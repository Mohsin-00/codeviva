"""A project made from a few lines of code, without Git and without files, and the server for a test."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path, PurePosixPath
from typing import Any

from fastapi.testclient import TestClient

from codeviva.code.languages import BY_EXTENSION
from codeviva.code.secrets import mask_secrets
from codeviva.errors import Problem
from codeviva.main import create_app
from codeviva.prepare import Preparer
from codeviva.probes.base import PROBES, Finding
from codeviva.project import Project, understand
from codeviva.repo import RepoLink, Source
from codeviva.settings import Settings
from codeviva.store import Store
from codeviva.writer.model import Model

SAMPLES = Path(__file__).parents[1] / "codeviva" / "samples"
SAMPLE = SAMPLES / "clinic-booking"
NEW = {"student": "Ayesha", "link": "https://github.com/ayesha/clinic", "minutes": 20}


def project_of(files: dict[str, str]) -> Project:
    source = Source()
    for path, code in files.items():
        code = code.strip("\n") + "\n"
        source.mentions.update(re.findall(r"[A-Za-z_$][\w$]*", code))
        lang = BY_EXTENSION[PurePosixPath(path).suffix]
        source.code.append((path, mask_secrets(code).encode(), lang))
    return understand(source)


def sample_project(name: str = "clinic-booking") -> Project:
    root = SAMPLES / name
    return project_of(
        {
            path.relative_to(root).as_posix(): path.read_text(encoding="utf-8")
            for path in sorted(root.rglob("*"))
            if path.suffix in BY_EXTENSION and path.suffix != ".ipynb"
        }
    )


def findings(kind: str, files: dict[str, str]) -> list[Finding]:
    project = project_of(files)
    return [found for unit in project.units for found in PROBES[kind].run(unit, project)]


# ---------------------------------------------------------------- the server


def from_samples(link: RepoLink, into: Path, token: str) -> None:
    """In place of GitHub. `…/ayesha/clinic` is the clinic, and `…/anyone/salon-booking` the salon."""
    if link.name == "missing":
        raise Problem(f"GitHub has no public repository at {link.label}.")
    folder = SAMPLES / link.name
    shutil.copytree(folder if folder.is_dir() else SAMPLE, into)
    who = {f"GIT_{role}_{what}": "Ayesha" for role in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")}
    for command in (["init", "-q"], ["add", "-A", "-f"], ["commit", "-q", "-m", "all"]):
        subprocess.run(["git", "-C", str(into), *command], check=True, env={**os.environ, **who})


def server(
    folder: Path,
    model: Model | None = None,
    model_name: str = "",
    base_url: str = "http://localhost",
    **settings: Any,
) -> TestClient:
    chosen = Settings(
        **{
            "model": model.name if model else model_name,
            "database": folder / "test.db",
            "web": folder / "none",
            **settings,
        }
    )
    store = Store(chosen.database)
    preparer = Preparer(store, chosen, copy=from_samples, model=model)
    return TestClient(create_app(chosen, preparer, store, model=model), base_url=base_url)


def ready(client: TestClient, new: dict[str, Any] | None = None) -> dict[str, Any]:
    """Make a viva, and wait until its questions are there."""
    viva = client.post("/api/vivas", json={**NEW, **(new or {})}).json()
    return wait_for(client, viva["id"])


def wait_for(client: TestClient, viva_id: int) -> dict[str, Any]:
    deadline = time.monotonic() + 30
    viva = client.get(f"/api/vivas/{viva_id}").json()
    while viva["status"] == "working" and time.monotonic() < deadline:
        time.sleep(0.03)
        viva = client.get(f"/api/vivas/{viva_id}").json()
    return viva
