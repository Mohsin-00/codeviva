"""React: when effects run, what they leave behind, and how state is changed."""

from __future__ import annotations

import re
from collections.abc import Iterator

from tree_sitter import Node

from ..code.model import Unit, last_line, line, squeeze, text, walk
from ..code.syntax import arguments, names_in
from ..project import Project
from .base import CORE, STRETCH, WHAT_IF, WHY, Draft, Finding, at, listing, probe, spot

_EFFECTS = {"useEffect", "useLayoutEffect", "React.useEffect"}
# What an effect starts, and what would stop it again.
_STARTS = {
    "setInterval": ("a timer", "clearInterval"),
    "addEventListener": ("a listener", "removeEventListener"),
    "WebSocket": ("a connection", "close"),
    "EventSource": ("a connection", "close"),
    "onSnapshot": ("a subscription", "the function that it returned"),
    "subscribe": ("a subscription", "unsubscribe"),
}


def _state(unit: Unit) -> dict[str, str]:
    """`const [count, setCount] = useState(0)` -> {"count": "setCount"}."""
    return dict(re.findall(r"\[\s*(\w+)\s*,\s*(set\w+)\s*\]\s*=\s*(?:React\.)?useState", unit.source))


def _cleans_up(effect: Node) -> bool:
    """Whether the function given to `useEffect` returns one of its own."""
    body = effect.child_by_field_name("body")
    if body is None or body.type != "statement_block":
        return False
    return any(step.type == "return_statement" and step.named_child_count > 0 for step in body.named_children)


@probe("effect", "When an effect runs", WHAT_IF, CORE, 9, on="javascript")
def effect(unit: Unit, project: Project) -> Iterator[Finding]:
    if unit.kind not in ("component", "hook"):
        return
    state = _state(unit)
    for call in unit.calls:
        given = arguments(call.node)
        if call.full not in _EFFECTS or not given or given[0].type not in unit.lang.functions:
            continue
        inside = text(given[0])
        start = next((name for name in _STARTS if re.search(rf"\b{name}\s*\(", inside)), None)
        if start and not _cleans_up(given[0]):
            yield _left_running(unit, call.node, start)
            continue
        needs = given[1] if len(given) > 1 and given[1].type == "array" else None
        changes = [name for name, setter in state.items() if re.search(rf"\b{setter}\(", inside)]
        yield from _by_dependencies(unit, call.node, needs, changes, state, _cleans_up(given[0]))


def _left_running(unit: Unit, node: Node, start: str) -> Finding:
    what, stop = _STARTS[start]
    return Finding(
        unit,
        ((line(node), line(node) + 1),),
        Draft(
            f"{spot(unit, node)} starts an effect with {what} in it (`{start}`), and nothing stops it. Somebody opens "
            "this page, leaves it, and comes back, five times in all. What is running then?",
            (
                "Five of them. Each visit starts another one, and the old ones are never stopped.",
                "It gets slower, and things happen several times.",
                f"The effect has to return a function that ends it, with {stop if ' ' in stop else f'`{stop}`'}.",
            ),
            "When exactly does React call that returned function?",
            "Says that React stops it when the page closes.",
        ),
        kind="effect_left_running",
        topic="An effect that never stops",
        level=STRETCH,
        boost=1.2,
    )


