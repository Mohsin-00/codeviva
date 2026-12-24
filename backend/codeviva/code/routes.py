"""The addresses of a web API, and which function answers each one.

They are where a request enters the program, which makes them the best place to begin a
question of the kind "take me through what happens when …".
"""

from __future__ import annotations

import re
from dataclasses import replace

from .graph import Graph
from .listing import bare_lines
from .model import Route, SourceFile, Unit, line, text
from .parse import HTTP_METHODS
from .syntax import arguments, string_value

_FLASK_STYLE = re.compile(
    r"@(?P<app>[\w.]+)\.(?P<method>route|get|post|put|patch|delete)\(\s*[rf]?([\"'])(?P<path>.*?)\3"
)
_PREFIX = r"\b{app}\s*=\s*\w+\([^)]*?(?:url_)?prefix\s*=\s*[\"']([^\"']*)[\"']"
_SPRING = re.compile(
    r"@(?P<method>Get|Post|Put|Patch|Delete|Request)Mapping\b(?:\(\s*(?:(?:value|path)\s*=\s*)?\{?\s*\"(?P<path>[^\"]*)\")?"
)
_ASP_NET = re.compile(r"\bHttp(?P<method>Get|Post|Put|Patch|Delete)\b(?:\(\s*\"(?P<path>[^\"]*)\")?")
_NEST = re.compile(r"^@(?P<method>Get|Post|Put|Patch|Delete)\(\s*(?:[\"'`](?P<path>[^\"'`]*)[\"'`])?\s*\)")
_NEXT_FILE = re.compile(r"(?:^|/)app/(?P<path>.*?)/?route\.(?:ts|js|tsx|jsx)$")
# `axios.post("/login", data)` calls an API. It does not make one.
_CLIENTS = re.compile(r"(axios|http|fetch|client|request|ajax|api)$|\$", re.IGNORECASE)


# Where a file with routes is hung into the application, and under which address:
# `app.use("/api/users", userRoutes)`, `include_router(users.router, prefix="/users")`.
_MOUNTS = (
    re.compile(r"\.use\(\s*[\"'`](?P<path>/[^\"'`]*)[\"'`]\s*,\s*(?:[\w.]+\s*,\s*)*(?:require\([\"'](?P<module>[^\"']+)[\"']\)|(?P<name>\w+)\s*\))"),
    re.compile(r"(?:include_router|register_blueprint)\(\s*(?P<name>\w+)[\w.]*\s*,[^()]*?prefix\s*=\s*[\"'](?P<path>[^\"']*)[\"']"),
    re.compile(r"path\(\s*r?[\"'](?P<path>[^\"']*)[\"']\s*,\s*include\(\s*[\"'](?P<module>[\w.]+)[\"']"),
)  # fmt: skip


def _mounts(units: dict[SourceFile, list[Unit]], graph: Graph) -> dict[SourceFile, str]:
    found: dict[SourceFile, str] = {}
    for file in units:
        if file.lang.family not in ("python", "javascript"):
            continue
        source = "\n".join(bare_lines(file))
        for pattern in _MOUNTS:
            for match in pattern.finditer(source):
                parts = match.groupdict()
                origin = graph.import_of(parts.get("name") or "", file)
                module = parts.get("module") or (origin[0] if origin else "")
                for other in units:
                    if other is file or not module:
                        continue
                    # The routes are in that module, or in one that takes the same object from it.
                    if graph.is_module(other, module) or origin and origin in graph.imports(other):
                        found[other] = match["path"]
    return found


def find_routes(units: dict[SourceFile, list[Unit]], graph: Graph) -> list[Route]:
    mounts = _mounts(units, graph)
    found: list[Route] = []
    for file, members in units.items():
        if file.is_test:
            continue
        under = mounts.get(file, "")
        for unit in members:
            if file.lang.key == "python":
                found += [_under(under, route) for route in _python(unit, graph)]
            elif file.lang.family == "javascript":
                found += [_under(under, route) for route in _javascript(unit, graph)]
            elif file.lang.key == "java" and unit.kind == "method":
                found += _spring(unit, members)
            elif file.lang.key == "csharp" and unit.kind == "method":
                found += _asp_net(unit, members)
            elif file.lang.key == "php":
                found += _laravel(unit, graph)
    return found


def _under(prefix: str, route: Route) -> Route:
    return replace(route, path=_join(prefix, route.path)) if prefix.strip("/") else route


def _join(*parts: str) -> str:
    return "/" + "/".join(part.strip("/") for part in parts if part.strip("/"))


