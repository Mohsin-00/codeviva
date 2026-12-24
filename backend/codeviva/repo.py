"""Getting a repository from GitHub, and choosing what to read in it.

A student decides what is in the repository, so it is treated like any other upload from a
stranger: nothing in it is run, links to files outside of it are not followed, and there is
a limit to its size.
"""

from __future__ import annotations

import base64
import os
import re
import subprocess
import tempfile
import time
from collections import Counter, defaultdict
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from .code.languages import BY_EXTENSION, Lang
from .code.notebook import notebook_source
from .code.secrets import mask_secrets
from .errors import Problem

MAX_CLONE_MB = 400
MAX_CLONE_SECONDS = 180
MAX_FILE_BYTES = 400_000
MAX_CODE_BYTES = 2_500_000

_LINK = re.compile(
    r"""^(?:https?://(?:www\.)?github\.com/|(?:www\.)?github\.com/|git@github\.com:)
        (?P<owner>[A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/
        (?P<name>[A-Za-z0-9._-]{1,100}?)(?:\.git)?
        (?:/(?:tree|blob|commits)/(?P<branch>[^/?\#\s]+)[^\s]*|/?(?:[?\#][^\s]*)?)$""",
    re.VERBOSE,
)


@dataclass(frozen=True)
class RepoLink:
    owner: str
    name: str
    branch: str = ""

    @property
    def url(self) -> str:
        return f"https://github.com/{self.owner}/{self.name}"

    @property
    def label(self) -> str:
        return f"{self.owner}/{self.name}"


def read_link(link: str) -> RepoLink:
    """Take apart whatever was copied from the address bar."""
    match = _LINK.match(link.strip())
    if match is None or match["name"] in (".", ".."):
        raise Problem(
            "That does not look like a link to a GitHub repository. "
            "It should be like https://github.com/student/project"
        )
    return RepoLink(match["owner"], match["name"], match["branch"] or "")


# ---------------------------------------------------------------- cloning


def clone(link: RepoLink, into: Path, token: str = "") -> None:
    command = [
        "git",
        "-c", "core.symlinks=false",  # a link to /etc/passwd arrives as a text file, not a link
        "-c", f"core.hooksPath={os.devnull}",
        "clone", "--quiet", "--single-branch", "--no-tags",
        *(["--branch", link.branch] if link.branch else []),
        "--", f"{link.url}.git", str(into),
    ]  # fmt: skip
    environment = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"}
    if token:
        # By environment, because arguments can be read by every user of the machine.
        login = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        environment |= {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
            "GIT_CONFIG_VALUE_0": f"Authorization: Basic {login}",
        }
    with tempfile.TemporaryFile() as said:
        try:
            git = subprocess.Popen(
                command, env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=said
            )
        except FileNotFoundError:
            raise Problem("Git is not installed on this computer, so no repository can be read.") from None
        _wait(git, into)
        said.seek(0)
        complaint = said.read().decode("utf-8", "replace")
    if git.returncode != 0:
        raise Problem(_explain(complaint, link, has_token=bool(token)))


def _wait(git: subprocess.Popen[bytes], into: Path) -> None:
    """Let git work, but not for ever and not without a limit to the size."""
    deadline = time.monotonic() + MAX_CLONE_SECONDS
    while git.poll() is None:
        too_big = _megabytes(into) > MAX_CLONE_MB
        if too_big or time.monotonic() > deadline:
            git.kill()
            git.wait()
            raise Problem(
                f"This repository is larger than {MAX_CLONE_MB} MB. Large files such as datasets "
                "or node_modules have probably been committed."
                if too_big
                else f"GitHub took longer than {MAX_CLONE_SECONDS // 60} minutes to send this repository."
            )
        time.sleep(0.2)


def _megabytes(folder: Path) -> float:
    total = 0
    for root, _, names in os.walk(folder):
        for name in names:
            with suppress(OSError):  # git moves files about while it works
                total += os.lstat(os.path.join(root, name)).st_size
    return total / 1_000_000


