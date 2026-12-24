"""Databases: queries, and what happens when many people use one at the same time."""

from __future__ import annotations

import re
from collections.abc import Iterator

from tree_sitter import Node

from ..code.model import Call, Unit, line, parents, text
from ..code.syntax import arguments, interpolations, pieces, read_call
from ..project import Project
from .base import (
    CORE,
    STRETCH,
    TRACE,
    WHAT_IF,
    WHY,
    Draft,
    Finding,
    at,
    called,
    probe,
    spot,
)

# In capitals it is SQL. In small letters it may be a sentence, such as "select a seat from the list".
_SQL = re.compile(
    r"\b(?:SELECT\b.+?\bFROM|INSERT\s+INTO|UPDATE\b.+?\bSET|DELETE\s+FROM)\b"
    r"|(?i:\bselect\s+(?:\*|[\w.]+\s*,|count\().*?\bfrom\b|\bselect\b.+?\bfrom\b.+?\bwhere\b.+?=|\binsert\s+into\b"
    r"|\bupdate\s+\w+\s+set\b|\bdelete\s+from\b)",
    re.DOTALL,
)


_HOLDS_A_RESULT = {"assignment", "variable_declarator", "assignment_expression", "init_declarator"}
_RUNS_SQL = re.compile(
    r"exec|query|fetch|prepare|select|insert|update|delete|find|get|raw|text|run|sql|command|cursor|\bdb\b",
    re.IGNORECASE,
)
_HOLDS_SQL = re.compile(r"sql|quer|stmt|statement|command|\bq\b|insert|select|update", re.IGNORECASE)


# `$sql .= " AND category = '" . $category . "'"`: more of a query that began somewhere else.
_GOES_ON = re.compile(r"^[fFrRbB]{0,2}\W*(WHERE|AND|OR|ORDER\s+BY|LIMIT|SET)\b", re.IGNORECASE)
_ADDS_TO_A_TEXT = {"augmented_assignment", "augmented_assignment_expression"}


def _goes_on(node: Node, unit: Unit) -> bool:
    """Whether a text is added to the end of a query."""
    adds = next((above for above in parents(node, unit.node) if above.type in _ADDS_TO_A_TEXT), None)
    return adds is not None and bool(_HOLDS_SQL.search(text(adds.child_by_field_name("left"))))


def _is_a_query(node: Node, unit: Unit) -> bool:
    """Whether a text with SQL in it is sent to a database, and is not just some text with SQL in it."""
    if _goes_on(node, unit):
        return True
    for above in parents(node, unit.node):
        if above.type in unit.lang.calls:
            call = read_call(above, unit.lang)
            return call is not None and bool(_RUNS_SQL.search(call.name))
        if above.type in _HOLDS_A_RESULT:
            name = text(above.child_by_field_name("left") or above.child_by_field_name("name"))
            return bool(_HOLDS_SQL.search(name))
    return False


def _is_sql(written: str, node: Node, unit: Unit) -> bool:
    return bool(_SQL.search(written) or _GOES_ON.search(written) and _goes_on(node, unit))


# Table names and lists of placeholders are often put in by hand, and cannot be passed as values.
_NOT_FROM_A_USER = re.compile(
    r"join\(|table|placeholder|column|clause|\bcols?\b|\bwhere\b|\bfields\b", re.IGNORECASE
)
_CONSTANT = re.compile(r"^\$?[A-Z][A-Z0-9_]*$|^\d+$")


