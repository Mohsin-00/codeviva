"""A question as it is stored and shown: the words, the answer guide, and the code it is about."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from .excerpt import rows, shown_lines
from .probes.base import AREA_OF, OWN, PROBES, STRETCH, WARM_UP
from .project import Project
from .writer import Question

Card = dict[str, Any]


@dataclass(frozen=True)
class Origin:
    """Where the code came from, to link to it on GitHub. Empty for the sample class."""

    url: str = ""
    commit: str = ""

    def link(self, path: str, lines: tuple[tuple[int, int], ...]) -> str:
        """To the commit that was read, so that it still fits after the student has pushed again."""
        if not self.url:
            return ""
        address = f"{self.url}/blob/{self.commit or 'HEAD'}/{quote(path)}"
        if path.endswith(".ipynb"):
            return address  # GitHub shows a notebook without line numbers
        first, last = min(lines), max(lines, key=lambda run: run[1])
        return f"{address}#L{first[0]}-L{last[1]}" if len(lines) == 1 else f"{address}#L{first[0]}"


def make_card(
    question: Question, project: Project, origin: Origin, tile: int | None, painted: bool = True
) -> Card:
    """`tile` is the number of the function on the map. `painted` puts the lines of code into the card.

    A spare question gets its lines when somebody looks at it, because most are never used.
    """
    finding, unit = question.finding, question.finding.unit
    history = project.history
    code: Card = {
        "path": unit.path,
        "language": unit.lang.label,
        "url": origin.link(unit.path, finding.lines),
        "focus": sorted({number for start, end in finding.lines for number in range(start, end + 1)}),
        "runs": [list(run) for run in shown_lines(finding)],
        "hidden": finding.hide_code,
        "author": history.author_of(unit.path) if len(history.people) > 1 else "",
        "tile": tile,
        "name": unit.name,
        "start": unit.start,
    }
    if painted:
        code["rows"] = rows(finding)
    return {
        "question": question.question,
        "good_answer": question.good_answer,
        "follow_up": question.follow_up,
        "weak_answer": question.weak_answer,
        "written_by": question.written_by,
        "plain": finding.draft.question,
        "kind": finding.kind,
        "topic": finding.topic,
        "style": finding.style,
        "level": finding.level,
        "code": code,
    }


def own_card(question: str, good_answer: list[str], teacher: str) -> Card:
    """A question that the teacher wrote. It has no code, and only the guide that was typed in."""
    return {
        "question": question,
        "good_answer": good_answer,
        "follow_up": "",
        "weak_answer": "",
        "written_by": teacher or "the teacher",
        "plain": question,
        "kind": "own",
        "topic": OWN,
        "style": "own",
        "level": 2,
        "code": None,
    }


def area_of(kind: str) -> str:
    return AREA_OF.get(kind, "Other")


def topic_of(kind: str) -> str:
    """What a kind of question is called, such as "Two people at the same moment"."""
    if kind == "own":
        return OWN
    if kind == "effect_left_running":
        return "An effect that never stops"
    return PROBES[kind].topic if kind in PROBES else "Walking through the code"


def place_for(card: Card, asked: list[Card]) -> int:
    """Where a new question goes so that the viva still leads from easy to hard."""
    if not asked:
        return 1
    level = min(max(card["level"], WARM_UP), STRETCH)
    later = [
        question["place"] for question in asked if question["level"] > level and question["mark"] is None
    ]
    after_marked = max((q["place"] for q in asked if q["mark"] is not None), default=0) + 1
    return max(min(later, default=len(asked) + 1), after_marked)
