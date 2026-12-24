"""Close to the machine: what the user types, files, memory, threads and surprises of the language."""

from __future__ import annotations

import re
from collections.abc import Iterator

from tree_sitter import Node

from ..code.model import Unit, line, parents, squeeze, text
from ..code.syntax import arguments, condition
from ..project import Project
from .base import CORE, STRETCH, WARM_UP, WHAT_IF, WHY, Draft, Finding, at, called, probe, spot

# ---------------------------------------------------------------- what the user types


def _in_try(node: Node, unit: Unit) -> Node | None:
    """The handler that would catch an error raised here."""
    here = node
    for above in parents(node, unit.node):
        if above.type == "try_statement" and here == above.child_by_field_name("body"):
            return next((catch for catch in unit.of(unit.lang.catches) if catch.parent == above), None)
        here = above
    return None


@probe("typed_text", "When somebody types nonsense", WHAT_IF, WARM_UP, 7)
def typed_text(unit: Unit, project: Project) -> Iterator[Finding]:
    """A number read from the keyboard."""
    if unit.file.is_test:
        return
    for node, what, happens, better in _reads_number(unit):
        catch = _in_try(node, unit)
        if catch is not None and unit.lang.key != "cpp":
            happens += f" It is caught on line {line(catch)}. Says what the program does then."
        elif unit.lang.key != "cpp":
            happens += " Nothing here catches it, so the program stops."
        yield Finding(
            unit,
            at(node),
            Draft(
                f"{spot(unit, node)} reads a number: `{what}`. I type `abc` and press Enter. What happens?",
                (happens, better),
                "And if I type a number that makes no sense, such as -5?",
                "Says that the user is supposed to type a number.",
            ),
        )
        return


def _reads_number(unit: Unit) -> Iterator[tuple[Node, str, str, str]]:
    key = unit.lang.key
    for call in unit.calls:
        inside = text(arguments(call.node)[0]) if arguments(call.node) else ""
        shown = squeeze(text(call.node), 50)
        if key == "python" and call.full in ("int", "float") and re.match(r"input\(", inside):
            yield (
                call.node, shown, f"`{call.name}()` raises a `ValueError`.",
                "Better: `try` it in a loop, and ask again until it is a number.",
            )  # fmt: skip
        elif (
            key == "java"
            and call.name in ("nextInt", "nextDouble", "nextFloat", "nextLong")
            and call.receiver
        ):
            yield (
                call.node, shown, f"`{call.name}` throws an `InputMismatchException`.",
                "The wrong text stays in the scanner, so just asking again would read `abc` once more.",
            )  # fmt: skip
        elif (
            key == "csharp"
            and re.search(r"ReadLine\(\)", inside)
            and re.match(
                r"(int|double|decimal|float|long)\.Parse$|Convert\.To(Int32|Double|Decimal)$", call.full
            )
        ):
            yield (
                call.node, shown, f"`{call.shown}` throws a `FormatException`.",
                "`TryParse` would say whether it worked, without an exception.",
            )  # fmt: skip
    if key == "cpp":
        for node in unit.of(("expression_statement",)):
            match = re.match(r"(?:std::)?cin\s*>>\s*(\w+)", text(node))
            if match and re.search(
                rf"\b(int|double|float|long|short)\b[^;(){{}}]*\b{match.group(1)}\b", unit.source
            ):
                yield (
                    node, squeeze(text(node).rstrip(";"), 50),
                    f"Reading fails, and `cin` stays in an error state. `{match.group(1)}` does not get a useful value.",
                    "Every `cin >>` after that is skipped, so a menu in a loop runs round for ever. It takes "
                    "`cin.clear()` and `cin.ignore()` to go on.",
                )  # fmt: skip


# ---------------------------------------------------------------- files


@probe("open_file", "A file that stays open", WHAT_IF, CORE, 6, on="python cpp")
def open_file(unit: Unit, project: Project) -> Iterator[Finding]:
    if unit.file.is_test:
        return
    if unit.lang.key == "cpp":
        yield from _unchecked_stream(unit)
        return
    for call in unit.calls:
        holder = call.node.parent
        if call.full != "open" or holder is None or holder.type != "assignment":
            continue
        name = text(holder.child_by_field_name("left"))
        close = next((c for c in unit.calls if c.full == f"{name}.close"), None)
        yield Finding(
            unit,
            at(call.node, *([close.node] if close is not None else [])),
            Draft(
                f"{spot(unit, call.node)} opens a file without `with`. What happens to the file if one of the next lines "
                "fails?",
                (
                    f"`{name}.close()` on line {close.line} is never reached, so the file stays open."
                    if close is not None
                    else "It is never closed by this code. It stays open until Python cleans up.",
                    "What was written last may not be on the disk yet.",
                    "`with open(…) as f:` closes it in any case, also after an error.",
                ),
                "What does `with` do at the end of its block?",
                "Says that Python closes files by itself, so it does not matter.",
            ),
        )
        return


