"""One viva from beginning to end: clone, read, look for questions, write them, check them."""

from __future__ import annotations

import logging
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from langchain_core.language_models import BaseChatModel

from .alike import fingerprints
from .archive import for_archive
from .atlas import draw
from .card import Origin, make_card
from .errors import Problem
from .pick import MINUTES_EACH, by_person, by_worth, in_order, pick
from .probes import find_all
from .probes.base import Finding
from .project import Project, read_project
from .repo import RepoLink, clone, read_link
from .samples import copy_sample, is_sample
from .settings import Settings
from .store import Reading, Store
from .writer import Question, write
from .writer.model import Model

log = logging.getLogger(__name__)

Clone = Callable[[RepoLink, Path, str], None]

_MOST_SPARE = 300


class Preparer:
    """Does the slow part in the background, and tells the store how far it is."""

    def __init__(
        self, store: Store, settings: Settings, copy: Clone = clone, model: Model | None = None
    ) -> None:
        self._store = store
        self._settings = settings
        self._clone = copy
        self._model = model or Model(settings.model, settings.calls_per_minute)

    def run(self, viva_id: int) -> None:
        try:
            self._prepare(viva_id)
        except Problem as problem:
            self._store.fail(viva_id, str(problem))
        except Exception:
            log.exception("Viva %d could not be prepared", viva_id)
            self._store.fail(
                viva_id,
                "Something went wrong while reading this repository. The log of the server has the details.",
            )

    def _prepare(self, viva_id: int) -> None:
        viva = self._store.viva(viva_id)
        if viva is None:
            return  # deleted while it was waiting

        def now(step: str) -> None:
            self._store.set_step(viva_id, step)

        now("Copying the repository")
        project, origin = self._read(viva["link"], lambda: now("Reading the code"))

        now("Looking for what is worth asking")
        findings = find_all(project)
        total = len(findings)
        if viva["author"]:
            findings = by_person(findings, project.history, viva["author"])
        count = viva["minutes"] // MINUTES_EACH
        chosen = pick(findings, project, count + max(3, count // 2))
        if not chosen:
            raise Problem(
                "There is too little code here to ask about."
                if not viva["author"]
                else f"There is too little code by “{viva['author']}” here to ask about."
            )

        model, notes = self._get_model()
        now(f"Writing the questions with {self._settings.model}" if model else "Writing the questions")
        sheet = write(
            chosen, project, viva["repo"], model, self._settings.model, self._settings.questions_per_call
        )
        if len(chosen) < count:
            notes.append(
                f"Only {len(chosen)} different questions could be made. The project is small, or most of its code is of one kind."
            )

        now("Drawing the map")
        atlas = draw(project)
        written = {id(question.finding): question for question in sheet.questions}

        def card(question: Question, painted: bool = True) -> dict[str, Any]:
            return make_card(question, project, origin, atlas.number.get(question.finding.unit), painted)

        self._store.finish(
            viva_id,
            _report(project, origin, total, [*notes, *sheet.notes], self._settings.model if model else ""),
            asked=[card(written[id(finding)]) for finding in in_order(chosen[:count])],
            spare=[
                *(card(written[id(finding)]) for finding in chosen[count:]),
                *(
                    card(Question.plain(finding), painted=False)
                    for finding in _others(findings, chosen, project)
                ),
            ],
            reading=Reading(for_archive(project), atlas.as_json(), fingerprints(project)),
            sketch=atlas.sketch(),
        )

    def _read(self, link: str, copied: Callable[[], None]) -> tuple[Project, Origin]:
        """The project, and where it is from. The copy is deleted again at the end of this."""
        with tempfile.TemporaryDirectory(prefix="codeviva-", ignore_cleanup_errors=True) as folder:
            root = Path(folder) / "repo"
            if is_sample(link):
                copy_sample(link, root)
                url = ""
            else:
                repo = read_link(link)
                self._clone(repo, root, self._settings.github_token)
                url = repo.url
            copied()
            project = read_project(root)
        return project, Origin(url, project.history.commit if url else "")

    def _get_model(self) -> tuple[BaseChatModel | None, list[str]]:
        """The model, or a note on why there is none. The viva goes on without it."""
        if not self._model:
            return None, []
        try:
            return self._model.get(), []
        except Problem as problem:
            return None, [f"The questions are the plain ones. {problem}"]


def _others(findings: list[Finding], chosen: list[Finding], project: Project) -> list[Finding]:
    """What else could be asked, the best first. The teacher can look through it and pick something."""
    taken = {finding.draft.question for finding in chosen}
    others = []
    for finding in by_worth(findings, project):
        if finding.draft.question not in taken:
            taken.add(finding.draft.question)
            others.append(finding)
    return others[:_MOST_SPARE]


def _report(project: Project, origin: Origin, findings: int, notes: list[str], model: str) -> dict[str, Any]:
    history = project.history
    if project.too_many:
        notes = [f"The repository is very large. {project.too_many} files were left out.", *notes]
    return {
        "url": origin.url,
        "commit": origin.commit,
        "languages": project.languages(),
        "files": len(project.files),
        "lines": project.lines,
        "functions": sum(unit.is_code for unit in project.units),
        "not_theirs": project.not_theirs,
        "findings": findings,
        "history": {
            "commits": history.commits,
            "first": history.first,
            "last": history.last,
            "biggest": round(history.biggest, 3),
            "people": [[name, round(share, 3)] for name, share in history.people[:8]],
            "growth": history.growth(),
        },
        "notes": notes,
        "model": model,
    }