def _by_dependencies(
    unit: Unit, node: Node, needs: Node | None, changes: list[str], state: dict[str, str], cleans_up: bool
) -> Iterator[Finding]:
    here = spot(unit, node)
    lines = ((line(node), line(node)), (last_line(node), last_line(node)))
    then = (
        "What is the function for that the effect returns?"
        if cleans_up
        else "How did you find out what has to go into that list?"
    )
    names = [squeeze(text(part), 30) for part in needs.named_children] if needs is not None else []
    if needs is None:
        yield Finding(
            unit,
            lines,
            Draft(
                f"{here} starts an effect without a list of dependencies at the end. When does it run? What would "
                "happen if it changed the state?",
                (
                    "After every single render.",
                    "Changing the state causes a render, which runs the effect, which changes the state. It can go "
                    "round for ever.",
                ),
                "What would you write there so that it runs only once?",
                "Says that it runs once, when the page loads.",
            ),
            boost=1.1,
        )
    elif not names:
        loop = (
            f"After every render. And since it changes `{changes[0]}`, which causes a render, it would never stop."
            if changes
            else "After every render, not only the first one."
        )
        yield Finding(
            unit,
            lines,
            Draft(
                f"{here} starts an effect that ends with `[]`. How often does it run while the page is open? And how "
                "often if you delete the `[]`?",
                (
                    "Once, after the page is shown for the first time. In development, strict mode runs it twice.",
                    f"Without it: {loop[0].lower() + loop[1:]}",
                ),
                then,
                "Says that `[]` is needed because React wants it.",
            ),
        )
    else:
        other = next((name for name in state if name not in " ".join(names)), "")
        yield Finding(
            unit,
            lines,
            Draft(
                f"{here} starts an effect that depends on {listing(names[:4])}. Tell me every moment at which it runs. "
                "What would go wrong if you left the list empty?",
                (
                    f"After the first render, and again after each render in which {listing(names[:4], 'or')} has changed.",
                    *([f"Not when only `{other}` changes."] if other else []),
                    f"With an empty list it would go on using the first value of {listing(names[:2], 'or')}.",
                ),
                then,
                "Says that it runs whenever anything on the page changes.",
            ),
        )


@probe("update_from_old", "Changing state from its old value", WHY, STRETCH, 6, on="javascript")
def update_from_old(unit: Unit, project: Project) -> Iterator[Finding]:
    """`setCount(c => c + 1)`, where `setCount(count + 1)` looks as if it did the same."""
    if unit.kind not in ("component", "hook") and not re.search(
        r"\buse[A-Z]", unit.file.lines[0] + unit.source
    ):
        return
    setters = {setter: name for name, setter in _state(unit).items()}
    for call in unit.calls:
        given = arguments(call.node)
        if call.name not in setters or call.receiver or not given or given[0].type != "arrow_function":
            continue
        name = setters[call.name]
        if not list(names_in(given[0])):
            continue
        yield Finding(
            unit,
            at(call.node),
            Draft(
                f"{spot(unit, call.node)} hands a function to `{call.name}`. You could also have used `{name}` itself to "
                "work out the new value. When would that go wrong?",
                (
                    f"When `{name}` is old by then: after an `await`, in a timer, or with several changes in a row.",
                    "The function gets the newest value from React, whatever has happened in between.",
                ),
                "What would you see on the page if two clicks came very quickly?",
                "Says that both ways do the same.",
            ),
        )
        return


@probe("index_as_key", "Keys in a list", WHAT_IF, CORE, 6, on="javascript")
def index_as_key(unit: Unit, project: Project) -> Iterator[Finding]:
    """`items.map((item, index) => <li key={index}>)`."""
    for node in unit.of(("jsx_attribute",)):
        match = re.fullmatch(r"key=\{(?:`?[\w-]*\$?\{?)?(index|idx|i|key|k)\}?`?\}", text(node))
        if match is None:
            continue
        above = node.parent
        callback = None
        while above is not None and callback is None:
            callback = above if above.type == "arrow_function" else None
            above = above.parent
        call = callback.parent.parent if callback is not None and callback.parent is not None else None
        if call is None or ".map" not in text(call.child_by_field_name("function"))[-6:]:
            continue
        params = callback.child_by_field_name("parameters")
        given = [text(p) for p in walk(params) if p.type == "identifier"] if params is not None else []
        if match.group(1) not in given[1:]:
            continue
        items = squeeze(text(call.child_by_field_name("function")).removesuffix(".map").rstrip("?"), 30)
        yield Finding(
            unit,
            at(node),
            Draft(
                f"{spot(unit, node)} uses the position in the list as the `key`. Somebody deletes the first of the "
                f"`{items}`. What does React think has happened?",
                (
                    "The second one now has key 0, so React takes it for the first one, and thinks that the last one is "
                    "gone.",
                    "What is typed or open in a row can end up in the wrong row.",
                    "Something that stays with the item, such as its id, would be right.",
                ),
                "When is it all right to use the position?",
                "Says that the key is only there to get rid of the warning.",
            ),
        )
        return
