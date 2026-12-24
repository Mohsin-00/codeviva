"""How the functions of a program belong together: who calls whom, and what depends on what."""

from __future__ import annotations

import re
from collections.abc import Iterator

from ..code.model import Unit, last_line, line, parents, short_path, squeeze, text
from ..project import Project
from .base import (
    CHANGE,
    CORE,
    EXPLAIN,
    STRETCH,
    TRACE,
    WARM_UP,
    Draft,
    Finding,
    at,
    called,
    listing,
    probe,
    spot,
    with_place,
)  # fmt: skip


@probe("call_chain", "Following a request", TRACE, CORE, 10)
def call_chain(unit: Unit, project: Project) -> Iterator[Finding]:
    """Where the program begins to do something, and which functions run after that."""
    if not unit.is_code or unit.file.is_test:
        return
    route = project.route_of.get(unit)
    starts = (
        route is not None
        or unit.name in ("main", "Main", "run", "handler")
        and not project.graph.used_by(unit)
    )
    if not starts:
        return
    path = _path(unit, project)
    files = {step.path for step in path} | {unit.path}
    if len(path) < 2 or len(files) < 2 and len(path) < 4:
        return
    if route is not None:
        opening = f"A request comes in for `{route.label.strip()}`."
    else:
        opening = f"The program starts in {called(unit)}."
    first = [link.callee for link in project.graph.runs(unit)]
    deeper = [
        f"{called(callee)} goes on to {listing([link.callee.name for link in further][:4])}."
        for callee in first
        if (further := project.graph.runs(callee))
    ]
    yield Finding(
        unit,
        ((unit.start, min(unit.end, unit.start + 2)),),
        Draft(
            f"{opening} Take me through it: which of your own functions run, in which order, and what does "
            "each one hand to the next?",
            (
                f"{called(unit)} is where it begins ({unit.place}).",
                f"From there: {', then '.join(with_place(callee) for callee in first[:5])}.",
                *deeper[:2],
            ),
            "Which of these would you look at first if the answer came back empty?",
            "Describes what the feature is for, without naming the functions.",
        ),
        also=tuple(path[:4]),
        boost=0.7 + 0.1 * min(len(path), 6) + (0.1 if len(files) > 2 else 0),
    )


def _path(unit: Unit, project: Project, depth: int = 3) -> list[Unit]:
    """The functions below this one, in the order they are called, without repeats."""
    seen: list[Unit] = []

    def follow(current: Unit, left: int) -> None:
        for link in project.graph.runs(current):
            if link.callee in seen or link.callee is unit:
                continue
            seen.append(link.callee)
            if left > 1:
                follow(link.callee, left - 1)

    follow(unit, depth)
    return seen


@probe("change_impact", "What a change would break", CHANGE, STRETCH, 8)
def change_impact(unit: Unit, project: Project) -> Iterator[Finding]:
    """A function that several others depend on."""
    if not unit.is_code or unit.file.is_test or unit.is_accessor or unit.name.startswith("__"):
        return
    callers = [
        link for link in project.graph.used_by(unit) if not link.caller.file.is_test and not link.passed
    ]
    places = {link.caller.path for link in callers}
    if not 2 <= len(callers) <= 7 or len(places) < 2:
        return
    more = "prop" if unit.kind == "component" else "argument"
    yield Finding(
        unit,
        ((unit.start, unit.start),),
        Draft(
            f"Suppose {called(unit)} needs one more {more} from tomorrow on. Which other places in the "
            "project do you have to change? Tell me before you search for them.",
            (
                f"Used in {len(callers)} places: "
                + ", ".join(
                    f"{called(link.caller)} ({short_path(link.caller.path)}:{link.line})"
                    for link in callers[:4]
                )
                + (" and more." if len(callers) > 4 else "."),
                "Knows at least the most important one without looking.",
                "A second version with the old arguments would keep the old calls working."
                if unit.lang.key == "java"
                else f"A default value for the new {more} would keep the old ones working.",
            ),
            "How would you find out that you had missed one?",
            "Has no idea who uses the function, or names only the file it is in.",
        ),
        boost=0.9 + 0.05 * len(places),
    )


