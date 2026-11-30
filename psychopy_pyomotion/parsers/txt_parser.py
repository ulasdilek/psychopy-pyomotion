"""BioMotion toolbox data3d (``.txt``), for compatibility with the MATLAB
BioMotion toolbox (van Boxtel & Lu).  In PyoMotion, ``.txt`` means this format
and nothing else (V3 SRS AD-19).

The toolbox writes it with ``BioMotion.SaveData3D`` (MATLAB ``save -ASCII`` of
``JointsInfo'``) and reads it with ``load(file)'``: a whitespace-separated
number matrix with **one column per marker and three rows per frame** (x, y,
z of frame 1, then x, y, z of frame 2, ...).  y is vertical, as in PyoMotion
(the toolbox swaps Y and Z when it converts a C3D file).  The file states no
marker names, units or frame rate: markers are named ``J1`` ... ``Jn`` after
the toolbox's 1-based joint numbers, and units (mm) and frame rate (120 Hz) are
assumed, with notes, unless set in the component.  ``NaN`` is a missing sample.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .base_parser import BaseMoCapParser
from .import_settings import SOURCE_ASSUMED, RawData

FORMAT = "BioMotion toolbox data3d"


class Data3DParser(BaseMoCapParser):
    """Read the BioMotion toolbox's data3d text files (``.txt``; mm and 120 Hz assumed)."""

    supported_extensions = ["txt"]
    format_name = FORMAT

    def read(self, filepath: Path) -> RawData:
        name = filepath.name
        rows, width = [], None
        with open(filepath, encoding="utf-8-sig", errors="replace") as f:
            for number, line in enumerate(f, start=1):
                fields = line.split()
                if not fields:
                    continue
                if not rows and fields[0].upper() == "HIERARCHY":
                    raise ValueError(
                        f"{name} is a BVH file. In PyoMotion, .txt means the "
                        "BioMotion toolbox's data3d format only; rename the file "
                        "to .bvh.")
                try:
                    values = [float(v) for v in fields]
                except ValueError:
                    bad = next(v for v in fields if not _is_number(v))
                    raise ValueError(
                        f"{name}, line {number}: '{bad}' is not a number. In PyoMotion, "
                        ".txt means the BioMotion toolbox's data3d format: a number "
                        "matrix with one column per marker and three rows (x, y, z) "
                        "per frame.") from None
                if width is None:
                    width = len(values)
                elif len(values) != width:
                    raise ValueError(f"{name}, line {number}: {len(values)} numbers, "
                                     f"expected {width} (one per marker)")
                rows.append(values)
        if not rows:
            raise ValueError(f"{name} contains no numbers (BioMotion data3d expected)")
        if len(rows) % 3:
            raise ValueError(
                f"{name}: {len(rows)} rows of numbers; BioMotion data3d has three rows "
                "(x, y, z) per frame, so the count must be a multiple of 3")
        matrix = np.array(rows, dtype=np.float64)                  # (3 * frames, markers)
        positions = matrix.reshape(-1, 3, width).transpose(0, 2, 1)
        return RawData(
            format=FORMAT, positions=positions,
            marker_names=[f"J{i + 1}" for i in range(width)],
            default_units="mm", default_units_source=SOURCE_ASSUMED,
            default_axis="Y",
        )


def _is_number(text: str) -> bool:
    try:
        float(text)
    except ValueError:
        return False
    return True