def _filled_in(node: Node, unit: Unit) -> list[str]:
    """The values that end up inside an SQL command, or nothing if this is not one."""
    strings = unit.lang.strings
    if node.type in strings:
        parts = interpolations(node) if _is_sql(text(node), node, unit) else []
    else:  # "SELECT … " + name, or "SELECT … %s" % name
        if node.parent is not None and node.parent.type == node.type:
            return []
        joined = pieces(node)
        written = " ".join(text(piece) for piece in joined if piece.type in strings)
        parts = (
            [piece for piece in joined if piece.type not in strings] if _is_sql(written, node, unit) else []
        )
    around = "{}() " if unit.lang.key == "php" else "${}() "  # in PHP, the `$` belongs to the name
    values = [" ".join(text(part).strip(around).split()) for part in parts]
    return [
        value
        for value in values
        if value and len(value) < 60 and not _CONSTANT.match(value) and not _NOT_FROM_A_USER.search(value)
    ]


@probe("sql_from_text", "SQL that is put together from text", WHAT_IF, CORE, 11)
def sql_from_text(unit: Unit, project: Project) -> Iterator[Finding]:
    """A value that becomes part of the SQL command, where a user can change what it does."""
    if unit.file.is_test:
        return
    for node in unit.of((*unit.lang.strings, "binary_expression", "binary_operator")):
        values = _filled_in(node, unit)
        if not values or not _is_a_query(node, unit):
            continue
        source = text(node)
        if re.search(r"\binsert\s+into\b", source, re.IGNORECASE):
            trick = (
                "A quote ends the text early, and whatever comes after it is read as SQL.",
                "So they can write other values than you meant, or add rows of their own.",
            )
        else:
            before = source[: source.find(values[0])]
            quoted = re.search(r"'[\"\s+.%&${(]*$", before) or "'%s'" in source
            example = "' OR '1'='1" if quoted else "0 OR 1=1"
            trick = (
                f"Something like `{example}`. What they type is read as part of the SQL.",
                "Then the condition is true for every row, so they see or change data that is not theirs.",
            )
        yield Finding(
            unit,
            at(node),
            Draft(
                f"{spot(unit, node)} puts `{values[0]}` straight into the SQL. What could somebody type there to "
                "make the query do something you did not plan?",
                (
                    *trick,
                    "Placeholders (`?` or `%s`) prevent it. The value is sent apart from the command and is never "
                    "read as SQL.",
                ),
                "Show me how this line looks with a placeholder.",
                "Says that the login page already checks the input.",
            ),
        )
        return


_PLACEHOLDER = re.compile(r"(?<=[\s=(,])(:[a-z_]\w*|@[A-Za-z_]\w*|\$\d|%s|%\(\w+\)s|\?)(?!')")


@probe("placeholder", "Placeholders in SQL", WHY, CORE, 6)
def placeholder(unit: Unit, project: Project) -> Iterator[Finding]:
    """The safe way to put a value into a query, and whether it was chosen on purpose."""
    if unit.file.is_test:
        return
    for node in unit.of(unit.lang.strings):
        whole = node
        while whole.parent is not None and whole.parent.type in ("binary_expression", "binary_operator"):
            whole = whole.parent  # the query may be put together from several strings
        source = text(node).rstrip("'\"`")
        sign = _PLACEHOLDER.search(source) if _SQL.search(text(whole)) else None
        if sign is None or _filled_in(node, unit) or not _is_a_query(node, unit):
            continue
        number = line(node) + source[: sign.start()].count("\n")
        yield Finding(
            unit,
            ((number, number),),
            Draft(
                f"{spot(unit, number)} has `{sign.group(1)}` in the query where a value should be. Why did you not put the "
                "value into the text yourself? What could go wrong then?",
                (
                    "The value is sent apart from the command, so the database never reads it as SQL.",
                    "Put into the text, somebody could type something like `' OR '1'='1` and change the query.",
                    "It also takes care of quotes, as in the name O'Brien.",
                ),
                "Which line gives that placeholder its value?",
                "Says that it is just how it is written, or that it is faster.",
            ),
        )
        return


