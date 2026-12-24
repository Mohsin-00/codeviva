"""Machine learning: how the data is split, and what the model gets to see too early."""

from __future__ import annotations

import re
from collections.abc import Iterator

from ..code.model import Unit, line, text
from ..code.syntax import named_arguments
from ..project import Project
from .base import STRETCH, WARM_UP, WHAT_IF, WHY, Draft, Finding, at, probe, spot

_LEARNS_FROM_DATA = re.compile(
    r"(scaler|standard|minmax|robust|normali[sz]|vectori[sz]|tfidf|count_?vec|pca|imputer|selector|poly|transformer|preprocess)",
    re.IGNORECASE,
)


@probe("split", "Data the model has not seen", WHY, WARM_UP, 9, on="python")
def split(unit: Unit, project: Project) -> Iterator[Finding]:
    for call in unit.calls:
        if call.name != "train_test_split":
            continue
        given = {name: text(value) for name, value in named_arguments(call.node).items()}
        share = given.get("test_size", "")
        kept = (
            f"{float(share) * 100:g}% of the data" if re.fullmatch(r"0?\.\d+", share) else "part of the data"
        )
        yield Finding(
            unit,
            at(call.node),
            Draft(
                f"{spot(unit, call.node)} keeps back {kept} with `train_test_split`. Suppose you had measured the "
                "accuracy on the training rows instead. What would that number have told you?",
                (
                    "Almost nothing. The model has seen those rows with their answers, so the score is too good.",
                    "What counts is how it does with data it has never seen.",
                    *(
                        [
                            f"`random_state={given['random_state']}` makes the split the same in every run. The number "
                            "itself means nothing."
                        ]
                        if "random_state" in given
                        else [
                            "Without `random_state` the split is different in every run, and so is the score."
                        ]
                    ),
                ),
                "How far apart are your two scores, and what does that tell you?",
                "Says that it is always done that way.",
            ),
        )
        return


@probe("leak", "What the model sees too early", WHAT_IF, STRETCH, 11, on="python")
def leak(unit: Unit, project: Project) -> Iterator[Finding]:
    """Scaling or counting words over all of the data, and splitting it only after that."""
    divide = next((call for call in unit.calls if call.name == "train_test_split"), None)
    if divide is None:
        return
    for call in unit.calls:
        if call.name != "fit_transform" or call.line >= divide.line:
            continue
        made = re.search(rf"\b{re.escape(call.receiver)}\s*=\s*(\w+)\(", unit.source)
        kind = made.group(1) if made else call.receiver
        if "label" in kind.lower() or not _LEARNS_FROM_DATA.search(kind):
            continue
        yield Finding(
            unit,
            at(call.node, divide.node),
            Draft(
                f"You call `{call.shown}` on line {call.line}, and split the data after that, on line "
                f"{line(divide.node)}. What does the test data give away to the model that way?",
                (
                    f"`{call.receiver}` has learned from all rows, so also from those it is tested on later.",
                    "The score can look better than it would be with really new data.",
                    "Split first. Then `fit_transform` on the training part, and only `transform` on the test part.",
                ),
                "Why is it only `transform` for the test data?",
                "Says that the order makes no difference, because the labels were not used.",
            ),
        )
        return
