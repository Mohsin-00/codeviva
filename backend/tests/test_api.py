"""The whole way, from the link that a teacher types in to the marks. Only GitHub is replaced."""

from __future__ import annotations

import json
import mimetypes
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from codeviva.record import record
from codeviva.settings import Settings
from codeviva.store import Store

from .helpers import NEW, SAMPLE, ready, server, wait_for


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with server(tmp_path) as client:
        yield client


def test_from_a_link_to_a_set_of_questions(client: TestClient) -> None:
    viva = ready(client)
    assert viva["status"] == "ready", viva["error"]
    assert viva["repo"] == "ayesha/clinic"
    assert [q["place"] for q in viva["questions"]] == list(range(1, 11))
    assert viva["spare"] > 20

    report = viva["report"]
    assert [name for name, _ in report["languages"]] == ["Python", "JavaScript"]
    assert report["history"]["commits"] == 1
    assert report["notes"] == []

    for question in viva["questions"]:
        code = question["code"]
        assert question["question"] and question["good_answer"] and question["follow_up"]
        assert question["area"] != "Other"
        assert code["url"].startswith(
            f"https://github.com/ayesha/clinic/blob/{report['commit']}/{code['path']}#L"
        )
        assert set(code["focus"]) & {row["n"] for row in code["rows"]}, "the lines asked about are shown"


def test_no_secret_leaves_the_repository(client: TestClient, tmp_path: Path) -> None:
    viva = ready(client)
    assert b"clinic-secret-2024" in (SAMPLE / "backend" / "app.py").read_bytes()
    assert all(b"clinic-secret-2024" not in path.read_bytes() for path in tmp_path.glob("test.db*"))
    shown = client.get(f"/api/vivas/{viva['id']}/file", params={"path": "backend/app.py"}).text
    assert "SECRET_KEY" in shown and "clinic-secret" not in shown


def test_marks_and_notes(client: TestClient) -> None:
    viva = ready(client)
    first, second = viva["questions"][:2]
    url = f"/api/vivas/{viva['id']}/questions/{first['id']}"

    client.patch(url, json={"mark": 2, "seconds": 95})
    viva = client.patch(url, json={"note": "Knew it at once", "ticks": [2, 0, 1]}).json()
    asked = viva["questions"][0]
    assert (asked["mark"], asked["note"], asked["ticks"]) == (2, "Knew it at once", [2, 0, 1])
    assert asked["seconds"] == 95
    client.patch(f"/api/vivas/{viva['id']}/questions/{second['id']}", json={"mark": 1})

    [row] = client.get("/api/vivas").json()
    assert [q["mark"] for q in row["questions"]] == [2, 1, *[None] * 8]
    about = {name: asked[name] for name in ("kind", "area", "topic")}
    assert row["questions"][0] == {"mark": 2, "seconds": 95, **about}
    assert client.patch(url, json={"mark": 5}).status_code == 422
    assert client.patch(url, json={}).status_code == 404

    viva = client.patch(url, json={"mark": None}).json()
    assert viva["questions"][0]["mark"] is None


def test_the_mark_sheet_is_safe_to_open_in_a_spreadsheet(client: TestClient) -> None:
    viva = ready(client, {"student": '=HYPERLINK("http://x")', "roll": "7", "course": "Web, 7A"})
    client.patch(
        f"/api/vivas/{viva['id']}/questions/{viva['questions'][0]['id']}", json={"mark": 1, "seconds": 130}
    )
    rows = client.get("/api/marks.csv").text.strip().splitlines()
    assert rows[0].endswith(
        "Student,Roll number,Class,Repository,Date,Questions,Marked,Points,Out of,Percent,Minutes"
    )
    assert rows[1].startswith("\"'=HYPERLINK")
    assert ',7,"Web, 7A",ayesha/clinic,' in rows[1]
    assert rows[1].endswith(",10,1,1,2,50,2")
    assert len(client.get("/api/marks.csv", params={"course": "Other"}).text.strip().splitlines()) == 1


# ---------------------------------------------------------------- which questions are asked


def test_a_question_can_be_swapped_until_none_are_left(client: TestClient) -> None:
    viva = ready(client)
    seen = {q["question"] for q in viva["questions"]}
    for left in range(viva["spare"] - 1, -1, -1):
        third = viva["questions"][2]
        viva = client.post(f"/api/vivas/{viva['id']}/questions/{third['id']}/swap").json()
        new = viva["questions"][2]
        assert new["question"] not in seen
        assert new["place"] == 3
        assert new["code"]["rows"], "the code is shown for every question that is asked"
        assert viva["spare"] == left
        seen.add(new["question"])
    answer = client.post(f"/api/vivas/{viva['id']}/questions/{viva['questions'][2]['id']}/swap")
    assert answer.status_code == 409


