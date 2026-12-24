"""Which lines of the code go with a question.

A short function is shown whole. Of a long one, only the beginning and the lines that the
question is about, with the gaps marked. The teacher and the language model get the same lines.
"""

from __future__ import annotations

from .code.listing import Line, bare_lines, paint
from .code.model import SourceFile, Unit
from .probes.base import Finding

_WHOLE = 48  # lines that still fit on a screen
_AROUND = 5
_SMALLEST_GAP = 3


def shown_lines(finding: Finding, whole: int = _WHOLE) -> list[tuple[int, int]]:
    """The runs of lines to show, from top to bottom."""
    unit = finding.unit
    if finding.show is not None:
        return [finding.show]
    if unit.length <= whole:
        return [(unit.start, unit.end)]
    wanted = [
        (max(unit.start, first - _AROUND), min(unit.end, last + _AROUND)) for first, last in finding.lines
    ]
    if unit.kind != "file":
        wanted.append((unit.start, min(unit.end, unit.start + 2)))
    wanted.sort()
    runs = [wanted[0]]
    for first, last in wanted[1:]:
        if first <= runs[-1][1] + _SMALLEST_GAP + 1:
            runs[-1] = (runs[-1][0], max(runs[-1][1], last))
        else:
            runs.append((first, last))
    return runs


def rows(finding: Finding) -> list[dict[str, int | Line]]:
    """The painted lines for the screen: {"n": 42, "t": [["def", "k"], …]}. A gap has no number."""
    found: list[dict[str, int | Line]] = []
    file = finding.unit.file
    for index, (first, last) in enumerate(shown_lines(finding)):
        if index:
            found.append({"n": 0, "t": []})
        found += [{"n": number, "t": line} for number, line in enumerate(paint(file, first, last), first)]
    return found


def for_model(finding: Finding) -> str:
    """The same lines as plain text, with their numbers and without comments."""
    parts = [numbered(finding.unit.file, first, last) for first, last in shown_lines(finding)]
    return "\n  …\n".join(parts)


def beginning(unit: Unit, most: int = 26) -> str:
    """The first lines of a function that the question also touches."""
    last = min(unit.end, unit.start + most - 1)
    more = "\n  …" if last < unit.end else ""
    return numbered(unit.file, unit.start, last) + more


def numbered(file: SourceFile, first: int, last: int) -> str:
    """Lines of a file as plain text, with their numbers and without comments."""
    bare = bare_lines(file)
    return "\n".join(
        f"{number:>4} | {bare[number - 1]}" for number in range(first, last + 1) if bare[number - 1].strip()
    )
