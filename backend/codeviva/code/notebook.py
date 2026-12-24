"""Jupyter notebooks, read as one Python file.

Most machine learning projects live in a notebook. It is JSON on disk, so its code cells are
put one below the other, each under a marker with the number of the cell.
"""

from __future__ import annotations

import json


def notebook_source(raw: str) -> str:
    """The code of a notebook, or nothing if it is not in Python."""
    try:
        book = json.loads(raw)
        cells = book["cells"]
    except (ValueError, KeyError, TypeError):
        return ""
    language = book.get("metadata", {}).get("kernelspec", {}).get("language", "python")
    if language.lower() != "python":
        return ""
    rows: list[str] = []
    for number, cell in enumerate(cells, start=1):
        if cell.get("cell_type") != "code":
            continue
        source = cell.get("source", "")
        lines = ("".join(source) if isinstance(source, list) else source).rstrip().split("\n")
        if lines and lines[0].startswith("%%") or not any(row.strip() for row in lines):
            continue  # a cell in another language, such as %%bash
        rows.append(f"# %% cell {number}")
        # `!pip install` and `%matplotlib inline` are not Python.
        rows += [f"# {row}" if row.lstrip().startswith(("!", "%")) else row for row in lines]
        rows.append("")
    return "\n".join(rows)
