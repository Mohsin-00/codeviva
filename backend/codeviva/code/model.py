"""The pieces a repository is taken apart into."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from functools import cached_property

from tree_sitter import Node, Tree

from .languages import Lang


def text(node: Node | None) -> str:
    """The source code of a node."""
    return node.text.decode("utf-8", "replace") if node is not None and node.text else ""


def line(node: Node) -> int:
    """The line a node starts on, counted from 1 as editors do."""
    return node.start_point[0] + 1


def last_line(node: Node) -> int:
    return node.end_point[0] + 1


def squeeze(source: str, limit: int = 70) -> str:
    """Code on one line, short enough to be read inside a sentence.

    There it stands between backticks, so the ones around a text in JavaScript have to go.
    """
    flat = " ".join(source.replace("`", "").split())
    return flat if len(flat) <= limit else flat[: limit - 1].rstrip() + "…"


def short_path(path: str) -> str:
    """The end of a long path, such as `…/owner/Pet.java`, which is enough to find a file."""
    return path if len(path) <= 44 else "…/" + "/".join(path.split("/")[-2:])


def walk(node: Node, closed: frozenset[int] = frozenset()) -> Iterator[Node]:
    """Every node below `node`, in the order of the source.

    Nodes whose id is in `closed` are returned, but not looked into.
    """
    stack = list(reversed(node.children))
    while stack:
        current = stack.pop()
        yield current
        if current.id not in closed:
            stack.extend(reversed(current.children))


def parents(node: Node, stop: Node | None = None) -> Iterator[Node]:
    """The nodes around `node`, from the inside out, up to and without `stop`."""
    current = node.parent
    while current is not None and (stop is None or current.id != stop.id):
        yield current
        current = current.parent


@dataclass(eq=False)
class SourceFile:
    path: str  # from the root of the repository, with forward slashes
    lang: Lang
    source: bytes
    tree: Tree
    is_test: bool = False

    @cached_property
    def lines(self) -> list[str]:
        return self.source.decode("utf-8", "replace").split("\n")

    @property
    def name(self) -> str:
        return self.path.rsplit("/", 1)[-1]


@dataclass(frozen=True, eq=False)
class Call:
    """One place where something is called."""

    name: str  # `save` in `self.db.save(row)`
    receiver: str  # `self.db`
    node: Node
    awaited: bool = False

    @property
    def line(self) -> int:
        return line(self.node)

    @property
    def full(self) -> str:
        """The same with a dot in every language, to compare with."""
        return f"{self.receiver}.{self.name}" if self.receiver else self.name

    @property
    def shown(self) -> str:
        """As it is written in the source, to read out."""
        kind = self.node.type
        sign = "::" if kind.startswith("scoped") else "->" if "member_call" in kind else "."
        target = self.node.child_by_field_name("function")
        if target is not None and target.type == "field_expression" and "->" in text(target):
            sign = "->"
        whole = f"{self.receiver}{sign}{self.name}" if self.receiver else self.name
        return squeeze(whole, 48)


@dataclass(eq=False)
class Unit:
    """Something with a name that a teacher can ask about.

    Mostly a function or a method. Code that is outside every function belongs to
    a unit of the kind "file", so that a script or a notebook can be asked about too.
    """

    file: SourceFile
    kind: str  # file, class, function, method, route, component or hook
    name: str
    qualname: str
    node: Node
    start: int
    end: int
    owner: str = ""  # the class it is in
    params: tuple[str, ...] = ()
    decorators: tuple[str, ...] = ()
    bases: tuple[str, ...] = ()
    is_async: bool = False
    inner: frozenset[int] = field(default_factory=frozenset)  # nodes that are units themselves
    calls: list[Call] = field(default_factory=list)

    @property
    def id(self) -> str:
        return f"{self.file.path}:{self.start}:{self.qualname}"

    @property
    def path(self) -> str:
        return self.file.path

    @property
    def lang(self) -> Lang:
        return self.file.lang

    @property
    def is_code(self) -> bool:
        """True for what can be called, false for classes and whole files."""
        return self.kind not in ("file", "class")

    @property
    def place(self) -> str:
        return f"{short_path(self.path)}:{self.start}"

    @cached_property
    def is_accessor(self) -> bool:
        """`getName()` and the like, which there is nothing to say about."""
        return bool(re.match(r"(get|set|is|has)[A-Z]", self.name)) and self.length <= 4 and not self.calls

    @cached_property
    def nodes(self) -> list[Node]:
        """Everything in the unit, except what belongs to a unit inside it."""
        return [node for node in walk(self.node, self.inner) if node.id not in self.inner]

    @cached_property
    def _by_type(self) -> dict[str, list[Node]]:
        table: dict[str, list[Node]] = defaultdict(list)
        for node in self.nodes:
            if node.is_named:
                table[node.type].append(node)
        return table

    def of(self, types: Iterable[str]) -> list[Node]:
        """The nodes of these types, in the order of the source."""
        found = [node for kind in types for node in self._by_type.get(kind, ())]
        return sorted(found, key=lambda node: node.start_byte)

    @cached_property
    def source(self) -> str:
        return "\n".join(self.file.lines[self.start - 1 : self.end])

    def source_line(self, number: int) -> str:
        rows = self.file.lines
        return rows[number - 1] if 0 < number <= len(rows) else ""

    @property
    def length(self) -> int:
        return self.end - self.start + 1

    @cached_property
    def complexity(self) -> int:
        """In how many places the code can go more than one way."""
        lang = self.lang
        return 1 + len(self.of(lang.ifs | lang.branches | lang.loops | lang.catches))


@dataclass(frozen=True, eq=False)
class Route:
    """An address of a web API and the function that answers it."""

    method: str
    path: str
    unit: Unit
    line: int
    guards: tuple[str, ...] = ()

    @property
    def label(self) -> str:
        return f"{self.method} {self.path}"
