"""C3D format parser.

Z is up by convention.  Units come from ``POINT:UNITS`` (mm if it is absent
or unknown, with a note).  Samples the file marks as invalid (negative
residual) are missing (NaN).
"""

from __future__ import annotations

from pathlib import Path

import c3d
import numpy as np

from .base_parser import BaseMoCapParser
from .import_settings import SOURCE_ASSUMED, UNITS_TO_M, RawData


class _Reader(c3d.Reader):
    """``c3d.Reader`` that accepts a harmless analog-rate mismatch.

    A C3D file states the number of analog samples per marker frame twice: in
    its header, and as ANALOG:RATE / POINT:RATE.  The library refuses a file
    where they differ, even one without analog channels (many files of the CMU
    database: header 1, parameters 600 / 120), where neither value affects what
    is read.  With analog channels the value sets where each frame's markers
    start, so such a file is still refused.
    """

    def _check_metadata(self):
        stated = self._header.analog_per_frame
        expected = self.analog_rate / self.point_rate if self.point_rate else 0
        if stated != expected:
            if self.analog_used:
                raise ValueError(
                    f"the file is inconsistent: its header gives {stated} analog "
                    f"samples per marker frame, its parameters {expected:g} "
                    f"(ANALOG:RATE {self.analog_rate:g} Hz / POINT:RATE "
                    f"{self.point_rate:g} Hz), and it has {self.analog_used} analog "
                    "channel(s), so the marker data can't be located reliably. "
                    "Export the file again from the capture software."
                )
            self._header.analog_per_frame = expected    # in memory only
        super()._check_metadata()                       # the library's other checks


def _marker_names(reader: c3d.Reader, n_markers: int) -> list[str]:
    """One name per trajectory.

    A parameter holds at most 255 labels, so further ones are in
    ``POINT:LABELS2``, ``LABELS3``, ... (a Vicon convention that c3d.org
    documents).  The lists are joined in that order, however long each one is,
    up to the first number that is missing.  ``POINT:USED`` decides how many
    trajectories there are: extra labels are dropped, and a trajectory without
    a label (or with a blank one) is named ``unnamed_<index>``, counted from 0.
    """
    names: list[str] = []
    number = 1
    while len(names) < n_markers:
        key = "POINT:LABELS" if number == 1 else f"POINT:LABELS{number}"
        param = reader.get(key)
        if param is None:
            break
        names += [str(s).strip() for s in np.ravel(param.string_array)]
        number += 1
    names = names[:n_markers] + [""] * (n_markers - len(names))
    return [name or f"unnamed_{i}" for i, name in enumerate(names)]


def _point_units(reader: c3d.Reader) -> str | None:
    param = reader.get("POINT:UNITS")
    if param is None:
        return None
    try:
        text = param.string_value.strip().lower()
    except Exception:
        return None
    return text if text in UNITS_TO_M else None


class C3DParser(BaseMoCapParser):
    """Read C3D files (Z up; units from ``POINT:UNITS``; gaps from negative residuals)."""

    supported_extensions = ["c3d"]
    format_name = "C3D"

    def read(self, filepath: Path) -> RawData:
        with open(filepath, "rb") as f:
            try:
                reader = _Reader(f)
            except ValueError as exc:
                raise ValueError(f"Cannot read {filepath.name}: {exc}") from None
            except Exception as exc:        # struct errors, failed checks, ...
                raise ValueError(f"Cannot read {filepath.name}: not a readable C3D "
                                 f"file ({type(exc).__name__}: {exc})") from None
            frame_rate = float(reader.header.frame_rate)
            units = _point_units(reader)
            frames = []
            for _, points, _ in reader.read_frames():
                # points: (n_markers, 5) - x, y, z, residual, camera mask;
                # a negative residual marks a sample that wasn't recorded
                xyz = points[:, :3].astype(np.float64)
                xyz[points[:, 3] < 0] = np.nan
                frames.append(xyz)
            names = _marker_names(reader, frames[0].shape[0] if frames else 0)

        if not frames:
            raise ValueError(f"{filepath.name} contains no frames")
        notes = []
        if units is None:
            notes.append(f"{filepath.name}: POINT:UNITS is missing or unknown; mm assumed.")
        return RawData(
            format="C3D", positions=np.array(frames), marker_names=names,
            frame_rate=frame_rate, units=units, vertical_axis="Z",
            default_units="mm", default_units_source=SOURCE_ASSUMED, notes=notes,
        )
