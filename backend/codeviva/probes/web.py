"""Pages and servers: how they talk to each other, and with which settings."""

from __future__ import annotations

import re
from collections.abc import Iterator

from tree_sitter import Node

from ..code.model import Call, Route, Unit, line, squeeze, text
from ..code.secrets import MASK
from ..code.syntax import arguments, named_arguments, pieces
from ..project import Project
from .base import (
    CHANGE,
    CORE,
    TRACE,
    WARM_UP,
    WHAT_IF,
    WHY,
    Draft,
    Finding,
    at,
    called,
    listing,
    probe,
    spot,
)


@probe("unchecked_answer", "When the server says no", WHAT_IF, CORE, 8, on="javascript python")
def unchecked_answer(unit: Unit, project: Project) -> Iterator[Finding]:
    """An answer from a server that is used without a look at its status."""
    if unit.file.is_test:
        return
    source = unit.source
    if re.search(r"\.ok\b|\.status\b|status_code|raise_for_status|statusCode", source):
        return
    for call in unit.calls:
        if unit.lang.family == "javascript" and call.full in ("fetch", "window.fetch"):
            if not re.search(r"\.json\(\)|\.text\(\)", source):
                continue
            where = squeeze(text(arguments(call.node)[0]), 45) if arguments(call.node) else ""
            yield Finding(
                unit,
                at(call.node),
                Draft(
                    f"{spot(unit, call.node)} fetches {f'`{where}`' if where else 'something'}, and the code goes "
                    "straight on to the answer. Suppose the server replies with an error 500. What happens next?",
                    (
                        "`fetch` only fails if there is no connection. An error 500 counts as an answer, so the "
                        "code carries on.",
                        "Reading the answer then fails, or the code uses an error message as if it were the data.",
                        "What is missing is a look at `res.ok` before the answer is used.",
                    ),
                    "What does the person in front of the screen see?",
                    "Says that `catch` takes care of it.",
                ),
            )
            return
        if unit.lang.key == "python" and re.match(
            r"^(requests|httpx)\.(get|post|put|patch|delete)$", call.full
        ):
            waits = "timeout" not in named_arguments(call.node) and call.receiver == "requests"
            yield Finding(
                unit,
                at(call.node),
                Draft(
                    f"{spot(unit, call.node)} calls another server with `{call.shown}`. What does your program do if "
                    "that server replies with an error 500? And if it never replies?",
                    (
                        f"`{call.shown}` does not raise an error for a 500. The code goes on and treats the reply as "
                        "good data.",
                        "It takes `raise_for_status()` or a look at `status_code` to notice.",
                        "No `timeout` is given, so without a reply this line waits for ever."
                        if waits
                        else "Without a reply it gives up after the timeout, with an error.",
                    ),
                    "Which of the two would you handle first, and how?",
                    "Says that `requests` raises an error by itself.",
                ),
            )
            return


_CLIENT = re.compile(r"(axios|http|api|client|instance|request)\w*$", re.IGNORECASE)
_METHODS = {"get", "post", "put", "patch", "delete"}


def _requests(unit: Unit) -> Iterator[tuple[Call, str, str]]:
    """The requests that a page sends: the call, the method and the address."""
    fixed = dict(
        re.findall(r"(?:const|let|var)\s+(\w+)\s*=\s*[\"'`]([^\"'`$]*)[\"'`]", "\n".join(unit.file.lines))
    )
    for call in unit.calls:
        given = arguments(call.node)
        if not given:
            continue
        if call.full in ("fetch", "window.fetch"):
            named = named_arguments(call.node).get("method")
            method = text(named).strip("\"'`").upper() if named is not None else "GET"
        elif call.name in _METHODS and _CLIENT.search(call.receiver):
            method = call.name.upper()
        else:
            continue
        address = re.sub(r"^https?://[^/]+|\?.*$", "", _address(given[0], fixed))
        if address.strip("/"):
            yield call, method, address


def requests_to(unit: Unit, project: Project) -> Iterator[tuple[Call, Route]]:
    """Which of the project's own addresses a page asks, and where."""
    if unit.lang.family != "javascript" or not project.routes:
        return
    for call, method, address in _requests(unit):
        route = _answered_by(method, address, project)
        if route is not None and route.unit is not unit:
            yield call, route


