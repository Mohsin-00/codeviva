"""Errors: which ones are caught, and what happens to them."""

from __future__ import annotations

import re
from collections.abc import Iterator

from tree_sitter import Node

from ..code.model import Call, Unit, line, squeeze, text
from ..code.syntax import BLOCKS, read_call, statements
from ..project import Project
from .base import CORE, WHAT_IF, WHY, Draft, Finding, at, probe, spot

_LOGS = re.compile(
    r"^(print|println|printf|puts|echo|write_?line|log|debug|info|warn|warning|error|exception|"
    r"print_exc|print_?stack_?trace|error_log|var_dump|alert)$",
    re.IGNORECASE,
)
_LITERAL = re.compile(
    r"^(None|null|nullptr|undefined|True|False|true|false|-?\d+(\.\d+)?|\"\"|''|\[\]|\{\}|new \w+(<.*>)?\(\))$"
)
_ANY_ERROR = {
    "", "Exception", "BaseException", "Throwable", "\\Exception", "\\Throwable", "System.Exception", "...",
    "std::exception", "Error",
}  # fmt: skip


def _handler(node: Node) -> Node | None:
    body = node.child_by_field_name("body")
    if body is None:
        body = next((child for child in reversed(node.named_children) if child.type == "block"), None)
    return body


def _caught(node: Node, unit: Unit) -> str:
    """The type of error that a handler is for. Empty if it takes everything."""
    if unit.lang.family == "javascript":
        return ""
    for field in ("value", "type", "parameters"):  # Python, PHP, C++
        if (named := node.child_by_field_name(field)) is not None:
            source = text(named).strip("() ") if field != "value" else text(named)
            return re.sub(
                r"\s+as\s+\w+$|\s*[&*]*\s*\w*$" if field == "parameters" else r"\s+as\s+\w+$", "", source
            )
    for child in node.named_children:
        if child.type in ("catch_formal_parameter", "catch_declaration"):  # Java, C#
            return text(child.child_by_field_name("type") or child.named_children[0])
    return ""


def fate(node: Node, unit: Unit) -> str:
    """What a handler does with the error, if it does not deal with it. Empty if it does."""
    did = ""
    for step in statements(_handler(node)):
        source = text(step).rstrip("; ")
        call = _call_in(step, unit)
        if step.type == "pass_statement" or source in ("...", ""):
            continue
        if source.startswith(("cout", "cerr", "std::cout", "std::cerr", "echo")):
            did = did or "only prints it"
        elif call is not None and _LOGS.match(call.name):
            did = did or (
                "only logs it"
                if re.search(r"log", call.receiver, re.I) and "console" not in call.receiver
                else "only prints it"
            )
        elif step.type == "return_statement":
            value = source.removeprefix("return").strip()
            if value and not _LITERAL.match(value):
                return ""
            return f"returns `{value}`" if value else "leaves the function"
        elif step.type == "continue_statement":
            return "goes on with the next one"
        else:
            return ""
    return did or "does nothing with it"


def _afterwards(handler: Node, unit: Unit, does: str) -> str:
    """Where the program goes once the handler is done, as a sentence for the answer guide."""
    if does.startswith("returns"):
        return f"`{unit.name}` {does}, so the caller cannot tell a failure from an ordinary result."
    if does == "leaves the function":
        return f"`{unit.name}` ends there and gives nothing back. The caller is not told why."
    if does.startswith("goes on"):
        return "The one that failed is left out, and the loop goes on. Nobody is told that it is missing."
    here = handler.parent
    while here is not None and here.id != unit.node.id:
        after = here.next_named_sibling
        while after is not None and "comment" in after.type:
            after = after.next_named_sibling
        above = here.parent
        if after is not None and above is not None and above.type in BLOCKS:
            first = squeeze(text(after).split("\n")[0].rstrip("{: "), 60)
            return f"The program then goes on with line {line(after)}, `{first}`, as if nothing had happened."
        if above is not None and above.type in unit.lang.loops:
            return "The loop goes on with the next round, as if nothing had happened."
        here = above
    return f"`{unit.name}` ends there, as if nothing had happened. The caller is not told."


def _call_in(step: Node, unit: Unit) -> Call | None:
    node = step.named_child(0) if step.type == "expression_statement" else step
    return read_call(node, unit.lang) if node is not None and node.type in unit.lang.calls else None


