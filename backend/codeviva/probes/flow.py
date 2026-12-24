"""How the code runs: loops, recursion, and the conditions in front of a line."""

from __future__ import annotations

import re
from collections.abc import Iterator

from tree_sitter import Node

from ..code.model import Unit, line, parents, squeeze, text
from ..code.syntax import BLOCKS, arguments, condition, statements
from ..project import Project
from .base import (
    CORE,
    STRETCH,
    TRACE,
    WHAT_IF,
    Draft,
    Finding,
    at,
    called,
    probe,
    spot,
)  # fmt: skip

_ITSELF = ("", "self", "cls", "this", "$this")


@probe("recursion", "A function that calls itself", TRACE, CORE, 9)
def recursion(unit: Unit, project: Project) -> Iterator[Finding]:
    if not unit.is_code or unit.kind == "route":
        return
    owner = unit.owner if unit.lang.family in ("java", "csharp", "cpp", "php") else ""
    again = [
        call
        for call in unit.calls
        if call.name == unit.name
        and call.receiver in _ITSELF
        and (bool(call.receiver) == (unit.kind == "method") or owner)
        and not call.node.type.startswith("jsx_")
        and not (unit.lang.key in ("java", "csharp", "cpp") and len(arguments(call.node)) != len(unit.params))
    ]
    if not again:
        return
    call = again[0]
    stop = next(
        (
            node
            for node in unit.of(unit.lang.ifs)
            if line(node) <= call.line and _leaves(node, unit) and not _inside(call.node, node)
        ),
        None,
    )
    ending = (
        f"`{condition(stop)}` on line {line(stop)}: then it returns without calling itself again."
        if stop is not None
        else "Names the case in which no further call is made, and where that is decided."
    )
    yield Finding(
        unit,
        at(call.node, *([stop] if stop is not None else [])),
        Draft(
            f"{spot(unit, call.node)} calls `{unit.name}` again. What makes that stop? "
            "Take the smallest input you can think of and walk me through the calls.",
            (
                ending,
                f"Each call gets something smaller or further down: `{squeeze(text(call.node), 60)}`.",
                "Follows one real input to the end, including what is handed back on the way out.",
            ),
            "What would you see on the screen if that condition were never met?",
            "Explains what recursion is, instead of what this function does with a real input.",
        ),
    )


@probe("nested_loops", "A loop inside a loop", WHAT_IF, CORE, 7)
def nested_loops(unit: Unit, project: Project) -> Iterator[Finding]:
    loops = unit.of(unit.lang.loops)
    for inner in loops:
        around = [node for node in parents(inner, unit.node) if node.type in unit.lang.loops]
        if not around:
            continue
        outer = around[-1]
        heads = [_loop_head(outer), _loop_head(inner)]
        if any(re.match(r"(while|do)\b", head) for head in heads):
            continue
        where = (
            f"on lines {line(outer)} and {line(inner)}"
            if any("…" in head for head in heads)
            else f"`{heads[0]}` and then `{heads[1]}`"
        )
        yield Finding(
            unit,
            at(outer, inner),
            Draft(
                f"In {called(unit)} there is a loop inside a loop: {where}. "
                "If both have ten times as much to go through, how much longer does it take? "
                "Could you do it without the inner loop?",
                (
                    "The inner loop runs in full for every step of the outer one, so the work multiplies: "
                    "about a hundred times as long.",
                    "A way out, such as a dictionary that is filled before the loop, or a reason why one of "
                    "the two always stays short.",
                ),
                "Which of the two gets longer when the program has more users?",
                "Says “ten times longer”, or that computers are fast enough.",
            ),
            boost=1.2 if len(around) > 1 else 1.0,
        )
        return


def _loop_head(node: Node) -> str:
    body = node.child_by_field_name("body")
    source = text(node)
    if body is not None:
        source = source[
            : len((node.text or b"")[: body.start_byte - node.start_byte].decode("utf-8", "replace"))
        ]
    return squeeze(source.strip().rstrip(":{").strip(), 60)


# ---------------------------------------------------------------- what has to be true


def _leaves(node: Node, unit: Unit) -> bool:
    """An `if` whose body ends the function or the round of the loop."""
    if node.child_by_field_name("alternative") is not None:
        return False
    body = node.child_by_field_name("consequence") or node.child_by_field_name("body")
    steps = statements(body)
    if not steps:
        return False
    last = steps[-1]
    return last.type in unit.lang.exits or (
        last.type == "expression_statement"
        and last.named_child_count > 0
        and last.named_children[0].type in unit.lang.exits
    )


def _inside(node: Node, holder: Node) -> bool:
    return holder.start_byte <= node.start_byte and node.end_byte <= holder.end_byte


