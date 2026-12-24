"""Things somebody had to decide: numbers, settings of a model, patterns and data structures.

The code runs with almost any value. Why it is this one is known only to whoever chose it.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

from tree_sitter import Node

from ..code.listing import bare_lines
from ..code.model import Unit, line, parents, squeeze, text
from ..code.syntax import arguments, named_arguments, string_value
from ..project import Project
from .base import CORE, TRACE, WHAT_IF, WHY, Draft, Finding, at, called, probe, spot, with_place

# ---------------------------------------------------------------- settings of models

# What it does, what happens when it is too high, and when it is too low.
_TUNING: dict[str, tuple[str, str, str]] = {
    "epochs": (
        "how many times the training goes through all of the data",
        "it learns the training data by heart: the training score still rises, the score on new data falls",
        "it stops while both scores are still getting better",
    ),
    "batch_size": (
        "how many examples it looks at before it corrects its weights",
        "it needs more memory and takes fewer, smoother steps",
        "the steps are noisy, and an epoch takes longer",
    ),
    "learning_rate": (
        "how big each correction of the weights is",
        "the loss jumps about or grows",
        "it learns very slowly, or gets stuck",
    ),
    "n_estimators": (
        "how many trees have a vote",
        "it takes longer, and after some point it gets no better",
        "the result depends too much on chance",
    ),
    "max_depth": (
        "how many questions in a row a tree may ask",
        "it learns the training data by heart",
        "it is too simple to see the pattern",
    ),
    "n_neighbors": (
        "how many of the closest examples have a vote",
        "far away examples join in, and small groups are outvoted",
        "a single odd example can decide",
    ),
    "n_clusters": (
        "how many groups it has to find",
        "groups that belong together are split",
        "different things end up in one group",
    ),
    "dropout": (
        "the share of units that are switched off at random in each training step",
        "too little is left to learn with",
        "it relies on a few units and learns the training data by heart",
    ),
    "temperature": (
        "how freely the language model picks its next word",
        "the answers differ each time and go wrong more often",
        "nearly the same answer every time",
    ),
    "max_tokens": (
        "how long the answer of the language model may get",
        "it costs more and takes longer",
        "the answer stops in the middle of a sentence, or of the JSON",
    ),
    "chunk_size": (
        "how long the pieces are that a text is cut into before the search",
        "a piece covers several topics, so the search is vague and the prompt gets long",
        "a piece does not have enough around it to make sense",
    ),
    "chunk_overlap": (
        "how much of one piece is repeated at the start of the next",
        "the same text is found and paid for several times",
        "a sentence on the border loses what came before it",
    ),
    "top_k": (
        "how many of the best matches are used",
        "text that does not belong there gets in",
        "the piece with the answer may be left out",
    ),
}
_SAME = {
    "lr": "learning_rate",
    "learning_rate_init": "learning_rate",
    "num_epochs": "epochs",
    "n_epochs": "epochs",
    "max_output_tokens": "max_tokens",
    "maxOutputTokens": "max_tokens",
    "chunkSize": "chunk_size",
    "chunkOverlap": "chunk_overlap",
    "topK": "top_k",
    "k": "top_k",
    "rate": "dropout",
}


@probe("tuning", "A setting of the model", WHY, CORE, 8)
def tuning(unit: Unit, project: Project) -> Iterator[Finding]:
    if unit.file.is_test:
        return
    seen: set[str] = set()
    for call in unit.calls:
        given = dict(named_arguments(call.node))
        if call.name in ("Dropout", "KNeighborsClassifier") and (first := arguments(call.node)[:1]):
            given.setdefault("dropout" if call.name == "Dropout" else "n_neighbors", first[0])
        for name, value in given.items():
            meaning = _SAME.get(name, name)
            if meaning not in _TUNING or meaning in seen or not re.search(r"\d|^[A-Za-z_.]+$", text(value)):
                continue
            if name == "k" and not re.search(
                r"retriev|search|query|similar|top", text(call.node), re.IGNORECASE
            ):
                continue
            if name == "rate" and call.name != "Dropout":
                continue
            seen.add(meaning)
            does, high, low = _TUNING[meaning]
            shown = squeeze(text(value), 30)
            number = bool(re.match(r"^[\d.e_-]+$", shown))
            yield Finding(
                unit,
                at(value),
                Draft(
                    f"{spot(unit, value)} sets `{name}` to `{shown}`. What does that setting do, and how did you "
                    f"{'end up with that number' if number else 'pick its value'}? How would you notice that it is too high?",
                    (
                        f"It is {does}.",
                        f"Too high: {high}.",
                        f"Too low: {low}.",
                        "Has tried other values, or can say where this one comes from.",
                    ),
                    "What did you try before that, and what came out?",
                    "Says that it is the usual value, but not what it does.",
                ),
                boost=1.1 if meaning in ("epochs", "temperature", "chunk_size", "learning_rate") else 0.9,
            )


# ---------------------------------------------------------------- numbers

_PLAIN_NUMBERS = {
    "0", "1", "2", "-1", "10", "100", "0.0", "1.0", "0.5",
    "7", "12", "24", "60", "365", "1000", "1_000", "1024", "3600", "86400", "86_400",  # only convert units
}  # fmt: skip
_NOT_A_DECISION = re.compile(
    r"port|status|code|version|year|width|height|size|margin|padding|radius|font|index|offset|axis|indent|column|"
    r"row|color|x$|y$|random_state|seed|id$|len$|length$|argc|count$|decimals|digits|zoom|lat|lng|lon|test_size|days_in|month|day$",
    re.IGNORECASE,
)


@probe("number", "A number somebody chose", WHY, CORE, 7)
def number(unit: Unit, project: Project) -> Iterator[Finding]:
    """A limit, a waiting time or a threshold."""
    if unit.file.is_test:
        return
    for node, value, name, boost in _named_constants(unit):
        users = sorted(_who_reads(name, unit, project), key=lambda user: -project.importance(user))
        low, high = _extremes(value)
        # The number is one line. What it does can be seen where it is used, so that is what is shown.
        shown = users[0] if users else unit
        yield Finding(
            shown,
            _mentions(name, shown)[:3] if users else at(node)[:1],
            Draft(
                f"On line {line(node)} of `{unit.file.name}`, `{name}` is {value}. How did you arrive at that? What would "
                f"be different with {low}, and with {high}?",
                (
                    _FAIR,
                    *(
                        [f"It is used in {', '.join(with_place(user) for user in users[:2])}."]
                        if users
                        else []
                    ),
                    "Says what gets worse in each of the two directions.",
                ),
                "Who would notice first if it was wrong?",
                "Says that it works like this, without knowing what it changes.",
            ),
            boost=boost,
            subject=f"{unit.path}:{name}",
        )
    for node, value, code, boost in [*_waiting_times(unit), *_thresholds(unit)][:3]:
        low, high = _extremes(value)
        yield Finding(
            unit,
            at(node)[:1],
            Draft(
                f"{spot(unit, node)} has the number {value} in it: `{code}`. How did you arrive at that? What would be "
                f"different with {low}, and with {high}?",
                (_FAIR, "Says what gets worse in each of the two directions."),
                "Who would notice first if it was wrong?",
                "Says that it works like this, without knowing what it changes.",
            ),
            boost=boost,
        )


_FAIR = (
    "A reason from this project: something they measured, tried out, read, or were asked for. “I tried a few” is a "
    "fair answer."
)


def _mentions(name: str, unit: Unit) -> tuple[tuple[int, int], ...]:
    """The lines of a function that use a name."""
    rows = bare_lines(unit.file)
    pattern = re.compile(rf"\b{re.escape(name)}\b")
    return tuple(
        (number, number) for number in range(unit.start, unit.end + 1) if pattern.search(rows[number - 1])
    )


def _value(node: Node | None, unit: Unit) -> str:
    """A number, or a product of numbers such as `60 * 60 * 24`."""
    source = text(node).strip()
    if node is None or not re.fullmatch(r"[\d_.]+[a-zA-Z]?(\s*[*]\s*[\d_.]+[a-zA-Z]?)*", source):
        return ""
    return source.rstrip("fFlLdDmMuU")


_A_SETTING = re.compile(
    r"timeout|limit|max|min|interval|ttl|threshold|retries|attempts|seconds|minutes|hours|grace|concurren|every|_m?s$",
    re.IGNORECASE,
)


def _named_constants(unit: Unit) -> Iterator[tuple[Node, str, str, float]]:
    if unit.kind not in ("file", "class"):
        return
    for node in unit.of(("assignment", "variable_declarator", "init_declarator", "preproc_def")):
        name = text(
            node.child_by_field_name("left")
            or node.child_by_field_name("name")
            or node.child_by_field_name("declarator")
        )
        value = _value(node.child_by_field_name("right") or node.child_by_field_name("value"), unit)
        in_capitals = name.isupper() and "_PER_" not in name
        is_setting = unit.kind == "class" and _A_SETTING.search(name)
        if not value or value in ("0", "1", "0.0", "1.0") or not (in_capitals or is_setting):
            continue
        if not _NOT_A_DECISION.search(name.lower()):
            yield node, value, name, 1.2


def _waiting_times(unit: Unit) -> Iterator[tuple[Node, str, str, float]]:
    for call in unit.calls:
        given = named_arguments(call.node)
        node = given.get("timeout") or given.get("max_retries") or given.get("retries") or given.get("limit")
        plain = arguments(call.node)
        if node is None and call.name in ("setTimeout", "setInterval") and len(plain) > 1:
            node = plain[1]
        if (
            node is None
            and call.full in ("time.sleep", "asyncio.sleep", "Thread.sleep", "Thread.Sleep")
            and plain
        ):
            node = plain[0]
        value = _value(node, unit)
        if node is not None and value and value not in ("0", "1"):
            whole = " ".join(text(call.node).split())
            yield node, value, whole if len(whole) <= 50 else f"{call.shown}(… {value} …)", 0.9


def _thresholds(unit: Unit) -> Iterator[tuple[Node, str, str, float]]:
    for node in unit.of(("comparison_operator", "binary_expression")):
        parts = [child for child in node.children if "comment" not in child.type]
        if len(parts) != 3 or text(parts[1]) not in ("<", "<=", ">", ">="):
            continue
        for value_node, other in ((parts[2], parts[0]), (parts[0], parts[2])):
            value = _value(value_node, unit)
            about = squeeze(text(other), 40)
            if (
                value
                and value not in _PLAIN_NUMBERS
                and "…" not in about
                and not _NOT_A_DECISION.search(about)
                and not _in_loop_head(node, unit)
            ):
                yield node, value, squeeze(text(node), 50), 1.0


def _in_loop_head(node: Node, unit: Unit) -> bool:
    """`i < 20` in `for (i = 0; i < 20; i++)`."""
    loop = next((above for above in parents(node, unit.node) if above.type == "for_statement"), None)
    body = loop.child_by_field_name("body") if loop is not None else None
    return body is not None and node.end_byte <= body.start_byte


def _extremes(value: str) -> tuple[str, str]:
    """A much smaller and a much larger number, to think with."""
    if "*" in value:
        return "a tenth of it", "ten times as much"
    amount = float(value.replace("_", ""))
    if 0 < amount < 1:
        return ("0.1", "0.99") if amount > 0.15 else (f"{amount / 10:g}", "0.5")
    if "." in value:
        return f"{amount / 10:g}", f"{amount * 10:g}"
    whole = int(amount)
    return (str(max(1, whole // 10)) if whole > 1 else "0"), str(whole * 10)


def _who_reads(name: str, unit: Unit, project: Project) -> list[Unit]:
    """The functions that use a constant."""
    return [
        other
        for other in project.units
        if other.is_code
        and not other.file.is_test
        and other.lang.family == unit.lang.family
        and name in other.source
        and _mentions(name, other)
    ]


# ---------------------------------------------------------------- money

_MONEY = re.compile(
    r"(balance|price|amount|salary|total_?(price|cost|amount)|cost|fee|payment|wage|budget)$", re.IGNORECASE
)


@probe("money_as_float", "Money as a decimal number", WHAT_IF, CORE, 7, on="java csharp cpp")
def money_as_float(unit: Unit, project: Project) -> Iterator[Finding]:
    """`double balance`: close enough for a drawing, not for a bank."""
    if unit.kind != "class":
        return
    for node in unit.of(("field_declaration",)):
        match = re.search(r"\b(double|float)\b[\s*&]+(\w+)\s*(?:=[^;]*)?;", text(node))
        if match is None or not _MONEY.search(match.group(2)):
            continue
        kind, name = match.groups()
        better = {"java": "`BigDecimal`", "csharp": "`decimal`"}.get(
            unit.lang.key, "a whole number of the smallest coin"
        )
        yield Finding(
            unit,
            at(node),
            Draft(
                f"{spot(unit, node)} keeps `{name}` as a `{kind}`. Add 0.1 to it ten times, starting from 0. Is it exactly "
                "1 then? What does that mean for money?",
                (
                    f"No. A `{kind}` cannot hold 0.1 exactly, so small errors add up.",
                    "A comparison with `==` can fail, and a sum can be off by a coin.",
                    f"For money: {better}"
                    + (
                        ", or whole numbers of the smallest coin."
                        if "`" in better
                        else ", such as cents or paisa."
                    ),
                ),
                "Where in your program would such an error show first?",
                "Says yes, or that rounding on the screen solves it.",
            ),
        )
        return


# ---------------------------------------------------------------- data structures

_MUCH_MORE = "What would be different with a thousand times as much in it?"

# What it is, what else it could have been, a second question, and the reason.
_STRUCTURES: dict[str, tuple[str, str, str, str]] = {
    "set": ("a set", "a plain list", _MUCH_MORE, "Looking something up in a set takes the same time however big it is. A list is gone through one by one. A set also drops duplicates."),
    "map": ("a map", "a plain list", _MUCH_MORE, "It finds a value by its key at once. In a list you would have to go through everything."),
    "sorted": ("a sorted map", "an ordinary hash map", _MUCH_MORE, "It keeps its keys in order, which a hash map does not. Each access takes a little longer for it."),
    "deque": ("a deque", "a plain list", _MUCH_MORE, "Taking something from the front is quick. In a list everything behind it has to move up."),
    "queue": ("a queue", "a stack", "What would come out in the wrong order?", "What came first leaves first. With a stack the newest would be next, and the oldest would wait the longest."),
    "stack": ("a stack", "a queue", "What would come out in the wrong order?", "What came last leaves first, which is what you need to go back or undo. A queue would start with the oldest."),
    "heap": ("a priority queue", "a sorted list", _MUCH_MORE, "It always gives the smallest or most urgent item without sorting everything again after each change."),
    "defaultdict": ("a `defaultdict`", "an ordinary dictionary", "What would you have to write in addition?", "A key that is not there yet starts with a default value instead of raising `KeyError`. Otherwise you would have to check for the key each time."),
    "linked": ("a linked list", "an array", _MUCH_MORE, "Adding or removing at the ends is quick, as nothing has to move. Getting to the middle is slow."),
}  # fmt: skip
_KINDS = {
    "set": "set", "Set": "set", "HashSet": "set", "unordered_set": "set", "LinkedHashSet": "set",
    "Map": "map", "HashMap": "map", "Dictionary": "map", "unordered_map": "map", "ConcurrentHashMap": "map",
    "TreeMap": "sorted", "SortedDictionary": "sorted", "deque": "deque", "ArrayDeque": "deque",
    "Queue": "queue", "queue": "queue", "Stack": "stack", "stack": "stack", "PriorityQueue": "heap",
    "priority_queue": "heap", "defaultdict": "defaultdict", "LinkedList": "linked",
}  # fmt: skip


@probe("structure", "The choice of a data structure", WHY, CORE, 6)
def structure(unit: Unit, project: Project) -> Iterator[Finding]:
    if unit.file.is_test:
        return
    for node, name, kind in _structures(unit):
        if project.graph.resolve(kind, unit) is not None:
            continue  # a class of their own with the same name
        label, other, then, reason = _STRUCTURES[_KINDS[kind]]
        if _KINDS[kind] == "set" and not _is_searched(name, unit):
            continue
        looked_up = [
            (number, number)
            for number, row in enumerate(unit.source.split("\n"), unit.start)
            if unit.is_code and _looks_into(name).search(row)
        ]
        yield Finding(
            unit,
            (*at(node)[:1], *looked_up[:2]),
            Draft(
                f"`{name}` on line {line(node)} in {called(unit)} is {label}. Why not {other}? {then}",
                (*re.split(r"(?<=\.) ", reason), "Points to the place in the code where that matters."),
                f"What do you do with `{name}` most often: add, look up, or go through all of it?",
                "Says that both would work the same.",
            ),
            boost=1.0 if _KINDS[kind] not in ("map", "linked") else 0.6,
        )
        return


_PYTHON_STRUCTURES = ("set", "deque", "defaultdict", "Queue", "PriorityQueue")


def _structures(unit: Unit) -> Iterator[tuple[Node, str, str]]:
    """Where a variable is given a set, a queue and so on: the place, the variable, the kind."""
    for call in unit.calls:
        if call.name not in _KINDS or call.receiver not in ("", "collections", "queue"):
            continue
        if unit.lang.family == "python" and call.name not in _PYTHON_STRUCTURES:
            continue
        if call.name == "set" and arguments(call.node):
            continue  # `set(names)` is mostly there to drop duplicates
        holder = call.node.parent
        if holder is None or holder.type not in (
            "assignment",
            "variable_declarator",
            "assignment_expression",
        ):
            continue
        name = text(holder.child_by_field_name("left") or holder.child_by_field_name("name"))
        if re.fullmatch(r"[\w.]+", name):
            yield call.node, name, call.name
    if unit.lang.key == "cpp":
        for node in unit.of(("declaration", "field_declaration")):
            match = re.match(r"(?:std::)?(\w+)<.*>\s+(\w+)\s*(?:[;={(]|$)", " ".join(text(node).split()))
            if match and match.group(1) in _KINDS:
                yield node, match.group(2), match.group(1)


def _is_searched(name: str, unit: Unit) -> bool:
    """Whether the code asks if something is in it."""
    source = unit.source if unit.is_code else "\n".join(bare_lines(unit.file))
    return bool(_looks_into(name).search(source))


def _looks_into(name: str) -> re.Pattern[str]:
    name = re.escape(name)
    return re.compile(rf"\bin {name}\b|{name}\.(has|contains|Contains|count|find)\(")


# ---------------------------------------------------------------- patterns

_PIECE = re.compile(
    r"(?P<atom>\\[dwsDWSb]|\[\^?(?:\\.|[^\]\\])+\]|\((?:\?[:=!]|\?<?[=!])?(?:\\.|[^()\\])*\)|\^|\$|\.)(?P<times>[+*?]\??|\{\d+(?:,\d*)?\})?"
)
_ATOMS = {
    r"\d": "a digit", r"\w": "a letter, a digit or an underscore", r"\s": "a space or a line break",
    r"\D": "anything but a digit", r"\W": "anything but a letter, digit or underscore",
    r"\S": "anything but a space", ".": "any character",
}  # fmt: skip
_TIMES = {
    "+": "once or more", "*": "as often as you like, or not at all", "?": "once or not at all",
    "+?": "once or more, but as few as possible", "*?": "as few as possible, or none",
}  # fmt: skip


def explain_pattern(pattern: str) -> list[tuple[str, str]]:
    """The parts of a regular expression that are not plain letters, in words."""
    found: list[tuple[str, str]] = []
    for match in _PIECE.finditer(pattern):
        atom, times = match["atom"], match["times"] or ""
        if atom in ("^", "$"):
            found.append((atom, "the text has to begin here" if atom == "^" else "the text has to end here"))
            continue
        if atom == r"\b":
            found.append((atom, "the edge of a word"))
            continue
        if atom.startswith("(?!"):
            what = f"what comes next is not `{atom[3:-1]}`"
        elif atom.startswith("(?="):
            what = f"what comes next has to match `{atom[3:-1]}`, without using it up"
        elif atom.startswith("("):
            if not times:
                continue
            what = "the whole group"
        elif atom.startswith("[^"):
            what = f"any character except `{atom[2:-1]}`"
        elif atom.startswith("["):
            what = f"one of `{atom[1:-1]}`"
        else:
            what = _ATOMS[atom]
        if times.startswith("{"):
            least, _, most = times[1:-1].partition(",")
            how = (
                f"exactly {least} times"
                if "," not in times
                else f"{least} times or more"
                if not most
                else f"{least} to {most} times"
            )
        else:
            how = _TIMES.get(times, "")
        found.append((atom + times, f"{what}, {how}" if how else what))
    return found


@probe("pattern", "A text pattern", TRACE, CORE, 7)
def pattern(unit: Unit, project: Project) -> Iterator[Finding]:
    if unit.file.is_test:
        return
    for node, source in _patterns(unit):
        parts = explain_pattern(source)
        hard = [part for part in parts if part[0] not in ("^", "$") and len(part[0]) > 2]
        if len(parts) < 2 or not hard or not 8 <= len(source) <= 90 or "`" in source:
            continue
        piece, meaning = max(hard, key=lambda part: len(part[0]) if len(part[0]) < 24 else 0)
        others = [part for part in parts if part[0] != piece][:2]
        yield Finding(
            unit,
            at(node)[:1],
            Draft(
                f"{spot(unit, node)} has this pattern: `{source}`. Give me one text that it accepts and one that it "
                f"refuses. What is the `{piece}` in it for?",
                (
                    f"`{piece}` means: {meaning}.",
                    *(f"`{other}` means: {what}." for other, what in others),
                    "Both examples are right when you go through the pattern from left to right.",
                ),
                "Which wrong input would still get through?",
                "Knows what it is meant to check, but cannot say how.",
            ),
        )
        return


def _patterns(unit: Unit) -> Iterator[tuple[Node, str]]:
    for node in unit.of(("regex",)):
        yield node, re.sub(r"^/|/[a-z]*$", "", text(node))
    for call in unit.calls:
        given = arguments(call.node)
        if not given:
            continue
        if call.receiver == "re" or call.full in ("Pattern.compile", "RegExp", "Regex", "preg_match"):
            source = string_value(given[0])
        elif call.full == "Regex.IsMatch" and len(given) > 1:
            source = string_value(given[1])
        else:
            continue
        if source:
            yield given[0], source.replace("\\\\", "\\").strip("/")
