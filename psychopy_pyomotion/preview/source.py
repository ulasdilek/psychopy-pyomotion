"""Which MoCap data the preview shows (V2 SRS AD-13).

=========================================================  ===================
MoCap data field                                           preview source
=========================================================  ===================
constant path                                              that file
set every repeat, ``$column`` with **one** distinct file   that file
set every repeat, ``$column`` with **several** files       the selected file
an expression / code, or no column found                   placeholder walker
empty                                                      nothing
=========================================================  ===================
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from psychopy_pyomotion.conditions import column_values, variable_name
from psychopy_pyomotion.preview.values import Unresolved, evaluate

ASSETS = Path(__file__).resolve().parent.parent / "assets"
PLACEHOLDER_PATH = ASSETS / "placeholder_walker.trc"
PLACEHOLDER_CREDIT = (
    "Placeholder walker: CMU Graphics Lab Motion Capture Database "
    "(mocap.cs.cmu.edu), subject 7, trial 11; one gait cycle, 14 joints."
)

FILE, PLACEHOLDER, NONE = "file", "placeholder", "none"


@dataclass
class PreviewSource:
    kind: str                         # FILE, PLACEHOLDER or NONE
    path: str | None = None           # the file to draw (FILE / PLACEHOLDER)
    files: list[str] = field(default_factory=list)   # files the experiment uses
    column: str | None = None         # the conditions column, if any
    note: str = ""                    # why (shown in the panel)

    @property
    def is_placeholder(self) -> bool:
        return self.kind == PLACEHOLDER


def resolve_path(path: str, root: str | Path | None) -> str:
    p = Path(str(path).strip())
    if not p.is_absolute() and root is not None:
        p = Path(root) / p
    return str(p)


def choose_source(value, updates: str, rows: list[dict] | None,
                  root: str | Path | None = None,
                  selected: str | None = None) -> PreviewSource:
    """Decide the preview source from the *MoCap data* field.

    *rows* are the enclosing Loops' conditions (None when there is no Loop
    or they couldn't be read); *root* is the experiment folder.  With several
    files, *selected* is the one picked in the panel's file table; without a
    (valid) pick it is the first file that exists.
    """
    text = str(value if value is not None else "").strip()
    placeholder = str(PLACEHOLDER_PATH)
    if text in ("", "None"):
        return PreviewSource(NONE, note="No MoCap file is set.")

    if updates != "set every repeat":
        if text.startswith("$"):
            try:
                text = str(evaluate(text[1:]))
            except Unresolved:
                return PreviewSource(PLACEHOLDER, placeholder,
                                     note="The file is chosen by code.")
        path = resolve_path(text, root)
        return PreviewSource(FILE, path, files=[path])

    column = variable_name(text)
    if column is None:
        return PreviewSource(PLACEHOLDER, placeholder,
                             note="The file is chosen by an expression at run time.")
    files = [resolve_path(f, root) for f in column_values(rows or [], column)]
    if not files:
        where = "the Loop's conditions" if rows else "a Loop's conditions (no Loop found)"
        return PreviewSource(PLACEHOLDER, placeholder, column=column,
                             note=f"No '{column}' column in {where}.")
    if len(files) == 1:
        return PreviewSource(FILE, files[0], files=files, column=column)
    if selected not in files:
        selected = next((f for f in files if Path(f).is_file()), files[0])
    return PreviewSource(FILE, selected, files=files, column=column)


# ── The preview condition (which conditions row the preview shows) ───────────

def condition_loop(rows_by_loop: list[list[dict]], column: str | None = None) -> int | None:
    """The Loop whose rows the *Preview condition* selector steps through: the
    innermost one naming the files (*column*), else the innermost one with
    conditions."""
    with_rows = [i for i, rows in enumerate(rows_by_loop) if rows]
    naming = [i for i in with_rows if column and any(column in r for r in rows_by_loop[i])]
    return (naming or with_rows or [None])[-1]


def condition_values(rows_by_loop: list[list[dict]], loop: int | None, row: int) -> dict:
    """Conditions values of *row* (0-based) of *loop*, over the first row of
    every other Loop."""
    merged: dict = {}
    for rows in rows_by_loop:
        if rows:
            merged.update(rows[0])
    if loop is not None:
        merged.update(rows_by_loop[loop][row])
    return merged


def row_files(rows: list[dict], column: str | None,
              root: str | Path | None = None) -> list[str | None]:
    """The file each conditions row names (None if it names none)."""
    files = []
    for row in rows:
        value = str(row.get(column, "") if column else "").strip()
        files.append(resolve_path(value, root) if value not in ("", "None") else None)
    return files


def row_for_file(files: list[str | None], row: int, path: str | None) -> int:
    """The row to show when file *path* is selected: *row* if it uses the file,
    else the first row that does (*row* if none does)."""
    if 0 <= row < len(files) and files[row] == path:
        return row
    return next((i for i, f in enumerate(files) if f == path), row)


def nearest_allowed(allowed: list[int], wanted: int, current: int) -> int:
    """Where the selector lands when it may only show *allowed* rows: the next
    one in the direction of the step from *current* (else the last that way)."""
    if not allowed:
        return current
    if wanted in allowed:
        return wanted
    if wanted > current:
        return next((i for i in allowed if i > wanted), allowed[-1])
    return next((i for i in reversed(allowed) if i < wanted), allowed[0])
