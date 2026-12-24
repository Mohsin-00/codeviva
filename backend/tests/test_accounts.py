"""Who may see what, on a server that others can reach."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from codeviva import accounts
from codeviva.accounts import hash_password, password_fits
from codeviva.password import main as new_password
from codeviva.store import Store

from .helpers import ready, server, wait_for

SARA = {
    "name": "Dr. Sara",
    "email": "Sara@uni.example",
    "password": "correct horse",
    "invitation": "let-me-in",
}
ALI = {**SARA, "name": "Ali", "email": "ali@uni.example"}


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with server(
        tmp_path, base_url="https://viva.uni.example", host="0.0.0.0", invitation="let-me-in"
    ) as client:
        yield client


def log_in(client: TestClient, who: dict[str, str]) -> int:
    client.cookies.clear()
    return client.post("/api/session", json={"email": who["email"], "password": who["password"]}).status_code


def about(client: TestClient) -> Any:
    return client.get("/api/about").json()


def test_nothing_without_an_account(client: TestClient) -> None:
    assert about(client) == {"model": "", "accounts": True, "teacher": None}
    for address in ("/api/vivas", "/api/vivas/1", "/api/vivas/1/map", "/api/vivas/1/spare", "/api/marks.csv"):
        assert client.get(address).status_code == 401
    assert client.post("/api/classes/sample").status_code == 401
    assert client.delete("/api/vivas/1").status_code == 401


def test_an_account_needs_the_invitation(client: TestClient) -> None:
    refused = client.post("/api/account", json={**SARA, "invitation": "please"})
    assert refused.status_code == 401
    assert client.post("/api/account", json={**SARA, "password": "short"}).status_code == 422
    assert client.post("/api/account", json={**SARA, "email": "sara"}).status_code == 422
    assert client.post("/api/account", json=SARA).status_code == 204
    assert about(client)["teacher"] == {"name": "Dr. Sara", "email": "sara@uni.example"}
    assert "already an account" in client.post("/api/account", json=SARA).json()["detail"]


def test_the_cookie_is_out_of_reach(client: TestClient) -> None:
    cookie = client.post("/api/account", json=SARA).headers["set-cookie"].lower()
    assert all(word in cookie for word in ("httponly", "samesite=lax", "secure", "max-age="))


def test_a_teacher_does_not_see_the_vivas_of_another(client: TestClient) -> None:
    client.post("/api/account", json=SARA)
    viva = ready(client, {"course": "Web"})
    other = ready(client, {"course": "Web", "link": "https://github.com/b/salon-booking"})
    question = viva["questions"][0]["id"]
    client.cookies.clear()
    client.post("/api/account", json=ALI)
    assert client.get("/api/vivas").json() == []
    url = f"/api/vivas/{viva['id']}"
    tries = [
        client.get(url), client.get(f"{url}/map"), client.get(f"{url}/spare"), client.get(f"{url}/alike"),
        client.get(f"{url}/file", params={"path": "backend/db.py"}),
        client.patch(url, json={"student": "X"}), client.delete(url), client.post(f"{url}/retry"),
        client.post(f"{url}/members", json={"name": "Ali"}), client.post(f"{url}/questions", json={"question": "Why?"}),
        client.patch(f"{url}/questions/{question}", json={"mark": 0}), client.delete(f"{url}/questions/{question}"),
        client.post(f"{url}/questions/{question}/swap"), client.post(f"{url}/questions/{question}/reword"),
        client.post(f"{url}/questions/{question}/hear", json={"answer": "x"}),
    ]  # fmt: skip
    assert {answer.status_code for answer in tries} == {404}

    # Not even next to one of his own.
    mine = ready(client, {"course": "Web", "link": "https://github.com/ali/salon-booking"})
    assert client.get(f"/api/vivas/{mine['id']}/alike").json() == []
    where = {"path": "reservations.py", "start": 27, "their_path": "backend/booking.py", "their_start": 23}
    assert client.get(f"/api/vivas/{mine['id']}/alike/{viva['id']}", params=where).status_code == 404

    assert log_in(client, SARA) == 204
    assert {row["id"] for row in client.get("/api/vivas").json()} == {viva["id"], other["id"]}
    assert client.get(url).json()["questions"][0]["mark"] is None


def test_logging_out_ends_it_on_the_server_too(client: TestClient) -> None:
    client.post("/api/account", json=SARA)
    old = client.cookies.get("codeviva")
    assert client.delete("/api/session").status_code == 204
    client.cookies.clear()
    client.cookies.set("codeviva", old or "")
    assert client.get("/api/vivas").status_code == 401


def test_guessing_passwords_takes_too_long(client: TestClient) -> None:
    client.post("/api/account", json=SARA)
    wrong = {**SARA, "password": "wrong horse"}
    assert [log_in(client, wrong) for _ in range(9)] == [401] * 8 + [429]
    assert log_in(client, SARA) == 429, "the right one has to wait as well, or it would be a way to tell"


def test_a_session_does_not_last_for_ever(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(accounts, "DAYS", -1)
    client.post("/api/account", json=SARA)
    assert client.get("/api/vivas").status_code == 401


def test_a_forgotten_password_is_replaced(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CODEVIVA_DATABASE", str(tmp_path / "test.db"))
    client.post("/api/account", json=SARA)
    password = new_password(["sara@uni.example"])
    assert about(client)["teacher"] is None  # whoever was logged in is not any more
    assert log_in(client, SARA) == 401
    assert log_in(client, {**SARA, "password": password}) == 204
    with pytest.raises(SystemExit, match="no account"):
        new_password(["nobody@uni.example"])


def test_only_hashes_are_stored(client: TestClient, tmp_path: Path) -> None:
    client.post("/api/account", json=SARA)
    token = (client.cookies.get("codeviva") or "").encode()
    stored = b"".join(path.read_bytes() for path in tmp_path.glob("test.db*"))
    assert token and token not in stored
    assert b"correct horse" not in stored
    first, second = hash_password("correct horse"), hash_password("correct horse")
    assert first != second
    assert password_fits("correct horse", first) and not password_fits("correct hors", first)


def test_the_first_teacher_takes_over_what_was_there(tmp_path: Path) -> None:
    with server(tmp_path) as client:
        viva = ready(client)
    with server(tmp_path, base_url="https://uni.example", host="0.0.0.0", invitation="let-me-in") as client:
        client.post("/api/account", json=SARA)
        assert [row["id"] for row in client.get("/api/vivas").json()] == [viva["id"]]
        client.cookies.clear()
        client.post("/api/account", json=ALI)
        assert client.get("/api/vivas").json() == []


def test_on_a_teachers_own_computer_nobody_else_is_answered(tmp_path: Path) -> None:
    """A website could point its own address at 127.0.0.1, and ask for the marks."""
    with server(tmp_path) as client:
        assert about(client)["accounts"] is False
        assert client.get("/api/vivas").json() == []
        assert client.get("/api/vivas", headers={"host": "127.0.0.1:8000"}).status_code == 200
        refused = client.get("/api/vivas", headers={"host": "evil.example"})
        assert refused.status_code == 403
        assert "CODEVIVA_HOST" in refused.json()["detail"]


def test_another_website_cannot_change_anything(client: TestClient) -> None:
    client.post("/api/account", json=SARA)
    client.post("/api/classes/sample")
    for row in client.get("/api/vivas").json():
        wait_for(client, row["id"])
    refused = client.post("/api/classes/sample", headers={"sec-fetch-site": "cross-site"})
    assert refused.status_code == 403
    assert len(client.get("/api/vivas").json()) == 8


def test_the_page_only_loads_what_is_its_own(client: TestClient) -> None:
    policy = client.get("/").headers["content-security-policy"]
    assert "default-src 'self'" in policy and "frame-ancestors 'none'" in policy


def test_an_invitation_is_made_up_if_none_is_set(tmp_path: Path) -> None:
    store = Store(tmp_path / "test.db")
    first, second = accounts.Accounts(store), accounts.Accounts(store)
    assert len(first.invitation) >= 8 and first.invitation != second.invitation