_CAN_FAIL = re.compile(
    r"parse|load|open|read|write|connect|send|receive|verify|validate|decode|request|fetch|query|execute|save|download|"
    r"^PDO$|Socket|FileInputStream|FileReader|Scanner",
    re.IGNORECASE,
)


def risky_call(try_node: Node | None, unit: Unit) -> Call | None:
    """The call inside a `try` that is most likely to fail."""
    body = try_node.child_by_field_name("body") if try_node is not None else None
    if body is None:
        return None
    inside = [
        call
        for call in unit.calls
        if body.start_byte <= call.node.start_byte < body.end_byte
        and not _LOGS.match(call.name)
        and not call.node.type.startswith("jsx_")
        and call.name not in ("str", "int", "len", "list", "dict", "range")
    ]
    waiting = [call for call in inside if call.awaited]
    likely = [call for call in inside if _CAN_FAIL.search(call.name)]
    ordinary = [
        call for call in inside if "creation" not in call.node.type and call.node.type != "new_expression"
    ]
    return (waiting or likely or ordinary or inside or [None])[0]


@probe("swallowed_error", "An error that goes nowhere", WHAT_IF, CORE, 9)
def swallowed_error(unit: Unit, project: Project) -> Iterator[Finding]:
    """A handler that drops the error, or turns it into a harmless looking value."""
    for node in unit.of(unit.lang.catches):
        does, caught = fate(node, unit), _caught(node, unit)
        call = risky_call(node.parent, unit)
        if not does or call is None:
            continue
        here = spot(unit, node)
        if caught not in _ANY_ERROR:
            kinds = " and ".join(
                f"`{kind.strip()}`" for kind in re.split(r"[,|]", caught.strip("()")) if kind.strip()
            )
            draft = Draft(
                f"{here} catches {kinds} and {does}. When does that error come up here, "
                "and is it all right to carry on after it?",
                (
                    f"Names the case: what has to go wrong with `{call.shown}` on line {call.line}.",
                    "Says what the function gives back then, and whether the caller can live with that.",
                ),
                f"Which errors from `{call.shown}` would still get through?",
                "Says it is there so that the program does not crash, but not when it would.",
            )
            yield Finding(unit, at(node, call.node), draft, boost=0.75)
            continue
        draft = Draft(
            f"{here} catches every error and {does}. Say `{call.shown}` on line {call.line} fails while "
            "somebody is using the program. What do they see, and how would you find out about it?",
            (
                _afterwards(node, unit, does),
                "Says whether the person using the program can tell that something went wrong.",
                "If they cannot: catch only the error that is expected, and show it, log it or pass it on.",
            ),
            "Which errors did you have in mind when you wrote this, and which ones does it hide as well?",
            "Says that the `try` “handles the error”, but not what happens after that.",
        )
        yield Finding(unit, at(node, call.node), draft, boost=1.0 if does != "only logs it" else 0.7)


@probe("broad_catch", "Catching every error", WHY, CORE, 5, on="python java csharp php cpp")
def broad_catch(unit: Unit, project: Project) -> Iterator[Finding]:
    """A handler for every kind of error, which also hides plain mistakes."""
    for node in unit.of(unit.lang.catches):
        caught = _caught(node, unit)
        call = risky_call(node.parent, unit)
        if caught not in _ANY_ERROR or fate(node, unit) or call is None:
            continue
        first = squeeze(text(node).split("\n")[0].rstrip("{: "), 50)
        slip = {
            "python": "A misspelt name raises `NameError`, which",
            "java": "A `NullPointerException` from a slip in the code",
            "csharp": "A `NullReferenceException` from a slip in the code",
        }.get(unit.lang.key, "An error caused by a slip in the code")
        yield Finding(
            unit,
            at(node, call.node),
            Draft(
                f"{spot(unit, node)} says `{first}`, so it takes every kind of error. Which ones did you "
                f"expect from the lines above it? And where does a plain typing mistake in there end up?",
                (
                    f"Names a real error, such as the ones `{call.shown}` on line {call.line} can cause.",
                    f"{slip} lands in the same handler and looks like an expected failure.",
                    "Catching only the expected type would let real bugs show themselves.",
                ),
                "How would you write it if you wanted to catch only the one you expected?",
                "Says “in case something goes wrong” and cannot name anything that would.",
            ),
        )
