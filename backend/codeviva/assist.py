"""What a teacher can ask for once the questions are there: one more, better words, or a second pair of ears."""

from __future__ import annotations

from typing import Any

from .archive import Archive
from .atlas import tile_of
from .card import Card, Origin, make_card
from .code.model import Unit
from .errors import Problem
from .excerpt import beginning, numbered
from .probes import find_in
from .probes.base import Finding
from .probes.calls import walk_through
from .project import Project
from .store import Store
from .writer import BY_RULE, write
from .writer.answer import hear
from .writer.model import Model


class Assistant:
    def __init__(self, store: Store, archive: Archive, model: Model) -> None:
        self._store = store
        self._archive = archive
        self._model = model

    def ask_about(self, viva_id: int, tile: int) -> Card:
        """A question about any function that the teacher points at on the map."""
        atlas = self._store.atlas(viva_id)
        if atlas is None or not 0 <= tile < len(atlas["tiles"]):
            raise Problem("There is no such place on the map.")
        place = atlas["tiles"][tile]
        project = self._archive.project(viva_id)
        unit = project.unit(atlas["files"][place["file"]]["path"], place["start"], place["name"])
        if unit is None:
            raise Problem("This function could not be found again.")
        return self._write(viva_id, walk_through(unit, project), project)

    def reword(self, viva_id: int, card: Card) -> Card:
        """The same question in the words of the model."""
        if not self._model:
            raise Problem("There is no language model. See “With a language model” in the README.")
        project = self._archive.project(viva_id)
        finding = _find_again(card, project)
        if finding is None:
            raise Problem("This question cannot be written again.")
        better = self._write(viva_id, finding, project)
        if better["written_by"] == BY_RULE:
            raise Problem(f"What {self._model.name} wrote did not match the code. The plain question stays.")
        return better

    def _write(self, viva_id: int, finding: Finding, project: Project) -> Card:
        viva = self._store.viva(viva_id) or {}
        chat = self._model.get() if self._model else None
        [question] = write([finding], project, viva["repo"], chat, self._model.name).questions
        origin = Origin(viva["report"]["url"], viva["report"]["commit"])
        return make_card(question, project, origin, tile_of(finding.unit, self._store.atlas(viva_id) or {}))

    def hear(self, viva_id: int, card: Card, answer: str) -> dict[str, Any]:
        """Compare an answer with the answer guide."""
        if not self._model:
            raise Problem("There is no language model to compare the answer. Tick the points yourself.")
        project = self._archive.project(viva_id)
        return hear(answer, card, _code_of(card, project), project, self._model.get(), self._model.name)


def _find_again(card: Card, project: Project) -> Finding | None:
    """The finding that a stored question was made from. The same code gives the same findings."""
    unit = _unit_of(card, project)
    if unit is None:
        return None
    if card["kind"] == "walk_through":
        return walk_through(unit, project)
    found = find_in([unit], project)
    return next((f for f in found if f.kind == card["kind"] and f.draft.question == card.get("plain")), None)


def _unit_of(card: Card, project: Project) -> Unit | None:
    code = card["code"]
    return project.unit(code["path"], code["start"], code["name"]) if code and "start" in code else None


def _code_of(card: Card, project: Project) -> str:
    """The lines a question is about, and the beginning of what they call."""
    unit = _unit_of(card, project)
    if unit is None:
        return ""
    parts = [
        f'<code file="{unit.path}">',
        "\n  …\n".join(numbered(unit.file, first, last) for first, last in card["code"]["runs"]),
        "</code>",
    ]
    for link in project.graph.runs(unit)[:3]:
        parts += [f'<code file="{link.callee.path}">', beginning(link.callee), "</code>"]
    return "\n".join(parts)
