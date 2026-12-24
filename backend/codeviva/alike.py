"""Finding the same code in the projects of two students, even if the names were changed.

A function is read as a row of signs. Every name that the student chose becomes the same sign, and
so does every text and every number. What belongs to the language or to a library stays as it is.
Short pieces of that row are turned into numbers, and some of them are kept: the "fingerprints" of
the function (Schleimer, Wilkerson and Aiken, 2003, as in MOSS). Two functions that share most of
their fingerprints do the same steps in the same order.

That is a reason to ask, and not a proof of anything: both may have used the same tutorial. What
most of a class has in common is probably from the teacher, so it does not count.
"""

from __future__ import annotations

import zlib
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from typing import Any, NamedTuple

from .code.listing import is_comment
from .code.model import Unit, line, text
from .project import Project

_PIECE = 9  # signs that are looked at together
_WINDOW = 5  # of so many pieces in a row, one is kept
_SHORTEST = 45  # signs; anything shorter looks like many other functions
_ALIKE = 0.5  # the share of fingerprints from which two functions are shown
_SAME_RUN = 6  # signs in a row that count as the same when two functions are laid side by side

_NAME, _TEXT, _NUMBER = "name", "text", "number"
_IMPORTS = {
    "import_statement", "import_from_statement", "import_declaration", "using_directive", "preproc_include",
    "package_declaration", "namespace_use_declaration",
}  # fmt: skip


class Sign(NamedTuple):
    sign: str
    line: int
    word: str  # what is really there


def signs(unit: Unit, foreign: frozenset[str]) -> list[Sign]:
    """The row of signs. `foreign` are the names that come from the language or a library."""
    lang = unit.lang
    found: list[Sign] = []
    stack = [unit.node]
    while stack:
        node = stack.pop()
        kind = node.type
        if node is not unit.node and node.id in unit.inner or kind in _IMPORTS or is_comment(node, unit.file):
            continue
        if kind == "decorator" and unit.kind == "file":
            continue  # `@app.route(…)` stands outside of the function, but says nothing about the file
        if kind in lang.strings or kind == "jsx_text":
            if text(node).strip():
                found.append(Sign(_TEXT, line(node), text(node)))
        elif kind in lang.numbers:
            found.append(Sign(_NUMBER, line(node), text(node)))
        elif node.child_count == 0:
            word = text(node)
            if "identifier" in kind or kind == "name":
                found.append(Sign(word if word in foreign or _in_markup(node) else _NAME, line(node), word))
            elif word not in ("", ";"):
                found.append(Sign(word, line(node), word))
        else:
            stack.extend(reversed(node.children))
    return found


def _in_markup(node: Any) -> bool:
    """`div` and `className` in JSX. The names of tags and attributes are not chosen by the student."""
    return (
        node.parent is not None
        and node.parent.type.startswith("jsx_")
        and "expression" not in node.parent.type
    )


def foreign_names(unit: Unit, project: Project) -> frozenset[str]:
    """What a function uses that is not from this project: `fetchall`, `useState`, `jsonify`."""
    called = {call.name for call in unit.calls} - project.defined
    return frozenset(called | project.graph.from_outside(unit.file))


def _worth_comparing(unit: Unit) -> bool:
    return unit.kind != "class" and not unit.file.is_test


def fingerprints(project: Project) -> list[dict[str, Any]]:
    """For every function that is long enough: where it is, and the numbers that stand for it."""
    found = []
    for unit in project.units:
        if not _worth_comparing(unit) or unit.length < 4:
            continue
        row = signs(unit, foreign_names(unit, project))
        if len(row) >= _SHORTEST:
            found.append(
                {
                    "path": unit.path,
                    "name": unit.name,
                    "start": unit.start,
                    "end": unit.end,
                    "family": unit.lang.family,
                    "prints": sorted(_winnow([s.sign for s in row])),
                }
            )
    return found


def _winnow(row: list[str]) -> set[int]:
    """The smallest number of every window. The same code gives the same ones, wherever it stands."""
    numbers = [zlib.crc32("\n".join(row[i : i + _PIECE]).encode()) for i in range(len(row) - _PIECE + 1)]
    return {min(numbers[i : i + _WINDOW]) for i in range(max(1, len(numbers) - _WINDOW + 1))}


# ---------------------------------------------------------------- comparing a class