def _unchecked_stream(unit: Unit) -> Iterator[Finding]:
    for node in unit.of(("declaration",)):
        match = re.match(r"(?:std::)?(ifstream|fstream)\s+(\w+)\s*[({]", text(node))
        if match is None:
            continue
        name = match.group(2)
        if re.search(rf"{name}\.(is_open|good|fail)\(|!\s*{name}\b|if\s*\(\s*{name}\s*\)", unit.source):
            continue
        yield Finding(
            unit,
            at(node),
            Draft(
                f"{spot(unit, node)} opens a file: `{squeeze(text(node).rstrip(';'), 50)}`. The file is not there. What does "
                "the program do?",
                (
                    "It goes on. Opening fails without an error message.",
                    "Everything that is read from it fails too, so the variables keep what was in them, or the loop never "
                    "starts.",
                    f"`if (!{name})` right after it would notice.",
                ),
                "What would the user see on the screen?",
                "Says that it stops with an error.",
            ),
        )
        return


# ---------------------------------------------------------------- memory


@probe("never_freed", "Memory that is not given back", WHAT_IF, CORE, 7, on="cpp")
def never_freed(unit: Unit, project: Project) -> Iterator[Finding]:
    if unit.file.is_test or not unit.is_code:
        return
    near = {link.caller.file for link in project.graph.used_by(unit)} | {unit.file}
    near |= {file for file in project.files if _same_name(file.path, unit.path)}
    if any(b"delete" in file.source for file in near):
        return  # somebody takes care of it
    for node in unit.of(("new_expression",)):
        if re.search(r"(unique|shared)_ptr", unit.source_line(line(node))):
            continue
        yield Finding(
            unit,
            at(node),
            Draft(
                f"{spot(unit, node)} takes memory with `{squeeze(text(node), 40)}`. Where is it given back? What happens if "
                f"{called(unit)} runs a million times?",
                (
                    "Nowhere: there is no `delete` for it. The program takes more and more memory until it ends.",
                    "It takes a `delete` in the right place, such as the destructor. Or something that frees itself: a "
                    "plain object, a `std::vector` or a `std::unique_ptr`.",
                ),
                "Who should be responsible for deleting it: the one who made it, or the one who uses it?",
                "Says that it is freed at the end of the function.",
            ),
        )
        return


def _same_name(one: str, other: str) -> bool:
    return one.rsplit(".", 1)[0] == other.rsplit(".", 1)[0]


# ---------------------------------------------------------------- threads


_LOCK_BLOCK = re.compile(r"^(?:async\s+)?with\s+([\w.]*(?:lock|mutex|semaphore)[\w.]*)\s*:", re.IGNORECASE)
_LOCK_OTHER = re.compile(r"^(?:lock|synchronized)\s*\(([^)]*)\)", re.IGNORECASE)
_LOCK_GUARD = re.compile(r"(?:lock_guard|unique_lock|scoped_lock)(?:<[^;]*>)?\s+\w+\s*[({]\s*([\w.>-]+)")


@probe("lock", "Two threads at once", WHAT_IF, STRETCH, 9)
def lock(unit: Unit, project: Project) -> Iterator[Finding]:
    if unit.file.is_test:
        return
    for node in unit.of(("with_statement", "lock_statement", "synchronized_statement", "declaration")):
        source = text(node)
        match = _LOCK_BLOCK.match(source) or _LOCK_OTHER.match(source) or _LOCK_GUARD.search(source)
        if match is None:
            continue
        name = match.group(1)
        block = node.child_by_field_name("body") or next(
            (c for c in node.named_children if "block" in c.type), None
        )
        first = (
            next((c for c in block.named_children if "comment" not in c.type), None)
            if block is not None
            else None
        )
        who = "tasks" if source.startswith("async") else "threads"
        yield Finding(
            unit,
            at(node),
            Draft(
                f"{spot(unit, node)} takes the lock `{name}`. You delete that lock, and two {who} get here at the same "
                "time. Tell me step by step what can go wrong.",
                (
                    "Both can read the same old value, and both write their own new one. One change is lost.",
                    f"The lock is there for what follows, beginning with `{squeeze(text(first), 50)}`."
                    if first is not None
                    else "Says exactly which data the lock protects.",
                    "It would only go wrong now and then, which makes it hard to find.",
                ),
                "What happens if an error comes up while the lock is held?",
                "Says that the program would crash, but not how.",
            ),
        )
        return