_CLAUSES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        r"\bSKIP\s+LOCKED\b",
        "Two processes run the query on line {line} at the same moment. What does `SKIP LOCKED` change about what "
        "each of them gets?",
        (
            "The first one locks the rows it takes. The second one leaves those out and takes others.",
            "So no row is handled twice, and nobody has to wait.",
            "Without it, the second one would wait until the first one is done.",
        ),
    ),
    (
        r"\bFOR\s+UPDATE\b(?!\s+SKIP)",
        "The query on line {line} ends with `FOR UPDATE`. Somebody else asks for the same row a moment later. What "
        "happens to them?",
        (
            "They wait until the first transaction is finished, and then see what it wrote.",
            "It keeps two people from reading the same old value and both writing a new one.",
            "The lock is let go at the end of the transaction, not at the end of the query.",
        ),
    ),
    (
        r"\bON\s+(CONFLICT|DUPLICATE\s+KEY)\b",
        "Look at the `{clause}` on line {line}. When does that part come into play, and what happens to the row that is "
        "already there?",
        (
            "When a row with the same key exists. Without it, the query would fail with an error.",
            "Says whether the old row stays as it is or is changed, as the query says after that.",
            "It does the check and the write in one step, so two requests cannot get in each other's way.",
        ),
    ),
    (
        r"\bLEFT\s+(OUTER\s+)?JOIN\b",
        "The query on line {line} uses a `LEFT JOIN`. Which rows would be missing with a plain `JOIN`?",
        (
            "The rows of the first table that have nothing to go with them in the second.",
            "With `LEFT JOIN` they stay, with empty (`NULL`) values for the second table.",
            "Gives an example from this project's own tables.",
        ),
    ),
    (
        r"\bGROUP\s+BY\b",
        "The query on line {line} has a `GROUP BY`. What does one row of its result stand for? Give me an example.",
        (
            "One row for each different value of what comes after `GROUP BY`.",
            "Says what is counted or added up within each group.",
        ),
    ),
    (
        r"\bJOIN\b",
        "Read me the query on line {line} in your own words. How does the database know which rows belong together?",
        (
            "Names the two tables and the columns that have to match, from the `ON` part.",
            "Says what one row of the result stands for.",
        ),
    ),
)


@probe("sql_clause", "What a query does", TRACE, CORE, 7)
def sql_clause(unit: Unit, project: Project) -> Iterator[Finding]:
    """The part of a query that is worth explaining, the rarest first."""
    if unit.file.is_test:
        return
    for rank, (pattern, question, answer) in enumerate(_CLAUSES):
        for node in unit.of(unit.lang.strings):
            source = text(node)
            match = re.search(pattern, source, re.IGNORECASE)
            if match is None or not _SQL.search(source) or not _is_a_query(node, unit):
                continue
            number = line(node) + source[: match.start()].count("\n")
            clause = " ".join(match.group(0).upper().split())
            yield Finding(
                unit,
                ((number, number), (line(node), min(line(node) + 2, number))),
                Draft(
                    question.format(line=number, clause=clause).replace(
                        f"line {number}", f"line {number} in {called(unit)}", 1
                    ),
                    answer,
                    "How would you check that you are right, with only a few rows in the tables?",
                    "Reads the SQL out loud instead of saying what comes back.",
                ),
                boost=1.35 - 0.1 * rank,
            )
            return


