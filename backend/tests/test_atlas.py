"""The map of a program."""

from __future__ import annotations

import pytest

from codeviva import atlas as atlas_module
from codeviva.atlas import Atlas, draw
from codeviva.project import Project

from .helpers import project_of, sample_project


@pytest.fixture(scope="module")
def project() -> Project:
    return sample_project()


@pytest.fixture(scope="module")
def atlas(project: Project) -> Atlas:
    return draw(project)


def parts(atlas: Atlas) -> dict[str, str]:
    return {f"{atlas.files[t['file']]['path'].split('/')[-1]}:{t['name']}": t["part"] for t in atlas.tiles}


def test_every_line_of_code_is_on_the_map_once(project: Project, atlas: Atlas) -> None:
    assert sum(tile["lines"] for tile in atlas.tiles) == project.lines
    [booking] = [tile for tile in atlas.tiles if tile["name"] == "book_slot"]
    assert (booking["start"], booking["end"], booking["ways"]) == (23, 44, 4)


def test_the_colour_says_what_a_function_works_with(atlas: Atlas) -> None:
    found = parts(atlas)
    assert found["app.py:login"] == "route"
    assert found["booking.py:book_slot"] == "data"
    assert found["auth.py:make_token"] == "logic"
    assert found["Slots.jsx:Slots"] == found["Slots.jsx:handleBook"] == "page"
    assert found["test_booking.py:test_a_taken_slot_cannot_be_booked_again"] == "rest"
    assert found["app.py:app.py"] == "rest"


@pytest.mark.parametrize(
    "name, code, part",
    [
        ("a.js", "async function f(id) { return User.findOne({ id }); }", "data"),
        ("a.js", "function f(a) { return Object.create(a); }", "logic"),
        ("a.js", "const s = new mongoose.Schema({ a: 1 });", "data"),
        ("a.js", "import axios from 'axios'; const api = axios.create({ a: 1 });", "logic"),
        ("a.py", "def f():\n    return session.get('user')\n", "logic"),
        ("a.py", "def f(id):\n    return session.get(User, id)\n", "data"),
        ("a.py", "class User(db.Model):\n    id = 1\n", "data"),
        ("A.java", "class A { Book f(Long id) { return bookRepository.findById(id); } }", "data"),
        ("A.cs", "class A { int F() { return _context.Members.Count(); } }", "data"),
        ("A.cs", "class A { string F() { return HttpContext.Request.Get(); } }", "logic"),
        ("a.php", "<?php function f($pdo) { return $pdo->query('SELECT a FROM b'); }", "data"),
    ],
)
def test_parts_in_other_languages(name: str, code: str, part: str) -> None:
    assert part in parts(draw(project_of({name: code}))).values()


def test_lines_between_the_tiles(atlas: Atlas) -> None:
    names = [tile["name"] for tile in atlas.tiles]
    calls = {(names[a], names[b]) for a, b, _ in atlas.links}
    assert ("book_slot", "send_reminder") in calls
    requests = {(names[a], names[b]) for a, b, _ in atlas.requests}
    assert requests == {("login", "login"), ("getSlots", "slots"), ("bookSlot", "book")}
    assert ["POST /api/bookings", names.index("book")] in atlas.routes


def test_a_very_large_project_still_fits(project: Project, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(atlas_module, "_MOST_TILES", 10)
    small = draw(project)
    assert len(small.tiles) < 30
    assert sum(tile["lines"] for tile in small.tiles) == project.lines
    monkeypatch.setattr(atlas_module, "_MOST_IN_A_SKETCH", 5)
    assert len(small.sketch()) == 5


def test_the_sketch_has_the_largest_tiles_first(atlas: Atlas) -> None:
    for tiles in atlas.sketch():
        assert tiles == sorted(tiles, reverse=True)
        assert all(0 <= shade < 15 for _, shade in tiles)
