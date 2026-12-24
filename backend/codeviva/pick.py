"""Choosing the questions for one viva.

The probes find far more than anyone can ask in ten minutes. Taking the best ones by weight
would give five questions about the same function. So each question that is chosen makes the
ones like it less attractive: from the same function, the same file, or of the same kind.
"""

from __future__ import annotations

from collections import Counter

from .errors import Problem
from .probes.base import EXPLAIN, FIND, TRACE, WARM_UP, Finding
from .project import Project
from .repo import History

MINUTES_EACH = 2

# What is left of a finding's value for each question already chosen that shares this with it.
_SAME_SUBJECT = 0.12
_SAME_NAME = 0.3  # often a copy of the same function in another file
_SAME_KIND = 0.25
_SAME_STYLE = 0.75
_SAME_FILE = 0.6
_SAME_FOLDER = 0.9


def pick(findings: list[Finding], project: Project, count: int) -> list[Finding]:
    """The most telling questions that are not too much alike, the best one first.

    A small project may give fewer than `count`. The same question about five files would not
    tell a teacher more than the same question about two.
    """
    most_of_a_kind = max(2, count // 6)
    pool = by_worth(findings, project)
    worth = {id(f): _worth(f, project) for f in pool}
    chosen: list[Finding] = []
    used: Counter[tuple[str, str]] = Counter()
    while pool and len(chosen) < count:
        best = max(pool, key=lambda f: worth[id(f)] * _freshness(f, used))
        chosen.append(best)
        used.update(_traits(best).items())
        pool = [
            f
            for f in pool
            if f is not best
            and f.draft.question != best.draft.question
            and used["kind", f.kind] < most_of_a_kind
        ]
    return chosen


def _worth(finding: Finding, project: Project) -> float:
    return finding.weight * project.importance(finding.unit)


def by_worth(findings: list[Finding], project: Project) -> list[Finding]:
    """All of them, the most telling first, and always in the same order."""
    worth = {id(f): _worth(f, project) for f in findings}
    return sorted(findings, key=lambda f: (-worth[id(f)], f.unit.id, f.kind))


def _traits(finding: Finding) -> dict[str, str]:
    path = finding.unit.path
    return {
        "subject": finding.subject or finding.unit.id,
        "name": finding.subject or finding.unit.name,
        "kind": finding.kind,
        "style": finding.style,
        "file": path,
        "folder": path.rpartition("/")[0],
    }


def _freshness(finding: Finding, used: Counter[tuple[str, str]]) -> float:
    """From 1 for something new down to almost 0 for more of the same."""
    seen = {trait: used[trait, value] for trait, value in _traits(finding).items()}
    left = _SAME_KIND ** seen["kind"] * _SAME_STYLE ** seen["style"]
    left *= _SAME_FILE ** seen["file"] * _SAME_FOLDER ** seen["folder"]
    # The same function has the same name, which should not count twice.
    return left * (_SAME_SUBJECT ** seen["subject"] if seen["subject"] else _SAME_NAME ** seen["name"])


def in_order(chosen: list[Finding]) -> list[Finding]:
    """From easy to hard, beginning with a question that lets the student talk."""
    openers = {EXPLAIN: 0, FIND: 1, TRACE: 2}
    ranked = sorted(chosen, key=lambda f: (f.level, openers.get(f.style, 3)))
    if ranked and ranked[0].level != WARM_UP:
        ranked.sort(key=lambda f: (f.level, f.unit.complexity))
    return ranked


def by_person(findings: list[Finding], history: History, person: str) -> list[Finding]:
    """Only code that one member of a group has written most of."""
    wanted = person.strip().lower()
    names = [name for name, _ in history.people]
    matching = [name for name in names if wanted in name.lower()]
    if not matching:
        known = ", ".join(names[:8]) or "none"
        raise Problem(
            f"Nobody called “{person}” has committed code here. The names on the commits are: {known}."
        )
    return [f for f in findings if history.author_of(f.unit.path) in matching]
