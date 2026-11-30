"""TRC format parser (Motion Analysis / OpenSim "PathFileType 4").

Layout::

    PathFileType  4  (X/Y/Z)  name.trc
    DataRate  CameraRate  NumFrames  NumMarkers  Units  OrigDataRate  ...
    60.00     60.00       151        41          mm     60.00         ...
    Frame#  Time  Marker1        Marker2 ...
                  X1  Y1  Z1     X2  Y2  Z2 ...
    (blank line)
    1       0.000 x   y   z      x   y   z  ...

Tab-delimited in most exports; comma- and space-delimited files exist too.
The frame rate comes from ``DataRate`` and the units from ``Units``.  TRC
states no vertical axis: Y up is assumed (OpenSim's convention), with a note.
Empty fields and ``NaN`` are missing samples.  Header counts that disagree
with the data give a note; the data wins.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from .base_parser import BaseMoCapParser
from .import_settings import SOURCE_ASSUMED, UNITS_TO_M, RawData


def _SPACES(line: str) -> list[str]:
    return line.split()


def _splitter(first_line: str):
    if "\t" in first_line:
        return lambda line: line.rstrip("\r\n").split("\t")
    if "," in first_line:
        return lambda line: line.rstrip("\r\n").split(",")
    return _SPACES


def _number(text: str, where: str) -> float:
    text = text.strip()
    if text == "" or text.lower() in ("nan", "-nan", "na", "null"):
        return np.nan
    try:
        return float(text)
    except ValueError:
        raise ValueError(f"{where}: '{text}' is not a number") from None


class TRCParser(BaseMoCapParser):
    """Read TRC marker files (PathFileType 4; units and rate from the header; Y up assumed)."""

    supported_extensions = ["trc"]
    format_name = "TRC"

    def read(self, filepath: Path) -> RawData:
        name = filepath.name
        lines = filepath.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        if len(lines) < 5 or not lines[0].strip().lower().startswith("pathfiletype"):
            raise ValueError(f"{name}: not a TRC file (line 1 should start with "
                             "'PathFileType')")
        split = _splitter(lines[0])

        keys = [k.strip() for k in split(lines[1])]
        values = [v.strip() for v in split(lines[2])]
        header = {k.lower(): v for k, v in zip(keys, values) if k}

        names_row = split(lines[3])
        if not names_row or names_row[0].strip().lower() not in ("frame#", "frame"):
            raise ValueError(f"{name}, line 4: expected 'Frame#', 'Time' and the marker names")
        names = [n.strip() for n in names_row[2:] if n.strip()]
        if not names:
            raise ValueError(f"{name}, line 4: no marker names")
        n_markers = len(names)

        rows = []
        for number, line in enumerate(lines[5:], start=6):
            fields = split(line)
            if not any(f.strip() for f in fields):
                continue                          # blank (or only delimiters)
            where = f"{name}, line {number}"
            coords = fields[2:2 + 3 * n_markers]
            # with tabs or commas, missing trailing fields are empty samples;
            # space-delimited rows must be complete
            if len(coords) < 3 * n_markers and split is _SPACES:
                raise ValueError(f"{where}: {len(coords)} numbers, expected {3 * n_markers}")
            coords += [""] * (3 * n_markers - len(coords))
            rows.append([_number(f, where) for f in coords])
        if not rows:
            raise ValueError(f"{name} contains no frames")
        positions = np.array(rows, dtype=np.float64).reshape(len(rows), n_markers, 3)

        notes = []
        rate = _header_number(header, "datarate") or _header_number(header, "camerarate")
        units_text = header.get("units", "").strip().lower()
        units = units_text if units_text in UNITS_TO_M else None
        if units is None:
            notes.append(f"{name}: Units is missing or unknown ({units_text or 'empty'}); "
                         "mm assumed.")
        stated_frames = _header_number(header, "numframes")
        if stated_frames is not None and int(stated_frames) != len(rows):
            notes.append(f"{name}: the header says {int(stated_frames)} frames, the file "
                         f"has {len(rows)}; the file's data is used.")
        stated_markers = _header_number(header, "nummarkers")
        if stated_markers is not None and int(stated_markers) != n_markers:
            notes.append(f"{name}: the header says {int(stated_markers)} markers, the "
                         f"file names {n_markers}; the names are used.")

        return RawData(
            format="TRC", positions=positions, marker_names=names,
            frame_rate=rate, units=units,
            default_units="mm", default_units_source=SOURCE_ASSUMED,
            default_axis="Y", default_axis_source=SOURCE_ASSUMED, notes=notes,
        )


def _header_number(header: dict, key: str) -> float | None:
    try:
        value = float(re.sub(r"\s", "", header.get(key, "")))
    except ValueError:
        return None
    return value if np.isfinite(value) and value > 0 else None


def write_trc(path, names, frames, rate=120.0, units="m") -> Path:
    """Write a tab-delimited TRC file.  *frames* is (n_frames, n_markers, 3),
    Y up, in *units*; NaN is written as an empty field (a missing sample)."""
    frames = np.asarray(frames, dtype=float)
    n_frames, n_markers = frames.shape[:2]
    lines = [
        f"PathFileType\t4\t(X/Y/Z)\t{Path(path).name}",
        "DataRate\tCameraRate\tNumFrames\tNumMarkers\tUnits\tOrigDataRate\tOrigDataStartFrame\tOrigNumFrames",
        f"{rate}\t{rate}\t{n_frames}\t{n_markers}\t{units}\t{rate}\t1\t{n_frames}",
        "Frame#\tTime\t" + "\t\t\t".join(names),
        "\t\t" + "\t".join(f"{a}{i + 1}" for i in range(n_markers) for a in "XYZ"),
        "",
    ]
    for f in range(n_frames):
        cells = ["" if np.isnan(v) else repr(float(v)) for v in frames[f].reshape(-1)]
        lines.append("\t".join([str(f + 1), f"{f / rate:.6f}"] + cells))
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return Path(path)
