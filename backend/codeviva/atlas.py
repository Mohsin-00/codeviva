"""The program drawn as a map: a block for every file, and in it a tile for every function.

The size of a tile is the number of its lines, and its colour says what the function works with.
The page draws the map from this, and shows on it where the questions are.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from .code.listing import bare_lines
from .code.model import SourceFile, Unit
from .probes.database import uses_database
from .probes.web import requests_to
from .project import Project

PAGE, ROUTE, LOGIC, DATA, REST = "page", "route", "logic", "data", "rest"
PARTS = (PAGE, ROUTE, LOGIC, DATA, REST)

_MOST_TILES = 1500  # of a very large project, only the largest functions get a tile of their own
_MOST_IN_A_SKETCH = 260

_ON_PAGE = re.compile(rb"\bdocument\.|\bwindow\.|from ['\"]react|from ['\"]vue|\$\(")
_MODEL_BASES = {"Model", "Base", "DbContext", "IdentityDbContext", "Document", "SQLModel", "DeclarativeBase"}
_ENTITY = re.compile(r"@(Entity|Table|Document|Repository)\b|\bTable\(")
_ROUTER = re.compile(
    r"\b(router|app|routes?|bp|blueprint)\.(get|post|put|patch|delete|route|use)$|^(path|re_path)$", re.I
)
_SCHEMA = re.compile(
    r"^(mongoose\.)?(Schema|model)$|^(mongoose\.Schema)$|\.define$|\.createTable$|^create_engine$"
)


@dataclass
class Atlas:
    """The map, and the number of the tile for each function."""

    files: list[dict[str, Any]]
    tiles: list[dict[str, Any]]
    links: list[list[int]]  # from, to, line
    requests: list[list[int]]  # the same for a page that asks the server
    routes: list[list[Any]]  # address, tile
    number: dict[Unit, int] = field(default_factory=dict)

    def as_json(self) -> dict[str, Any]:
        return {
            "files": self.files,
            "tiles": self.tiles,
            "links": self.links,
            "requests": self.requests,
            "routes": self.routes,
        }

    def sketch(self) -> list[list[list[int]]]:
        """Just enough to draw it small: for each file its tiles, as size and colour."""
        files: dict[int, list[list[int]]] = defaultdict(list)
        for tile in self.tiles:
            files[tile["file"]].append([tile["lines"], _shade(tile)])
        if len(self.tiles) <= _MOST_IN_A_SKETCH:
            return [sorted(tiles, reverse=True) for tiles in files.values()]
        # Too many to tell apart in a small picture. Then each file is one tile, in its main colour.
        whole = []
        for tiles in files.values():
            shades: dict[int, int] = defaultdict(int)
            for size, shade in tiles:
                shades[shade] += size
            whole.append([[sum(shades.values()), max(shades, key=lambda shade: shades[shade])]])
        whole.sort(key=lambda tiles: -tiles[0][0])
        return whole[:_MOST_IN_A_SKETCH]


def _shade(tile: dict[str, Any]) -> int:
    """The colour as one number: which part of the program, and how many ways lead through the function."""
    ways = tile["ways"]
    return PARTS.index(tile["part"]) * 3 + (0 if ways <= 2 else 1 if ways <= 6 else 2)


def draw(project: Project) -> Atlas:
    lines = _own_lines(project)
    units = [unit for unit in project.units if lines[unit]]
    if len(units) > _MOST_TILES:
        kept = set(sorted(units, key=lambda unit: -lines[unit] * project.importance(unit))[:_MOST_TILES])
        whole = {unit.file: unit for unit in project.units if unit.kind == "file"}
        for unit in units:
            if unit not in kept and unit.kind != "file":
                lines[whole[unit.file]] += lines[unit]  # the rest of its file takes it in
        units = [unit for unit in units if unit in kept or unit.kind == "file"]

    numbers = {unit: number for number, unit in enumerate(units)}
    file_numbers = {file: number for number, file in enumerate(project.files)}
    return Atlas(
        files=[_file(file, project) for file in project.files],
        tiles=[
            {
                "name": unit.name,
                "title": unit.qualname,
                "kind": unit.kind,
                "file": file_numbers[unit.file],
                "start": unit.start,
                "end": unit.end,
                "lines": lines[unit],
                "part": part_of(unit, project),
                "ways": unit.complexity if unit.kind not in ("file", "class") else 1,
            }
            for unit in units
        ],
        links=sorted(
            [numbers[link.caller], numbers[link.callee], link.line]
            for link in project.graph.links()
            if link.caller in numbers and link.callee in numbers
        ),
        requests=[
            [numbers[unit], numbers[route.unit], call.line]
            for unit in units
            for call, route in requests_to(unit, project)
            if route.unit in numbers
        ],
        routes=[
            [route.label.strip(), numbers[route.unit]] for route in project.routes if route.unit in numbers
        ],
        number=numbers,
    )


def tile_of(unit: Unit, stored: dict[str, Any]) -> int | None:
    """The number of a function on a map that was drawn before."""
    for number, tile in enumerate(stored.get("tiles", ())):
        same = tile["start"] == unit.start and tile["name"] == unit.name
        if same and stored["files"][tile["file"]]["path"] == unit.path:
            return number
    return None


def _file(file: SourceFile, project: Project) -> dict[str, Any]:
    history = project.history
    return {
        "path": file.path,
        "language": file.lang.label,
        "test": file.is_test,
        "author": history.author_of(file.path),
        "since": history.since.get(file.path, ""),
    }


def _own_lines(project: Project) -> dict[Unit, int]:
    """How many lines with code belong to each unit, and not to another one inside it."""
    count: dict[Unit, int] = dict.fromkeys(project.units, 0)
    by_file: dict[SourceFile, list[Unit]] = defaultdict(list)
    for unit in project.units:
        by_file[unit.file].append(unit)
    for file, members in by_file.items():
        owner: list[Unit | None] = [None] * (len(file.lines) + 2)
        # From the outside in, so that the innermost one is written last.
        for unit in sorted(
            members, key=lambda unit: -math.inf if unit.kind == "file" else unit.start - unit.end / 1e6
        ):
            for number in range(unit.start, min(unit.end, len(file.lines)) + 1):
                owner[number] = unit
        for number, row in enumerate(bare_lines(file), start=1):
            unit = owner[number]
            if unit is not None and row.strip():
                count[unit] += 1
    return count


def part_of(unit: Unit, project: Project) -> str:
    """What a function works with. It decides the colour of its tile."""
    file = unit.file
    if file.is_test:
        return REST
    if unit in project.route_of or unit.kind == "route" or _lists_routes(unit):
        return ROUTE
    if _keeps_data(unit):
        return DATA
    if file.lang.family == "javascript" and (
        unit.kind in ("component", "hook")
        or file.path.endswith((".jsx", ".tsx"))
        or unit.is_code
        and _ON_PAGE.search(file.source)
    ):
        return PAGE if unit.kind != "file" else REST
    if unit.kind == "file" and unit.inner:
        return REST  # imports and settings above the functions
    return LOGIC


def _lists_routes(unit: Unit) -> bool:
    """`router.post("/login", login)`: the code that says which function answers which address."""
    if unit.kind != "file":
        return False
    # `@app.route("/")` stands above a function, and that has its own tile.
    calls = [call for call in unit.calls if call.node.parent is None or call.node.parent.type != "decorator"]
    return sum(bool(_ROUTER.search(call.full)) for call in calls) >= 2


def _keeps_data(unit: Unit) -> bool:
    if unit.kind == "class":
        return bool(_MODEL_BASES & set(unit.bases)) or any(_ENTITY.search(d) for d in unit.decorators)
    return uses_database(unit) or any(_SCHEMA.search(call.full) for call in unit.calls)
