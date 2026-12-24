"""A database as version 1 of CodeViva made it."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

_TABLES = """
CREATE TABLE vivas (
    id INTEGER PRIMARY KEY, student TEXT NOT NULL, repo TEXT NOT NULL, link TEXT NOT NULL,
    author TEXT NOT NULL DEFAULT '', minutes INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'working',
    step TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '', report TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE TABLE questions (
    id INTEGER PRIMARY KEY, viva_id INTEGER NOT NULL REFERENCES vivas(id) ON DELETE CASCADE,
    place INTEGER, dropped INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL,
    mark INTEGER CHECK (mark IN (0, 1, 2)), note TEXT NOT NULL DEFAULT ''
);
CREATE INDEX questions_of_viva ON questions (viva_id, place);
"""


def _body(question: str) -> str:
    code = {"path": "a.py", "language": "Python", "url": "", "focus": [8], "hidden": False, "author": ""}
    code |= {"rows": [{"n": 8, "t": [["LIMIT = 3", ""]]}]}
    guide = {"good_answer": ["Because."], "follow_up": "Why?", "weak_answer": "No idea."}
    about = {"written_by": "rules", "kind": "number", "topic": "A number", "style": "why", "level": 2}
    return json.dumps({"question": question, **guide, **about, "code": code})


def make_old_database(path: Path) -> int:
    history = {"commits": 1, "first": "2026-12-01", "last": "2026-12-01", "biggest": 1.0, "people": []}
    report = {"url": "", "commit": "", "languages": [["Python", 1.0]], "files": 1, "lines": 9}
    report |= {"findings": 2, "not_theirs": 0, "history": history, "notes": [], "model": ""}
    db = sqlite3.connect(path)
    with db:
        db.executescript(_TABLES)
        db.execute(
            "INSERT INTO vivas (id, student, repo, link, minutes, status, report, created_at) VALUES "
            "(7, 'Ayesha', 'ayesha/old', 'https://github.com/ayesha/old', 10, 'ready', ?, '2026-12-24T03:00:00+00:00')",
            (json.dumps(report),),
        )
        db.execute(
            "INSERT INTO questions (viva_id, place, body, mark) VALUES (7, 1, ?, 2)", (_body("Why 3?"),)
        )
        db.execute(
            "INSERT INTO questions (viva_id, place, body) VALUES (7, NULL, ?)", (_body("And line 9?"),)
        )
    db.close()
    return 7