def _address(node: Node, fixed: dict[str, str]) -> str:
    """`API_URL + "login"` with the constants filled in, and `*` for what is not known."""
    source = text(node)
    if node.type == "string":
        return source[1:-1]
    if node.type == "template_string":
        return re.sub(r"\$\{\s*(.*?)\s*\}", lambda part: fixed.get(part.group(1), "*"), source[1:-1])
    if node.type == "binary_expression":
        return "".join(_address(part, fixed) for part in pieces(node))
    return fixed.get(source, "*")


def _answered_by(method: str, address: str, project: Project) -> Route | None:
    """The route on the server that a request ends up at, if there is only one it can be."""
    asked = [part for part in address.split("/") if part]
    best: list[tuple[int, Route]] = []
    for route in project.routes:
        parts = [part for part in route.path.split("/") if part]
        if route.method not in (method, "") or not parts or len(parts) > len(asked):
            continue
        tail = asked[len(asked) - len(parts) :]
        if all(a == b or a == "*" or b[:1] in ":{<" for a, b in zip(tail, parts, strict=True)):
            best.append((len(parts), route))
    longest = max((size for size, _ in best), default=0)
    found = {route.unit: route for size, route in best if size == longest}
    return next(iter(found.values())) if len(found) == 1 else None


@probe("to_the_server", "From the page to the server", TRACE, CORE, 10, on="javascript")
def to_the_server(unit: Unit, project: Project) -> Iterator[Finding]:
    """A request in the frontend, and the function in the same repository that answers it."""
    if unit.file.is_test or not unit.is_code or unit in project.route_of:
        return
    for call, method, address in _requests(unit):
        route = _answered_by(method, address, project)
        if route is None or route.unit.path == unit.path:
            continue
        answer = route.unit
        steps = [
            c.full
            for c in sorted(answer.calls, key=lambda c: c.node.end_byte)
            if not re.match(r"(res|response|console|print|logger|log)\b", c.full) and len(c.full) < 32
        ]
        steps = list(dict.fromkeys(steps))[:4]
        yield Finding(
            unit,
            at(call.node),
            Draft(
                f"{spot(unit, call.node)} sends a `{method} {route.path}` request. Which function on the server "
                "gets it? Tell me what it does, step by step, until the answer is sent.",
                (
                    f"{called(answer)[0].upper() + called(answer)[1:]} ({answer.place}).",
                    *([f"On the way it calls {listing(steps)}."] if steps else []),
                    "Says what comes back, and what the page does with it.",
                ),
                "What does the page show if that answer is an error?",
                "Knows the page or the server, but not how the two are connected.",
            ),
            also=(answer,),
        )
        return


@probe("localhost", "An address that only works at home", WHAT_IF, WARM_UP, 6, on="javascript")
def localhost(unit: Unit, project: Project) -> Iterator[Finding]:
    """`http://localhost:5000` in code that runs in somebody else's browser."""
    if unit.file.is_test or not _in_browser(unit, project):
        return
    for node in unit.of(unit.lang.strings):
        match = re.search(r"https?://(localhost|127\.0\.0\.1)(:\d+)?", text(node))
        if match is None or re.search(r"process\.env|import\.meta\.env", unit.source_line(line(node))):
            continue
        yield Finding(
            unit,
            at(node),
            Draft(
                f"{spot(unit, node)} calls `{match.group(0)}`. You put the site online and a friend opens it on "
                "their phone. What happens?",
                (
                    "`localhost` always means the device itself. The phone looks for the server on the phone, and "
                    "finds nothing.",
                    "The address has to come from a setting, so that it can differ between your computer and the "
                    "real site.",
                ),
                "In how many files would you have to change it?",
                "Says that it works, because it worked on their own computer.",
            ),
        )
        return


def _in_browser(unit: Unit, project: Project) -> bool:
    source = unit.file.source
    return not re.search(
        rb"require\(['\"]express|from ['\"]express|listen\(|mongoose|process\.exit|createServer", source
    )


