"""Small questions about syntax trees, answered the same way for every language."""

from __future__ import annotations

import re
from collections.abc import Iterator

from tree_sitter import Node

from .languages import Lang
from .model import Call, text, walk

# How a call names what it calls: node type -> (field with the object, field with the name).
_MEMBERS = {
    "attribute": ("object", "attribute"),
    "member_expression": ("object", "property"),
    "member_access_expression": ("expression", "name"),
    "field_expression": ("argument", "field"),
    "qualified_identifier": ("scope", "name"),
}
_NEW = {
    "new_expression": "constructor",
    "object_creation_expression": "type",
}
_AWAITS = {"await", "await_expression"}
_QUOTED = re.compile(r"""^[A-Za-z$@]{0,3}(\"{3}|'{3}|"|'|`)(.*)\1$""", re.DOTALL)
_INTERPOLATIONS = {"interpolation", "template_substitution"}


def _split(target: Node | None) -> tuple[str, str]:
    """`self.db.save` -> ("self.db", "save")."""
    if target is None:
        return "", ""
    if target.type in _MEMBERS:
        owner, name = _MEMBERS[target.type]
        inner = target.child_by_field_name(name)
        if inner is not None and inner.type == "qualified_identifier":
            return _split(inner)
        return text(target.child_by_field_name(owner)), _bare(inner)
    if target.type == "member_binding_expression":  # C#: `user?.Save()`
        around = target.parent
        while around is not None and around.type != "conditional_access_expression":
            around = around.parent
        owner = text(around.child_by_field_name("condition")) if around else ""
        return owner, _bare(target.child_by_field_name("name"))
    if target.named_child_count == 0 or target.type in ("generic_name", "template_function", "name"):
        return "", _bare(target)
    return "", ""


def _bare(node: Node | None) -> str:
    """A name without its type arguments: `Get<User>` -> "Get"."""
    if node is None:
        return ""
    if node.type in ("generic_name", "generic_type", "template_function", "template_type"):
        return text(node.child_by_field_name("name") or node.named_child(0))
    return text(node)


def read_call(node: Node, lang: Lang) -> Call | None:
    """The call at a node, or nothing if what is called has no name."""
    kind = node.type
    if kind.startswith("jsx_"):
        name = text(node.child_by_field_name("name"))
        return Call(name, "", node) if name[:1].isupper() and name.isidentifier() else None

    if kind in _NEW:
        target = node.child_by_field_name(_NEW[kind])
        if target is None and lang.key == "php":
            target = next((c for c in node.named_children if c.type in ("name", "qualified_name")), None)
        receiver, name = _split(target)
        name = name or _bare(target).rsplit(".", 1)[-1]
    elif kind in ("method_invocation", "member_call_expression", "nullsafe_member_call_expression"):
        receiver = text(node.child_by_field_name("object"))
        name = text(node.child_by_field_name("name"))
    elif kind == "scoped_call_expression":
        receiver = text(node.child_by_field_name("scope"))
        name = text(node.child_by_field_name("name"))
    else:
        receiver, name = _split(node.child_by_field_name("function"))

    if not name or "\n" in name:
        return None
    above = node.parent
    return Call(name, receiver, node, awaited=above is not None and above.type in _AWAITS)


def arguments(node: Node) -> list[Node]:
    """What a call is given, in order. Named arguments are left out."""
    holder = node.child_by_field_name("arguments")
    if holder is None:
        return []
    found = []
    for child in holder.named_children:
        if "comment" in child.type or child.type == "keyword_argument":
            continue
        if child.type == "argument":  # C# and PHP put each one in a wrapper
            if child.child_by_field_name("name") is not None or not child.named_children:
                continue
            child = child.named_children[-1]
        found.append(child)
    return found


def named_arguments(node: Node) -> dict[str, Node]:
    """`f(limit=5)` in Python and `f({ limit: 5 })` in JavaScript, as {"limit": <5>}."""
    holder = node.child_by_field_name("arguments")
    found: dict[str, Node] = {}
    for child in holder.named_children if holder is not None else ():
        if child.type in ("keyword_argument", "argument"):
            name, value = child.child_by_field_name("name"), child.child_by_field_name("value")
            if name is not None:
                found[text(name)] = value or child.named_children[-1]
        elif child.type == "object":
            for pair in child.named_children:
                key, value = pair.child_by_field_name("key"), pair.child_by_field_name("value")
                if key is not None and value is not None:
                    found.setdefault(text(key).strip("\"'"), value)
    return found


def string_value(node: Node | None) -> str | None:
    """What is between the quotes. Nothing for anything that is not a plain string."""
    if node is None or interpolations(node):
        return None
    match = _QUOTED.match(text(node))
    return match.group(2) if match else None


def interpolations(node: Node) -> list[Node]:
    """The parts of a string that are filled in at run time."""
    inside = [child for child in node.named_children if child.type in _INTERPOLATIONS]
    if node.type in ("encapsed_string", "heredoc"):  # PHP writes "Hello $name"
        inside += [n for n in walk(node) if n.type in ("variable_name", "member_access_expression")]
    return inside


def condition(node: Node) -> str:
    """The test of an `if` or a `while`, without the brackets around it."""
    holder = node.child_by_field_name("condition")
    source = text(holder)
    if holder is not None and holder.type in ("parenthesized_expression", "condition_clause"):
        source = source.strip()[1:-1]
    return " ".join(source.split())


def statements(block: Node | None) -> list[Node]:
    """What a block does, step by step. A single statement counts as a block of one."""
    if block is None:
        return []
    if block.type in BLOCKS:
        return [child for child in block.named_children if "comment" not in child.type]
    return [block]


BLOCKS = {"block", "statement_block", "compound_statement", "declaration_list", "module", "program"}


def names_in(node: Node) -> Iterator[str]:
    """Every variable, field and function that an expression mentions."""
    if "identifier" in node.type or node.type == "name":
        yield text(node)
    for child in walk(node):
        if child.named_child_count == 0 and ("identifier" in child.type or child.type == "name"):
            yield text(child)


def pieces(node: Node) -> list[Node]:
    """`"a" + b + "c"` -> its parts."""
    found: list[Node] = []
    for child in node.named_children:
        if child.type == node.type:
            found += pieces(child)
        elif "comment" not in child.type:
            found.append(child)
    return found
