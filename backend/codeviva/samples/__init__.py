"""A small class to try CodeViva with. The students and their projects are made up."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ..errors import Problem

COURSE = "Sample class"
_LINK = "sample:"  # in place of an address on GitHub
_HERE = Path(__file__).parent


@dataclass(frozen=True)
class Sample:
    student: str
    roll: str
    project: str
    commits: tuple[tuple[str, str, str], ...]  # day, who, and which files or folders
    author: str = ""  # in the group project: only this person's code

    @property
    def link(self) -> str:
        return _LINK + self.project

    @property
    def repo(self) -> str:
        return f"sample/{self.project}"


CLASS = (
    Sample("Ayesha", "S-01", "clinic-booking", (
        ("2026-10-05", "Ayesha", "README.md backend/db.py"),
        ("2026-10-19", "Ayesha", "backend/auth.py"),
        ("2026-11-02", "Ayesha", "backend/booking.py backend/reminders.py"),
        ("2026-11-16", "Ayesha", "backend/app.py backend/test_booking.py"),
        ("2026-12-07", "Ayesha", "."),
    )),
    Sample("Bilal", "S-02", "salon-booking", (("2026-12-13", "Bilal", "."),)),
    Sample("Hina", "S-03", "canteen-orders", (
        ("2026-10-12", "Hina", "README.md server/server.js server/models"),
        ("2026-11-01", "Hina", "server/controllers server/middleware"),
        ("2026-11-20", "Sara", "client/src/components client/src/api.js"),
        ("2026-12-02", "Hina", "server/routes"),
        ("2026-12-09", "Sara", "."),
    ), author="Hina"),
    Sample("Usman", "S-04", "library-desk", (
        ("2026-10-08", "Usman", "README.md src/main/java/library/Book.java src/main/java/library/Member.java"),
        ("2026-11-05", "Usman", "src/main"),
        ("2026-11-28", "Usman", "."),
    )),
    Sample("Sana", "S-05", "gym-members", (
        ("2026-10-15", "Sana", "README.md Models Data"),
        ("2026-11-11", "Sana", "Services"),
        ("2026-12-04", "Sana", "."),
    )),
    Sample("Hamza", "S-06", "flat-prices", (
        ("2026-10-20", "Hamza", "README.md explore.ipynb clean.py"),
        ("2026-11-24", "Hamza", "train.py"),
        ("2026-12-11", "Hamza", "."),
    )),
    Sample("Zainab", "S-07", "complaint-box", (
        ("2026-10-25", "Zainab", "README.md config.php login.php register.php"),
        ("2026-11-18", "Zainab", "functions.php report.php index.php"),
        ("2026-12-08", "Zainab", "."),
    )),
    Sample("Omar", "S-08", "parking-lot", (
        ("2026-11-03", "Omar", "README.md Vehicle.h Vehicle.cpp"),
        ("2026-11-30", "Omar", "."),
    )),
)  # fmt: skip


def is_sample(link: str) -> bool:
    return link.startswith(_LINK)


def copy_sample(link: str, into: Path) -> None:
    """Put a sample project where a clone would be, with a history."""
    sample = next((sample for sample in CLASS if sample.link == link), None)
    if sample is None:
        raise Problem("There is no such sample.")
    shutil.copytree(_HERE / sample.project, into, ignore=shutil.ignore_patterns("__pycache__"))
    _git(into, "init", "-q")
    for day, who, paths in sample.commits:
        when = f"{day}T12:00:00+05:00"
        signature = {
            f"GIT_{role}_{what}": value
            for role in ("AUTHOR", "COMMITTER")
            for what, value in (("NAME", who), ("EMAIL", f"{who.lower()}@example.com"), ("DATE", when))
        }
        _git(into, "add", "-f", "--", *paths.split())
        _git(into, "commit", "-q", "-m", "Work on it", environment=signature)


def _git(root: Path, *command: str, environment: dict[str, str] | None = None) -> None:
    """Without the settings of this computer, which could want to sign or to check a commit."""
    settings = ("commit.gpgsign=false", f"core.hooksPath={os.devnull}", "core.autocrlf=false")
    try:
        subprocess.run(
            ["git", "-C", str(root), *(part for setting in settings for part in ("-c", setting)), *command],
            env={**os.environ, **(environment or {})},
            check=True,
            capture_output=True,
            timeout=60,
        )
    except FileNotFoundError:
        raise Problem("Git is not installed on this computer, so no repository can be read.") from None
