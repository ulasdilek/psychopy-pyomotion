"""Marker selection: pick markers by label (name) or by index.

A selection is a comma-separated list; each item is either a marker name
(label) or a 0-based index into the file's marker list, e.g.
``"liu:RSHO, 3, 7"``.  A name takes precedence over an index, so a marker
that is literally called ``"3"`` is still found by its name.
"""

from __future__ import annotations

from typing import Sequence


def split_selection(text) -> list[str]:
    """Items of a selection string (stripped, empty items dropped)."""
    return [item.strip() for item in str(text).split(",") if item.strip()]


def as_selection(value) -> str:
    """A selection as text, from the forms a conditions file gives: a string,
    one index, or a list of names / indices (an empty cell = all markers)."""
    if value is None or (isinstance(value, float) and value != value):  # NaN
        return ""
    if isinstance(value, (list, tuple)):
        return ", ".join(as_selection(v) for v in value)
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = str(value).strip()
    return "" if text == "None" else text


def match_selection(text, marker_names: Sequence[str]) -> tuple[list[int], list[str]]:
    """``(indices, missing)``: the selected markers the data has (in the order
    given, without repeats) and the items that are neither a marker name nor a
    valid 0-based index."""
    names = list(marker_names)
    indices: list[int] = []
    missing: list[str] = []
    for item in split_selection(text):
        if item in names:
            index = names.index(item)
        elif item.isascii() and item.isdigit() and int(item) < len(names):
            index = int(item)
        else:
            missing.append(item)
            continue
        if index not in indices:
            indices.append(index)
    return indices, missing


def resolve_selection(text, marker_names: Sequence[str]) -> list[int]:
    """Like :func:`match_selection`, but every item must be in the data.

    Raises ``ValueError`` listing every missing item together with the
    available ``index: name`` pairs.
    """
    indices, missing = match_selection(text, marker_names)
    if missing:
        names = list(marker_names)
        listing = ", ".join(f"{i}: {n}" for i, n in enumerate(names))
        raise ValueError(
            f"markers not found in data: {missing}. Use a marker name or an index "
            f"from 0 to {len(names) - 1}. Available (index: name): {listing}"
        )
    return indices
