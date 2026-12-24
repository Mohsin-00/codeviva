"""From a file to its units: functions, methods, classes, components and route handlers."""

from __future__ import annotations

import re
from dataclasses import dataclass

from tree_sitter import Node

from .languages import Lang
from .model import SourceFile, Unit, last_line, line, text, walk
from .syntax import arguments, read_call, string_value

HTTP_METHODS = {"get", "post", "put", "patch", "delete"}
# `const load = useCallback(() => …)`: the name belongs to the function inside the call.
_MAX_WRAPPERS = 2
_TEST_PATH = re.compile(
    r"(^|/)(tests?|__tests__|spec|e2e)/|(^|/)(tests?\.py|test_[^/]*)$|_test\.\w+$|\.(test|spec)\.\w+$|Tests?\.(java|cs)$"
)


def parse(path: str, source: bytes, lang: Lang) -> SourceFile:
    return SourceFile(
        path=path,
        lang=lang,
        source=source,
        tree=lang.parser.parse(source),
        is_test=bool(_TEST_PATH.search(path)),
    )


@dataclass
class _Definition:
    name: str
    kind: str
    node: Node  # the function or the class itself
    shown: Node  # what to show of it: with decorators, or from `const name =` on
    owner: str = ""
    decorators: tuple[str, ...] = ()


def read_units(file: SourceFile) -> list[Unit]:
    """Everything in a file that can be asked about. The first unit is the file itself."""
    lang = file.lang
    root = file.tree.root_node
    found: list[tuple[_Definition, list[_Definition]]] = []

    stack: list[tuple[Node, list[_Definition]]] = [(root, [])]
    while stack:
        node, around = stack.pop()
        for child in reversed(node.children):
            definition = _define(child, lang, file) if child.is_named else None
            if definition is not None:
                found.append((definition, around))
                stack.append((child, [*around, definition]))
            else:
                stack.append((child, around))

    found.sort(key=lambda pair: pair[0].node.start_byte)
    inner = frozenset(definition.node.id for definition, _ in found)
    units = [
        Unit(
            file=file,
            kind="file",
            name=file.name,
            qualname=file.name,
            node=root,
            start=1,
            end=max(1, len(file.lines)),
            inner=inner,
        )
    ]
    for definition, around in found:
        classes = [outer.name for outer in around if outer.kind == "class"]
        owner = definition.owner or (classes[-1] if classes else "")
        scope = [outer.name for outer in around] or ([definition.owner] if definition.owner else [])
        units.append(
            Unit(
                file=file,
                kind=_kind(definition, around, lang),
                name=definition.name,
                qualname=("::" if lang.key == "cpp" else ".").join([*scope, definition.name]),
                node=definition.node,
                start=line(definition.shown),
                end=max(last_line(definition.shown), last_line(definition.node)),
                owner=owner if definition.kind != "class" else "",
                params=_params(definition.node),
                decorators=definition.decorators,
                bases=_bases(definition.node) if definition.kind == "class" else (),
                is_async=_is_async(definition.node),
                inner=inner,
            )
        )
    for unit in units:
        calls = (read_call(node, lang) for node in unit.of(lang.calls))
        unit.calls = [call for call in calls if call is not None]
    return units


# ---------------------------------------------------------------- what defines what


def _define(node: Node, lang: Lang, file: SourceFile) -> _Definition | None:
    if node.type in lang.classes:
        name = text(node.child_by_field_name("name"))
        has_body = node.child_by_field_name("body") is not None or lang.key == "csharp"
        if not name or not has_body:
            return None
        return _Definition(name, "class", node, _with_decorators(node), decorators=_decorators(node))
    if node.type not in lang.functions:
        return None
    if lang.family == "javascript":
        return _define_javascript(node, file)
    if lang.key == "cpp":
        return _define_cpp(node)
    name = text(node.child_by_field_name("name"))
    if not name or (lang.key in ("java", "csharp") and node.child_by_field_name("body") is None):
        return None  # a method of an interface has nothing in it to ask about
    return _Definition(name, "function", node, _with_decorators(node), decorators=_decorators(node))


def _define_javascript(node: Node, file: SourceFile) -> _Definition | None:
    if node.type in ("function_declaration", "generator_function_declaration", "method_definition"):
        name = text(node.child_by_field_name("name"))
        above = node.parent
        shown = above if above is not None and above.type == "export_statement" else node
        decorators: list[str] = []
        before = node.prev_named_sibling
        while before is not None and before.type == "decorator":
            decorators.insert(0, text(before))
            shown, before = before, before.prev_named_sibling
        if not name:
            return None
        return _Definition(name, "function", node, shown, decorators=tuple(decorators))

    # Arrow functions have no name of their own. It is in what is around them.
    here, above = node, node.parent
    for _ in range(_MAX_WRAPPERS + 1):
        while above is not None and above.type in ("parenthesized_expression", "as_expression"):
            here, above = above, above.parent
        if above is None:
            return None
        if above.type == "variable_declarator":
            name = above.child_by_field_name("name")
            if name is None or name.type != "identifier":
                return None
            shown = above.parent or above
            if shown.parent is not None and shown.parent.type == "export_statement":
                shown = shown.parent
            return _Definition(text(name), "function", node, shown)
        if above.type in ("assignment_expression", "pair", "field_definition", "public_field_definition"):
            field = {"assignment_expression": "left", "pair": "key", "field_definition": "property"}
            name = above.child_by_field_name(field.get(above.type, "name"))
            if name is not None and name.type == "member_expression":
                name = name.child_by_field_name("property")
            label = text(name).strip("\"'#")
            if label == "exports":  # `module.exports = …`
                label = file.name.split(".")[0]
            return _Definition(label, "function", node, above) if label.isidentifier() else None
        if above.type == "export_statement":
            return _Definition(file.name.split(".")[0], "function", node, above)
        if above.type != "arguments" or above.parent is None:
            return None
        call = above.parent
        route = _inline_route(call, here)
        if route:
            return _Definition(route, "route", node, call)
        if arguments(call)[:1] != [here]:
            return None
        here, above = call, call.parent
    return None