def path_to(target: Node, unit: Unit) -> list[tuple[int, str]]:
    """Everything that decides whether a statement runs, from the outside in."""
    lang = unit.lang
    chain = [target, *parents(target, unit.node)]
    steps: list[tuple[int, str]] = []
    for child, holder in reversed(list(zip(chain, [*chain[1:], unit.node], strict=True))):
        if holder.type in lang.ifs or holder.type == "elif_clause":
            test = condition(holder)
            if holder.child_by_field_name("condition") == child:
                continue
            if child in (holder.child_by_field_name("consequence"), holder.child_by_field_name("body")):
                steps.append((line(holder), f"`{squeeze(test)}` is true"))
            else:
                steps.append((line(holder), f"`{squeeze(test)}` is false"))
                for other in holder.children_by_field_name("alternative"):  # Python lists every elif
                    if other == child:
                        break
                    if other.type == "elif_clause":
                        steps.append((line(other), f"`{squeeze(condition(other))}` is false too"))
        elif holder.type in lang.loops and child == holder.child_by_field_name("body"):
            head = _loop_head(holder)
            if head.startswith("while"):
                if (test := condition(holder)) not in ("True", "true", "1"):
                    steps.append((line(holder), f"`{squeeze(test)}` is true"))
            elif not head.startswith("do"):
                steps.append((line(holder), f"the loop `{head}` has something to go through"))
        elif holder.type in lang.catches:
            steps.append((line(holder), "something inside the `try` fails"))
        elif holder.type in (
            "switch_case",
            "case_statement",
            "switch_section",
            "switch_block_statement_group",
        ):
            head = text(holder).split("\n")[0].split(":")[0]
            steps.append((line(holder), f"`{squeeze(head)}` is the one that matches"))
        if holder.type in BLOCKS:
            for before in holder.named_children:
                if before.start_byte >= child.start_byte:
                    break
                if before.type in lang.ifs and _leaves(before, unit):
                    steps.append(
                        (
                            line(before),
                            f"`{squeeze(condition(before))}` is false, or it would have stopped there",
                        )
                    )
    return steps


@probe("reach_line", "What it takes to get to a line", TRACE, CORE, 7)
def reach_line(unit: Unit, project: Project) -> Iterator[Finding]:
    """The statement that sits behind the most conditions."""
    if not unit.is_code or unit.complexity < 4:
        return
    best: tuple[float, Node, list[tuple[int, str]]] | None = None
    for node in unit.nodes:
        if node.type not in _STATEMENTS and node.type not in unit.lang.exits:
            continue
        source = text(node).strip("; ")
        if source in ("return", "break", "continue", "pass") or "\n" in source[:60]:
            continue
        steps = path_to(node, unit)
        if len(steps) < 3:
            continue
        score = (
            min(len(steps), 5) + (0.5 if node.type in unit.lang.exits else 0) - 0.4 * max(0, len(steps) - 5)
        )
        if best is None or score > best[0]:
            best = (score, node, steps)
    if best is None:
        return
    _, node, steps = best
    lines = [(number, number) for number, _ in steps]
    yield Finding(
        unit,
        (*at(node)[:1], *lines),
        Draft(
            f"{spot(unit, node)} says `{squeeze(text(node), 60)}`. What has to be the case for the program "
            "to get there? Give me an example that does.",
            tuple(f"Line {number}: {what}." for number, what in steps[:6]),
            "And what would you change in your example so that it only just misses that line?",
            "Reads the line itself out loud, and skips the conditions above it.",
        ),
        level=STRETCH if len(steps) > 3 else CORE,
        boost=1 + 0.06 * min(len(steps), 6),
    )


_STATEMENTS = {"expression_statement", "raise_statement", "throw_statement", "local_declaration_statement"}
_FLIPPED = {"<": "<=", "<=": "<", ">": ">=", ">=": ">"}


@probe("boundary", "The edge of a comparison", WHAT_IF, CORE, 5)
def boundary(unit: Unit, project: Project) -> Iterator[Finding]:
    """`<=` where `<` would also run, but be wrong for exactly one value."""
    best: tuple[float, Node, str, str, str] | None = None
    for node in unit.of(("comparison_operator", "binary_expression")):
        parts = [child for child in node.children if "comment" not in child.type]
        if len(parts) != 3 or text(parts[1]) not in _FLIPPED:
            continue
        holder = next((p for p in parents(node, unit.node) if p.type not in _PARTS_OF_A_TEST), None)
        if holder is None or not (
            holder.type in unit.lang.ifs | {"elif_clause", "while_statement"}
            or "conditional" in holder.type
            or holder.type == "ternary_expression"
        ):
            continue
        left, sign, right = squeeze(text(parts[0]), 45), text(parts[1]), squeeze(text(parts[2]), 45)
        if "…" in left + right:
            continue  # too long to be read out loud
        trivial = {"0", "1", "0.0"} & {left, right}
        score = (0.6 if trivial else 1.0) + (0.3 if not re.search(r"\d", left + right) else 0)
        if best is None or score > best[0]:
            best = (score, node, left, sign, right)
    if best is None:
        return
    score, node, left, sign, right = best
    takes_equal = "=" in sign
    yield Finding(
        unit,
        at(node)[:1],
        Draft(
            f"{spot(unit, node)} tests `{left} {sign} {right}`. Suppose it said `{_FLIPPED[sign]}` instead. "
            "Which case would then turn out differently, and what would that mean for the person using it?",
            (
                f"Only one: when `{left}` and `{right}` are equal.",
                f"With `{sign}` the test is {'true' if takes_equal else 'false'} for that case. "
                f"With `{_FLIPPED[sign]}` it would be {'false' if takes_equal else 'true'}.",
                "Says in plain words what happens to somebody who is exactly on the edge.",
            ),
            "How would you check that you picked the right one?",
            "Says that it makes no real difference, or picks an example that is not on the edge.",
        ),
        boost=score,
    )


_PARTS_OF_A_TEST = {
    "parenthesized_expression", "boolean_operator", "binary_expression", "not_operator",
    "unary_expression", "condition_clause", "prefix_unary_expression",
}  # fmt: skip
