"""A viva should not be ten questions about one function."""

from __future__ import annotations

from collections import Counter

import pytest

from codeviva.errors import Problem
from codeviva.pick import by_person, in_order, pick
from codeviva.probes import find_all
from codeviva.project import Project
from codeviva.repo import History

from .helpers import project_of, sample_project


@pytest.fixture(scope="module")
def project() -> Project:
    return sample_project()


def test_the_choice_is_varied(project: Project) -> None:
    chosen = pick(find_all(project), project, 10)
    assert len(chosen) == 10
    assert len({f.kind for f in chosen}) == 10
    assert max(Counter(f.unit.path for f in chosen).values()) <= 3
    assert len({f.style for f in chosen}) >= 4
    assert {f.unit.lang.family for f in chosen} == {"python", "javascript"}


def test_what_matters_most_in_the_sample_is_found(project: Project) -> None:
    kinds = {f.kind for f in pick(find_all(project), project, 12)}
    # Two patients who book one slot, a timer that never stops, and the way from the page to the server.
    assert {"check_then_save", "effect_left_running", "to_the_server"} <= kinds


def test_the_same_repository_gives_the_same_questions(project: Project) -> None:
    first, second = (pick(find_all(project), project, 8) for _ in range(2))
    assert [f.draft for f in first] == [f.draft for f in second]


def test_the_easy_ones_come_first(project: Project) -> None:
    levels = [f.level for f in in_order(pick(find_all(project), project, 10))]
    assert levels == sorted(levels)


def test_a_group_member_is_asked_about_their_own_files(project: Project) -> None:
    history = History(
        people=[("Ali Raza", 0.6), ("Sara Khan", 0.4)],
        by_file={
            "backend/booking.py": Counter({"Sara Khan": 90}),
            "backend/auth.py": Counter({"Ali Raza": 80, "Sara Khan": 5}),
        },
    )
    findings = by_person(find_all(project), history, "sara")
    assert {f.unit.path for f in findings} == {"backend/booking.py"}
    with pytest.raises(Problem, match="Ali Raza, Sara Khan"):
        by_person(find_all(project), history, "Bilal")


def test_a_small_project_gives_fewer_questions() -> None:
    project = project_of({"a.py": "def f(n):\n    if n > 3:\n        return 1\n"})
    assert 1 <= len(pick(find_all(project), project, 10)) < 10
