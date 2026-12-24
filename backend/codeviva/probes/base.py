"""What a probe is.

A probe knows one thing that is worth asking about, and how to find it in the syntax tree:
an error that is caught and dropped, a loop inside a loop, a password check. What it finds is
true of the code by construction, so it can also write a plain question and an answer guide
for it without any language model. A model, if there is one, only improves the wording.

To add one, write a generator that takes a unit and the project and yields findings, and put
`@probe(...)` above it. Nothing else has to change.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from tree_sitter import Node

from ..code.model import Unit, last_line, line
from ..project import Project

# How a question is meant. Shown to the teacher, and used to keep a viva varied.
EXPLAIN, TRACE, WHY, WHAT_IF, CHANGE, FIND = "explain", "trace", "why", "what if", "change", "find"

WARM_UP, CORE, STRETCH = 1, 2, 3


# What a question is about, in a few words that also say what to teach again.
_AREAS = {
    "Structure": "call_chain centrepiece walk_through script find_it change_impact never_called own_decorator override",
    "Logic": "recursion nested_loops reach_line boundary generator pattern",
    "Errors": "swallowed_error broad_catch unchecked_answer typed_text test_proves",
    "Security": "token_made token_checked password_hashed password_checked guarded cors secret_in_code debug_mode "
    "sql_from_text",
    "Database": "placeholder sql_clause query_in_loop check_then_save all_or_nothing",
    "Web": "effect effect_left_running update_from_old index_as_key to_the_server localhost",
    "Choices": "number tuning structure money_as_float private_field split leak",
    "Memory": "open_file never_freed lock shared_default await_in_loop",
}
AREA_OF = {kind: area for area, kinds in _AREAS.items() for kind in kinds.split()}
OWN = "Own question"  # written by the teacher


@dataclass(frozen=True)
class Draft:
    """A question with everything the teacher needs to judge the answer."""

    question: str
    good_answer: tuple[str, ...]
    follow_up: str
    weak_answer: str


@dataclass(eq=False)
class Finding:
    """One place in the code that is worth a question."""

    unit: Unit
    lines: tuple[tuple[int, int], ...]  # what to point at
    draft: Draft
    boost: float = 1.0  # above 1 for a clearer or more serious case
    hide_code: bool = False  # when finding the code is the question
    also: tuple[Unit, ...] = ()  # other functions that the answer needs
    show: tuple[int, int] | None = None  # the lines to show, if it is not up to `excerpt.py`
    subject: str = ""  # what it is about, if that is not the function it is shown in
    # Filled in by the probe that found it:
    kind: str = ""
    topic: str = ""
    style: str = ""
    level: int = CORE
    weight: float = 0.0


Look = Callable[[Unit, Project], Iterator[Finding]]


@dataclass(frozen=True)
class Probe:
    kind: str
    topic: str  # a few words for the teacher
    style: str
    level: int
    weight: float  # from 1 to 10: how much the answer tells about understanding
    look: Look
    on: frozenset[str] = field(default_factory=frozenset)  # language families, or all of them

    def run(self, unit: Unit, project: Project) -> Iterator[Finding]:
        if self.on and unit.lang.family not in self.on:
            return
        for finding in self.look(unit, project):
            finding.kind = finding.kind or self.kind
            finding.topic = finding.topic or self.topic
            finding.style = finding.style or self.style
            finding.level = finding.level if finding.level != CORE else self.level
            finding.weight = self.weight * finding.boost
            yield finding


PROBES: dict[str, Probe] = {}


def probe(
    kind: str, topic: str, style: str, level: int, weight: float, on: str = ""
) -> Callable[[Look], Look]:
    def register(look: Look) -> Look:
        PROBES[kind] = Probe(kind, topic, style, level, weight, look, frozenset(on.split()))
        return look

    return register


# ---------------------------------------------------------------- words for the drafts


def at(*nodes: Node) -> tuple[tuple[int, int], ...]:
    """The lines of these nodes, no more than three of each."""
    return tuple((line(node), min(last_line(node), line(node) + 2)) for node in nodes)


def called(unit: Unit) -> str:
    """A unit as it is named inside a sentence."""
    if unit.kind == "file":
        return f"`{unit.name}`"
    if unit.kind == "route":
        return f"the `{unit.name}` handler"
    return f"`{unit.qualname if unit.owner else unit.name}`"


def spot(unit: Unit, node: Node | int) -> str:
    """The beginning of a sentence about a line: "Line 42 in `load_user`"."""
    number = node if isinstance(node, int) else line(node)
    return f"Line {number} {'of' if unit.kind == 'file' else 'in'} {called(unit)}"


def listing(names: list[str], end: str = "and") -> str:
    """`a`, `b` and `c`."""
    marked = [f"`{name}`" for name in names]
    return marked[0] if len(marked) == 1 else f"{', '.join(marked[:-1])} {end} {marked[-1]}"


def with_place(unit: Unit) -> str:
    return f"{called(unit)} ({unit.place})"
