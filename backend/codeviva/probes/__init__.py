"""Finding what is worth asking about. See `base.py` for what a probe is."""

from __future__ import annotations

import logging

from ..code.model import Unit
from ..project import Project
from . import calls, database, errors, find, flow, learning, logins, machine, react, values, web  # noqa: F401  (they register themselves)
from .base import PROBES, Finding

log = logging.getLogger(__name__)


def find_all(project: Project) -> list[Finding]:
    """Everything in a project that could be asked about."""
    return find_in(project.units, project)


def find_in(units: list[Unit], project: Project) -> list[Finding]:
    """What there is to ask about these functions."""
    found: list[Finding] = []
    for probe in PROBES.values():
        for unit in units:
            try:
                found += probe.run(unit, project)
            except Exception:  # one odd file must not cost the teacher the other questions
                log.exception("The probe %s failed on %s", probe.kind, unit.id)
    return found