def test_a_spare_question_goes_where_it_fits_from_easy_to_hard(client: TestClient) -> None:
    viva = ready(client)
    url = f"/api/vivas/{viva['id']}"
    spare = client.get(f"{url}/spare").json()
    assert len(spare) == viva["spare"]
    assert all("rows" not in question["code"] for question in spare)

    easy = next(question for question in spare if question["level"] == 1)
    viva = client.post(f"{url}/questions", json={"spare": easy["id"]}).json()
    levels = [question["level"] for question in viva["questions"]]
    assert levels == sorted(levels) and len(levels) == 11
    assert [question["place"] for question in viva["questions"]] == list(range(1, 12))
    assert easy["id"] in [question["id"] for question in viva["questions"]]
    assert client.post(f"{url}/questions", json={"spare": easy["id"]}).status_code == 409

    viva = client.delete(f"{url}/questions/{easy['id']}").json()
    assert [question["place"] for question in viva["questions"]] == list(range(1, 11))
    [again] = [q for q in client.get(f"{url}/spare").json() if q["id"] == easy["id"]]
    assert again["dropped"], "it is still there, but it is not swapped in by itself"


def test_a_new_question_does_not_go_before_those_that_were_answered(client: TestClient) -> None:
    viva = ready(client)
    url = f"/api/vivas/{viva['id']}/questions"
    for question in viva["questions"][:9]:
        client.patch(f"{url}/{question['id']}", json={"mark": 2})
    easy = next(q for q in client.get(f"/api/vivas/{viva['id']}/spare").json() if q["level"] == 1)
    viva = client.post(url, json={"spare": easy["id"]}).json()
    assert next(q["place"] for q in viva["questions"] if q["id"] == easy["id"]) == 10


def test_a_teacher_can_ask_something_else(client: TestClient) -> None:
    viva = ready(client)
    url = f"/api/vivas/{viva['id']}/questions"
    viva = client.post(url, json={"question": "Why Flask?", "good_answer": ["Small.", " "]}).json()
    [own] = [q for q in viva["questions"] if q["kind"] == "own"]
    assert (own["question"], own["good_answer"], own["code"]) == ("Why Flask?", ["Small."], None)
    assert client.post(url, json={}).status_code == 422
    assert client.post(url, json={"spare": 999_999}).status_code == 404


def test_there_is_a_question_for_every_place_on_the_map(client: TestClient) -> None:
    viva = ready(client)
    atlas = client.get(f"/api/vivas/{viva['id']}/map").json()
    for name in ("fetch_all", "db.py", "App", "send_reminder"):
        number = next(n for n, tile in enumerate(atlas["tiles"]) if tile["name"] == name)
        viva = client.post(f"/api/vivas/{viva['id']}/questions", json={"tile": number}).json()
        [asked] = [
            q for q in viva["questions"] if q["kind"] == "walk_through" and q["code"]["tile"] == number
        ]
        assert f"`{name}`" in asked["question"]
        assert len(asked["good_answer"]) >= 2
        assert asked["code"]["rows"]
    assert client.post(f"/api/vivas/{viva['id']}/questions", json={"tile": 5000}).status_code == 422


def test_every_question_knows_its_place_on_the_map(client: TestClient) -> None:
    viva = ready(client)
    atlas = client.get(f"/api/vivas/{viva['id']}/map").json()
    for question in [*viva["questions"], *client.get(f"/api/vivas/{viva['id']}/spare").json()]:
        tile = atlas["tiles"][question["code"]["tile"]]
        assert tile["name"] == question["code"]["name"]
        assert atlas["files"][tile["file"]]["path"] == question["code"]["path"]


def test_a_file_of_the_project_can_be_opened(client: TestClient) -> None:
    viva = ready(client)
    url = f"/api/vivas/{viva['id']}/file"
    rows = client.get(url, params={"path": "backend/db.py"}).json()["rows"]
    assert "".join(text for text, _ in rows[0]["t"]) == "import sqlite3"
    assert rows[0]["n"] == 1
    for path in ("../../etc/passwd", "nothing.py", "/etc/passwd"):
        assert client.get(url, params={"path": path}).status_code == 422


# ---------------------------------------------------------------- a class


