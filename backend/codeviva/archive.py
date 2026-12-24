"""The code of a viva after its copy has been deleted.

What was read is kept, with the secrets masked. So a teacher can open any function during the
viva, and more questions can be made later, without asking GitHub again. By then, the student may
have changed the repository.
"""

from __future__ import annotations

from collections import Counter, OrderedDict
from collections.abc import Callable, Hashable
from threading import Lock
from typing import Any, Generic, TypeVar

from .code.languages import BY_KEY
from .code.listing import Line, paint
from .code.model import SourceFile
from .code.parse import parse
from .errors import Problem
from .project import Project, understand
from .repo import Source
from .store import Store

_LONGEST_FILE = 4000  # lines that are sent to the screen at once

K = TypeVar("K", bound=Hashable)
T = TypeVar("T")


def for_archive(project: Project) -> dict[str, Any]:
    """What has to be kept of a project to read it again later."""
    names = {unit.name for unit in project.units}
    return {
        "files": [[f.path, f.lang.key, f.source.decode("utf-8", "replace")] for f in project.files],
        "mentions": {name: count for name, count in project.mentions.items() if name in names},
    }


class Archive:
    def __init__(self, store: Store) -> None:
        self._store = store
        self._projects: _Recent[int, Project] = _Recent(4)
        self._files: _Recent[tuple[int, str], SourceFile] = _Recent(60)

    def forget(self, viva_id: int) -> None:
        """A viva that is deleted or read again. A new one can get the same number."""
        self._projects.drop(lambda number: number == viva_id)
        self._files.drop(lambda key: key[0] == viva_id)

    def project(self, viva_id: int) -> Project:
        """The whole project, as it was when the questions were made."""
        return self._projects.get(viva_id, lambda: self._read(viva_id))

    def _read(self, viva_id: int) -> Project:
        kept = self._code(viva_id)
        code = [(path, source.encode(), BY_KEY[lang]) for path, lang, source in kept["files"]]
        return understand(Source(code=code, mentions=Counter(kept["mentions"])))

    def file(self, viva_id: int, path: str) -> SourceFile:
        return self._files.get((viva_id, path), lambda: self._parse(viva_id, path))

    def _parse(self, viva_id: int, path: str) -> SourceFile:
        for own_path, lang, source in self._code(viva_id)["files"]:
            if own_path == path:
                return parse(path, source.encode(), BY_KEY[lang])
        raise Problem(f"There is no file {path} in this project.")

    def _code(self, viva_id: int) -> dict[str, Any]:
        kept = self._store.code(viva_id)
        if kept is None:
            raise Problem("The code of this viva was not kept, because it was made with an older version.")
        return kept

    def rows(
        self, viva_id: int, path: str, runs: list[list[int]] | None = None
    ) -> list[dict[str, int | Line]]:
        """Lines of a file with their colours: all of them, or only some runs with the gaps marked."""
        file = self.file(viva_id, path)
        found: list[dict[str, int | Line]] = []
        for index, (first, last) in enumerate(runs or [[1, min(len(file.lines), _LONGEST_FILE)]]):
            if index:
                found.append({"n": 0, "t": []})
            last = min(last, len(file.lines))
            found += [{"n": number, "t": row} for number, row in enumerate(paint(file, first, last), first)]
        return found


class _Recent(Generic[K, T]):
    """Keeps the few things that were used last, because reading a project again takes a moment."""

    def __init__(self, most: int) -> None:
        self._most = most
        self._kept: OrderedDict[K, T] = OrderedDict()
        self._lock = Lock()

    def get(self, key: K, make: Callable[[], T]) -> T:
        with self._lock:
            if key in self._kept:
                self._kept.move_to_end(key)
                return self._kept[key]
        made = make()  # outside of the lock, so that a large project does not hold up the others
        with self._lock:
            self._kept[key] = made
            while len(self._kept) > self._most:
                self._kept.popitem(last=False)
        return made

    def drop(self, belongs: Callable[[K], bool]) -> None:
        with self._lock:
            for key in [key for key in self._kept if belongs(key)]:
                del self._kept[key]