def _explain(complaint: str, link: RepoLink, has_token: bool) -> str:
    said = complaint.lower()
    if "remote branch" in said and "not found" in said:
        return f"{link.label} has no branch called {link.branch}."
    if any(sign in said for sign in ("could not read username", "not found", "authentication failed", "403")):
        return f"GitHub has no public repository at {link.label}. Check the link, or ask the student to " + (
            "give the account behind CODEVIVA_GITHUB_TOKEN access to it."
            if has_token
            else "make it public. For private repositories, see CODEVIVA_GITHUB_TOKEN in the README."
        )
    if "could not resolve host" in said or "failed to connect" in said:
        return "GitHub could not be reached. Check the internet connection and try again."
    last = (complaint.strip().splitlines() or ["no reason given"])[-1]
    return f"Git could not copy {link.label}: {last}"


def _git(root: Path, *command: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(root), "-c", "core.quotePath=false", *command],
        capture_output=True,
        timeout=60,
        check=False,
    )
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else ""


# ---------------------------------------------------------------- choosing files

_OTHERS_FOLDERS = re.compile(
    r"(^|/)(\.[^/]+|node_modules|bower_components|vendor|third_party|external|dist|build|out|target|bin|obj|"
    r"venv|env|virtualenv|site-packages|__pycache__|migrations|coverage|Pods|packages/[^/]+\.\d[^/]*|"
    r"wwwroot/lib|static/(?:vendor|admin|rest_framework)|assets/(?:vendor|plugins)|components/ui)/",
    re.IGNORECASE,
)
_OTHERS_FILES = re.compile(
    r"(^|/)(manage\.py|wsgi\.py|asgi\.py|setup\.py|reportWebVitals\.\w+|setupTests\.\w+|"
    r"service-?worker\.\w+|registerServiceWorker\.\w+|gulpfile\.js|Gruntfile\.js|mvnw.*|"
    r"(?:jquery|bootstrap|popper|modernizr|angular|vue|react|swiper|slick|owl\.carousel|aos|"
    r"sweetalert2?|datatables|select2)(?:[.-][\w.-]+)?\.js|AssemblyInfo\.cs|[^/]*\.min\.js|[^/]*\.bundle\.js|"
    r"[^/]*\.config\.[cm]?[jt]s|[^/]*\.d\.ts|[^/]*\.designer\.cs|[^/]*\.g\.cs|[^/]*_pb2(_grpc)?\.py|"
    r"[^/]*\.generated\.\w+)$",
    re.IGNORECASE,
)
_GENERATED = re.compile(r"(auto-?generated|@generated|code generated by|do not edit)", re.IGNORECASE)
_NOT_WORTH_READING = re.compile(
    r"(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|poetry\.lock|\.csv|\.svg|\.map)$"
)


@dataclass
class Source:
    """What is read from a repository before any of it is understood."""

    code: list[tuple[str, bytes, Lang]] = field(default_factory=list)
    mentions: Counter[str] = field(default_factory=Counter)  # how often each name is in any file
    not_theirs: int = 0  # files that a tool or a library put there
    too_many: int = 0  # files beyond the limit


def read_source(root: Path) -> Source:
    source = Source()
    size = 0
    for path in _tracked(root):
        others = bool(_OTHERS_FOLDERS.search(path) or _OTHERS_FILES.search(path))
        lang = BY_EXTENSION.get(Path(path).suffix.lower())
        if others:
            source.not_theirs += lang is not None
            continue
        if _NOT_WORTH_READING.search(path):
            continue
        raw = _read(root / path, limit=MAX_FILE_BYTES * (10 if path.endswith(".ipynb") else 1))
        if raw is None:
            continue
        source.mentions.update(re.findall(r"[A-Za-z_$][\w$]*", raw))
        if path.endswith(".ipynb"):
            raw = notebook_source(raw)
        if lang is None or not raw.strip():
            continue
        if _looks_generated(raw):
            source.not_theirs += 1
            continue
        code = mask_secrets(raw).encode("utf-8")
        if size + len(code) > MAX_CODE_BYTES:
            source.too_many += 1
            continue
        size += len(code)
        source.code.append((path, code, lang))
    return source


def _tracked(root: Path) -> list[str]:
    """The files in the last commit. Links and submodules have modes of their own."""
    listed = _git(root, "ls-files", "--stage", "-z")
    paths = []
    for entry in listed.split("\0"):
        details, _, path = entry.partition("\t")
        if path and details[:6] in ("100644", "100755"):
            paths.append(path)
    return paths