def test_a_whole_class_at_once(client: TestClient) -> None:
    students = [
        {"student": "Ayesha", "roll": "1", "link": "https://github.com/ayesha/clinic-booking"},
        {"student": "Bilal", "roll": "2", "link": "github.com/bilal/salon-booking"},
    ]
    new = {"course": "Web 7A", "minutes": 10, "students": students}
    assert client.post("/api/classes", json=new).json() == {"started": 2}
    vivas = {viva["student"]: wait_for(client, viva["id"]) for viva in client.get("/api/vivas").json()}
    assert {(viva["course"], viva["status"]) for viva in vivas.values()} == {("Web 7A", "ready")}
    assert vivas["Bilal"]["roll"] == "2"

    [other] = client.get(f"/api/vivas/{vivas['Bilal']['id']}/alike").json()
    assert other["student"] == "Ayesha"
    pair = next(pair for pair in other["pairs"] if pair["mine"]["name"] == "reserve_time")
    assert pair["theirs"]["name"] == "book_slot"
    where = {
        "path": pair["mine"]["path"], "start": pair["mine"]["start"],
        "their_path": pair["theirs"]["path"], "their_start": pair["theirs"]["start"],
    }  # fmt: skip
    both = client.get(f"/api/vivas/{vivas['Bilal']['id']}/alike/{other['viva']}", params=where).json()
    assert both["same"] > 0.9
    assert ["customer_id", "patient_id"] in both["renamed"]
    assert both["my_rows"][0]["n"] == where["start"]

    overview = client.get("/api/alike", params={"course": "Web 7A"}).json()
    assert overview[str(vivas["Ayesha"]["id"])] == [
        {"viva": vivas["Bilal"]["id"], "student": "Bilal", "functions": 3}
    ]


def test_one_wrong_link_stops_the_whole_class(client: TestClient) -> None:
    students = [{"student": "Ayesha", "link": NEW["link"]}, {"student": "Bilal", "link": "gitlab.com/b/x"}]
    answer = client.post("/api/classes", json={"course": "Web 7A", "students": students})
    assert answer.status_code == 422
    assert answer.json()["detail"].startswith("Line 2, Bilal: That does not look like a link")
    assert client.get("/api/vivas").json() == []


def test_the_sample_class(client: TestClient) -> None:
    assert client.post("/api/classes/sample").json() == {"course": "Sample class"}
    vivas = [wait_for(client, viva["id"]) for viva in client.get("/api/vivas").json()]
    assert [viva["student"] for viva in vivas][:2] == ["Ayesha", "Bilal"]
    for viva in vivas:
        assert viva["status"] == "ready", viva["error"]
        assert len(viva["questions"]) == 10
        assert viva["report"]["url"] == "" and viva["questions"][0]["code"]["url"] == ""
    hina = next(viva for viva in vivas if viva["student"] == "Hina")
    assert {q["code"]["author"] for q in hina["questions"]} == {"Hina"}


def test_everybody_in_a_group_can_get_a_viva(client: TestClient) -> None:
    client.post("/api/classes/sample")
    hina = next(viva for viva in client.get("/api/vivas").json() if viva["student"] == "Hina")
    url = f"/api/vivas/{hina['id']}"
    assert wait_for(client, hina["id"])["members"] == ["Sara"]
    assert client.post(f"{url}/members", json={"name": "Hina"}).status_code == 409

    assert client.post(f"{url}/members", json={"name": "Sara"}).json()["members"] == []
    sara = wait_for(client, client.get("/api/vivas").json()[0]["id"])
    assert (sara["student"], sara["status"], sara["course"]) == ("Sara", "ready", "Sample class")
    assert {q["code"]["author"] for q in sara["questions"]} == {"Sara"}
    assert sara["members"] == []
    assert client.post(f"{url}/members", json={"name": "Sara"}).status_code == 409  # not a second one


def test_the_details_of_a_student_can_be_changed(client: TestClient) -> None:
    viva = ready(client)
    changed = client.patch(f"/api/vivas/{viva['id']}", json={"roll": " 42 ", "course": "Web 7B"}).json()
    assert (changed["student"], changed["roll"], changed["course"]) == ("Ayesha", "42", "Web 7B")
    assert client.patch(f"/api/vivas/{viva['id']}", json={"student": ""}).status_code == 422


# ---------------------------------------------------------------- when something is wrong


def test_a_link_that_is_wrong_is_refused_at_once(client: TestClient) -> None:
    for link in ("https://gitlab.com/a/b", "sample:clinic-booking", "file:///etc"):
        answer = client.post("/api/vivas", json={**NEW, "link": link})
        assert answer.status_code == 422
        assert "does not look like a link" in answer.json()["detail"]
    assert client.get("/api/vivas").json() == []


def test_a_repository_that_cannot_be_read_can_be_tried_again(client: TestClient) -> None:
    viva = ready(client, {"link": "https://github.com/ayesha/missing"})
    assert viva["status"] == "failed"
    assert "no public repository" in viva["error"]
    assert client.post(f"/api/vivas/{viva['id']}/retry").status_code == 202
    done = ready(client)
    assert client.post(f"/api/vivas/{done['id']}/retry").status_code == 409


def test_an_unknown_group_member_gives_the_names_that_exist(client: TestClient) -> None:
    viva = ready(client, {"author": "Bilal"})
    assert viva["status"] == "failed"
    assert "The names on the commits are: Ayesha." in viva["error"]