# Called by a framework or the language, by their name.
_CALLED_BY_NAME = re.compile(
    r"^(__\w+__|main|Main|setup|loop|run|handler|constructor|render|component\w+|get(Static|ServerSide)\w+|"
    r"[oO]n[A-Z]\w*|Configure\w*|Invoke(Async)?|Dispose|toString|equals|hashCode|clean\w*|save|handle|boot|up|down|index|default|"
    r"[A-Z]\w*_(Click|Load|\w*Changed)|operator\W+|~\w+|test\w*|GET|POST|PUT|PATCH|DELETE)$"
)


def _used_without_its_name(unit: Unit) -> bool:
    """`window.onload = function …`, `{ onSuccess: () => … }` and `export default function Page()`."""
    above = unit.node.parent
    return above is not None and (
        above.type in ("assignment_expression", "pair") or text(above).startswith("export default")
    )


@probe("never_called", "Code that is never used", TRACE, CORE, 7)
def never_called(unit: Unit, project: Project) -> Iterator[Finding]:
    """A function whose name is nowhere else in the repository."""
    if (
        not unit.is_code
        or unit.kind == "route"
        or unit.file.is_test
        or unit.decorators
        or unit.length < 4
        or unit.name == unit.owner
        or _used_without_its_name(unit)
        or _CALLED_BY_NAME.match(unit.name)
        or project.mentions[unit.name] != 1
    ):
        return
    if unit.owner and (home := project.graph.class_named(unit.owner, unit.file)) and home.bases:
        return  # it may be there because the base class asks for it
    yield Finding(
        unit,
        ((unit.start, unit.start),),
        Draft(
            f"Where does {called(unit)} get called from, and what would users miss if you deleted it?",
            (
                "Nowhere. The name is not used anywhere else in the repository, so nothing would change.",
                "“I do not think it is used any more” is the right answer.",
                "Can say why it is still there: an earlier version, or a plan that was dropped.",
            ),
            "How would you make sure that it is safe to delete?",
            "Makes up a place where it is called.",
        ),
    )


@probe("centrepiece", "A function at the centre", EXPLAIN, WARM_UP, 7)
def centrepiece(unit: Unit, project: Project) -> Iterator[Finding]:
    """An opening question about a function that much of the program depends on."""
    if not unit.is_code or unit.file.is_test or not 8 <= unit.length <= 90:
        return
    importance = project.importance(unit)
    if importance < 1.6 or unit in project.route_of:
        return
    used_by = [link.caller for link in project.graph.used_by(unit) if not link.caller.file.is_test]
    used_by.sort(key=lambda caller: (caller.kind == "file", -project.importance(caller)))
    uses = [link.callee for link in project.graph.runs(unit) if link.callee.name != unit.owner]
    if not used_by:
        return
    what = (
        "What does it show, and where does it get that from?"
        if unit.kind == "component"
        else ("What goes in, what comes out, and who needs it?")
    )
    given = f"Gets {listing(list(unit.params[:5]))}." if unit.params else "Takes nothing from the caller."
    yield Finding(
        unit,
        ((unit.start, unit.start),),
        Draft(
            f"Explain {called(unit)} to me as if I had never seen the project. {what}",
            (
                given,
                f"Used by {', '.join(with_place(u) for u in used_by[:3])}.",
                *([f"Relies on {listing([u.name for u in uses[:4]])}."] if uses else []),
                "Uses their own words, not the names of the variables one after another.",
            ),
            "What was the hardest part of it to get right?",
            "Reads the code line by line, and never says what it is for.",
        ),
        boost=min(1.25, importance / 2.8),
    )


