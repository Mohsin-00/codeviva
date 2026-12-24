"""Links, cloning, and what is read from a repository that somebody else controls."""

from __future__ import annotations

import os
import subprocess
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import pytest

from codeviva import repo
from codeviva.errors import Problem
from codeviva.repo import History, RepoLink, clone, read_history, read_link, read_source


@pytest.mark.parametrize(
    "link, expected",
    [
        ("https://github.com/ali/shop", RepoLink("ali", "shop")),
        ("  github.com/ali/shop.git ", RepoLink("ali", "shop")),
        ("https://www.github.com/ali/shop/", RepoLink("ali", "shop")),
        ("https://github.com/ali/shop/tree/dev/src", RepoLink("ali", "shop", "dev")),
        ("https://github.com/ali/shop?tab=readme-ov-file#top", RepoLink("ali", "shop")),
        ("git@github.com:ali/shop.git", RepoLink("ali", "shop")),
        ("https://github.com/ali/shop.js", RepoLink("ali", "shop.js")),
    ],
)
def test_links_from_the_address_bar(link: str, expected: RepoLink) -> None:
    assert read_link(link) == expected


@pytest.mark.parametrize(
    "link",
    ["", "shop", "https://gitlab.com/ali/shop", "https://github.com/ali", "file:///etc/passwd", "--upload-pack=touch x",
     "https://github.com/ali/..", "https://github.com/ali/shop --config=x", "https://github.com.evil.com/a/b"],
)  # fmt: skip
def test_other_links_are_refused(link: str) -> None:
    with pytest.raises(Problem):
        read_link(link)


def git(folder: Path, *command: str, name: str = "Ali") -> None:
    who = {
        "GIT_AUTHOR_NAME": name,
        "GIT_AUTHOR_EMAIL": f"{name}@x.pk",
        "GIT_COMMITTER_NAME": name,
        "GIT_COMMITTER_EMAIL": f"{name}@x.pk",
    }
    subprocess.run(
        ["git", "-C", str(folder), *command], check=True, capture_output=True, env={**os.environ, **who}
    )


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q", "-b", "main")
    return tmp_path


def commit(folder: Path, files: dict[str, str], name: str = "Ali") -> None:
    for path, content in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(content, encoding="utf-8", newline="\n")
    git(folder, "add", "-A", "-f")
    git(folder, "commit", "-q", "-m", "work", name=name)


def test_only_the_students_own_code_is_read(folder: Path) -> None:
    commit(
        folder,
        {
            "app.py": "x = 1\n",
            "node_modules/lib/index.js": "x\n",
            "static/jquery-3.6.min.js": "x\n",
            "api_pb2.py": "x = 1\n",
            "made.py": "# Auto-generated. Do not edit.\nx = 1\n",
            "bundle.js": "a" * 9000,
            "notes.txt": "helper is mentioned here\n",
        },
    )
    source = read_source(folder)
    assert [path for path, _, _ in source.code] == ["app.py"]
    assert source.not_theirs == 5
    assert source.mentions["helper"] == 1


def test_secrets_are_masked_while_the_files_are_read(folder: Path) -> None:
    commit(folder, {"app.py": 'API_KEY = "a1b2c3d4e5f6"\nx = 1\n'})
    [(_, code, _)] = read_source(folder).code
    assert b"a1b2c3d4e5f6" not in code
    assert code.count(b"\n") == 2  # the line numbers stay right


def test_files_from_windows_are_read_like_all_others(folder: Path) -> None:
    code = "x = 1\ny = 2\n"
    commit(folder, {"plain.py": code})
    (folder / "crlf.py").write_bytes(code.replace("\n", "\r\n").encode("utf-8-sig"))
    (folder / "from_powershell.py").write_bytes(code.replace("\n", "\r\n").encode("utf-16"))
    (folder / "picture.py").write_bytes(b"\x89PNG\0\0")
    git(folder, "-c", "core.autocrlf=false", "add", "-A")
    git(folder, "commit", "-q", "-m", "more")

    read = {path: found.decode() for path, found, _ in read_source(folder).code}
    assert read == {"plain.py": code, "crlf.py": code, "from_powershell.py": code}


@pytest.mark.skipif(os.name == "nt", reason="Windows needs special rights to make links")
def test_a_link_out_of_the_repository_is_not_followed(
    folder: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    outside = tmp_path_factory.mktemp("outside") / "secret.py"
    outside.write_text("the_secret = 1\n", encoding="utf-8")
    commit(folder, {"app.py": "x = 1\n"})
    (folder / "leak.py").symlink_to(outside)
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "link")

    assert [path for path, _, _ in read_source(folder).code] == ["app.py"]

    copy = tmp_path_factory.mktemp("copy") / "repo"
    copy_locally(folder, copy)
    assert not (copy / "leak.py").is_symlink()
    assert "the_secret" not in (copy / "leak.py").read_text(encoding="utf-8")


def copy_locally(origin: Path, into: Path) -> None:
    """The real clone, from a folder on this computer in place of GitHub."""

    class Local(RepoLink):
        @property
        def url(self) -> str:
            return f"{origin}/"  # `clone` adds ".git", which is the folder with the history

    clone(Local("ali", "shop"), into)


def test_history_says_who_wrote_what_and_how_it_grew(folder: Path) -> None:
    commit(folder, {"a.py": "x = 1\n" * 90})
    commit(folder, {"b.py": "y = 1\n" * 10}, name="Sara")
    history = read_history(folder, {"a.py", "b.py"})
    assert history.commits == 2
    assert history.people == [("Ali", 0.9), ("Sara", 0.1)]
    assert history.biggest == 0.9
    assert history.author_of("b.py") == "Sara"
    assert len(history.commit) == 40
    assert [block[1:] for block in history.growth()["blocks"]] == [["Ali", 0.9], ["Sara", 0.1]]


def test_a_strange_name_does_not_stop_the_reading(folder: Path) -> None:
    commit(folder, {"a.py": "x = 1\n"})
    commit(folder, {"b.py": "y = 1\n"}, name="Sa\x1era")
    commit(folder, {"c.py": "z = 1\n"}, name="A\x1fli")
    assert read_history(folder, {"a.py", "b.py", "c.py"}).people == [("Ali", 1.0)]


def test_a_long_time_is_cut_into_pieces() -> None:
    begin = date(2024, 9, 1)
    lines = Counter({((begin + timedelta(n)).isoformat(), "Ali"): 1 for n in range(480)})
    lines += Counter({("2024-09-03", "Sara"): 30, ("0000-00-00", "Ali"): 9, ("2031-01-01", "Bot"): 1})
    growth = History(people=[("Ali", 0.94), ("Sara", 0.058), ("Bot", 0.002)], by_day=lines).growth(most=48)
    assert (growth["from"], growth["to"], growth["days"]) == ("2024-09-01", "2025-12-24", 10)
    assert len(growth["blocks"]) == 49
    assert growth["blocks"][:2] == [["2024-09-01", "Ali", 0.0192], ["2024-09-01", "Sara", 0.0577]]
    assert growth["blocks"][2][0] == "2024-09-11"
    assert History().growth() == {}


def test_what_git_says_is_put_into_words() -> None:
    said = repo._explain(
        "fatal: could not read Username for 'https://github.com'", RepoLink("ali", "nope"), has_token=False
    )
    assert "no public repository at ali/nope" in said
    assert "no branch called dev" in repo._explain(
        "Remote branch dev not found", RepoLink("a", "b", "dev"), has_token=False
    )