def test_a_missing_page_says_how_to_build_it(client: TestClient) -> None:
    assert "npm run build" in client.get("/").text


def test_scripts_run_also_where_windows_says_that_they_are_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mimetypes.init()
    monkeypatch.setitem(mimetypes.types_map, ".js", "text/plain")
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "page.js").write_text("1", encoding="utf-8")
    with server(tmp_path, web=tmp_path / "web") as client:
        kind = client.get("/page.js").headers["content-type"]
    assert kind.startswith("text/javascript")


def test_deleting_takes_everything_along(client: TestClient, tmp_path: Path) -> None:
    viva = ready(client)
    url = f"/api/vivas/{viva['id']}"
    client.get(f"{url}/file", params={"path": "backend/db.py"})
    assert client.delete(url).status_code == 204
    for address in (url, f"{url}/map", f"{url}/spare", f"{url}/file?path=backend/db.py"):
        assert client.get(address).status_code == 404
    assert client.delete(url).status_code == 404
    assert Store(tmp_path / "test.db").code(viva["id"]) is None

    # A new viva can get the same number. It must not show the code of the old one.
    salon = ready(client, {"link": "https://github.com/bilal/salon-booking"})
    assert salon["id"] == viva["id"]
    assert client.get(f"{url}/file", params={"path": "backend/db.py"}).status_code == 422
    assert client.get(f"{url}/file", params={"path": "prices.py"}).status_code == 200


def test_work_that_was_cut_off_is_not_shown_as_running(tmp_path: Path) -> None:
    store = Store(tmp_path / "test.db")
    viva_id = store.add_viva("Ayesha", "a/b", "https://github.com/a/b", 10)
    with server(tmp_path) as client:
        viva = client.get(f"/api/vivas/{viva_id}").json()
    assert viva["status"] == "failed"
    assert "Try again" in viva["error"]


def test_a_missing_key_is_explained_and_the_viva_goes_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for key in ("GOOGLE_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    with server(tmp_path, model_name="google_genai:gemini-3.8-flash") as client:
        viva = ready(client)
        url = f"/api/vivas/{viva['id']}/questions/{viva['questions'][0]['id']}"
        answer = client.post(f"{url}/hear", json={"answer": "It logs in."})
    assert viva["status"] == "ready"
    assert len(viva["questions"]) == 10
    assert "put GOOGLE_API_KEY into the file .env" in viva["report"]["notes"][0]
    assert answer.status_code == 422 and "GOOGLE_API_KEY" in answer.json()["detail"]


def test_a_viva_from_the_first_version_still_opens(tmp_path: Path) -> None:
    """Its database had two tables, and no code and no map in it."""
    from .old_database import make_old_database

    viva_id = make_old_database(tmp_path / "test.db")
    with server(tmp_path) as client:
        viva = client.get(f"/api/vivas/{viva_id}").json()
        assert (viva["student"], viva["has_map"], viva["course"]) == ("Ayesha", False, "")
        assert viva["questions"][0]["mark"] == 2
        assert viva["questions"][0]["area"] == "Choices"
        assert client.get(f"/api/vivas/{viva_id}/map").status_code == 404
        assert client.get(f"/api/vivas/{viva_id}/alike").json() == []
        [row] = client.get("/api/vivas").json()
        [asked] = row["questions"]
        assert (asked["mark"], asked["area"], asked["topic"]) == (2, "Choices", "A number somebody chose")
        swapped = client.post(f"/api/vivas/{viva_id}/questions/{viva['questions'][0]['id']}/swap").json()
        assert swapped["questions"][0]["question"] == "And line 9?"


def test_a_viva_can_be_recorded_for_the_demo(client: TestClient, tmp_path: Path) -> None:
    viva = ready(client)

    def ask(address: str) -> Any:
        return client.get(f"/api{address}").json()

    assert record([viva["id"]], ask, tmp_path / "recorded.json") == 1
    [recorded] = json.loads((tmp_path / "recorded.json").read_text(encoding="utf-8"))
    assert [q["question"] for q in recorded["viva"]["questions"]] == [
        q["question"] for q in viva["questions"]
    ]
    assert len(recorded["spare"]) == viva["spare"]
    assert set(recorded["files"]) == {file["path"] for file in recorded["map"]["files"]}
    with pytest.raises(SystemExit):
        record([99], ask, tmp_path / "recorded.json")


def test_settings_come_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CODEVIVA_HOST", "0.0.0.0")
    monkeypatch.setenv("PORT", "9000")
    monkeypatch.setenv("CODEVIVA_CALLS_PER_MINUTE", "8")
    settings = Settings.from_environment()
    assert (settings.accounts, settings.port, settings.calls_per_minute) == (True, 9000, 8)
    assert not Settings().accounts