def walk_through(unit: Unit, project: Project) -> Finding:
    """A question about any function, class or file. It is only made when a teacher asks for it."""
    draft = {"class": _about_a_class, "file": _about_a_file}.get(unit.kind, _about_a_function)(unit, project)
    return Finding(
        unit,
        ((unit.start, unit.start),),
        draft,
        kind="walk_through",
        topic="Walking through the code",
        style=EXPLAIN,
        level=CORE,
        also=tuple(link.callee for link in project.graph.runs(unit)[:3]),
    )


def _about_a_function(unit: Unit, project: Project) -> Draft:
    is_page = unit.kind == "component"
    names = list(dict.fromkeys(link.callee.name for link in project.graph.runs(unit)))[:5]
    used_by = [link.caller for link in project.graph.used_by(unit) if not link.caller.file.is_test]
    ends = [node for node in unit.of(("return_statement",)) if node.named_children]
    errors = unit.of(("raise_statement", "throw_statement", "throw_expression"))
    what = (
        "What does the user see, and where does it get that from?"
        if is_page
        else "What does it start with, what does it do with that, and what is different when it is done?"
    )
    order = ", in this order" if len(names) > 1 and not is_page else ""
    facts = [
        f"Gets {listing(list(unit.params[:5]))}." if unit.params else "Gets nothing from the caller.",
        *([f"{'Uses' if is_page else 'Calls'} {listing(names)}{order}."] if names else []),
        *(
            [f"Gives back `{squeeze(text(ends[-1].named_children[0]), 60)}` (line {line(ends[-1])})."]
            if ends and not is_page
            else []
        ),
        *([f"Stops with an error on line {line(errors[0])}, and says when that happens."] if errors else []),
        *([f"Used by {', '.join(with_place(u) for u in used_by[:2])}."] if used_by else []),
    ]
    return Draft(
        f"Walk me through {called(unit)}. {what}",
        (*facts[:4], "Says what it is for, and not only what each line does."),
        "Which line of it could you leave out, and what would go wrong then?",
        "Reads the code aloud, line by line.",
    )


def _about_a_class(unit: Unit, project: Project) -> Draft:
    methods = [
        u for u in project.units if u.file is unit.file and u.owner == unit.name and u.kind == "method"
    ]
    names = [u.name for u in methods if u.name != unit.name and not u.is_accessor and u.name[:2] != "__"]
    users = {link.caller.path for link in project.graph.used_by(unit) if not link.caller.file.is_test}
    users.discard(unit.path)
    return Draft(
        f"What is one `{unit.qualname}` in this program? Tell me what it knows, what it can do, and who makes one.",
        (
            f"Can do {listing(list(dict.fromkeys(names))[:5])}." if names else "Only holds data.",
            *([f"Is based on {listing(list(unit.bases[:3]))}."] if unit.bases else []),
            *([f"Used in {listing(sorted(users)[:3])}."] if users else []),
            "Gives an example of a real one, with its values.",
        ),
        "What would be harder if this were not a class?",
        "Lists the names of the fields and methods.",
    )


def _about_a_file(unit: Unit, project: Project) -> Draft:
    inside = [u for u in project.units if u.file is unit.file and u.kind != "file"]
    names = list(dict.fromkeys(u.name for u in inside if u.qualname == u.name))
    if not names:
        steps = list(dict.fromkeys(call.shown for call in unit.calls if len(call.shown) < 36))
        return Draft(
            f"Take me through `{unit.name}` from top to bottom. What is there at the end that was not there before?",
            (
                *([f"Among other things it calls {listing(steps[:4])}."] if steps else []),
                "Says when this file runs, and what needs it.",
                "Names the steps, and not every line.",
            ),
            "What would you notice first if this file were missing?",
            "Reads out one line after another without saying what they are for.",
        )
    users = {link.caller.path for u in inside for link in project.graph.used_by(u)} - {unit.path}
    return Draft(
        f"Why is `{unit.name}` a file of its own? What belongs in it, and what does not?",
        (
            f"It holds {listing(names[:5])}.",
            *([f"Used by {listing(sorted(users)[:3])}."] if users else []),
            "Names one thing that these pieces have in common.",
        ),
        "Where would you put a new function that does something similar?",
        "Says that the framework or a tutorial wants it like this.",
    )


