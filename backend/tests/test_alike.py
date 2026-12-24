"""The same code in two projects, with other names and with small changes."""

from __future__ import annotations

import random
import re
from typing import Any

import pytest

from codeviva.alike import Comparison, _runs, common, fingerprints, side_by_side
from codeviva.project import Project

from .helpers import SAMPLES, project_of, sample_project

ORIGINAL = """
from db import connect, fetch_one

LIMIT = 3


def book_slot(patient_id, slot_id):
    slot = fetch_one("SELECT * FROM slots WHERE id = ?", (slot_id,))
    if slot is None:
        return {"error": "This slot does not exist"}
    taken = fetch_one("SELECT COUNT(*) AS n FROM bookings WHERE slot_id = ?", (slot_id,))
    if taken["n"] >= LIMIT:
        return {"error": "Somebody else has just taken this slot"}
    db = connect()
    cursor = db.execute("INSERT INTO bookings (patient_id, slot_id) VALUES (?, ?)", (patient_id, slot_id))
    db.commit()
    return {"id": cursor.lastrowid, "starts_at": slot["starts_at"]}
"""
RENAMED = '''
from storage import get_db, one

MAX = 5


# reserve a time for a customer
def reserve(customer, time):
    """Reserve a time."""
    entry = one("SELECT * FROM times WHERE id = ?", (time,))
    if entry is None:
        return {'error': 'Time not found'}

    others = one("SELECT COUNT(*) AS n FROM reservations WHERE time = ?", (time,))
    if others["n"] >= MAX:
        return {'error': 'Sorry'}
    connection = get_db()   # opens the database
    row = connection.execute(
        "INSERT INTO reservations (customer, time) VALUES (?, ?)",
        (customer, time),
    )
    connection.commit()
    return {'id': row.lastrowid, 'starts_at': entry["starts_at"]}
'''
STORAGE = "def get_db():\n    return 1\ndef one(sql, values):\n    return 2\n"
DB = "def connect():\n    return 1\ndef fetch_one(sql, values):\n    return 2\n"


def printed(number: int, project: Project, repo: str = "") -> dict[str, Any]:
    prints = fingerprints(project)
    return {"id": number, "student": f"S{number}", "repo": repo or f"r/{number}", "prints": prints}


def pairs(one: Project, two: Project) -> list[tuple[str, str]]:
    found = Comparison([printed(1, one), printed(2, two)]).of(1)
    return [(p["mine"]["name"], p["theirs"]["name"]) for other in found for p in other["pairs"]]


@pytest.fixture
def original() -> Project:
    return project_of({"booking.py": ORIGINAL, "db.py": DB})


@pytest.fixture
def renamed() -> Project:
    return project_of({"times.py": RENAMED, "storage.py": STORAGE})


def test_other_names_texts_and_comments_do_not_hide_it(original: Project, renamed: Project) -> None:
    assert pairs(original, renamed) == [("book_slot", "reserve")]
    mine, theirs = original.unit_at("booking.py", 6), renamed.unit_at("times.py", 7)
    assert mine is not None and theirs is not None
    both = side_by_side(mine, original, theirs, renamed)
    assert both["same"] > 0.95
    assert ["patient_id", "customer"] in both["renamed"]
    assert ["db", "connection"] in both["renamed"]
    assert 7 in both["my_lines"]


def test_a_few_new_lines_do_not_hide_it_either(original: Project) -> None:
    changed = RENAMED.replace(
        "    connection = get_db()",
        "    print(entry)\n    if customer == 7:\n        return None\n    connection = get_db()",
    )
    project = project_of({"times.py": changed, "storage.py": STORAGE})
    assert pairs(original, project) == [("book_slot", "reserve")]


def test_code_that_does_something_else_is_left_alone() -> None:
    """The samples were written independently, except for the salon."""
    names = [path.name for path in SAMPLES.iterdir() if path.is_dir() and not path.name.startswith("__")]
    projects = [printed(n, sample_project(name), name) for n, name in enumerate(sorted(names))]
    comparison = Comparison(projects)
    found = {(p["repo"], other["repo"]) for p in projects for other in comparison.of(p["id"])}
    assert found == {("clinic-booking", "salon-booking"), ("salon-booking", "clinic-booking")}
    assert {n for others in comparison.overview().values() for n in (o["functions"] for o in others)} == {3}


def test_a_copy_in_javascript() -> None:
    code = """
import { useEffect, useState } from "react";
import { getOrders } from "./api";
export default function Orders({ shop }) {
  const [orders, setOrders] = useState([]);
  const [filter, setFilter] = useState("all");
  useEffect(() => {
    getOrders(shop).then((data) => setOrders(data.filter((order) => order.open)));
  }, [shop]);
  return (
    <section className="orders">
      <select value={filter} onChange={(event) => setFilter(event.target.value)} />
      {orders.map((order) => <p key={order.id}>{order.name}</p>)}
    </section>
  );
}
"""
    copy = re.sub(r"\b(o|O)rder", lambda m: "book" if m[1] == "o" else "Book", code).replace(";", "")
    one = project_of({"Orders.jsx": code, "api.js": "export const getOrders = (shop) => fetch(shop);"})
    two = project_of({"Books.jsx": copy, "api.js": "export const getBooks = (shop) => fetch(shop);"})
    assert pairs(one, two) == [("Orders", "Books")]


def test_what_most_of_the_class_has_does_not_count(original: Project, renamed: Project) -> None:
    """A template from the teacher. In a group project, all members have the same repository."""
    projects = [printed(n, original if n % 2 else renamed) for n in range(6)]
    assert common(projects)
    assert Comparison(projects).overview() == {}
    assert len(Comparison(projects[:3]).of(0)) == 2
    group = [printed(1, original, "a/b"), printed(2, original, "A/b")]
    assert Comparison(group).of(1) == []


def test_short_functions_and_imports_do_not_count() -> None:
    short = "import os\nimport sys\nimport json\nimport re\nimport time\nimport math\ndef f(a, b):\n    return a + b\n"
    assert fingerprints(project_of({"a.py": short})) == []


def test_what_is_the_same_is_only_counted_once() -> None:
    chance = random.Random(5)
    for _ in range(200):
        one, two = ([chance.choice("ab(") for _ in range(chance.randrange(40))] for _ in range(2))
        my_end = their_end = 0
        for a, b, size in _runs(one, two):
            assert size > 0
            assert a >= my_end and b >= their_end
            assert one[a : a + size] == two[b : b + size]
            my_end, their_end = a + size, b + size
