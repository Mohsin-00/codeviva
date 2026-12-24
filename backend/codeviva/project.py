"""A repository after it has been read: its functions, how they are connected, and its story."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

from .code.graph import Graph
from .code.listing import bare_lines
from .code.model import Route, SourceFile, Unit
from .code.parse import parse, read_units
from .code.routes import find_routes
from .errors import Problem
from .repo import History, Source, read_history, read_source


@dataclass(eq=False)
class Project:
    files: list[SourceFile]
    units: list[Unit]
    graph: Graph
    routes: list[Route]
    mentions: Counter[str]
    history: History = field(default_factory=History)
    not_theirs: int = 0
    too_many: int = 0

    @cached_property
    def names(self) -> frozenset[str]:
        """Every name that the code uses. Words in comments do not count."""
        found: set[str] = set()
        for file in self.files:
            found.update(re.findall(r"[A-Za-z_$][\w$]*", "\n".join(bare_lines(file))))
            found.update(re.findall(r"\w+", file.path))
        return frozenset(found)

    @cached_property
    def defined(self) -> frozenset[str]:
        """The names of all functions and classes of the project."""
        return frozenset(unit.name for unit in self.units if unit.kind != "file")

    def unit(self, path: str, start: int, name: str) -> Unit | None:
        """The function that begins at a line of a file."""
        return next(
            (u for u in self.units if u.path == path and u.start == start and u.name == name),
            None,
        )

    def unit_at(self, path: str, start: int) -> Unit | None:
        """The same without the name. If a file begins with a function, the function is meant."""
        here = [u for u in self.units if u.path == path and u.start == start]
        return max(here, key=lambda u: (u.kind != "file", u.kind != "class"), default=None)

    @cached_property
    def route_of(self) -> dict[Unit, Route]:
        return {route.unit: route for route in reversed(self.routes)}

    @cached_property
    def lines(self) -> int:
        """Lines with code on them, tests included."""
        return sum(1 for file in self.files for row in bare_lines(file) if row.strip())

    def languages(self) -> list[tuple[str, float]]:
        """The share of each language, the largest first."""
        sizes: Counter[str] = Counter()
        for file in self.files:
            sizes[file.lang.label] += len(file.source)
        total = sum(sizes.values()) or 1
        return [(name, size / total) for name, size in sizes.most_common()]

    def importance(self, unit: Unit) -> float:
        """How much of the program hangs on a function. An ordinary one is about 1.5."""
        used_by, uses = len(self.graph.used_by(unit)), len(self.graph.uses(unit))
        score = 1 if unit.is_code else 1.5  # whole files and classes have no callers of their own
        score += 0.35 * math.log2(1 + used_by) + 0.2 * math.log2(1 + uses)
        score += 0.05 * min(unit.complexity, 10)
        if unit in self.route_of:
            score += 0.4
        if unit.file.is_test:
            score *= 0.25
        elif self._has_modules and unit.path.endswith(".ipynb"):
            score *= 0.6  # tried out in a notebook, and then written properly in a module
        return score

    @cached_property
    def _has_modules(self) -> bool:
        return sum(file.path.endswith(".py") for file in self.files) > 3


def understand(source: Source) -> Project:
    """Parse what was read, and connect it."""
    if not source.code:
        raise Problem(
            "There is no code here that CodeViva can read. It knows Python, JavaScript, "
            "TypeScript, Java, C#, C++ and PHP."
        )
    units: dict[SourceFile, list[Unit]] = {}
    for path, code, lang in source.code:
        file = parse(path, code, lang)
        units[file] = read_units(file)
    graph = Graph(units)
    return Project(
        files=list(units),
        units=[unit for members in units.values() for unit in members],
        graph=graph,
        routes=find_routes(units, graph),
        mentions=source.mentions,
        not_theirs=source.not_theirs,
        too_many=source.too_many,
    )


def read_project(root: Path) -> Project:
    source = read_source(root)
    project = understand(source)
    project.history = read_history(root, {path for path, _, _ in source.code})
    return project