def _python(unit: Unit, graph: Graph) -> list[Route]:
    found = []
    for decorator in unit.decorators:
        if match := _FLASK_STYLE.match(decorator):
            method = match["method"].upper()
            if method == "ROUTE":
                named = re.search(r"methods\s*=\s*[\[({]([^\])}]*)", decorator)
                several = re.findall(r"\w+", named.group(1).upper()) if named else ["GET"]
                method = next((m for m in several if m != "GET"), "GET")  # a form page takes both
            source = unit.file.source.decode("utf-8", "replace")
            prefix = re.search(_PREFIX.format(app=re.escape(match["app"])), source)
            path = _join(prefix.group(1) if prefix else "", match["path"])
            found.append(Route(method, path, unit, unit.start))
    if unit.kind == "file" and unit.name == "urls.py":  # Django
        for call in unit.calls:
            given = arguments(call.node)
            path = (
                string_value(given[0]) if call.name in ("path", "re_path", "url") and len(given) > 1 else None
            )
            if path is None:
                continue
            view = given[1]
            if view.type == "call":  # `LoginView.as_view()`
                view = view.child_by_field_name("function").child_by_field_name("object") or view
            target = graph.reference(view, unit)
            if target is not None and target.is_code:
                found.append(Route("", _join(path), target, call.line))
    return found


def _javascript(unit: Unit, graph: Graph) -> list[Route]:
    if unit.kind == "route":
        method, _, path = unit.name.partition(" ")
        call = unit.node.parent.parent if unit.node.parent is not None else None
        between = arguments(call)[1:-1] if call is not None else []
        return [Route(method, path, unit, unit.start, tuple(text(node) for node in between))]

    found = []
    if (match := _NEXT_FILE.search(unit.path)) and unit.name.lower() in HTTP_METHODS:
        path = re.sub(r"\([^)]*\)/?", "", match["path"])
        found.append(Route(unit.name, _join(path), unit, unit.start))
    for decorator in unit.decorators:
        if match := _NEST.match(decorator):
            found.append(Route(match["method"].upper(), _join(match["path"] or ""), unit, unit.start))
    for call in unit.calls:
        given = arguments(call.node)
        if call.name not in HTTP_METHODS or not given:
            continue
        if chain := re.search(r"\.route\(\s*[\"'`]([^\"'`]*)[\"'`]\s*\)", call.receiver):
            path = chain.group(1)  # `router.route("/").get(list).post(add)`
        elif len(given) < 2 or _CLIENTS.search(call.receiver):
            continue
        else:
            path = string_value(given.pop(0))
        target = graph.reference(given[-1], unit) if path is not None and path[:1] == "/" else None
        if target is not None and target.is_code:
            guards = tuple(text(node) for node in given[:-1])
            found.append(Route(call.name.upper(), path, target, call.line, guards))
    return found


def _spring(unit: Unit, members: list[Unit]) -> list[Route]:
    home = next((u for u in members if u.kind == "class" and u.name == unit.owner), None)
    prefix = ""
    for decorator in home.decorators if home is not None else ():
        if (match := _SPRING.match(decorator)) and match["method"] == "Request":
            prefix = match["path"] or ""
    for decorator in unit.decorators:
        if match := _SPRING.match(decorator):
            method = match["method"].upper()
            if method == "REQUEST":
                named = re.search(r"RequestMethod\.(\w+)", decorator)
                method = named.group(1) if named else "GET"
            return [Route(method, _join(prefix, match["path"] or ""), unit, unit.start)]
    return []


def _asp_net(unit: Unit, members: list[Unit]) -> list[Route]:
    home = next((u for u in members if u.kind == "class" and u.name == unit.owner), None)
    prefix = ""
    for decorator in home.decorators if home is not None else ():
        if match := re.search(r"\bRoute\(\s*\"([^\"]*)\"", decorator):
            name = re.sub(r"Controller$", "", unit.owner).lower()
            prefix = match.group(1).replace("[controller]", name)
    for decorator in unit.decorators:
        if match := _ASP_NET.search(decorator):
            own = match["path"] or ""
            if not own and (named := re.search(r"\bRoute\(\s*\"([^\"]*)\"", " ".join(unit.decorators))):
                own = named.group(1)
            path = _join(own) if own.startswith("/") else _join(prefix, own)
            return [Route(match["method"].upper(), path.replace("[action]", unit.name), unit, unit.start)]
    return []


def _laravel(unit: Unit, graph: Graph) -> list[Route]:
    found = []
    for call in unit.calls:
        given = arguments(call.node)
        if call.receiver != "Route" or call.name not in HTTP_METHODS or len(given) < 2:
            continue
        path = string_value(given[0])
        named = re.search(
            r"(\w+)::class\s*,\s*[\"'](\w+)[\"']|[\"'](?:[\w\\]*\\)?(\w+)@(\w+)[\"']", text(given[1])
        )
        if path is None or named is None:
            continue
        owner, method = named.group(1) or named.group(3), named.group(2) or named.group(4)
        home = graph.class_named(owner, unit.file)
        target = graph.method(home, method) if home is not None else None
        if target is not None:
            found.append(Route(call.name.upper(), _join(path), target, line(call.node)))
    return found
