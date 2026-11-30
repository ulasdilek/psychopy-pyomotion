"""From what a file states to PyoMotion's coordinates (V3 SRS AD-18, AD-20).

Parsers return :class:`RawData`: positions as stored in the file, plus the
units, vertical axis and frame rate the file states (``None`` where it states
nothing) and the format's defaults.  :func:`finalize` resolves each value from,
in order, the component's :class:`ImportSettings`, the file, and the format's
default, converts the positions to metres with Y up, and records where every
value came from in :class:`ImportInfo`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

FROM_FILE = "from file"
UNITS_TO_M = {"mm": 0.001, "cm": 0.01, "m": 1.0, "in": 0.0254}
FILE_UNITS = (FROM_FILE, "mm", "cm", "m", "in")
VERTICAL_AXES = (FROM_FILE, "Y", "Z")
DEFAULT_FRAME_RATE = 120.0

# Where a value came from
SOURCE_FILE = "file"            # stated in the file
SOURCE_SETTINGS = "settings"    # the component's import settings
SOURCE_FORMAT = "format"        # the format's fixed convention (no note)
SOURCE_ASSUMED = "assumed"      # a guess, with a note


def _empty(value) -> bool:
    return value is None or str(value).strip() in ("", "None", FROM_FILE)


@dataclass(frozen=True)
class ImportSettings:
    """The component's *File units*, *Vertical axis* and *Frame rate* (None =
    from the file)."""

    units: str | None = None
    vertical_axis: str | None = None
    frame_rate: float | None = None

    @classmethod
    def make(cls, units=None, vertical_axis=None, frame_rate=None) -> "ImportSettings":
        u = None if _empty(units) else str(units).strip().lower()
        if u is not None and u not in UNITS_TO_M:
            raise ValueError(f"file units must be one of {FILE_UNITS}, got {units!r}")
        a = None if _empty(vertical_axis) else str(vertical_axis).strip().upper()
        if a is not None and a not in ("Y", "Z"):
            raise ValueError(f"vertical axis must be one of {VERTICAL_AXES}, got {vertical_axis!r}")
        r = None
        if not _empty(frame_rate):
            try:
                r = float(frame_rate)
            except (TypeError, ValueError):
                r = float("nan")
            if not np.isfinite(r) or r <= 0:
                raise ValueError(f"frame rate must be a number greater than 0, got {frame_rate!r}")
        return cls(u, a, r)


@dataclass
class ImportInfo:
    """How a file was read: the values used and where each came from."""

    format: str = ""
    units: str = "m"
    units_source: str = SOURCE_FORMAT
    vertical_axis: str = "Y"
    axis_source: str = SOURCE_FORMAT
    frame_rate_source: str = SOURCE_FILE
    notes: list[str] = field(default_factory=list)      # assumptions and other notes


@dataclass
class RawData:
    """A file's contents before conversion (positions in its own units/axes)."""

    format: str                         # e.g. "C3D", "BioMotion data3d"
    positions: np.ndarray               # (n_frames, n_markers, 3), NaN = missing
    marker_names: list[str]
    frame_rate: float | None = None     # stated by the file
    units: str | None = None            # stated by the file (mm, cm, m, in)
    vertical_axis: str | None = None    # stated by the file (Y or Z)
    default_units: str = "m"
    default_units_source: str = SOURCE_FORMAT
    default_axis: str = "Y"
    default_axis_source: str = SOURCE_FORMAT
    rate_required: bool = False         # refuse a file without a rate (unless set)
    notes: list[str] = field(default_factory=list)


def finalize(raw: RawData, settings: ImportSettings | None, name: str):
    """Convert *raw* to :class:`MoCapData` (metres, Y up) with import info."""
    from .base_parser import MoCapData

    settings = settings or ImportSettings()
    info = ImportInfo(format=raw.format, notes=list(raw.notes))

    if settings.units:
        info.units, info.units_source = settings.units, SOURCE_SETTINGS
    elif raw.units:
        info.units, info.units_source = raw.units, SOURCE_FILE
    else:
        info.units, info.units_source = raw.default_units, raw.default_units_source
        if info.units_source == SOURCE_ASSUMED:
            info.notes.append(f"{name} states no units; {info.units} assumed.")

    if settings.vertical_axis:
        info.vertical_axis, info.axis_source = settings.vertical_axis, SOURCE_SETTINGS
    elif raw.vertical_axis:
        info.vertical_axis, info.axis_source = raw.vertical_axis, SOURCE_FILE
    else:
        info.vertical_axis, info.axis_source = raw.default_axis, raw.default_axis_source
        if info.axis_source == SOURCE_ASSUMED:
            info.notes.append(f"{name} states no vertical axis; {info.vertical_axis} up assumed.")

    if settings.frame_rate:
        rate, info.frame_rate_source = settings.frame_rate, SOURCE_SETTINGS
    elif raw.frame_rate and np.isfinite(raw.frame_rate) and raw.frame_rate > 0:
        rate, info.frame_rate_source = float(raw.frame_rate), SOURCE_FILE
    elif raw.rate_required:
        raise ValueError(f"{name} states no frame rate; set Frame rate in the component")
    else:
        rate, info.frame_rate_source = DEFAULT_FRAME_RATE, SOURCE_ASSUMED
        info.notes.append(f"{name} states no frame rate; {DEFAULT_FRAME_RATE:g} Hz assumed.")

    frames = np.asarray(raw.positions, dtype=np.float64) * UNITS_TO_M[info.units]
    frames[np.isnan(frames).any(axis=2)] = np.nan      # a sample is missing as a whole
    if info.vertical_axis == "Z":
        # Z up -> Y up by swapping Y and Z, as the BioMotion toolbox does
        # (this mirrors depth; V3 SRS AD-22)
        frames = frames[:, :, [0, 2, 1]]
    return MoCapData(frames=frames, marker_names=_unique_names(raw.marker_names, name, info),
                     frame_rate=float(rate), info=info)


def _unique_names(names, file_name: str, info: ImportInfo) -> list[str]:
    """Every marker gets a non-empty, unique name: blanks become
    ``unnamed_<index>``, repeats get ``#2``, ``#3``, ... (with a note)."""
    out, seen, repeated = [], {}, []
    for i, raw in enumerate(names):
        name = str(raw).strip() or f"unnamed_{i}"
        if name in seen:
            seen[name] += 1
            repeated.append(name)
            candidate = f"{name}#{seen[name]}"
            while candidate in seen:
                seen[name] += 1
                candidate = f"{name}#{seen[name]}"
            name = candidate
        seen.setdefault(name, 1)
        out.append(name)
    if repeated:
        info.notes.append(f"{file_name}: repeated marker names ({', '.join(dict.fromkeys(repeated))}); "
                          "the later ones are called name#2, name#3, ...")
    return out
