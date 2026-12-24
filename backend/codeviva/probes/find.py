"""Show me where: whoever wrote a program finds their way around in it.

The code stays hidden for these questions until the teacher shows it.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from functools import lru_cache

from ..code.model import Unit, short_path
from ..project import Project
from .base import FIND, WARM_UP, Draft, Finding, probe
from .logins import CHECK, SIGN

_PLACES: tuple[tuple[re.Pattern[str], str, float], ...] = (
    (CHECK, "the password is checked when somebody logs in", 1.2),
    (SIGN, "the login token is made", 1.2),
    (
        re.compile(
            r"^mongoose\.connect$|sqlite3\.connect$|create_engine$|connector\.connect$|psycopg2\.connect$|create_pool$|"
            r"DriverManager\.getConnection$|^SqlConnection$|^mysqli_connect$|^PDO$|UseSqlServer$|^MongoClient$"
        ),
        "the program connects to its database",
        1.0,
    ),
    (
        re.compile(r"chat\.completions\.create$|messages\.create$|generate_content$|generateContent$|^llm\.a?invoke$|chain\.a?invoke$"),
        "the language model is called",
        1.1,
    ),
    (re.compile(r"^(model|clf|classifier|regressor|\w*_model)\.fit$"), "the model is trained", 1.1),
    (re.compile(r"^(joblib|pickle)\.dump$|^model\.save$|torch\.save$"), "the trained model is saved", 1.0),
    (re.compile(r"sendMail$|send_mail$|sendmail$|^smtplib\.SMTP"), "the email is sent", 1.1),
    (re.compile(r"^stripe\.|PaymentIntent|checkout\.sessions\.create$"), "the payment is started", 1.2),
    (re.compile(r"^multer$|request\.files\.get$|move_uploaded_file$|cloudinary\.uploader\.upload$"), "an uploaded file is received", 1.0),
)  # fmt: skip


_MOST_PLACES = 3  # with more than that, "show me where" has no clear answer


@probe("find_it", "Knowing where things are", FIND, WARM_UP, 7)
def find_it(unit: Unit, project: Project) -> Iterator[Finding]:
    if unit.file.is_test:
        return
    for what, (boost, places) in _places(project).items():
        mine = next((spot for spot in places if spot[0] is unit), None)
        if mine is not None and len(places) <= _MOST_PLACES and mine[0] is places[0][0]:
            yield _finding(what, places, boost)
            return
    route = project.route_of.get(unit)
    if route is not None and route.method in ("POST", "PUT", "PATCH", "DELETE") and len(project.routes) >= 4:
        yield _finding(f"a `{route.label}` request is answered", [(unit, unit.start)], 0.85)


Place = tuple[Unit, int]


@lru_cache(maxsize=4)
def _places(project: Project) -> dict[str, tuple[float, list[Place]]]:
    """What happens where, with the most central place first."""
    found: dict[str, tuple[float, list[Place]]] = {}
    for pattern, what, boost in _PLACES:
        spots: dict[Unit, int] = {}
        for unit in project.units:
            for call in unit.calls if not unit.file.is_test else ():
                if pattern.search(call.full):
                    spots.setdefault(unit, call.line)
        if spots:
            found[what] = boost, sorted(spots.items(), key=lambda spot: -project.importance(spot[0]))
    return found


def _finding(what: str, places: list[Place], boost: float) -> Finding:
    unit, number = places[0]
    inside = {"file": "outside of any function", "route": "in the handler"}.get(
        unit.kind, f"in `{unit.qualname}`"
    )
    others = [f"`{short_path(other.path)}`, line {where}" for other, where in places[1:]]
    return Finding(
        unit,
        ((number, number),),
        Draft(
            f"Open the project and show me where {what}. Please do not use the search.",
            (
                f"`{unit.path}`, line {number}, {inside}.",
                *([f"It also happens in {' and '.join(others)}."] if others else []),
                "Goes to the right folder and file without trying several.",
            ),
            "What calls this code?",
            "Reads file names one after another, or opens the wrong part of the project.",
        ),
        boost=boost,
        hide_code=True,
    )
