"""Checking a question from a language model against the code before a teacher sees it.

A model can name a function that does not exist, or a line that says something else. In a viva
that is worse than no question at all: the student is right, and looks wrong. So every name and
every line number is looked up. A question that fails goes back to the model once, with the
reason, and is replaced by the plain one if it fails again.
"""

from __future__ import annotations

import re

from ..excerpt import shown_lines
from ..probes.base import Finding
from ..project import Project
from .prompts import WrittenQuestion

LONGEST = 75  # words
_NAME = re.compile(r"[A-Za-z_$][\w$]*")
_CODE = re.compile(r"`([^`]+)`")
_LINES = re.compile(r"\b[Ll]ines?\s+(\d+(?:\s*(?:,|and|or|to|-|–)\s*\d+)*)")

# Words that may stand in backticks without being in the project.
_KNOWN = frozenset(
    """
    None True False null undefined true false nullptr self this cls super return if else elif for
    while do in of not and or is await async try except catch finally raise throw new delete import
    from with as lambda yield def function class const let var public private static void int str
    string float double bool char list dict set tuple array object len range print input open sum
    min max map filter reduce sorted JSON SQL HTML URL HTTP HTTPS API GET POST PUT PATCH DELETE
    SELECT FROM WHERE JOIN INSERT UPDATE INTO VALUES ORDER GROUP BY LIMIT AND OR NULL Exception
    Error TypeError ValueError KeyError NameError console log useEffect useState key
    """.split()
)


def problems(written: WrittenQuestion, finding: Finding, project: Project) -> list[str]:
    """What is wrong with a question, in words that the model can act on. Empty if nothing is."""
    found: list[str] = []
    asked = f"{written.question} {written.follow_up}"
    everything = " ".join([asked, *written.good_answer])
    plain = " ".join([finding.draft.question, *finding.draft.good_answer, finding.draft.follow_up])

    unknown = unknown_names(asked, project, also=plain)
    if unknown:
        found.append(f"There is no {listed(unknown)} in this project.")

    visible = _visible(finding) | line_numbers(plain)
    wrong = sorted(line_numbers(everything) - visible)
    if wrong:
        found.append(f"You mention line {', '.join(map(str, wrong))}, which is not part of the target.")

    if finding.hide_code:
        found += _gives_away(written.question, finding)
    elif not _is_about(written.question, finding):
        found.append(
            "The question names nothing from the code of the target, so it could be about any project."
        )

    words = len(written.question.split())
    if words > LONGEST:
        found.append(f"The question has {words} words. It has to be understood when it is heard once.")
    if not 1 <= len([point for point in written.good_answer if point.strip()]) <= 6:
        found.append("Give two to four points for a good answer.")
    if not written.question.strip() or not written.follow_up.strip():
        found.append("The question or the follow-up is empty.")
    return found


def too_much_alike(one: str, other: str) -> bool:
    """Whether two questions would sound the same to a student."""
    a, b = (set(re.findall(r"[a-z_]{3,}", question.lower())) for question in (one, other))
    return len(a & b) / max(1, len(a | b)) > 0.7


def unknown_names(text: str, project: Project, also: str = "") -> list[str]:
    """The names between backticks that are nowhere in the project, and not in `also` either."""
    allowed = project.names | _KNOWN | set(_NAME.findall(also))
    return [name for code in _CODE.findall(text) for name in _NAME.findall(code) if name not in allowed]


def line_numbers(text: str) -> set[int]:
    """The lines that a text mentions: "lines 12 and 15" -> {12, 15}."""
    return {int(number) for match in _LINES.findall(text) for number in re.findall(r"\d+", match)}


def _visible(finding: Finding) -> set[int]:
    lines = {number for first, last in shown_lines(finding) for number in range(first, last + 1)}
    for unit in finding.also:
        lines.update(range(unit.start, unit.end + 1))
    return lines


def _is_about(question: str, finding: Finding) -> bool:
    """Whether a question points at something in the code: a line, or a name from it."""
    if line_numbers(question):
        return True
    source = "\n".join(
        "\n".join(finding.unit.file.lines[first - 1 : last]) for first, last in shown_lines(finding)
    )
    own = set(_NAME.findall(source)) - _KNOWN
    own.update(_NAME.findall(finding.unit.name))
    named = {name for code in _CODE.findall(question) for name in _NAME.findall(code)}
    return bool(named & own) or finding.unit.name in question


def _gives_away(question: str, finding: Finding) -> list[str]:
    unit = finding.unit
    names = {unit.name, unit.qualname, unit.file.name, unit.file.name.rsplit(".", 1)[0]} - {""}
    said = {name for name in _NAME.findall(question)} & names
    if said or line_numbers(question):
        return [
            "The student has to find the place, so do not say the name of the function, the file or the line."
        ]
    return []


def listed(names: list[str]) -> str:
    return " or ".join(f"`{name}`" for name in dict.fromkeys(names))