def _inline_route(call: Node, handler: Node) -> str:
    """`router.post("/login", (req, res) => …)` -> "POST /login"."""
    target = call.child_by_field_name("function")
    if target is None or target.type != "member_expression":
        return ""
    method = text(target.child_by_field_name("property"))
    given = arguments(call)
    if method not in HTTP_METHODS or len(given) < 2 or given[-1] != handler:
        return ""
    path = string_value(given[0])
    return f"{method.upper()} {path}" if path is not None and path[:1] in ("/", "*") else ""


def _define_cpp(node: Node) -> _Definition | None:
    declarator = node.child_by_field_name("declarator")
    while declarator is not None and declarator.type != "function_declarator":
        declarator = declarator.child_by_field_name("declarator")
    name = declarator.child_by_field_name("declarator") if declarator is not None else None
    if name is None or node.child_by_field_name("body") is None:
        return None
    owner = ""
    if name.type == "qualified_identifier":
        parts = text(name).split("::")
        owner, label = parts[-2], parts[-1]
    else:
        label = text(name)
    if not re.fullmatch(r"~?\w+|operator\W+", label):
        return None
    return _Definition(label, "function", node, node, owner=owner)


def _kind(definition: _Definition, around: list[_Definition], lang: Lang) -> str:
    if definition.kind != "function":
        return definition.kind
    if definition.owner or (around and around[-1].kind == "class"):
        return "method"
    if lang.family == "javascript":
        if re.match(r"use[A-Z]", definition.name):
            return "hook"
        if definition.name[:1].isupper() and any(
            child.type.startswith("jsx_") for child in walk(definition.node)
        ):
            return "component"
    return "function"


# ---------------------------------------------------------------- details of a definition


def _with_decorators(node: Node) -> Node:
    above = node.parent
    return above if above is not None and above.type in ("decorated_definition", "export_statement") else node


def _decorators(node: Node) -> tuple[str, ...]:
    above = node.parent
    if above is not None and above.type == "decorated_definition":
        return tuple(text(child) for child in above.named_children if child.type == "decorator")
    found: list[str] = []
    for child in node.named_children:
        if child.type == "modifiers":  # Java
            found += [text(c) for c in child.named_children if "annotation" in c.type]
        elif child.type == "attribute_list":  # C# and PHP
            found.append(text(child))
    return tuple(found)


def _is_async(node: Node) -> bool:
    return any(
        child.type == "async" or (child.type == "modifier" and text(child) == "async")
        for child in node.children
    )


def _params(node: Node) -> tuple[str, ...]:
    if single := node.child_by_field_name("parameter"):  # `x => …`
        return (text(single),)
    holder = node.child_by_field_name("parameters")
    if holder is None:  # C++ keeps them in the declarator
        declarator = node.child_by_field_name("declarator")
        while declarator is not None and holder is None:
            holder = declarator.child_by_field_name("parameters")
            declarator = declarator.child_by_field_name("declarator")
    found: list[str] = []
    for child in holder.named_children if holder is not None else ():
        if "comment" in child.type:
            continue
        for field in ("name", "pattern", "left", "declarator"):
            if (named := child.child_by_field_name(field)) is not None:
                child = named
                break
        if child.type == "object_pattern":  # `({ user, onSave }) => …`
            found += [
                text(part.child_by_field_name("value") or part.child_by_field_name("left") or part)
                for part in child.named_children
            ]
            continue
        names = re.findall(r"[A-Za-z_$][\w$]*", text(child))
        if names:
            found.append(names[0] if child.type == "typed_parameter" else names[-1])
    return tuple(name for name in found if name not in ("self", "cls", "this", "void"))


def _bases(node: Node) -> tuple[str, ...]:
    holders = [
        child
        for child in node.children
        if child.type
        in (
            "class_heritage",
            "superclass",
            "super_interfaces",
            "base_list",
            "base_class_clause",
            "base_clause",
            "class_interface_clause",
        )
    ]
    if (python := node.child_by_field_name("superclasses")) is not None:
        holders = [python]
    found: list[str] = []
    for holder in holders:
        for part in re.split(r"[,\s(){}]+", re.sub(r"<[^<>]*>|\[[^\[\]]*\]", "", text(holder))):
            name = re.split(r"\.|::|\\", part.lstrip(":"))[-1]
            if name.isidentifier() and name not in (
                "extends",
                "implements",
                "public",
                "private",
                "protected",
                "virtual",
                "metaclass",
            ):
                found.append(name)
    return tuple(dict.fromkeys(found))