_DB_CALL = re.compile(
    r"(^|\.)(execute|executeQuery|executeUpdate|find_one|findOne|findById|findByPk|find_by_id|insert_one|insertOne|"
    r"update_one|updateOne|get_or_404|scalar|scalar_one|scalar_one_or_none|fetchrow|fetchval|mysqli_query|"
    r"findUnique|findFirst|SaveChanges|SaveChangesAsync|FindAsync|FirstOrDefaultAsync)$|\.objects\.(get|filter|create)$|"
    r"^(session|db|conn|connection|cursor|cur|pool|client)\.(query|get|fetch|fetch_one|all)$|\.query\.(get|filter_by)$"
)
# What a database is called when it is held in a variable, and what is done with it.
_DB_OBJECT = re.compile(
    r"(^|[._$>])(cursor|cur|conn|connection|db|database|prisma|knex|mongoose|sequelize|pdo|mysqli|entityManager)$"
    r"|repo(sitory)?$|(?<![Hh]ttp)[Cc]ontext\.\w+$|\.(objects|query)$|collection$|db\.session$",
    re.IGNORECASE,
)
_DB_VERB = re.compile(
    r"^(find|save|delete|update|insert|query|execute|fetch|get|exists|count|aggregate|add|remove|create|populate|"
    r"commit|filter|order|first|all|select|prepare|connect|ToList|Any|Include|Where)",
    re.IGNORECASE,
)
_MODEL_CALL = re.compile(
    r"^[A-Z]\w*\.(find\w*|create|insertMany|updateOne|updateMany|deleteOne|deleteMany|aggregate|countDocuments|"
    r"objects\.\w+|query\.\w+)$"
)


_OPENS_DB = re.compile(
    r"^(sqlite3|psycopg2?|pymysql|MySQLdb|mysql\.connector|asyncpg|aiosqlite)\.(connect|create_pool)$|^MongoClient$|"
    r"^pymongo\.MongoClient$|^create_engine$|^SqlConnection$|^PDO$|^mysqli(_connect)?$|DriverManager\.getConnection$"
)


def uses_database(unit: Unit) -> bool:
    """Whether a function reads or changes the database itself, and does not leave that to another one."""
    for call in unit.calls:
        if call.full == "session.get" and len(arguments(call.node)) < 2:
            continue  # Flask's own `session` is a cookie
        if (
            _DB_CALL.search(call.full)
            or _OPENS_DB.search(call.full)
            or _MODEL_CALL.match(call.full)
            and call.receiver not in _NOT_MODELS
            or _DB_OBJECT.search(call.receiver)
            and _DB_VERB.match(call.name)
        ):
            return True
    return any(_SQL.search(text(node)) and _is_a_query(node, unit) for node in unit.of(unit.lang.strings))


_NOT_MODELS = {"Object", "Array", "React", "Date", "Promise", "Math"}
_HTTP_CALL = re.compile(r"^(requests|httpx|axios)\.(get|post|put|patch|delete)$|^fetch$")
_WAITS_ON_PURPOSE = re.compile(
    r"sleep|delay|wait|next|read|recv|write|send|put|get$|acquire|flush|drain|close", re.IGNORECASE
)


def _loop_around(call: Call, unit: Unit) -> Node | None:
    """The `for` loop that a call is repeated by. Not what the loop goes through."""
    here = call.node
    for above in parents(call.node, unit.node):
        if above.type in unit.lang.functions:
            return None
        if above.type in unit.lang.loops:
            if "while" in above.type or "do_" in above.type or here != above.child_by_field_name("body"):
                return None
            return above
        here = above
    return None


@probe("query_in_loop", "A query for every item", WHAT_IF, STRETCH, 9)
def query_in_loop(unit: Unit, project: Project) -> Iterator[Finding]:
    if unit.file.is_test:
        return
    for call in unit.calls:
        loop = _loop_around(call, unit)
        far = _HTTP_CALL.search(call.full)
        if loop is None or not (_DB_CALL.search(call.full) or far):
            continue
        what = "request" if far else "query"
        way_out = (
            "Better: ask for all of them in one request, or send several at the same time."
            if far
            else "Better: get or save them all with one query, such as a `JOIN` or `WHERE id IN (…)`."
        )
        yield Finding(
            unit,
            at(loop, call.node),
            Draft(
                f"{spot(unit, call.node)} makes a {what} inside the loop that starts on line {line(loop)}. The loop has "
                f"200 rounds. How many {'requests' if far else 'queries'} is that, and what does the user notice?",
                (
                    "200, one for each round, and each has to travel to the server and back.",
                    "It is quick with the five rows of a test, and slow with real data.",
                    way_out,
                ),
                "How would you find out how many there really are?",
                "Says one, or that the database is fast.",
            ),
        )
        return