_LONGEST_SCRIPT = 44  # lines that are shown of it


@probe("script", "A file from top to bottom", EXPLAIN, WARM_UP, 5)
def script(unit: Unit, project: Project) -> Iterator[Finding]:
    """A page, a script or a notebook whose work is not inside any function."""
    if unit.kind != "file" or unit.file.is_test:
        return
    lines_with_calls = {call.line for call in unit.calls}
    steps = [
        node
        for node in unit.node.named_children
        if lines_with_calls & set(range(line(node), last_line(node) + 1))
        and node.id not in unit.inner
        and not re.match(
            r"import|from|require|include|using|package|export|def |class |@|const \w+ = require", text(node)
        )
    ]
    calls = list(dict.fromkeys(call.shown for call in unit.calls if len(call.shown) < 36))
    own_lines = sum(last_line(node) - line(node) + 1 for node in steps)
    if (
        len(steps) < 6
        or len(calls) < 3
        or own_lines < 0.4 * len([row for row in unit.file.lines if row.strip()])
    ):
        return
    first, last = line(steps[0]), last_line(steps[-1])
    yield Finding(
        unit,
        ((first, first),),
        Draft(
            f"Take me through `{unit.name}` from top to bottom. Where does it get its input from, what does it do with "
            "that, and what is there at the end that was not there before?",
            (
                f"Names the main steps. Among other things it calls {listing(calls[:4])}.",
                "Says where the input comes from: a file, a form, the address or the keyboard.",
                "Says what it leaves behind or sends back.",
            ),
            "Which of these steps could fail, and what would you see then?",
            "Reads out one line after another without saying what they are for.",
        ),
        show=(first, min(last, first + _LONGEST_SCRIPT - 1)),
    )


@probe("generator", "A function that pauses", TRACE, STRETCH, 6, on="python")
def generator(unit: Unit, project: Project) -> Iterator[Finding]:
    yields = [n for n in unit.of(("yield",)) if not any(p.type == "lambda" for p in parents(n, unit.node))]
    if not unit.is_code or not yields or unit.decorators or unit.file.is_test:
        return
    first = yields[0]
    yield Finding(
        unit,
        at(first),
        Draft(
            f"{spot(unit, first)} uses `yield`, not `return`. What do I get when I call "
            f"`{unit.name}`, and at which moment does that line run?",
            (
                "A generator. Nothing in the function runs yet.",
                "The code runs up to the `yield` each time the next item is asked for, such as by a `for` loop, "
                "and waits there.",
                "It hands out one item at a time, so they do not all have to fit in memory.",
            ),
            "What would you have to change if it used `return` with a list?",
            "Says that `yield` is the same as `return`.",
        ),
    )


@probe("own_decorator", "A decorator of their own", TRACE, STRETCH, 8, on="python")
def own_decorator(unit: Unit, project: Project) -> Iterator[Finding]:
    """A function that is wrapped by another function from the same project."""
    if unit.file.is_test:
        return
    for decorator in unit.decorators:
        name = re.match(r"@(\w+)", decorator)
        maker = project.graph.resolve(name.group(1), unit) if name else None
        wrapper = _wrapper(maker, project) if maker is not None and maker.is_code else None
        if maker is None or wrapper is None:
            continue
        yield Finding(
            unit,
            ((unit.start, unit.start),),
            Draft(
                f"`{unit.name}` has `@{maker.name}` above it, which is your own. When something calls "
                f"`{unit.name}`, which code runs first?",
                (
                    f"Not `{unit.name}`, but `{wrapper.name}` inside `{maker.name}` ({wrapper.place}).",
                    f"The decorator puts `{wrapper.name}` in the place of `{unit.name}`, and that calls the "
                    "original.",
                ),
                "What would be different if you removed that line?",
                "Treats the decorator as a comment or a label.",
            ),
            also=(maker,),
        )
        return


