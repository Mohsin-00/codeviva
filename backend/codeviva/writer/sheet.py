"""From findings to finished questions, with a language model if there is one.

Whatever goes wrong with the model, the teacher gets a full set of questions: each finding
already carries a plain one that was made by rule.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from dataclasses import dataclass, field

from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import Runnable

from ..probes.base import Finding
from ..project import Project
from .check import problems, too_much_alike
from .prompts import PROMPT, QuestionSheet, WrittenQuestion, describe_project, describe_target

log = logging.getLogger(__name__)

BY_RULE = "rules"
_AT_ONCE = 3  # calls that may run at the same time


@dataclass(frozen=True)
class Question:
    finding: Finding
    question: str
    good_answer: list[str]
    follow_up: str
    weak_answer: str
    written_by: str = BY_RULE

    @classmethod
    def plain(cls, finding: Finding) -> Question:
        """The question that the probe has made itself."""
        draft = finding.draft
        return cls(finding, draft.question, list(draft.good_answer), draft.follow_up, draft.weak_answer)


@dataclass
class Sheet:
    questions: list[Question]
    notes: list[str] = field(default_factory=list)  # for the teacher, if something was not as planned


def write(
    findings: list[Finding],
    project: Project,
    name: str,
    model: BaseChatModel | None = None,
    model_name: str = "",
    per_call: int = 4,
) -> Sheet:
    """One question for each finding, in the same order."""
    if model is None or not findings:
        return Sheet([Question.plain(finding) for finding in findings])

    chain = PROMPT | model.with_structured_output(QuestionSheet)
    about = describe_project(project, name)
    good, bad, failure = _ask(chain, about, list(enumerate(findings)), project, per_call)
    if bad and failure is None:
        again = [(number, findings[number]) for number in bad]
        better, _, failure = _ask(chain, about, again, project, per_call, bad)
        good |= better

    questions: list[Question] = []
    for number, finding in enumerate(findings):
        written = good.get(number)
        if written is None or any(too_much_alike(written.question, q.question) for q in questions):
            questions.append(Question.plain(finding))
        else:
            questions.append(_from_model(finding, written, model_name))
    return Sheet(questions, _notes(questions, failure, model_name))


def _ask(
    chain: Runnable,
    about: str,
    targets: list[tuple[int, Finding]],
    project: Project,
    per_call: int,
    reasons: dict[int, list[str]] | None = None,
) -> tuple[dict[int, WrittenQuestion], dict[int, list[str]], Exception | None]:
    """The questions that passed the check, the reasons why others did not, and what went wrong."""
    batches = list(_batches(targets, per_call))
    inputs = [
        {
            "project": about,
            "targets": "\n\n".join(describe_target(number, finding) for number, finding in batch),
            "again": _complaint({n: reasons[n] for n, _ in batch}) if reasons else "",
        }
        for batch in batches
    ]
    good: dict[int, WrittenQuestion] = {}
    bad: dict[int, list[str]] = {}
    failure: Exception | None = None
    answers = chain.batch(inputs, config={"max_concurrency": _AT_ONCE}, return_exceptions=True)
    for batch, answer in zip(batches, answers, strict=True):
        if isinstance(answer, Exception):
            log.warning("The model did not answer: %s", answer)
            failure = answer
            continue
        written = {question.target: question for question in answer.questions} if answer else {}
        for number, finding in batch:
            if number not in written:
                bad[number] = ["You left this target out."]
            elif wrong := problems(written[number], finding, project):
                bad[number] = wrong
                log.info("Question %d was refused: %s", number, " ".join(wrong))
            else:
                good[number] = written[number]
    return good, bad, failure


def _batches(targets: list[tuple[int, Finding]], size: int) -> Iterator[list[tuple[int, Finding]]]:
    for start in range(0, len(targets), size):
        yield targets[start : start + size]


def _complaint(reasons: dict[int, list[str]]) -> str:
    lines = [f"- Target {number}: {' '.join(why)}" for number, why in reasons.items()]
    return "\n\nYou have tried these before, and the questions were not right:\n" + "\n".join(lines)


def _from_model(finding: Finding, written: WrittenQuestion, model_name: str) -> Question:
    return Question(
        finding,
        written.question.strip(),
        [point.strip() for point in written.good_answer if point.strip()],
        written.follow_up.strip(),
        written.weak_answer.strip(),
        written_by=model_name,
    )


def _notes(questions: list[Question], failure: Exception | None, model_name: str) -> list[str]:
    by_rule = sum(question.written_by == BY_RULE for question in questions)
    if failure is not None:
        reason = str(failure).strip().split("\n")[0][:200] or type(failure).__name__
        return [
            f"{by_rule} of {len(questions)} questions are the plain ones, because {model_name} did not answer: {reason}"
        ]
    if by_rule:
        return [
            f"{by_rule} of {len(questions)} questions are the plain ones. What {model_name} wrote did not "
            "match the code, or was too close to another question."
        ]
    return []
