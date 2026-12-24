"""What is kept: the teachers, the vivas, their questions and the marks. SQLite, in one file.

`teacher` is the number of an account. It is empty (None) on a teacher's own computer, where
nobody has to log in. Every question to the store names it, so that one teacher can never get
to the vivas of another.
"""

from __future__ import annotations

import json
import sqlite3
import zlib
from collections.abc import Iterable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# What has to be done to bring a database from one version to the next. The first step makes
# the tables of version 1, which had no number yet. Never change a step, only add new ones.
_STEPS = (
    """
    CREATE TABLE IF NOT EXISTS vivas (
        id         INTEGER PRIMARY KEY,
        student    TEXT NOT NULL,
        repo       TEXT NOT NULL,              -- owner/name
        link       TEXT NOT NULL,              -- as the teacher typed it
        author     TEXT NOT NULL DEFAULT '',   -- ask only about this person's code
        minutes    INTEGER NOT NULL,
        status     TEXT NOT NULL DEFAULT 'working',  -- working, ready or failed
        step       TEXT NOT NULL DEFAULT '',   -- what is being done right now
        error      TEXT NOT NULL DEFAULT '',
        report     TEXT NOT NULL DEFAULT '{}', -- what was found in the repository
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS questions (
        id       INTEGER PRIMARY KEY,
        viva_id  INTEGER NOT NULL REFERENCES vivas(id) ON DELETE CASCADE,
        place    INTEGER,                      -- 1, 2, 3 …; empty for one that is not asked
        dropped  INTEGER NOT NULL DEFAULT 0,   -- the teacher did not want it
        body     TEXT NOT NULL,                -- the question, the answer guide and the code
        mark     INTEGER CHECK (mark IN (0, 1, 2)),  -- could not, partly, explained it
        note     TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX IF NOT EXISTS questions_of_viva ON questions (viva_id, place);
    """,
    """
    CREATE TABLE teachers (
        id         INTEGER PRIMARY KEY,
        name       TEXT NOT NULL,
        email      TEXT NOT NULL UNIQUE,
        password   TEXT NOT NULL,              -- a hash, see accounts.py
        created_at TEXT NOT NULL
    );
    CREATE TABLE sessions (
        token      TEXT PRIMARY KEY,           -- a hash of what is in the cookie
        teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
        ends_at    TEXT NOT NULL
    );
    ALTER TABLE vivas ADD COLUMN teacher_id INTEGER REFERENCES teachers(id) ON DELETE CASCADE;
    ALTER TABLE vivas ADD COLUMN course TEXT NOT NULL DEFAULT '';
    ALTER TABLE vivas ADD COLUMN roll TEXT NOT NULL DEFAULT '';        -- roll number of the student
    ALTER TABLE vivas ADD COLUMN sketch TEXT NOT NULL DEFAULT '[]';    -- the map of the code, very small
    ALTER TABLE questions ADD COLUMN kind TEXT NOT NULL DEFAULT '';    -- the probe that found it
    ALTER TABLE questions ADD COLUMN ticks TEXT NOT NULL DEFAULT '[]'; -- which points were in the answer
    ALTER TABLE questions ADD COLUMN answer TEXT NOT NULL DEFAULT '';  -- what the student said
    ALTER TABLE questions ADD COLUMN heard TEXT NOT NULL DEFAULT '';   -- what the model made of it
    ALTER TABLE questions ADD COLUMN seconds INTEGER NOT NULL DEFAULT 0;
    CREATE TABLE readings (                    -- large, so not in the table of the vivas
        viva_id  INTEGER PRIMARY KEY REFERENCES vivas(id) ON DELETE CASCADE,
        code     BLOB NOT NULL,                -- what was read, with the secrets masked
        atlas    BLOB NOT NULL,                -- the map of the program
        prints   BLOB NOT NULL                 -- to find the same code in another project
    );
    CREATE INDEX vivas_of_teacher ON vivas (teacher_id, course);
    """,
)

_ABOUT_A_VIVA = "id, student, roll, course, repo, minutes, status, step, error, report, sketch, created_at"
_CAN_BE_CHANGED = {"mark", "note", "ticks", "answer", "heard", "seconds"}