# ---------------------------------------------------------------- surprises


@probe("shared_default", "A default value that remembers", WHAT_IF, STRETCH, 8, on="python")
def shared_default(unit: Unit, project: Project) -> Iterator[Finding]:
    """`def add(item, items=[])`: the list is made once, not at each call."""
    if not unit.is_code or unit.file.is_test:
        return
    holder = unit.node.child_by_field_name("parameters")
    for node in holder.named_children if holder is not None else ():
        name, value = text(node.child_by_field_name("name")), text(node.child_by_field_name("value"))
        if value not in ("[]", "{}", "list()", "dict()", "set()"):
            continue
        changed = re.search(
            rf"\b{name}(\.(append|add|extend|update|insert|pop|remove|setdefault)\(|\[[^\]]+\]\s*=)",
            unit.source,
        )
        kind = "dictionary" if value in ("{}", "dict()") else "set" if value == "set()" else "list"
        yield Finding(
            unit,
            at(node),
            Draft(
                f"{spot(unit, node)} has the default `{name}={value}`. I call `{unit.name}` twice and leave `{name}` out both "
                f"times. Is the {kind} empty at the start of the second call?",
                (
                    "Not if the first call put something in it. Python makes the default once, when it reads the "
                    "`def`, and uses the same one each time.",
                    f"Here the function changes `{name}`, so it does remember."
                    if changed
                    else f"Here the function does not seem to change `{name}`, so it goes well for now.",
                    f"The usual way out: `{name}=None`, and make a new {kind} inside the function.",
                ),
                "Why does the same thing not happen with a number as the default?",
                "Says that it is a new one for each call.",
            ),
            boost=1.2 if changed else 0.7,
        )
        return


# ---------------------------------------------------------------- objects


@probe("private_field", "Why something is private", WHY, WARM_UP, 6, on="java csharp cpp")
def private_field(unit: Unit, project: Project) -> Iterator[Finding]:
    """A field that is hidden, and a method that checks before it changes it."""
    if unit.kind != "class" or unit.file.is_test:
        return
    hidden = set(_private_fields(unit))
    if not hidden:
        return
    methods = [
        u
        for u in project.units
        if u.owner == unit.name and u.lang.family == unit.lang.family and u.kind == "method"
    ]
    for method in methods:
        if method.name == unit.name or not _checks_what_it_is_given(method):
            continue
        for name in hidden:
            if not re.search(
                rf"(?<![\w.])(?:this(?:\.|->))?{name}\s*(?:[-+*/]?=(?!=)|\+\+|--)", method.source
            ):
                continue
            number = next(
                (
                    n
                    for n, row in enumerate(unit.file.lines, 1)
                    if unit.start <= n and re.search(rf"\b{name}\b\s*[;=,]", row)
                ),
                unit.start,
            )
            yield Finding(
                unit,
                ((number, number),),
                Draft(
                    f"`{name}` in `{unit.name}` is private. What could go wrong elsewhere in the program if you made it "
                    "public?",
                    (
                        "Any code could set it to anything.",
                        f"The check in `{method.name}` ({method.place}) would no longer protect it.",
                        "Kept private, there are only a few places where a mistake can be.",
                    ),
                    f"Which rule does `{method.name}` make sure of?",
                    "Says that fields are always private, or that it is for security.",
                ),
                also=(method,),
            )
            return


def _checks_what_it_is_given(method: Unit) -> bool:
    tests = [condition(node) for node in method.of(method.lang.ifs)]
    return any(re.search(rf"\b{re.escape(name)}\b", test) for test in tests for name in method.params)


def _private_fields(unit: Unit) -> Iterator[str]:
    access = "private"  # the default in a C++ class
    for child in (unit.node.child_by_field_name("body") or unit.node).named_children:
        if child.type == "access_specifier":
            access = text(child)
        elif child.type == "field_declaration":
            source = text(child)
            if "static" in source or "final" in source or "readonly" in source or "(" in source.split("=")[0]:
                continue
            if (
                unit.lang.key == "cpp"
                and access != "private"
                or unit.lang.key != "cpp"
                and "private" not in source
            ):
                continue
            if match := re.search(r"(\w+)\s*(?:=[^;]*)?;", source):
                yield match.group(1)