def _wrapper(maker: Unit, project: Project) -> Unit | None:
    """The function that a decorator returns in place of the one it is put on.

    It is inside the decorator, and calls the function that was handed to the one around it. A
    decorator that only registers a function has nothing like that in it.
    """
    family = [
        u for u in project.units if u.file is maker.file and u.qualname.startswith(maker.qualname + ".")
    ]
    for inner in family:
        around = inner.qualname.rpartition(".")[0]
        outer = next((u for u in [maker, *family] if u.qualname == around), None)
        if outer is not None and any(not c.receiver and c.name in outer.params for c in inner.calls):
            return inner
    return None


@probe(
    "override", "Which version of a method runs", TRACE, CORE, 8, on="python java csharp cpp php javascript"
)
def override(unit: Unit, project: Project) -> Iterator[Finding]:
    """The same method in a class and in the class it is based on, both in this project."""
    if unit.kind != "method" or unit.file.is_test or unit.name.startswith("__"):
        return
    if unit.name in (unit.owner, "constructor", "render"):
        return
    home = project.graph.class_named(unit.owner, unit.file)
    for base_name in home.bases if home is not None else ():
        base = project.graph.class_named(base_name, unit.file)
        original = project.graph.method(base, unit.name) if base is not None else None
        if original is None or original is unit:
            continue
        virtual = True
        held = f"I have a variable of the type `{base.name}`, with a `{unit.owner}` in it."
        if unit.lang.key == "cpp":
            held = f"I have a pointer of the type `{base.name}*`, and it points to a `{unit.owner}`."
            virtual = (
                "virtual" in text(original.node).split("{")[0] or "override" in text(unit.node).split("{")[0]
            )
        elif unit.lang.key == "csharp":
            virtual = bool(re.search(r"\boverride\b", text(unit.node).split("{")[0]))
        if virtual:
            reason = {
                "cpp": f"because `{unit.name}` is virtual in `{base.name}`",
                "csharp": "because it is marked `override`",
            }.get(unit.lang.key, "because the method is looked up in the class the object was made from")
            answer = (
                f"The one in `{unit.owner}` ({unit.place}), {reason}.",
                "It is decided while the program runs, by the object that is really there.",
            )
        else:
            answer = (
                f"The one in `{base.name}` ({original.place}): `{unit.name}` is not virtual there, so the type "
                f"of the {'pointer' if unit.lang.key == 'cpp' else 'variable'} decides.",
                "With `virtual` in the base class it would be the other one.",
            )
        yield Finding(
            unit,
            ((unit.start, unit.start),),
            Draft(
                f"`{base.name}` and `{unit.owner}` both have a method `{unit.name}`. {held} I call "
                f"`{unit.name}` on it. Which one runs, and who decides that?",
                answer,
                f"Why does `{unit.owner}` need its own `{unit.name}`?",
                "Says “both”, or guesses without a reason.",
            ),
            also=(original,),
        )
        return


@probe("test_proves", "What a test is for", EXPLAIN, CORE, 5, on="python java csharp")
def test_proves(unit: Unit, project: Project) -> Iterator[Finding]:
    """A test, and the function it is about."""
    is_test = unit.name.lower().startswith("test") or any("Test" in d or "Fact" in d for d in unit.decorators)
    if not unit.file.is_test or not unit.is_code or not is_test or not 3 <= unit.length <= 40:
        return
    tested = [link.callee for link in project.graph.runs(unit) if not link.callee.file.is_test]
    if not tested:
        return
    yield Finding(
        unit,
        ((unit.start, unit.start),),
        Draft(
            f"What does the test `{unit.name}` prove? Name a mistake in the program that would make it fail.",
            (
                f"It uses {listing([u.name for u in tested[:4]])}. Says in one sentence what they have to do.",
                "Names a real mistake that this test would catch.",
                "And one that it would not catch.",
            ),
            "Which case is still not covered by any test?",
            "“It checks that it works.”",
        ),
        boost=3.2,  # tests count for little in the ranking, so this makes up for it
        also=tuple(tested[:1]),
    )