@dataclass
class Reading:
    """What was read in a repository. The copy itself is deleted, so this is all there is later."""

    code: dict[str, Any] = field(default_factory=dict)
    atlas: dict[str, Any] = field(default_factory=dict)
    prints: list[Any] = field(default_factory=list)


def _pack(value: Any) -> bytes:
    return zlib.compress(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode(), 6)


def _unpack(packed: bytes) -> Any:
    return json.loads(zlib.decompress(packed))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: Path) -> None:
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._open() as db:
            db.execute("PRAGMA journal_mode = WAL")  # reading does not wait for writing
            _upgrade(db)

    @contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        """A connection for one piece of work, which is saved as a whole or not at all."""
        with closing(sqlite3.connect(self._path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db

    # ------------------------------------------------------------ vivas

    def add_viva(
        self,
        student: str,
        repo: str,
        link: str,
        minutes: int,
        author: str = "",
        course: str = "",
        roll: str = "",
        teacher: int | None = None,
    ) -> int:
        with self._open() as db:
            row = db.execute(
                "INSERT INTO vivas (student, repo, link, minutes, author, course, roll, teacher_id, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (student, repo, link, minutes, author, course, roll, teacher, _now()),
            )
            return int(row.lastrowid or 0)

    def vivas(self, teacher: int | None = None, course: str | None = None) -> list[dict[str, Any]]:
        """Every viva of a teacher with its marks in the order of the questions, the newest first."""
        with self._open() as db:
            vivas = [
                {
                    **dict(row),
                    "report": _in_short(json.loads(row["report"])),
                    "sketch": json.loads(row["sketch"]),
                    "questions": [],
                }
                for row in db.execute(
                    f"SELECT {_ABOUT_A_VIVA} FROM vivas WHERE teacher_id IS ? AND (? IS NULL OR course = ?) "
                    "ORDER BY id DESC",
                    (teacher, course, course),
                )
            ]
            by_id = {viva["id"]: viva for viva in vivas}
            for row in db.execute(
                "SELECT viva_id, kind, mark, seconds FROM questions WHERE place IS NOT NULL AND viva_id IN "
                "(SELECT id FROM vivas WHERE teacher_id IS ?) ORDER BY viva_id, place",
                (teacher,),
            ):
                if row["viva_id"] in by_id:
                    by_id[row["viva_id"]]["questions"].append(
                        {"kind": row["kind"], "mark": row["mark"], "seconds": row["seconds"]}
                    )
        return vivas

    def owns(self, viva_id: int, teacher: int | None) -> bool:
        with self._open() as db:
            found = db.execute("SELECT 1 FROM vivas WHERE id = ? AND teacher_id IS ?", (viva_id, teacher))
            return found.fetchone() is not None

    def viva(self, viva_id: int) -> dict[str, Any] | None:
        with self._open() as db:
            row = db.execute("SELECT * FROM vivas WHERE id = ?", (viva_id,)).fetchone()
            if row is None:
                return None
            asked = db.execute(
                "SELECT * FROM questions WHERE viva_id = ? AND place IS NOT NULL ORDER BY place, id",
                (viva_id,),
            ).fetchall()
            spare = db.execute(
                "SELECT COUNT(*) FROM questions WHERE viva_id = ? AND place IS NULL AND NOT dropped",
                (viva_id,),
            ).fetchone()[0]
        viva = {
            **dict(row),
            "report": json.loads(row["report"]),
            "sketch": json.loads(row["sketch"]),
            "questions": [_question(question) for question in asked],
            "spare": spare,
        }
        del viva["teacher_id"]
        return viva

    def examined(self, viva_id: int) -> set[str]:
        """Who has a viva about the same project in the same class, this one included. In small letters."""
        with self._open() as db:
            rows = db.execute(
                "SELECT other.student, other.author FROM vivas AS this JOIN vivas AS other "
                "ON other.repo = this.repo AND other.course = this.course AND other.teacher_id IS this.teacher_id "
                "WHERE this.id = ?",
                (viva_id,),
            ).fetchall()
        return {name.lower() for row in rows for name in row if name}

    def describe(self, viva_id: int, changes: dict[str, str]) -> None:
        """Change the name, the roll number or the class of a student."""
        allowed = {name: value for name, value in changes.items() if name in ("student", "roll", "course")}
        with self._open() as db:
            for name, value in allowed.items():  # names from the line above, not from outside
                db.execute(f"UPDATE vivas SET {name} = ? WHERE id = ?", (value, viva_id))

    def set_step(self, viva_id: int, step: str) -> None:
        with self._open() as db:
            db.execute("UPDATE vivas SET step = ? WHERE id = ?", (step, viva_id))

    def fail(self, viva_id: int, error: str) -> None:
        with self._open() as db:
            db.execute(
                "UPDATE vivas SET status = 'failed', step = '', error = ? WHERE id = ?", (error, viva_id)
            )

    def restart(self, viva_id: int) -> None:
        with self._open() as db:
            db.execute("DELETE FROM questions WHERE viva_id = ?", (viva_id,))
            db.execute("DELETE FROM readings WHERE viva_id = ?", (viva_id,))
            db.execute("UPDATE vivas SET status = 'working', step = '', error = '' WHERE id = ?", (viva_id,))

    def finish(
        self,
        viva_id: int,
        report: dict[str, Any],
        asked: list[dict[str, Any]],
        spare: Iterable[dict[str, Any]],
        reading: Reading | None = None,
        sketch: list[Any] | None = None,
    ) -> None:
        """Everything is saved together, so a viva is never half ready."""
        rows = [(viva_id, place, body["kind"], json.dumps(body)) for place, body in enumerate(asked, start=1)]
        rows += [(viva_id, None, body["kind"], json.dumps(body)) for body in spare]
        with self._open() as db:
            if db.execute("SELECT 1 FROM vivas WHERE id = ?", (viva_id,)).fetchone() is None:
                return  # deleted while it was being prepared
            db.executemany("INSERT INTO questions (viva_id, place, kind, body) VALUES (?, ?, ?, ?)", rows)
            if reading is not None:
                db.execute(
                    "INSERT OR REPLACE INTO readings (viva_id, code, atlas, prints) VALUES (?, ?, ?, ?)",
                    (viva_id, _pack(reading.code), _pack(reading.atlas), _pack(reading.prints)),
                )
            db.execute(
                "UPDATE vivas SET status = 'ready', step = '', report = ?, sketch = ? WHERE id = ?",
                (json.dumps(report), json.dumps(sketch or []), viva_id),
            )

    def delete(self, viva_id: int) -> bool:
        with self._open() as db:
            return db.execute("DELETE FROM vivas WHERE id = ?", (viva_id,)).rowcount > 0

    def give_up_unfinished(self) -> None:
        """Whatever was being worked on when the server stopped is not going on by itself."""
        with self._open() as db:
            db.execute(
                "UPDATE vivas SET status = 'failed', step = '', error = ? WHERE status = 'working'",
                ("The server was stopped while it was working on this. Try again.",),
            )

    # ------------------------------------------------------------ what was read

    def code(self, viva_id: int) -> dict[str, Any] | None:
        return self._reading(viva_id, "code")

    def atlas(self, viva_id: int) -> dict[str, Any] | None:
        return self._reading(viva_id, "atlas")

    def has_reading(self, viva_id: int) -> bool:
        with self._open() as db:
            return db.execute("SELECT 1 FROM readings WHERE viva_id = ?", (viva_id,)).fetchone() is not None

    def _reading(self, viva_id: int, what: str) -> Any:
        with self._open() as db:
            row = db.execute(f"SELECT {what} FROM readings WHERE viva_id = ?", (viva_id,)).fetchone()
        return _unpack(row[0]) if row is not None else None

    def prints(self, teacher: int | None, course: str) -> list[dict[str, Any]]:
        """What is needed to compare the projects of a class with each other."""
        with self._open() as db:
            rows = db.execute(
                "SELECT id, student, repo, prints FROM vivas JOIN readings ON viva_id = id "
                "WHERE teacher_id IS ? AND course = ? AND status = 'ready' ORDER BY id",
                (teacher, course),
            ).fetchall()
        return [{**dict(row), "prints": _unpack(row["prints"])} for row in rows]

    # ------------------------------------------------------------ questions

    def mark(self, viva_id: int, question_id: int, changes: dict[str, Any]) -> bool:
        """Change what was written down about an answer: the mark, the note, the ticks and so on."""
        allowed = {
            name: json.dumps(value) if name in ("ticks", "heard") else value
            for name, value in changes.items()
            if name in _CAN_BE_CHANGED
        }
        if not allowed:
            return False
        columns = ", ".join(f"{name} = ?" for name in allowed)  # names from the list above, not from outside
        with self._open() as db:
            done = db.execute(
                f"UPDATE questions SET {columns} WHERE id = ? AND viva_id = ? AND place IS NOT NULL",
                (*allowed.values(), question_id, viva_id),
            )
            return done.rowcount > 0

    def question(self, viva_id: int, question_id: int) -> dict[str, Any] | None:
        with self._open() as db:
            row = db.execute(
                "SELECT * FROM questions WHERE id = ? AND viva_id = ?", (question_id, viva_id)
            ).fetchone()
        return _question(row) if row is not None else None

    def rewrite(self, question_id: int, body: dict[str, Any]) -> None:
        """New words for a question. Its place and its mark stay."""
        with self._open() as db:
            db.execute("UPDATE questions SET body = ? WHERE id = ?", (json.dumps(body), question_id))

    def spare(self, viva_id: int) -> list[dict[str, Any]]:
        """The questions that are not asked. Those that are ready to be swapped in come first."""
        with self._open() as db:
            rows = db.execute(
                "SELECT * FROM questions WHERE viva_id = ? AND place IS NULL ORDER BY dropped, id", (viva_id,)
            ).fetchall()
        return [{**_question(row), "dropped": bool(row["dropped"])} for row in rows]

    def swap(self, viva_id: int, question_id: int) -> int | None:
        """Put the next spare question in the place of one the teacher does not want, and give its number."""
        with self._open() as db:
            old = db.execute(
                "SELECT place FROM questions WHERE id = ? AND viva_id = ? AND place IS NOT NULL",
                (question_id, viva_id),
            ).fetchone()
            new = db.execute(
                "SELECT id FROM questions WHERE viva_id = ? AND place IS NULL AND NOT dropped ORDER BY id LIMIT 1",
                (viva_id,),
            ).fetchone()
            if old is None or new is None:
                return None
            db.execute(_PUT_AWAY, (question_id,))
            db.execute("UPDATE questions SET place = ? WHERE id = ?", (old["place"], new["id"]))
            return int(new["id"])

    def put_in(self, viva_id: int, question_id: int, place: int) -> bool:
        """Ask a spare question too, at this place. Those after it move back by one."""
        with self._open() as db:
            spare = db.execute(
                "SELECT 1 FROM questions WHERE id = ? AND viva_id = ? AND place IS NULL",
                (question_id, viva_id),
            )
            if spare.fetchone() is None:
                return False
            db.execute(
                "UPDATE questions SET place = place + 1 WHERE viva_id = ? AND place >= ?", (viva_id, place)
            )
            db.execute("UPDATE questions SET place = ?, dropped = 0 WHERE id = ?", (place, question_id))
            return True

    def add_question(self, viva_id: int, body: dict[str, Any]) -> int:
        """A question that was made later. It is a spare one until it is put in."""
        with self._open() as db:
            row = db.execute(
                "INSERT INTO questions (viva_id, kind, body) VALUES (?, ?, ?)",
                (viva_id, body["kind"], json.dumps(body)),
            )
            return int(row.lastrowid or 0)

    def take_out(self, viva_id: int, question_id: int) -> bool:
        """Do not ask a question after all. Those after it move up."""
        with self._open() as db:
            row = db.execute(
                "SELECT place FROM questions WHERE id = ? AND viva_id = ? AND place IS NOT NULL",
                (question_id, viva_id),
            ).fetchone()
            if row is None:
                return False
            db.execute(_PUT_AWAY, (question_id,))
            db.execute(
                "UPDATE questions SET place = place - 1 WHERE viva_id = ? AND place > ?",
                (viva_id, row["place"]),
            )
            return True

    # ------------------------------------------------------------ teachers

    def add_teacher(self, name: str, email: str, password: str) -> int | None:
        """A new account, or nothing if the address is taken.

        The first teacher also gets the vivas that were made before there were accounts.
        """
        with self._open() as db:
            is_first = db.execute("SELECT 1 FROM teachers").fetchone() is None
            try:
                row = db.execute(
                    "INSERT INTO teachers (name, email, password, created_at) VALUES (?, ?, ?, ?)",
                    (name, email, password, _now()),
                )
            except sqlite3.IntegrityError:
                return None
            teacher = int(row.lastrowid or 0)
            if is_first:
                db.execute("UPDATE vivas SET teacher_id = ? WHERE teacher_id IS NULL", (teacher,))
            return teacher

    def has_teachers(self) -> bool:
        with self._open() as db:
            return db.execute("SELECT 1 FROM teachers").fetchone() is not None

    def teacher_by_email(self, email: str) -> dict[str, Any] | None:
        with self._open() as db:
            row = db.execute("SELECT * FROM teachers WHERE email = ?", (email,)).fetchone()
        return dict(row) if row is not None else None

    def set_password(self, email: str, password: str) -> bool:
        """Whoever is still logged in with the old password has to log in again."""
        with self._open() as db:
            db.execute(
                "DELETE FROM sessions WHERE teacher_id IN (SELECT id FROM teachers WHERE email = ?)", (email,)
            )
            changed = db.execute("UPDATE teachers SET password = ? WHERE email = ?", (password, email))
            return changed.rowcount > 0

    def add_session(self, token: str, teacher: int, ends_at: str) -> None:
        with self._open() as db:
            db.execute("DELETE FROM sessions WHERE ends_at < ?", (_now(),))
            db.execute(
                "INSERT INTO sessions (token, teacher_id, ends_at) VALUES (?, ?, ?)",
                (token, teacher, ends_at),
            )

    def teacher_of_session(self, token: str) -> dict[str, Any] | None:
        with self._open() as db:
            row = db.execute(
                "SELECT teachers.id, name, email FROM sessions JOIN teachers ON teachers.id = teacher_id "
                "WHERE token = ? AND ends_at > ?",
                (token, _now()),
            ).fetchone()
        return dict(row) if row is not None else None

    def end_session(self, token: str) -> None:
        with self._open() as db:
            db.execute("DELETE FROM sessions WHERE token = ?", (token,))


_PUT_AWAY = (
    "UPDATE questions SET place = NULL, dropped = 1, mark = NULL, note = '', ticks = '[]', answer = '', "
    "heard = '', seconds = 0 WHERE id = ?"
)


def _in_short(report: dict[str, Any]) -> dict[str, Any]:
    """What a list of vivas needs of a report."""
    return {
        "lines": report.get("lines", 0),
        "history": {"biggest": report.get("history", {}).get("biggest", 0)},
    }


def _question(row: sqlite3.Row) -> dict[str, Any]:
    return {
        **json.loads(row["body"]),
        "id": row["id"],
        "place": row["place"],
        "mark": row["mark"],
        "note": row["note"],
        "ticks": json.loads(row["ticks"]),
        "answer": row["answer"],
        "heard": json.loads(row["heard"]) if row["heard"] else None,
        "seconds": row["seconds"],
    }


def _upgrade(db: sqlite3.Connection) -> None:
    version = db.execute("PRAGMA user_version").fetchone()[0]
    for number, step in enumerate(_STEPS[version:], start=version + 1):
        db.executescript(f"BEGIN; {step} PRAGMA user_version = {number}; COMMIT;")
    if version < 2:
        for row in db.execute("SELECT id, body FROM questions WHERE kind = ''").fetchall():
            db.execute(
                "UPDATE questions SET kind = ? WHERE id = ?", (json.loads(row["body"])["kind"], row["id"])
            )