def _read(path: Path, limit: int) -> str | None:
    try:
        if path.is_symlink() or path.stat().st_size > limit:
            return None
        raw = path.read_bytes()
    except OSError:
        return None  # a name that this file system does not allow
    code = "utf-8-sig"
    if b"\0" in raw[:8000]:
        if raw[:2] not in (b"\xff\xfe", b"\xfe\xff"):
            return None  # a picture or a program
        code = "utf-16"
    return raw.decode(code, "replace").replace("\r\n", "\n")


def _looks_generated(source: str) -> bool:
    rows = source.split("\n")
    if _GENERATED.search("\n".join(rows[:5])):
        return True
    return len(source) > 5000 and len(source) / len(rows) > 250  # minified


# ---------------------------------------------------------------- history


@dataclass
class History:
    commit: str = ""
    commits: int = 0
    first: str = ""  # dates, as 2026-12-24
    last: str = ""
    biggest: float = 0.0  # the share of all lines that came in with the largest commit
    people: list[tuple[str, float]] = field(default_factory=list)  # name, share of the lines
    by_file: dict[str, Counter[str]] = field(default_factory=dict)  # path -> lines by each person
    since: dict[str, str] = field(default_factory=dict)  # path -> the date of its first commit
    by_day: Counter[tuple[str, str]] = field(default_factory=Counter)  # (date, name) -> lines

    def author_of(self, path: str) -> str:
        lines = self.by_file.get(path)
        return lines.most_common(1)[0][0] if lines else ""

    def growth(self, most: int = 90) -> dict[str, Any]:
        """When the code came in, and from whom: blocks with a date, a name and a share of all lines.

        A long time is cut into at most so many pieces. `days` says how many are in one of them.
        """
        who = [name for name, share in self.people if share >= 0.05][:5]
        days = {}
        for (day, name), lines in self.by_day.items():
            with suppress(ValueError):  # the date of a commit can be made up
                if name in who:
                    days[date.fromisoformat(day), name] = lines
        if not days:
            return {}
        begin, end = min(days)[0], max(days)[0]
        width = (end - begin).days // most + 1
        pieces: Counter[tuple[date, str]] = Counter()
        for (day, name), lines in days.items():
            pieces[day - timedelta((day - begin).days % width), name] += lines
        everything = self.by_day.total()
        return {
            "from": begin.isoformat(),
            "to": end.isoformat(),
            "days": width,
            "blocks": [
                [day.isoformat(), name, round(lines / everything, 4)]
                for (day, name), lines in sorted(pieces.items())
            ],
        }


def read_history(root: Path, code_paths: set[str]) -> History:
    """Who wrote which file, and whether the work grew or arrived all at once."""
    history = History(commit=_git(root, "rev-parse", "HEAD").strip())
    log = _git(root, "log", "--no-renames", "--numstat", "-n", "3000", "--format=%x1e%aI%x1f%aE%x1f%aN")
    names: dict[str, str] = {}
    totals: Counter[str] = Counter()
    sizes: list[int] = []
    by_file: dict[str, Counter[str]] = defaultdict(Counter)
    for entry in log.split("\x1e")[1:]:
        head, _, body = entry.partition("\n")
        if head.count("\x1f") != 2:
            continue  # a name with such a sign in it
        when, address, name = head.split("\x1f")
        name = names.setdefault(address.lower(), name)  # one person may have several names
        day = when[:10]
        history.commits += 1
        history.first = min(history.first or day, day)  # the dates can go back and forth
        history.last = max(history.last, day)
        size = 0
        for row in body.strip().split("\n"):
            added, _, rest = row.partition("\t")
            path = rest.partition("\t")[2]
            if path in code_paths and added.isdigit():
                by_file[path][name] += int(added)
                history.since[path] = day  # the log begins with the newest
                size += int(added)
        totals[name] += size
        sizes.append(size)
        if size:
            history.by_day[day, name] += size
    everything = sum(sizes)
    if everything:
        history.biggest = max(sizes) / everything
        history.people = [(name, lines / everything) for name, lines in totals.most_common() if lines]
    history.by_file = dict(by_file)
    return history
