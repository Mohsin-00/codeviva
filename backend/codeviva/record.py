"""`python -m codeviva.record 3 7` puts the vivas 3 and 7 into the demo. The server has to be running.

The demo is the same React app with these vivas in it, in one file that needs no server. Build it
with `npm run build:demo`. Everything in it can be read by whoever opens it, so only record what
the student agrees to.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from .settings import ROOT, Settings

RECORDING = ROOT / "frontend" / "src" / "demo" / "recorded.json"
_MOST_LINES = 3000  # of a larger project, only the files with questions are recorded
_MOST_SPARE = 80

Ask = Callable[[str], Any]


def record(viva_ids: list[int], ask: Ask, into: Path = RECORDING) -> int:
    """Write down what the server says about these vivas. `ask` gets an address and gives the answer."""
    listed = {viva["id"]: viva for viva in ask("/vivas")}
    recorded = []
    for viva_id in viva_ids:
        if listed.get(viva_id, {}).get("status") != "ready":
            raise SystemExit(f"There is no viva {viva_id} that is ready.")
        recorded.append(_one(viva_id, listed[viva_id], set(viva_ids), ask))
    # One line for each viva keeps the changes readable in Git.
    lines = ",\n".join(json.dumps(viva, ensure_ascii=False, separators=(",", ":")) for viva in recorded)
    into.write_text(f"[\n{lines}\n]\n", encoding="utf-8")
    return len(recorded)


def _one(viva_id: int, listed: dict[str, Any], known: set[int], ask: Ask) -> dict[str, Any]:
    viva = ask(f"/vivas/{viva_id}")
    spare = ask(f"/vivas/{viva_id}/spare")
    atlas = ask(f"/vivas/{viva_id}/map")
    used = {q["code"]["path"] for q in [*viva["questions"], *spare[: viva["minutes"]]] if q["code"]}
    paths = [file["path"] for file in atlas["files"]]
    if sum(tile["lines"] for tile in atlas["tiles"]) > _MOST_LINES:
        paths = [path for path in paths if path in used]
        spare = [q for q in spare if q["code"] and q["code"]["path"] in used][:_MOST_SPARE]
    for question in viva["questions"]:
        if question["code"]:
            del question["code"]["rows"]  # they are in the files

    alike = [other for other in ask(f"/vivas/{viva_id}/alike") if other["viva"] in known]
    for other in alike:
        for pair in other["pairs"]:
            mine, theirs = pair["mine"], pair["theirs"]
            where = {"path": mine["path"], "start": mine["start"]}
            where |= {"their_path": theirs["path"], "their_start": theirs["start"]}
            pair["side_by_side"] = ask(f"/vivas/{viva_id}/alike/{other['viva']}?{urlencode(where)}")
    return {
        "listed": listed,
        "viva": viva,
        "spare": spare,
        "map": atlas,
        "files": {path: ask(f"/vivas/{viva_id}/file?{urlencode({'path': path})}")["rows"] for path in paths},
        "alike": alike,
    }


def _ask_the_server(address: str) -> Any:
    try:
        with urlopen(
            f"http://localhost:{Settings.from_environment().port}/api{address}", timeout=60
        ) as answer:
            return json.load(answer)
    except HTTPError as error:
        raise SystemExit(f"The server refused: {json.load(error)['detail']}") from None
    except URLError:
        raise SystemExit("CodeViva is not running. Start it in another window first.") from None


if __name__ == "__main__":
    wanted = [int(argument) for argument in sys.argv[1:] if argument.isdecimal()]
    if not wanted:
        raise SystemExit(__doc__)
    print(f"{record(wanted, _ask_the_server)} vivas recorded in {RECORDING}")