@probe("await_in_loop", "Waiting one at a time", WHAT_IF, STRETCH, 8, on="javascript python csharp")
def await_in_loop(unit: Unit, project: Project) -> Iterator[Finding]:
    if unit.file.is_test:
        return
    together = {"javascript": "Promise.all", "python": "asyncio.gather", "csharp": "Task.WhenAll"}[
        unit.lang.family
    ]
    for call in unit.calls:
        if (
            not call.awaited
            or _WAITS_ON_PURPOSE.search(call.name)
            or _DB_CALL.search(call.full)
            or _HTTP_CALL.search(call.full)
        ):
            continue
        loop = _loop_around(call, unit)
        if loop is None or together in unit.source or re.match(r"(async for|for await)", text(loop)):
            continue
        yield Finding(
            unit,
            at(loop, call.node),
            Draft(
                f"{spot(unit, call.node)} waits for `{call.shown}` inside a loop. Say it takes half a second, and there "
                "are ten rounds. How long does the loop take? Could it be faster?",
                (
                    "About five seconds. Each round only starts when the one before it is done.",
                    f"With `{together}` they would all wait at the same time: about half a second.",
                    "Or a reason why they must run one after another, such as each one needing the last result.",
                ),
                "What could go wrong if you started all of them at once?",
                "Says half a second, because it is asynchronous.",
            ),
        )
        return


_LOOKS_UP = re.compile(
    r"^(find_one|findOne|findFirst|findUnique|findByEmail|findBy\w+|first|exists|scalar_one_or_none|fetchone|"
    r"get_or_none|FirstOrDefaultAsync|FirstOrDefault|AnyAsync|Any|existsBy\w+|countDocuments|count_documents|count)$"
)
_SAVES = re.compile(
    r"^(insert_one|insertOne|insert|create|save|add|AddAsync|Add|persist|insert_many|create_user|SaveChangesAsync)$"
)
_A_DATABASE = re.compile(
    r"session|\bdb\b|database|context|repo|store|dao|manager|objects|model|collection|entit", re.IGNORECASE
)
_ALREADY_SAFE = re.compile(
    r"IntegrityError|UniqueViolation|ON CONFLICT|transaction|with_for_update|FOR UPDATE|\bE?11000\b|DuplicateKey|\block\b|atomic",
    re.IGNORECASE,
)
_FOUND_NOTHING = re.compile(r"\bnot\b|!|is None|== ?null|=== ?null|== ?None")


@probe("check_then_save", "Two people at the same moment", WHAT_IF, STRETCH, 10)
def check_then_save(unit: Unit, project: Project) -> Iterator[Finding]:
    """First looking whether something exists, then saving it. In between, somebody else can do the same."""
    if unit.file.is_test or not unit.is_code or _ALREADY_SAFE.search(unit.source):
        return
    looks = [c for c in unit.calls if c.receiver and _LOOKS_UP.match(c.name) or _sql_verb(c) == "SELECT"]
    saves = [c for c in unit.calls if _is_a_save(c) or _sql_verb(c) == "INSERT"]
    for look in looks:
        test = _refusal(look, unit)
        save = next((c for c in saves if test is not None and c.node.start_byte > test.end_byte), None)
        if test is None or save is None:
            continue
        yield Finding(
            unit,
            at(look.node, test, save.node),
            Draft(
                f"In {called(unit)} you first look with `{look.shown}` on line {look.line} whether it is there already. "
                f"Then line {save.line} saves it. Two requests for the same thing arrive at the same moment. What can "
                "happen?",
                (
                    "Both can get past the check before either of them has saved. Then it is there twice.",
                    "An `if` in the program cannot prevent that, because each request runs its own copy.",
                    "The database can: with a unique index, or a transaction that locks.",
                ),
                "And if the database already has a unique index: what does the second user see?",
                "Says that this cannot happen, because it checks first.",
            ),
        )
        return


