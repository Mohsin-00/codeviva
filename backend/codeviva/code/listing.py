"""Code as it is shown: coloured by the real parser, and able to hide its comments.

Comments get in the way of a viva. They explain the code, so a student can read the answer
off the screen. They are also the one place where a student could talk to a language model.
So the listing marks them, for the screen to hide, and `bare_lines` leaves them out, for the
model to never see.
"""

from __future__ import annotations

from bisect import bisect_left
from functools import lru_cache

from tree_sitter import Node

from .model import SourceFile

_WORDS = {
    "true", "false", "none", "null", "this", "super", "self", "undefined", "null_literal",
    "boolean_literal", "null_pointer", "pass_statement", "break_statement", "continue_statement",
    "auto", "primitive_type", "integral_type", "floating_point_type", "boolean_type", "void_type",
    "predefined_type", "implicit_type", "modifier", "visibility_modifier",
}  # fmt: skip
_TYPES = {"type_identifier"}
_NAME_FIELDS = ("attribute", "property", "field", "name")

Token = tuple[int, int, str]  # first byte, last byte, class
Line = list[list[str]]  # [["def", "k"], [" load", "f"], …]


def is_comment(node: Node, file: SourceFile) -> bool:
    """Comments, and strings that only stand there to explain, such as Python's docstrings."""
    if node.type in file.lang.comments:
        return True
    above = node.parent
    return (
        node.type == "string"
        and file.lang.key == "python"
        and above is not None
        and above.type == "expression_statement"
        and above.named_child_count == 1
    )


def _called_names(node: Node, file: SourceFile) -> int:
    """The id of the node with the name of what is called or defined here, or 0."""
    lang = file.lang
    if node.type in lang.functions or node.type in lang.classes:
        name = node.child_by_field_name("name")
        return name.id if name is not None else 0
    if node.type == "function_declarator":
        name = node.child_by_field_name("declarator")
        return name.id if name is not None else 0
    if node.type in lang.calls:
        target = node.child_by_field_name("function") or node.child_by_field_name("name")
        for field in _NAME_FIELDS:
            if target is not None and (inner := target.child_by_field_name(field)) is not None:
                target = inner
                break
        return target.id if target is not None else 0
    return 0


@lru_cache(maxsize=512)
def tokens(file: SourceFile) -> tuple[Token, ...]:
    """The parts of a file that get a colour, in order."""
    lang = file.lang
    found: list[Token] = []
    names: set[int] = set()
    stack = [file.tree.root_node]
    while stack:
        node = stack.pop()
        if named := _called_names(node, file):
            names.add(named)
        kind = ""
        if is_comment(node, file):
            kind = "c"
        elif node.type in lang.strings and not any(
            "interpolation" in c.type or "substitution" in c.type for c in node.children
        ):
            kind = "s"
        elif node.type in lang.numbers:
            kind = "n"
        elif node.type in ("decorator", "marker_annotation", "annotation", "attribute_list"):
            kind = "d"
        elif node.id in names:
            kind = "f"
        elif node.type in _TYPES:
            kind = "t"
        elif node.type in _WORDS:
            kind = "k"
        elif node.child_count == 0:
            word = (node.text or b"").decode("utf-8", "replace")
            if node.type.startswith(("string", "escape")) or word in ('"', "'", "`"):
                kind = "s"
            elif not node.is_named and word[:1].isalpha():
                kind = "k"
        if kind:
            found.append((node.start_byte, node.end_byte, kind))
        else:
            stack.extend(reversed(node.children))
    return tuple(found)


@lru_cache(maxsize=512)
def _line_starts(file: SourceFile) -> tuple[int, ...]:
    starts = [0]
    for index, byte in enumerate(file.source):
        if byte == 0x0A:
            starts.append(index + 1)
    return tuple(starts)


def paint(file: SourceFile, first: int, last: int) -> list[Line]:
    """Lines `first` to `last` as runs of text with the class of their colour."""
    starts, parts = _line_starts(file), tokens(file)
    painted: list[Line] = []
    for number in range(first, last + 1):
        begin = starts[number - 1]
        end = starts[number] - 1 if number < len(starts) else len(file.source)
        row: Line = []
        here = begin
        index = max(0, bisect_left(parts, (begin,)) - 1)
        while index < len(parts) and parts[index][0] < end:
            token_begin, token_end, kind = parts[index]
            index += 1
            if token_end <= begin:
                continue
            token_begin, token_end = max(token_begin, begin), min(token_end, end)
            _add(row, file.source[here:token_begin], "")
            _add(row, file.source[token_begin:token_end], kind)
            here = token_end
        _add(row, file.source[here:end], "")
        painted.append(row)
    return painted


def _add(row: Line, piece: bytes, kind: str) -> None:
    if not piece:
        return
    words = piece.decode("utf-8", "replace").rstrip("\r")
    if row and row[-1][1] == kind:
        row[-1][0] += words
    elif words:
        row.append([words, kind])


@lru_cache(maxsize=512)
def bare_lines(file: SourceFile) -> tuple[str, ...]:
    """The lines of a file without comments. Line numbers stay as they are."""
    source = bytearray(file.source)
    for begin, end, kind in tokens(file):
        if kind == "c":
            source[begin:end] = bytes(b if b in b"\r\n" else 0x20 for b in source[begin:end])
    return tuple(row.rstrip() for row in source.decode("utf-8", "replace").split("\n"))