def common(projects: list[dict[str, Any]]) -> set[int]:
    """The fingerprints that most of the class have: a template, or an example from the lecture."""
    spread: Counter[int] = Counter()
    for repo in {project["repo"]: project for project in projects}.values():
        spread.update({number for unit in repo["prints"] for number in unit["prints"]})
    many = max(4, len({project["repo"] for project in projects}) // 2 + 1)
    return {number for number, count in spread.items() if count >= many}


class Comparison:
    """All projects of a class, ready to be compared with each other."""

    def __init__(self, projects: list[dict[str, Any]]) -> None:
        self._projects = projects
        ignore = common(projects)
        # For each function what is left of its fingerprints, and for each fingerprint where it is.
        self._own: dict[tuple[int, int], set[int]] = {}
        self._where: dict[int, list[tuple[int, int]]] = defaultdict(list)
        for number, project in enumerate(projects):
            for index, unit in enumerate(project["prints"]):
                own = set(unit["prints"]) - ignore
                if len(own) < 0.5 * len(unit["prints"]):
                    continue  # nearly all of it is what everybody has
                self._own[number, index] = own
                for fingerprint in own:
                    self._where[fingerprint].append((number, index))

    def of(self, viva_id: int) -> list[dict[str, Any]]:
        """The functions of one project that are also in others, with the closest project first."""
        number = next((n for n, project in enumerate(self._projects) if project["id"] == viva_id), None)
        if number is None:
            return []
        mine = self._projects[number]
        possible: dict[int, list[tuple[float, int, int]]] = defaultdict(list)
        for index, unit in enumerate(mine["prints"]):
            own = self._own.get((number, index), set())
            hits = Counter(place for fingerprint in own for place in self._where[fingerprint])
            for (other, their_index), count in hits.items():
                theirs = self._projects[other]
                if other == number or theirs["repo"].lower() == mine["repo"].lower():
                    continue  # a group project has one repository for several students
                same = 2 * count / (len(own) + len(self._own[other, their_index]))
                if same >= _ALIKE and unit["family"] == theirs["prints"][their_index]["family"]:
                    possible[other].append((same, index, their_index))
        length = sum(unit["end"] - unit["start"] + 1 for unit in mine["prints"]) or 1
        found = []
        for other, candidates in possible.items():
            theirs = self._projects[other]
            pairs = [
                {
                    "mine": _place(mine["prints"][a]),
                    "theirs": _place(theirs["prints"][b]),
                    "same": round(same, 3),
                }
                for same, a, b in _best(candidates)
            ]
            shared = sum(pair["mine"]["end"] - pair["mine"]["start"] + 1 for pair in pairs)
            found.append(
                {
                    "viva": theirs["id"],
                    "student": theirs["student"],
                    "repo": theirs["repo"],
                    "share": round(min(1.0, shared / length), 3),
                    "pairs": pairs,
                }
            )
        return sorted(found, key=lambda other: (-len(other["pairs"]), -other["share"], other["viva"]))

    def overview(self) -> dict[int, list[dict[str, Any]]]:
        """For each viva: which others have the same code, and in how many functions."""
        found = {project["id"]: self.of(project["id"]) for project in self._projects}
        return {
            viva_id: [
                {"viva": other["viva"], "student": other["student"], "functions": len(other["pairs"])}
                for other in others
            ]
            for viva_id, others in found.items()
            if others
        }


def _best(candidates: list[tuple[float, int, int]]) -> list[tuple[float, int, int]]:
    """Which function goes with which, each one only once."""
    taken_mine: set[int] = set()
    taken_theirs: set[int] = set()
    pairs = []
    for same, mine, theirs in sorted(candidates, key=lambda entry: (-entry[0], entry[1], entry[2])):
        if mine not in taken_mine and theirs not in taken_theirs:
            taken_mine.add(mine)
            taken_theirs.add(theirs)
            pairs.append((same, mine, theirs))
    return pairs


def _place(unit: dict[str, Any]) -> dict[str, Any]:
    return {name: unit[name] for name in ("path", "name", "start", "end")}


# ---------------------------------------------------------------- two functions side by side


def side_by_side(mine: Unit, my_project: Project, theirs: Unit, their_project: Project) -> dict[str, Any]:
    """How much of two functions is the same, on which lines, and which names are different."""
    one = signs(mine, foreign_names(mine, my_project))
    two = signs(theirs, foreign_names(theirs, their_project))
    runs = _runs([s.sign for s in one], [s.sign for s in two])
    names: dict[str, Counter[str]] = defaultdict(Counter)
    for my_start, their_start, size in runs:
        for a, b in zip(one[my_start : my_start + size], two[their_start:], strict=False):
            if a.sign == _NAME:
                names[a.word][b.word] += 1
    renamed = []
    for name, partners in names.items():
        partner, count = partners.most_common(1)[0]
        if partner != name and count >= 0.6 * sum(partners.values()):
            renamed.append([name, partner, count])
    renamed.sort(key=lambda entry: -entry[2])
    return {
        "same": round(2 * sum(size for *_, size in runs) / max(1, len(one) + len(two)), 3),
        "renamed": [[name, partner] for name, partner, _ in renamed[:12]],
        "my_lines": _lines(one, [(start, size) for start, _, size in runs]),
        "their_lines": _lines(two, [(start, size) for _, start, size in runs]),
    }


def _runs(one: list[str], two: list[str]) -> list[tuple[int, int, int]]:
    """Where the same signs follow each other in both: the place in one, the place in two, and how many.

    Not single signs are compared but pieces of a few. A single one, such as a bracket, is all over the
    place, and trying out each of them would take very long for a page with a thousand lines.
    """
    pieces = [
        ["\n".join(row[i : i + _SAME_RUN]) for i in range(len(row) - _SAME_RUN + 1)] for row in (one, two)
    ]
    runs = []
    my_end = their_end = 0
    for a, b, count in SequenceMatcher(None, *pieces, autojunk=False).get_matching_blocks():
        if count:
            known = max(0, my_end - a, their_end - b)  # signs that are part of the run before, too
            size = count + _SAME_RUN - 1 - known
            runs.append((a + known, b + known, size))
            my_end, their_end = a + known + size, b + known + size
    return runs


def _lines(row: list[Sign], runs: list[tuple[int, int]]) -> list[int]:
    """The lines of which more than half is the same."""
    total = Counter(s.line for s in row)
    same = Counter(row[index].line for first, size in runs for index in range(first, first + size))
    return sorted(number for number, count in same.items() if count > 0.5 * total[number])