def _is_a_save(call: Call) -> bool:
    """`User.create(…)` and `db.session.add(…)`, but not `names.add(…)`."""
    if not call.receiver or not _SAVES.match(call.name):
        return False
    return call.name.lower() not in ("add", "insert") or bool(_A_DATABASE.search(call.receiver))


def _sql_verb(call: Call) -> str:
    """`db.execute("INSERT INTO …")` -> "INSERT"."""
    given = arguments(call.node)
    match = re.match(r"\W*(SELECT|INSERT|UPDATE|DELETE)\b", text(given[0]), re.IGNORECASE) if given else None
    return match.group(1).upper() if match else ""


def _refusal(look: Call, unit: Unit) -> Node | None:
    """The `if` that turns somebody away because the look-up found something."""
    holder = next((p for p in parents(look.node, unit.node) if p.type in _HOLDS_A_RESULT), None)
    name = (
        text(holder.child_by_field_name("left") or holder.child_by_field_name("name"))
        if holder is not None
        else ""
    )
    for node in unit.of(unit.lang.ifs):
        test = node.child_by_field_name("condition")
        if test is None or _FOUND_NOTHING.search(text(test)):
            continue
        asks_directly = test.start_byte <= look.node.start_byte < test.end_byte
        asks_result = (
            name and node.start_byte > look.node.end_byte and re.search(rf"\b{re.escape(name)}\b", text(test))
        )
        body = node.child_by_field_name("consequence") or node.child_by_field_name("body")
        if (asks_directly or asks_result) and re.search(
            r"return|raise|throw|abort|flash|res\.|error", text(body), re.I
        ):
            return node
    return None


_OPENS_TRANSACTION = re.compile(
    r"transaction\(|\.begin\(|\.atomic\b|BeginTransaction|startTransaction", re.IGNORECASE
)


def _changes_data(call: Call) -> bool:
    return _sql_verb(call) in ("INSERT", "UPDATE", "DELETE") or _is_a_save(call)


@probe("all_or_nothing", "All or nothing", WHAT_IF, STRETCH, 9)
def all_or_nothing(unit: Unit, project: Project) -> Iterator[Finding]:
    """Several writes that belong together."""
    if unit.file.is_test:
        return
    for node in unit.of(("with_statement",)):
        head = text(node).split(":\n")[0]
        writes = [
            c for c in unit.calls if node.start_byte < c.node.start_byte < node.end_byte and _changes_data(c)
        ]
        if not _OPENS_TRANSACTION.search(head) or len({c.line for c in writes}) < 2:
            continue
        yield _transaction_finding(unit, line(node), writes, f"the block on line {line(node)}")
        return
    commit = next((c for c in unit.calls if c.name == "commit" and c.receiver), None)
    if commit is not None:
        writes = [c for c in unit.calls if c.line < commit.line and _changes_data(c)]
        if len({c.line for c in writes}) >= 2:
            yield _transaction_finding(unit, commit.line, writes, f"`{commit.shown}()` on line {commit.line}")


def _transaction_finding(unit: Unit, number: int, writes: list[Call], what: str) -> Finding:
    first, second = writes[0], next(c for c in writes if c.line != writes[0].line)
    return Finding(
        unit,
        ((number, number), *at(first.node, second.node)),
        Draft(
            f"In {called(unit)} the power goes out after line {first.line} and before line {second.line}. What is in the "
            "database when the computer is back?",
            (
                "Nothing from this function. Neither of the two changes.",
                f"They are in one transaction, because of {what}. It counts as a whole or not at all.",
                "Without it, the first change would be there and the second would be missing.",
            ),
            "Give me an example of what would be wrong with the data if only the first one were saved.",
            "Says that the first change is saved, because its line has already run.",
        ),
    )
