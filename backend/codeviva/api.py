"""What the page can ask the server.

Every function here begins with the teacher who is asking. A viva of somebody else does not exist
for them.
"""

# Without `from __future__ import annotations`: FastAPI has to see the types that are made below.

import csv
import io
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, StringConstraints

from .accounts import DAYS, Accounts
from .alike import Comparison, side_by_side
from .archive import Archive
from .assist import Assistant
from .card import area_of, own_card, place_for, topic_of
from .errors import Problem
from .prepare import Preparer
from .repo import read_link
from .samples import CLASS, COURSE
from .settings import Settings
from .store import Store

COOKIE = "codeviva"

Name = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]
SomeName = Annotated[Name, StringConstraints(min_length=1)]
Link = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
Minutes = Literal[10, 15, 20, 30]
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]


class Student(BaseModel):
    student: SomeName
    link: Link
    roll: Name = ""
    author: Name = ""  # in a group project: only this person's code


class NewViva(Student):
    minutes: Minutes = 10
    course: Name = ""


class NewClass(BaseModel):
    course: SomeName
    minutes: Minutes = 10
    students: Annotated[list[Student], Field(min_length=1, max_length=200)]


class Details(BaseModel):
    student: SomeName | None = None
    roll: Name | None = None
    course: Name | None = None


class Member(BaseModel):
    name: SomeName


class Marking(BaseModel):
    mark: Literal[0, 1, 2] | None = None
    note: str = Field(default="", max_length=2000)
    ticks: Annotated[list[Literal[0, 1, 2]], Field(max_length=12)] = []
    answer: Text = ""
    seconds: Annotated[int, Field(ge=0, le=36_000)] = 0


class MoreQuestions(BaseModel):
    """One of three: a spare question, any function on the map, or the teacher's own words."""

    spare: int | None = None
    tile: int | None = None
    question: Annotated[Text, StringConstraints(max_length=600)] = ""
    good_answer: Annotated[list[Text], Field(max_length=8)] = []


class Answer(BaseModel):
    answer: Annotated[Text, StringConstraints(min_length=1)]


class SignUp(BaseModel):
    name: SomeName
    email: Name
    password: Annotated[str, StringConstraints(max_length=200)]
    invitation: Name


class LogIn(BaseModel):
    email: Name
    password: Annotated[str, StringConstraints(max_length=200)]


@dataclass
class Services:
    """Everything that the functions below need."""

    settings: Settings
    store: Store
    accounts: Accounts
    archive: Archive
    assistant: Assistant
    preparer: Preparer
    workers: ThreadPoolExecutor