@probe("cors", "Which websites may call the API", WHY, WARM_UP, 6)
def cors(unit: Unit, project: Project) -> Iterator[Finding]:
    if unit.file.is_test:
        return
    for call in unit.calls:
        every = {
            "CORS": unit.lang.key == "python"
            and not named_arguments(call.node).keys() & {"origins", "resources"},
            "cors": unit.lang.family == "javascript" and not arguments(call.node),
            "AllowAnyOrigin": True,
            "add_middleware": bool(re.search(r"allow_origins\s*=\s*\[\s*[\"']\*[\"']", text(call.node))),
        }.get(call.name, False)
        if not every or call.name == "CORS" and not arguments(call.node):
            continue
        yield Finding(
            unit,
            at(call.node),
            Draft(
                f"{spot(unit, call.node)} switches on CORS. What did not work without it, and which websites may "
                "call your API now?",
                (
                    "The page and the API have different addresses, and the browser does not let a page read answers "
                    "from another address unless the server allows it.",
                    "As it is written, every website may.",
                    "It is a rule of the browser. Postman and curl never needed it.",
                ),
                "What would you write there once the site is online?",
                "Says that it makes the API secure.",
            ),
        )
        return


# ---------------------------------------------------------------- settings


@probe("secret_in_code", "A secret in the code", CHANGE, WARM_UP, 9)
def secret_in_code(unit: Unit, project: Project) -> Iterator[Finding]:
    """The mask that was put in the place of a key or a password."""
    if unit.file.is_test:
        return
    for node in unit.of(unit.lang.strings):
        if MASK not in text(node) or re.search(r"localhost|127\.0\.0\.1", text(node)):
            continue
        row = unit.source_line(line(node))
        named = re.search(r"([A-Za-z_][\w-]*)[\"']?\]?\s*(?::\s*\w+\s*)?[=:]", row)
        name = f" for `{named.group(1)}`" if named and named.group(1) not in ("http", "https") else ""
        default = re.search(r"getenv|environ|process\.env|\|\||\?\?|\benv\(|config\(", row)
        if default:
            setting = re.search(r"\b([A-Z][A-Z0-9_]{3,})\b", row)
            what = f"`{setting.group(1)}`" if setting else "the setting"
            yield Finding(
                unit,
                at(node),
                Draft(
                    f"Look at line {line(node)} in `{unit.file.name}`. On the server, somebody forgets to set {what}. "
                    "What does the program use then, and what could go wrong?",
                    (
                        "It uses the value in the code, without telling anyone.",
                        "That value can be read by everybody who can see the repository.",
                        "Safer: stop at the start with a clear message when the setting is missing.",
                    ),
                    "What could an attacker do with that value?",
                    "Says that a default is always good to have.",
                ),
                level=CORE,
            )
        else:
            yield Finding(
                unit,
                at(node),
                Draft(
                    f"There is a secret in the code on line {line(node)} of `{unit.file.name}`{name}. Who can see it, "
                    "now that the project is on GitHub? How do you put that right?",
                    (
                        "Everybody who can open the repository. It also stays in the history of Git after the line is "
                        "deleted.",
                        "It belongs in an environment variable or a `.env` file that is not committed.",
                        "The old one has to be replaced, because it has been public.",
                    ),
                    "Why is it not enough to delete the line and commit again?",
                    "Says that nobody will find it.",
                ),
            )
        return


@probe("debug_mode", "Debug mode", WHAT_IF, WARM_UP, 5, on="python")
def debug_mode(unit: Unit, project: Project) -> Iterator[Finding]:
    for call in unit.calls:
        value = named_arguments(call.node).get("debug") if call.name == "run" else None
        if value is None or text(value) != "True":
            continue
        yield Finding(
            unit,
            at(call.node),
            Draft(
                f"{spot(unit, call.node)} starts the server with `debug=True`. What does that do for you while you "
                "work on it, and what is the danger if it stays on for real users?",
                (
                    "It restarts the server when a file changes, and shows the full error in the browser.",
                    "With real users, strangers get to see that error page, with your code and file names in it.",
                    "Flask's page even has a console that runs Python on the server.",
                ),
                "How would you have it on at home and off on the server?",
                "Only says that it helps to find errors.",
            ),
        )
        return
