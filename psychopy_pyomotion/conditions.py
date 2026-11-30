"""Work out which MoCap files a Builder experiment will use.

When *MoCap data* is ``$column`` and set every repeat, the files come from
the *column* of the conditions file of the Loop(s) around the Routine.  The
component reads them at code-generation time and passes them to the runtime
as the preload list, so every file is loaded (and validated) at Begin
Experiment.

Pure helpers here; the component supplies the loop data (see
``BiologicalMotionComponent._preload_files``).
"""

from __future__ import annotations

import re
from typing import Iterable, Mapping

_BARE_VARIABLE = re.compile(r"^\s*\$\s*([A-Za-z_]\w*)\s*$")


def variable_name(code) -> str | None:
    """``"$trial_file"`` → ``"trial_file"``; None for anything that isn't a
    bare variable (an expression can't be traced back to a column)."""
    match = _BARE_VARIABLE.match(str(code))
    return match.group(1) if match else None


def column_values(rows: Iterable[Mapping], column: str) -> list[str]:
    """Distinct, non-empty values of *column* in *rows*, in first-seen order."""
    seen: dict[str, None] = {}
    for row in rows:
        value = row.get(column) if hasattr(row, "get") else None
        if value is None:
            continue
        text = str(value).strip()
        if text and text.lower() not in ("nan", "none"):
            seen.setdefault(text, None)
    return list(seen)