def make_api(on: Services) -> APIRouter:
    api = APIRouter(prefix="/api")
    store = on.store

    def teacher_of(request: Request) -> int | None:
        """The number of the teacher who is asking, or None where there are no accounts."""
        if not on.settings.accounts:
            return None
        teacher = on.accounts.teacher(request.cookies.get(COOKIE, ""))
        if teacher is None:
            raise HTTPException(401, "Please log in.")
        return int(teacher["id"])

    Teacher = Annotated[int | None, Depends(teacher_of)]

    def own(viva_id: int, teacher: Teacher) -> int:
        """The number of a viva, if it belongs to the teacher."""
        if not store.owns(viva_id, teacher):
            raise HTTPException(404, "This viva does not exist. It may have been deleted.")
        return viva_id

    Own = Annotated[int, Depends(own)]

    def whole(viva_id: int) -> dict[str, Any]:
        viva = store.viva(viva_id)
        if viva is None:
            raise HTTPException(404, "This viva does not exist. It may have been deleted.")
        for question in viva["questions"]:
            question["area"] = area_of(question["kind"])
            code = question["code"]
            if code is not None and "rows" not in code:
                code["rows"] = on.archive.rows(viva_id, code["path"], code["runs"])
        viva["has_map"] = store.has_reading(viva_id)
        viva["members"] = members_without(viva)
        return viva

    def members_without(viva: dict[str, Any]) -> list[str]:
        """Who else has written this project, and has no viva about it yet."""
        people = viva["report"].get("history", {}).get("people", [])
        wrote = [name for name, share in people if share >= 0.05]
        if len(wrote) < 2:
            return []
        have_one = store.examined(viva["id"])
        return [name for name in wrote if name.lower() not in have_one]

    def card_of(viva_id: int, question_id: int) -> dict[str, Any]:
        question = store.question(viva_id, question_id)
        if question is None:
            raise HTTPException(404, "This question is not part of the viva.")
        return question

    # ------------------------------------------------------------ accounts

    @api.get("/about")
    def about(request: Request) -> dict[str, Any]:
        """What the page has to know first: who is there, and where the code is sent."""
        teacher = None
        if on.settings.accounts:
            teacher = on.accounts.teacher(request.cookies.get(COOKIE, ""))
        return {
            "model": on.settings.model,
            "accounts": on.settings.accounts,
            "teacher": {"name": teacher["name"], "email": teacher["email"]} if teacher else None,
        }

    def let_in(token: str, request: Request, response: Response) -> None:
        response.set_cookie(
            COOKIE,
            token,
            max_age=DAYS * 24 * 3600,
            httponly=True,  # no script on the page can read it
            samesite="lax",  # and no other website can use it
            secure=request.url.scheme == "https",
        )

    def address(request: Request) -> str:
        return request.client.host if request.client else ""

    @api.post("/account", status_code=204)
    def sign_up(new: SignUp, request: Request, response: Response) -> None:
        token = on.accounts.sign_up(new.name, new.email, new.password, new.invitation, address(request))
        let_in(token, request, response)

    @api.post("/session", status_code=204)
    def log_in(who: LogIn, request: Request, response: Response) -> None:
        let_in(on.accounts.log_in(who.email, who.password, address(request)), request, response)

    @api.delete("/session", status_code=204)
    def log_out(request: Request, response: Response) -> None:
        on.accounts.log_out(request.cookies.get(COOKIE, ""))
        response.delete_cookie(COOKIE)

    # ------------------------------------------------------------ vivas

    def begin(new: Student, minutes: int, course: str, teacher: int | None) -> int:
        repo = read_link(new.link).label
        return store.add_viva(
            new.student,
            repo,
            new.link,
            minutes,
            author=new.author,
            course=course,
            roll=new.roll,
            teacher=teacher,
        )

    @api.get("/vivas")
    def list_vivas(teacher: Teacher) -> list[dict[str, Any]]:
        vivas = store.vivas(teacher)
        for viva in vivas:
            for question in viva["questions"]:
                question |= {"area": area_of(question["kind"]), "topic": topic_of(question["kind"])}
        return vivas

    @api.post("/vivas", status_code=202)
    def add_viva(new: NewViva, teacher: Teacher) -> dict[str, Any]:
        viva_id = begin(new, new.minutes, new.course, teacher)
        on.workers.submit(on.preparer.run, viva_id)
        return whole(viva_id)

    @api.post("/classes", status_code=202)
    def add_class(new: NewClass, teacher: Teacher) -> dict[str, int]:
        """A whole class at once. If one link is wrong, nothing is begun."""
        for line, student in enumerate(new.students, start=1):
            try:
                read_link(student.link)
            except Problem as problem:
                raise Problem(f"Line {line}, {student.student}: {problem}") from None
        started = [begin(student, new.minutes, new.course, teacher) for student in new.students]
        for viva_id in started:
            on.workers.submit(on.preparer.run, viva_id)
        return {"started": len(started)}

    @api.post("/classes/sample", status_code=202)
    def add_sample_class(teacher: Teacher) -> dict[str, Any]:
        """Eight made-up students, to see how it works without having a repository at hand."""
        for sample in reversed(CLASS):  # the newest is shown first
            viva_id = store.add_viva(
                sample.student, sample.repo, sample.link, 20,
                author=sample.author, course=COURSE, roll=sample.roll, teacher=teacher,
            )  # fmt: skip
            on.workers.submit(on.preparer.run, viva_id)
        return {"course": COURSE}

    @api.get("/vivas/{viva_id}")
    def get_viva(viva_id: Own) -> dict[str, Any]:
        return whole(viva_id)

    @api.patch("/vivas/{viva_id}")
    def change_details(viva_id: Own, details: Details) -> dict[str, Any]:
        store.describe(viva_id, details.model_dump(exclude_none=True))
        return whole(viva_id)

    @api.delete("/vivas/{viva_id}", status_code=204)
    def delete_viva(viva_id: Own) -> None:
        store.delete(viva_id)
        on.archive.forget(viva_id)

    @api.post("/vivas/{viva_id}/retry", status_code=202)
    def retry(viva_id: Own) -> dict[str, Any]:
        if whole(viva_id)["status"] != "failed":
            raise HTTPException(409, "Only a viva that failed can be tried again.")
        store.restart(viva_id)
        on.archive.forget(viva_id)
        on.workers.submit(on.preparer.run, viva_id)
        return whole(viva_id)

    @api.post("/vivas/{viva_id}/members", status_code=202)
    def add_member(viva_id: Own, member: Member, teacher: Teacher) -> dict[str, Any]:
        """The same project once more, with questions about the code of somebody else in the group."""
        viva = whole(viva_id)
        if member.name not in viva["members"]:
            raise HTTPException(
                409, f"{member.name} has a viva already, or has not written any of this code."
            )
        new_id = store.add_viva(
            member.name, viva["repo"], viva["link"], viva["minutes"],
            author=member.name, course=viva["course"], teacher=teacher,
        )  # fmt: skip
        on.workers.submit(on.preparer.run, new_id)
        return whole(viva_id)

    # ------------------------------------------------------------ the code

    @api.get("/vivas/{viva_id}/map")
    def get_map(viva_id: Own) -> dict[str, Any]:
        atlas = store.atlas(viva_id)
        if atlas is None:
            raise HTTPException(404, "There is no map, because this viva was made with an older version.")
        return atlas

    @api.get("/vivas/{viva_id}/file")
    def get_file(viva_id: Own, path: str) -> dict[str, Any]:
        """A whole file, with its colours. Secrets are masked, as everywhere."""
        return {"path": path, "rows": on.archive.rows(viva_id, path)}

    @api.get("/vivas/{viva_id}/alike")
    def get_alike(viva_id: Own, teacher: Teacher) -> list[dict[str, Any]]:
        """Which functions are in the projects of other students of the class, too."""
        return Comparison(store.prints(teacher, whole(viva_id)["course"])).of(viva_id)

    @api.get("/alike")
    def get_class_alike(teacher: Teacher, course: str = "") -> dict[int, list[dict[str, Any]]]:
        """The same for a whole class: who has code in common with whom."""
        return Comparison(store.prints(teacher, course)).overview()

    @api.get("/vivas/{viva_id}/alike/{other_id}")
    def get_side_by_side(
        viva_id: Own,
        other_id: int,
        teacher: Teacher,
        path: str,
        start: int,
        their_path: str,
        their_start: int,
    ) -> dict[str, Any]:
        """Two functions next to each other."""
        own(other_id, teacher)
        my_project, their_project = on.archive.project(viva_id), on.archive.project(other_id)
        mine, theirs = my_project.unit_at(path, start), their_project.unit_at(their_path, their_start)
        if mine is None or theirs is None:
            raise HTTPException(404, "One of the two functions is not there.")
        return {
            **side_by_side(mine, my_project, theirs, their_project),
            "my_rows": on.archive.rows(viva_id, path, [[mine.start, mine.end]]),
            "their_rows": on.archive.rows(other_id, their_path, [[theirs.start, theirs.end]]),
        }

    # ------------------------------------------------------------ questions

    @api.get("/vivas/{viva_id}/spare")
    def spare_questions(viva_id: Own) -> list[dict[str, Any]]:
        """Everything else that could be asked. The lines of code are left out, because there are so many."""
        found = []
        for question in store.spare(viva_id):
            code = question["code"]
            if code is not None:
                code = {name: value for name, value in code.items() if name != "rows"}
            found.append({**question, "area": area_of(question["kind"]), "code": code})
        return found

    @api.post("/vivas/{viva_id}/questions", status_code=201)
    def add_question(viva_id: Own, more: MoreQuestions, teacher: Teacher, request: Request) -> dict[str, Any]:
        asked = whole(viva_id)["questions"]
        if len(asked) >= 40:
            raise HTTPException(409, "Forty questions are enough for one viva.")
        if more.spare is not None:
            question_id = more.spare
            card = card_of(viva_id, question_id)
        else:
            if more.tile is not None:
                card = on.assistant.ask_about(viva_id, more.tile)
            elif more.question:
                who = on.accounts.teacher(request.cookies.get(COOKIE, "")) if teacher else None
                points = [point for point in more.good_answer if point]
                card = own_card(more.question, points, who["name"] if who else "")
            else:
                raise HTTPException(422, "Please type a question.")
            question_id = store.add_question(viva_id, card)
        if not store.put_in(viva_id, question_id, place_for(card, asked)):
            raise HTTPException(409, "This question is already in the viva.")
        return whole(viva_id)

    @api.patch("/vivas/{viva_id}/questions/{question_id}")
    def mark(viva_id: Own, question_id: int, marking: Marking) -> dict[str, Any]:
        """Only what is sent is changed, so a note does not take the mark away."""
        if not store.mark(viva_id, question_id, marking.model_dump(exclude_unset=True)):
            raise HTTPException(404, "This question is not part of the viva.")
        return whole(viva_id)

    @api.delete("/vivas/{viva_id}/questions/{question_id}")
    def take_out(viva_id: Own, question_id: int) -> dict[str, Any]:
        if not store.take_out(viva_id, question_id):
            raise HTTPException(404, "This question is not part of the viva.")
        return whole(viva_id)

    @api.post("/vivas/{viva_id}/questions/{question_id}/swap")
    def swap(viva_id: Own, question_id: int) -> dict[str, Any]:
        if store.swap(viva_id, question_id) is None:
            raise HTTPException(409, "There are no other questions left for this repository.")
        return whole(viva_id)

    @api.post("/vivas/{viva_id}/questions/{question_id}/reword")
    def reword(viva_id: Own, question_id: int) -> dict[str, Any]:
        """Let the model say it better."""
        card = card_of(viva_id, question_id)
        store.rewrite(question_id, on.assistant.reword(viva_id, card))
        return whole(viva_id)

    @api.post("/vivas/{viva_id}/questions/{question_id}/hear")
    def hear(viva_id: Own, question_id: int, answer: Answer) -> dict[str, Any]:
        """Compare what the student said with the answer guide. The teacher gives the mark."""
        card = card_of(viva_id, question_id)
        store.mark(viva_id, question_id, {"answer": answer.answer})
        heard = on.assistant.hear(viva_id, card, answer.answer)
        ticks = [point["said"] for point in heard["points"]]
        store.mark(viva_id, question_id, {"heard": heard, "ticks": ticks})
        return whole(viva_id)

    # ------------------------------------------------------------ marks

    @api.get("/marks.csv")
    def marks(teacher: Teacher, course: str | None = None) -> Response:
        """One line for each student, to paste into the mark sheet."""
        out = io.StringIO()
        sheet = csv.writer(out)
        sheet.writerow(
            ["Student", "Roll number", "Class", "Repository", "Date", "Questions", "Marked", "Points", "Out of",
             "Percent", "Minutes"]
        )  # fmt: skip
        for viva in reversed(store.vivas(teacher, course)):
            given = [q["mark"] for q in viva["questions"] if q["mark"] is not None]
            if not given:
                continue
            points, most = sum(given), 2 * len(given)
            minutes = round(sum(q["seconds"] for q in viva["questions"]) / 60)
            who = (_harmless(viva[name]) for name in ("student", "roll", "course"))
            sheet.writerow(
                [*who, viva["repo"], viva["created_at"][:10], len(viva["questions"]), len(given), points, most,
                 round(100 * points / most), minutes]
            )  # fmt: skip
        # The mark at the beginning makes Excel read names with accents correctly.
        return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8")

    return api


def _harmless(value: str) -> str:
    """A name that begins with `=` would be run as a formula by a spreadsheet."""
    return f"'{value}" if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value
