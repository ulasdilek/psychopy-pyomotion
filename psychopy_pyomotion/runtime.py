"""Runtime stimulus class for PyoMotion point-light display.

This module is used by the *generated* experiment code (not by Builder
directly).  It manages frame-by-frame playback of parsed MoCap data,
applying transforms, scrambling, and rendering markers via PsychoPy's
visual primitives.

Kept separate from the Builder component to avoid requiring PsychoPy
at import time: PsychoPy is only imported lazily when the stimulus is
drawn, when an automatic size needs the window's geometry, or when an
error is logged.  This keeps the playback logic testable without it.

Units
-----
* MoCap data is stored in **metres** (see ``MoCapData``).
* ``units`` is any PsychoPy unit (``"pix"``, ``"deg"``, ``"height"``,
  ``"norm"``, ``"cm"``, ...); ``None`` uses the window's units.  Positions,
  ``position``, ``marker_size`` and the drawn markers are all in these units.
* ``scale`` is in *units per millimetre* of MoCap data (e.g. 0.05 px/mm, as
  in the MATLAB BioMotion toolbox).  Values may be negative: a negative
  component mirrors the figure along that axis (-1 on x flips left-right,
  on y upside down, on z front-back).  ``None`` fits the figure to
  ``auto_scale_fraction`` of the window height: ``auto_scale="all files"``
  (default) uses the tallest frame over every loaded file so that relative
  sizes between files are kept, ``"per file"`` fits each file's tallest frame.
  In this automatic mode ``scale_factor`` (default 1) multiplies the fitted
  scale; use a negative factor to mirror.
* Visual-degree units work (PsychoPy converts them through the monitor
  calibration) but a warning is logged at load, because their size depends
  on the monitor's width and viewing distance in Monitor Center.

Drawing
-------
``draw()`` draws immediately.  The generated Builder code uses
``setAutoDraw(True)`` instead, like PsychoPy's own visual components, so the
window draws the stimulus at flip time in Component order (``depth``): a
Component further down the Routine is drawn on top.
"""

from __future__ import annotations

import glob
import logging
import time
import warnings
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Sequence

import numpy as np

from psychopy_pyomotion.parsers import ImportSettings, MoCapData, parse_file, supported_extensions
from psychopy_pyomotion.utils.missing import (
    AT_POSITION, DONT_DRAW, INTERPOLATE, MISSING_MODES, figure_height, interpolate_gaps, nan_bounds,
)
from psychopy_pyomotion.utils.markers import as_selection, resolve_selection
from psychopy_pyomotion.utils.projection import transform_points, orthographic_project
from psychopy_pyomotion.utils.scramble import (
    spatial_scramble,
    spatial_scramble_in_area,
    temporal_scramble,
)
from psychopy_pyomotion.validation import DEGREE_UNITS, parse_marker_color_line

logger = logging.getLogger(__name__)

# MoCapData is stored in metres, but ``scale`` is expressed in output units
# per millimetre (e.g. 0.05 px/mm), matching the MATLAB BioMotion toolbox.
METRES_TO_MM = 1000.0

# Files above this size get an INFO message in the PsychoPy log while loading (NFR-04).
LARGE_FILE_BYTES = 50 * 1024 * 1024

# Defaults for automatic sizing (used when scale / marker_size are None).
DEFAULT_AUTO_SCALE_FRACTION = 0.5   # figure height = 50% of window height
DEFAULT_AUTO_MARKER_FRACTION = 0.01    # marker diameter = 1% of window height

MARKER_SHAPES = ("circle", "square", "cross")

# Where the figure sits relative to the origin (before scale / position):
#   none               – coordinates as recorded
#   center             – whole animation shifted so the centre of the selected
#                        markers' bounding box is at the origin (travel kept)
#   center, no travel  – additionally removes the figure's horizontal (x, z)
#                        travel every frame, i.e. it walks in place
ANCHORS = ("none", "center", "center, no travel")

# What an automatic scale (scale=None) is fitted to:
#   per file  - the active file's tallest frame (every file ends up equally tall)
#   all files - the tallest frame over all loaded files (relative sizes kept)
AUTO_SCALE_MODES = ("per file", "all files")

_SEED_MAX = 2**31 - 1


@dataclass
class _Dataset:
    """One loaded MoCap file with the selections applied to it."""

    path: str
    data: MoCapData                 # after frame_range; NaN = missing
    marker_indices: list[int]       # drawn markers (all, with per-condition selection)
    _interpolated: np.ndarray | None = None
    _heights: dict = field(default_factory=dict)

    def frames(self, missing: str) -> np.ndarray:
        """The positions the runtime uses: gaps filled for *interpolate*."""
        if missing != INTERPOLATE:
            return self.data.frames
        if self._interpolated is None:
            self._interpolated = interpolate_gaps(self.data.frames)
        return self._interpolated

    def height_mm(self, missing: str) -> float:
        """Tallest single-frame height of the drawn markers (mm), from
        recorded (and, for *interpolate*, interpolated) samples."""
        key = missing == INTERPOLATE
        if key not in self._heights:
            frames = self.frames(missing)[:, self.marker_indices, :]
            self._heights[key] = figure_height(frames) * METRES_TO_MM
        return self._heights[key]


def _is_empty(value) -> bool:
    """True for the 'not set' values Builder can generate (None, '', [], ())."""
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() in ("", "None")
    if isinstance(value, (list, tuple)) and len(value) == 0:
        return True
    return False


def _expand_paths(spec) -> list[str]:
    """Expand a preload spec into a list of file paths.

    *spec* is None/empty, a path, a glob pattern (``stim/*.c3d``), a folder
    (every supported MoCap file in it), or a sequence of any of these.
    """
    if _is_empty(spec):
        return []
    if isinstance(spec, (list, tuple)):
        out: list[str] = []
        for item in spec:
            out.extend(_expand_paths(item))
        return out
    text = str(spec).strip()
    if any(ch in text for ch in "*?["):
        return sorted(glob.glob(text))
    path = Path(text)
    if path.is_dir():
        exts = {f".{e}" for e in supported_extensions()}
        return sorted(str(f) for f in path.iterdir() if f.suffix.lower() in exts)
    return [text]


def _as_vec3(value, name: str) -> np.ndarray:
    """Accept a scalar or a 3-sequence and return a float (3,) array."""
    arr = np.asarray(value, dtype=np.float64).reshape(-1)
    if arr.size == 1:
        arr = np.repeat(arr, 3)
    if arr.size != 3:
        raise ValueError(f"{name} must be a number or 3 values, got {value!r}")
    return arr


def _log(level: str, message: str) -> None:
    """Log to the stdlib logger and, if PsychoPy is installed, its log too
    (so the message reaches the PsychoPy console / log file)."""
    getattr(logger, level)(message)
    try:
        from psychopy import logging as psychopy_logging
        getattr(psychopy_logging, level)(message)
    except ImportError:  # pragma: no cover - PsychoPy absent in tests
        pass


def _log_error(message: str) -> None:
    _log("error", message)


def window_height_in_units(win, units: str) -> float:
    """Height of *win* expressed in PsychoPy *units*."""
    # PsychoPy defines its 'pix' unit as win.size / (useRetina + 1): with Retina
    # mode on (the macOS default) one 'pix' is two framebuffer pixels, so the
    # window is win.size[1] / 2 'pix' tall.
    retina = 2.0 if getattr(win, "useRetina", False) else 1.0
    h_pix = float(win.size[1]) / retina
    if units == "pix":
        return h_pix
    if units == "height":
        return 1.0
    if units == "norm":
        return 2.0
    from psychopy.tools.monitorunittools import convertToPix

    pix_per_unit = abs(float(
        convertToPix(np.array([0.0, 1.0]), np.array([0.0, 0.0]), units, win)[1]
    ))
    if pix_per_unit == 0:
        raise ValueError(f"Cannot convert units {units!r} for this window/monitor")
    return h_pix / pix_per_unit


def _cross_mask(res: int = 64, bar: float = 0.3) -> np.ndarray:
    """Plus-shaped mask in PsychoPy's [-1, 1] convention (1 = opaque)."""
    coords = np.linspace(-1.0, 1.0, res)
    xx, yy = np.meshgrid(coords, coords)
    half = bar  # half-width of each bar in normalised coords
    inside = (np.abs(xx) <= half) | (np.abs(yy) <= half)
    return np.where(inside, 1.0, -1.0)


class PyoMotionStim:
    """Runtime point-light biological motion stimulus.

    Typical use (also what the generated Builder code does)::

        stim = PyoMotionStim(win, mocap_path="walk.c3d", units="pix", scale=0.05)
        stim.load()                 # Begin Experiment
        stim.begin_routine()        # Begin Routine
        while running:              # Each Frame
            stim.update(t)          # t = time in seconds (real time)
            stim.draw()
            win.flip()
    """

    def __init__(
        self,
        win,
        name: str = "biomotion",
        mocap_path: str | None = "",
        preload=None,
        frame_range: tuple[int, int | None] | None = None,
        # Layout
        units: str | None = None,
        anchor: str = "none",
        scale: float | Sequence[float] | None = None,
        scale_factor: float | Sequence[float] | None = None,
        auto_scale: str = "all files",
        auto_scale_fraction: float = DEFAULT_AUTO_SCALE_FRACTION,
        position: Sequence[float] = (0.0, 0.0, 0.0),
        rotation: Sequence[float] = (0.0, 0.0, 0.0),
        # Appearance
        marker_selection: str = "",
        per_condition_selection: bool = False,
        marker_color=(1.0, 1.0, 1.0),
        specific_marker_color: str = "",
        opacity: float = 1.0,
        marker_size: float | None = None,
        marker_shape: str = "circle",
        # Playback
        loop: bool = False,
        stop_with_routine: bool = True,
        speed: float = 1.0,
        spatial_scramble_amount: float = 0.0,
        scramble_area: Sequence[float] | None = None,
        temporal_scramble: bool = False,
        temporal_segments: int = 10,
        temporal_independent: bool = False,
        temporal_allow_unchanged: bool = False,
        noise_marker_count: int = 0,
        # Missing samples (V3 SRS AD-21)
        missing_data: str = DONT_DRAW,
        missing_position: Sequence[float] = (0.0, 0.0),
        # How files are read (V3 SRS AD-20): None = what each file states
        file_units: str | None = None,
        vertical_axis: str | None = None,
        frame_rate: float | None = None,
        # Drawing order with autoDraw (Builder: -position in the Routine)
        depth: float = 0.0,
        # How files are read (default: the parser registry).  The Builder
        # preview passes a cached reader so files are parsed only once.
        parser=None,
        # False silences the log messages (used by the Builder preview, which
        # rebuilds the stimulus on every change; errors are still raised).
        verbose: bool = True,
    ):
        self.win = win
        self.name = name
        self.depth = float(depth)
        self._parse = parse_file if parser is None else parser
        self.verbose = bool(verbose)
        self._autoDraw = False
        # Current file. May be empty if files are chosen per routine with
        # setMocapData(); ``preload`` (path, glob, folder or list) names
        # further files to load up front at Begin Experiment.
        self.mocap_path = "" if _is_empty(mocap_path) else str(mocap_path)
        self.preload = preload
        # (start, stop) frame indices, 0-based, stop exclusive (Python slice);
        # stop None = to the end.
        self.frame_range = frame_range

        if marker_shape not in MARKER_SHAPES:
            raise ValueError(
                f"PyoMotion '{name}': marker_shape must be one of {MARKER_SHAPES}, "
                f"got {marker_shape!r}"
            )

        self.anchor = "none"
        self.setAnchor(anchor)
        self.units = None if _is_empty(units) or units == "from exp settings" else units
        # None for any of the values below means "use the default" (the
        # generated Builder code passes None for params that are set every
        # repeat/frame; their real value arrives through the setters).
        def _or(value, default):
            return default if value is None else value

        if auto_scale not in AUTO_SCALE_MODES:
            raise ValueError(
                f"PyoMotion '{name}': auto_scale must be one of "
                f"{AUTO_SCALE_MODES}, got {auto_scale!r}"
            )
        self.auto_scale = auto_scale
        fraction = DEFAULT_AUTO_SCALE_FRACTION if _is_empty(auto_scale_fraction) else float(auto_scale_fraction)
        if not np.isfinite(fraction) or fraction <= 0:
            raise ValueError(
                f"PyoMotion '{name}': auto_scale_fraction must be greater than 0, "
                f"got {auto_scale_fraction!r}"
            )
        self.auto_scale_fraction = fraction
        self._scale_request = None  # None = auto
        self._scale_factor = np.ones(3)
        self.setScale(scale)
        self.setScaleFactor(scale_factor)
        self.position = tuple(_as_vec3(_or(position, (0.0, 0.0, 0.0)), "position"))
        self.rotation = tuple(_as_vec3(_or(rotation, (0.0, 0.0, 0.0)), "rotation"))

        self.marker_selection_str = as_selection(marker_selection)
        self.per_condition_selection = bool(per_condition_selection)
        self.marker_color = _or(marker_color, (1.0, 1.0, 1.0))
        self.specific_marker_color_str = specific_marker_color or ""
        self.opacity = float(_or(opacity, 1.0))
        self._marker_size_request = None if _is_empty(marker_size) else float(marker_size)
        self.marker_shape = marker_shape

        self.loop = bool(loop)
        self.stop_with_routine = bool(stop_with_routine)
        self.setSpeed(_or(speed, 1.0))
        self.spatial_scramble_amount = float(_or(spatial_scramble_amount, 0.0))
        self.setScrambleArea(scramble_area)
        self.setTemporalScramble(_or(temporal_scramble, False))
        self.setTemporalSegments(_or(temporal_segments, 10))
        self.setTemporalIndependent(_or(temporal_independent, False))
        self.setTemporalAllowUnchanged(_or(temporal_allow_unchanged, False))
        self._uneven_noted: set = set()    # (file, segments) already warned about
        self.noise_marker_count = int(_or(noise_marker_count, 0))
        self.setMissingData(_or(missing_data, DONT_DRAW))
        self.setMissingPosition(_or(missing_position, (0.0, 0.0)))
        try:
            self.import_settings = ImportSettings.make(file_units, vertical_axis, frame_rate)
        except ValueError as exc:
            raise ValueError(f"PyoMotion '{name}': {exc}") from None

        # Data / state
        self._datasets: dict[str, _Dataset] = {}
        self._pending_path: str | None = None
        self._data: MoCapData | None = None
        self._frames: np.ndarray | None = None  # current trial (after scramble)
        self._marker_indices: list[int] | None = None
        self._color_map: dict[str, tuple[float, float, float]] = {}
        self._active: _Dataset | None = None
        self._current_frame: float = 0.0
        self._finished: bool = False
        self._last_t: float | None = None
        self._rng: np.random.Generator | None = None
        self._trial_rng: np.random.Generator | None = None
        self.seed: int | None = None          # experiment-level seed
        self.trial_seed: int | None = None    # seed of the current routine
        # Drawing (created lazily on first draw)
        self._marker_array = None
        self._noise = None
        self._colors_dirty = True

        # PsychoPy status bookkeeping (managed by the generated code)
        self.status: int = 0  # NOT_STARTED
        self.tStart: float | None = None
        self.tStop: float | None = None

    def _say(self, level: str, message: str) -> None:
        if self.verbose:
            _log(level, message)

    def _warn(self, message: str, *args) -> None:
        if self.verbose:
            logger.warning(message, *args)

    # ── Loading ───────────────────────────────────────────────────────────────
    def load(self, seed: int | None = None) -> None:
        """Parse and load MoCap data into memory (called at Begin Experiment).

        Loads the initial file (if any) plus everything named by ``preload``,
        so later per-routine file changes cost nothing.

        Parameters
        ----------
        seed : int or None
            Seed for scrambling and noise markers.  If None, it is drawn from
            NumPy's global random state, so seeding that in the experiment
            (e.g. ``np.random.seed(n)`` in a Begin Experiment code component)
            makes the stimulus reproducible.  The seed used is stored in
            ``self.seed``.
        """
        self._load(seed)

    def _load(self, seed: int | None) -> None:
        self._parse_specific_colors()
        self._warn_degree_units()

        paths = ([self.mocap_path] if self.mocap_path else []) + _expand_paths(self.preload)
        started = time.perf_counter()
        for path in paths:
            self._ensure_loaded(path)
        if self._datasets:
            self._say(
                "info",
                f"PyoMotion '{self.name}': preloaded {len(self._datasets)} MoCap "
                f"file(s) in {(time.perf_counter() - started) * 1000:.0f} ms",
            )
        if self.mocap_path:
            self._activate(self.mocap_path)

        # Seeding
        if seed is None:
            seed = int(np.random.randint(0, _SEED_MAX))
        self.seed = int(seed)
        self._rng = np.random.default_rng(self.seed)

    def _warn_degree_units(self) -> None:
        """Visual degrees depend on the monitor calibration: say so."""
        units = self.units or getattr(self.win, "units", None)
        if units in DEGREE_UNITS:
            self._say(
                "warning",
                f"PyoMotion '{self.name}': spatial units are visual degrees "
                f"({units!r}{'' if self.units else ', from the window'}). Their "
                "size depends on the monitor's width and viewing distance in "
                "Monitor Center; check those, or use cm, pix or height.",
            )

    def _ensure_loaded(self, path: str) -> _Dataset:
        """Parse *path* (once) and apply frame range / marker selection."""
        key = str(path)
        if key in self._datasets:
            return self._datasets[key]
        try:
            ds = self._load_dataset(key)
        except Exception as exc:
            # Runtime errors must be visible in the PsychoPy log (FR-17)
            self._say('error', f"PyoMotion '{self.name}': failed to load {key!r}: {exc}")
            raise
        self._datasets[key] = ds
        return ds

    def _load_dataset(self, key: str) -> _Dataset:
        filepath = Path(key)
        file_size = filepath.stat().st_size if filepath.exists() else 0
        if file_size > LARGE_FILE_BYTES:
            self._say(
                "info",
                f"PyoMotion '{self.name}': loading large MoCap file "
                f"({file_size / (1024 * 1024):.1f} MB): {filepath}",
            )

        data = self._parse(filepath, self.import_settings)
        for note in data.info.notes:
            self._say("warning", f"PyoMotion '{self.name}': {note}")

        # Restrict playback to a frame range
        if self.frame_range is not None:
            start, stop = self.frame_range
            start = 0 if _is_empty(start) else int(start)
            stop = data.n_frames if _is_empty(stop) else int(stop)
            if not 0 <= start < stop <= data.n_frames:
                raise ValueError(
                    f"frame_range ({start}, {stop}) is outside the data "
                    f"(0, {data.n_frames})"
                )
            data = replace(data, frames=data.frames[start:stop])

        # Resolve marker selection: every selected marker must be in every
        # file.  Per condition, it is applied (and checked) at begin_routine
        # instead, and the scale comes from all markers, so that it doesn't
        # change with the selection.
        if self.marker_selection_str.strip() and not self.per_condition_selection:
            marker_indices = resolve_selection(
                self.marker_selection_str, data.marker_names
            )
        else:
            marker_indices = list(range(data.n_markers))

        for name in self._color_map:
            if name not in data.marker_names:
                self._warn(
                    "PyoMotion '%s': marker '%s' in specific marker color is not "
                    "in %s; using the global marker color.",
                    self.name, name, key,
                )

        # (the figure's height, for auto scale, is computed when needed)
        return _Dataset(key, data, marker_indices)

    def _activate(self, path: str) -> None:
        """Make the (loaded) file at *path* the one that plays."""
        ds = self._ensure_loaded(path)
        self.mocap_path = ds.path
        self._data = ds.data
        self._marker_indices = ds.marker_indices
        self._active = ds
        self._frames = ds.frames(self.missing_data)
        self._colors_dirty = True

    def _parse_specific_colors(self) -> None:
        self._color_map = {}
        if not self.specific_marker_color_str.strip():
            return
        for line in self.specific_marker_color_str.strip().splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                marker_name, rgb = parse_marker_color_line(line)
            except ValueError as exc:
                # The Builder dialog rejects these (FR-16); this is the
                # safety net for scripts that skip the dialog.
                self._warn(
                    "PyoMotion '%s': ignoring malformed marker color line "
                    "'%s': %s", self.name, line, exc,
                )
                continue
            self._color_map[marker_name] = rgb

    def _get_marker_names(self) -> list[str]:
        """Return the list of marker names being rendered."""
        if self._data is None:
            return []
        if self._marker_indices is None:
            return self._data.marker_names
        return [self._data.marker_names[i] for i in self._marker_indices]

    # ── Routine / playback ────────────────────────────────────────────────────
    def begin_routine(self) -> None:
        """Prepare a new routine (trial).

        Draws a new trial seed, re-applies scrambling for this trial and
        resets playback (unless ``stop_with_routine`` is False and the
        animation hasn't finished, in which case it resumes).
        """
        if self._rng is None:
            raise RuntimeError(f"PyoMotion '{self.name}': call load() first")

        # A file chosen with setMocapData() takes effect now
        if self._pending_path is not None:
            path, self._pending_path = self._pending_path, None
            if path not in self._datasets:
                self._say(
                    "warning",
                    f"PyoMotion '{self.name}': {path} was not preloaded; loading "
                    "it now may delay this routine."
                    + (
                        " Auto scale is 'all files', so the scale may also change "
                        "if this file is taller than the others."
                        if self.auto_scale == "all files" and self._scale_request is None
                        else ""
                    ),
                )
            self._activate(path)
        if self._data is None:
            raise RuntimeError(
                f"PyoMotion '{self.name}': no MoCap file set (give a file, or "
                "set it every repeat)"
            )

        if self.per_condition_selection:
            self._select_for_routine()

        self.trial_seed = int(self._rng.integers(0, _SEED_MAX))
        self._trial_rng = np.random.default_rng(self.trial_seed)

        frames = self._active.frames(self.missing_data)
        if self.spatial_scramble_amount > 0:
            if self.scramble_area is None:
                frames = spatial_scramble(frames, self.spatial_scramble_amount, self._trial_rng)
            else:
                frames = self._scramble_in_area(frames)
        if self.temporal_scramble:
            frames = self._scramble_in_time(frames)
        self._frames = self._apply_anchor(frames)

        if self.stop_with_routine or self._finished:
            self._current_frame = 0.0
            self._finished = False
        self._last_t = None

    def _select_for_routine(self) -> None:
        """Per-condition selection: every marker must be in the active file."""
        names = self._data.marker_names
        try:
            indices = (resolve_selection(self.marker_selection_str, names)
                       if self.marker_selection_str.strip() else list(range(len(names))))
            if not indices:
                raise ValueError("the marker selection names no markers")
        except ValueError as exc:
            self._say("error", f"PyoMotion '{self.name}': {self.mocap_path}: {exc}")
            raise ValueError(f"PyoMotion '{self.name}': {self.mocap_path}: {exc}") from None
        self._marker_indices = indices
        self._colors_dirty = True

    def _scramble_in_area(self, frames: np.ndarray) -> np.ndarray:
        """BioMotion-style scramble of the selected markers: each one starts
        at a random point in ``scramble_area`` (spatial units) centred on the
        figure's first-frame centre, keeping its own motion."""
        sel = self._marker_indices
        scale = np.abs(np.asarray(self.scale, dtype=np.float64))   # units per mm
        if np.any(scale == 0):
            raise ValueError(
                f"PyoMotion '{self.name}': scramble area needs a non-zero scale"
            )
        area = np.asarray(self.scramble_area, dtype=np.float64)
        area_m = np.empty(3)
        area_m[:2] = area[:2] / scale[:2] / METRES_TO_MM
        if len(area) == 3:
            area_m[2] = area[2] / scale[2] / METRES_TO_MM
        else:   # like BioMotion's default ScrambleDepth: the motion's own depth
            depth = frames[:, sel, 2]
            area_m[2] = np.nanmax(depth) - np.nanmin(depth)
        out = frames.copy()
        out[:, sel, :] = spatial_scramble_in_area(
            frames[:, sel, :], self.spatial_scramble_amount, area_m, self._trial_rng
        )
        return out

    def _scramble_in_time(self, frames: np.ndarray) -> np.ndarray:
        """Temporal scramble of the played frames, in ``temporal_segments``
        segments."""
        n, k = frames.shape[0], self.temporal_segments
        if not (float(k).is_integer() and 2 <= k <= n):
            raise ValueError(
                f"PyoMotion '{self.name}': temporal_segments must be a whole "
                f"number from 2 to {n} (the number of played frames), got {k}"
            )
        k = int(k)
        if n % k and (self.mocap_path, k) not in self._uneven_noted:
            self._uneven_noted.add((self.mocap_path, k))
            self._say(
                "warning",
                f"PyoMotion '{self.name}': {n} frames don't divide into {k} equal "
                f"time segments; some are one frame longer ({self.mocap_path})",
            )
        return temporal_scramble(
            frames, k, independent=self.temporal_independent,
            allow_unchanged=self.temporal_allow_unchanged, rng=self._trial_rng,
        )

    def _apply_anchor(self, frames: np.ndarray) -> np.ndarray:
        """Shift *frames* (metres) according to ``anchor`` (see ``ANCHORS``)."""
        if self.anchor == "none":
            return frames
        # Per-condition selections anchor on all markers, so the figure stays
        # put when the selection changes
        indices = slice(None) if self.per_condition_selection else self._marker_indices
        sel = frames[:, indices, :]
        lo, hi = nan_bounds(sel)                 # missing samples don't count
        centre = (lo + hi) / 2.0
        if self.anchor == "center":
            return frames - centre
        # "center, no travel": per-frame horizontal centroid, static vertical centre
        offset = np.zeros((frames.shape[0], 3))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)    # frames with no data
            centroid = np.nanmean(sel, axis=1)
        centroid = np.nan_to_num(centroid)
        offset[:, 0] = centroid[:, 0]
        offset[:, 2] = centroid[:, 2]
        offset[:, 1] = centre[1]
        return frames - offset[:, np.newaxis, :]

    def update(self, t: float) -> bool:
        """Advance playback to time *t* (seconds, any monotonic clock).

        Playback follows real elapsed time between calls, so dropped frames
        don't slow the animation down.  The first call after
        :meth:`begin_routine` shows the first frame.

        Returns True while playing, False once finished.
        """
        dt = 0.0 if self._last_t is None else max(0.0, t - self._last_t)
        self._last_t = t
        return self.advance_frame(dt)

    def advance_frame(self, dt: float) -> bool:
        """Advance playback by *dt* seconds.

        Returns
        -------
        bool
            True if the animation is still playing; False if finished.
        """
        if self._data is None or self._finished:
            return False

        frames_to_advance = dt * self._data.frame_rate * self.speed
        self._current_frame += frames_to_advance

        if self._current_frame >= self._data.n_frames:
            if self.loop:
                self._current_frame %= self._data.n_frames
            else:
                self._current_frame = self._data.n_frames - 1
                self._finished = True
                return False
        return True

    def seek(self, frame: float) -> None:
        """Show MoCap frame *frame* (0-based within the played range) next,
        as if playback had reached it.  Used by the Builder preview."""
        if self._data is None:
            raise RuntimeError(f"PyoMotion '{self.name}': no MoCap data loaded")
        self._current_frame = float(min(max(frame, 0), self._data.n_frames - 1))
        self._finished = False
        self._last_t = None

    @property
    def is_finished(self) -> bool:
        return self._finished

    # ── Geometry ──────────────────────────────────────────────────────────────
    @property
    def scale(self) -> tuple[float, float, float]:
        """Effective signed scale (units per mm): the explicit scale, or the
        automatic fit times ``scale_factor``.  Negative values mirror."""
        if self._scale_request is None:
            height_mm = self._auto_scale_height_mm()
            if self.win is None or height_mm is None:
                raise RuntimeError(
                    f"PyoMotion '{self.name}': automatic scale needs a window "
                    "and loaded data (or pass an explicit scale)"
                )
            height_units = window_height_in_units(self.win, self._units())
            s = self.auto_scale_fraction * height_units / max(height_mm, 1e-9)
            return tuple(s * self._scale_factor)
        return tuple(self._scale_request)

    def _auto_scale_height_mm(self) -> float | None:
        """The figure height (mm) that automatic scale fits to the window."""
        if self.auto_scale == "all files" and self._datasets:
            return max(ds.height_mm(self.missing_data) for ds in self._datasets.values())
        return None if self._active is None else self._active.height_mm(self.missing_data)

    @property
    def marker_size(self) -> float:
        """Marker diameter in the stimulus units (auto if not set)."""
        if self._marker_size_request is not None:
            return self._marker_size_request
        if self.win is None:
            raise RuntimeError(
                f"PyoMotion '{self.name}': automatic marker size needs a window"
            )
        return DEFAULT_AUTO_MARKER_FRACTION * window_height_in_units(self.win, self._units())

    def _units(self) -> str:
        if self.units is not None:
            return self.units
        return getattr(self.win, "units", None) or "norm"

    def _project(self, points_m: np.ndarray) -> np.ndarray:
        """Metres → millimetres, then scale/rotate/translate and project to 2D."""
        transformed = transform_points(
            points_m * METRES_TO_MM, self.scale, self.position, self.rotation
        )
        return orthographic_project(transformed)

    def get_frame_positions_2d(self) -> np.ndarray | None:
        """2D positions (stimulus units) of the selected markers, current frame.

        Returns None if finished or no data.
        """
        if self._frames is None or self._data is None or self._finished:
            return None

        frame_idx = int(self._current_frame) % self._data.n_frames
        points_3d = self._frames[frame_idx, self._marker_indices, :]
        positions = self._project(points_3d)          # NaN rows: missing
        if self.missing_data == AT_POSITION:
            positions[np.isnan(positions).any(axis=1)] = self.missing_position
        return positions

    def get_noise_positions_2d(self) -> np.ndarray | None:
        """Random noise marker positions within the selected markers' bounding box.

        Uses the trial's seeded generator, so noise is reproducible.
        Returns None if there are no noise markers or the animation finished.
        """
        if self.noise_marker_count <= 0 or self._frames is None or self._finished:
            return None

        mins, maxs = nan_bounds(self._frames[:, self._marker_indices, :])

        rng = self._trial_rng if self._trial_rng is not None else self._rng
        noise_3d = rng.uniform(mins, maxs, size=(self.noise_marker_count, 3))
        return self._project(noise_3d)

    # ── Setters (called by generated code for 'set every repeat/frame') ──────
    def setMocapData(self, value, log=None) -> None:
        """Choose the MoCap file for the next routine (applied in
        :meth:`begin_routine`).  Files named at load time (``mocap_path`` and
        ``preload``) switch instantly; others are loaded on demand."""
        if _is_empty(value):
            return
        self._pending_path = str(value)

    def setScale(self, value, log=None) -> None:
        """Set scale in units per mm (a number or 3 values; negative values
        mirror the figure along that axis).  Empty = automatic."""
        if _is_empty(value):
            self._scale_request = None
            return
        self._scale_request = _as_vec3(value, "scale")

    def setScaleFactor(self, value, log=None) -> None:
        """Multiplier on the automatic scale (number or 3 values, default 1;
        negative mirrors).  Ignored when an explicit scale is set."""
        self._scale_factor = (
            np.ones(3) if _is_empty(value) else _as_vec3(value, "scale factor")
        )

    def setAnchor(self, value, log=None) -> None:
        """Set the anchor (see ``ANCHORS``); takes effect at the next
        :meth:`begin_routine`.  The Builder dialog has no *set every repeat*
        for the anchor; call this from a Code component to change it per
        Routine (Begin Routine tab).  None/empty means ``"none"``."""
        value = "none" if _is_empty(value) else str(value).strip()
        if value not in ANCHORS:
            raise ValueError(
                f"PyoMotion '{self.name}': anchor must be one of {ANCHORS}, got {value!r}"
            )
        self.anchor = value

    def setStartingCoord(self, value, log=None) -> None:
        self.position = tuple(_as_vec3(value, "position"))

    def setRotationPRY(self, value, log=None) -> None:
        self.rotation = tuple(_as_vec3(value, "rotation"))

    def setOpacity(self, value, log=None) -> None:
        self.opacity = float(value)
        if self._marker_array is not None:
            self._marker_array.opacities = self.opacity
        if self._noise is not None:
            self._noise.opacities = self.opacity

    def setMarkerSize(self, value, log=None) -> None:
        self._marker_size_request = None if _is_empty(value) else float(value)
        if self._marker_array is not None:
            self._marker_array.sizes = self.marker_size
        if self._noise is not None:
            self._noise.sizes = self.marker_size

    def setMarkerColor(self, value, log=None) -> None:
        self.marker_color = value
        self._colors_dirty = True

    def setSpeed(self, value, log=None) -> None:
        """Playback speed multiplier; must be greater than 0."""
        speed = float(value)
        if not np.isfinite(speed) or speed <= 0:
            raise ValueError(
                f"PyoMotion '{self.name}': speed must be greater than 0, got {value!r}"
            )
        self.speed = speed

    def setSpatialScramble(self, value, log=None) -> None:
        """Takes effect at the next :meth:`begin_routine`."""
        self.spatial_scramble_amount = float(value)

    def setScrambleArea(self, value, log=None) -> None:
        """Box for spatial scrambling, ``[width, height]`` or ``[width,
        height, depth]`` in spatial units (all >= 0).  None/empty = the
        default scramble (offsets up to the motion's bounding box).  Takes
        effect at the next :meth:`begin_routine`."""
        if _is_empty(value):
            self.scramble_area = None
            return
        try:
            area = [float(v) for v in np.ravel(np.asarray(value, dtype=object))]
        except (TypeError, ValueError):
            area = []
        if len(area) not in (2, 3) or any(not np.isfinite(v) or v < 0 for v in area):
            raise ValueError(
                f"PyoMotion '{self.name}': scramble_area must be [width, height] "
                f"or [width, height, depth], all >= 0; got {value!r}"
            )
        self.scramble_area = tuple(area)

    def setTemporalScramble(self, value, log=None) -> None:
        """Switch temporal scramble on or off.  Like the other temporal
        setters, takes effect at the next :meth:`begin_routine`."""
        self.temporal_scramble = self._to_bool(value, "temporal_scramble")

    def setTemporalSegments(self, value, log=None) -> None:
        """Number of time segments (checked at :meth:`begin_routine`)."""
        try:
            self.temporal_segments = float(value)
        except (TypeError, ValueError):
            raise ValueError(
                f"PyoMotion '{self.name}': temporal_segments must be a whole "
                f"number, got {value!r}"
            ) from None
        if self.temporal_segments.is_integer():
            self.temporal_segments = int(self.temporal_segments)

    def setTemporalIndependent(self, value, log=None) -> None:
        """Whether each marker's segments are shuffled separately."""
        self.temporal_independent = self._to_bool(value, "temporal_independent")

    def setTemporalAllowUnchanged(self, value, log=None) -> None:
        """Whether a shuffle may leave the segments in their original order."""
        self.temporal_allow_unchanged = self._to_bool(value, "temporal_allow_unchanged")

    def _to_bool(self, value, what: str) -> bool:
        """True / False from a bool, 0 / 1 or the same as text (conditions
        files); ``bool("False")`` would be True."""
        text = str(value).strip().lower()
        if text in ("true", "1", "1.0"):
            return True
        if text in ("false", "0", "0.0", ""):
            return False
        raise ValueError(
            f"PyoMotion '{self.name}': {what} must be True or False, got {value!r}"
        )

    def setMarkerSelection(self, value, log=None) -> None:
        """Markers to draw from the next :meth:`begin_routine` (names and / or
        indices); needs ``per_condition_selection=True``."""
        if not self.per_condition_selection:
            raise ValueError(
                f"PyoMotion '{self.name}': changing the marker selection needs "
                "Per-condition marker selection (per_condition_selection=True)"
            )
        self.marker_selection_str = as_selection(value)

    def setMissingData(self, value, log=None) -> None:
        """How missing samples are shown: ``"don't draw"``, ``"interpolate"``
        or ``"draw at position"``.  Takes effect at the next
        :meth:`begin_routine`."""
        text = str(value).strip().lower()
        if text not in MISSING_MODES:
            raise ValueError(
                f"PyoMotion '{self.name}': missing_data must be one of "
                f"{MISSING_MODES}, got {value!r}"
            )
        self.missing_data = text

    def setMissingPosition(self, value, log=None) -> None:
        """Screen position [x, y] (spatial units) for missing samples with
        ``missing_data="draw at position"``."""
        try:
            pos = np.asarray(value, dtype=np.float64).reshape(-1)
        except (TypeError, ValueError):
            pos = np.array([])
        if pos.size != 2 or not np.all(np.isfinite(pos)):
            raise ValueError(
                f"PyoMotion '{self.name}': missing_position must be [x, y], got {value!r}"
            )
        self.missing_position = tuple(float(v) for v in pos)

    def setNoiseMarkerCount(self, value, log=None) -> None:
        self.noise_marker_count = int(value)

    # ── Drawing ───────────────────────────────────────────────────────────────
    @property
    def autoDraw(self) -> bool:
        """Drawn automatically by the window at every flip (see setAutoDraw)."""
        return self._autoDraw

    @autoDraw.setter
    def autoDraw(self, value) -> None:
        self.setAutoDraw(value)

    def setAutoDraw(self, value, log=None) -> None:
        """Add to (or remove from) the window's autoDraw list.

        Same ordering rule as PsychoPy's visual stimuli: stimuli with a higher
        ``depth`` are drawn first, so in Builder (depth = -position in the
        Routine) Components lower in the Routine are drawn on top.  The window
        calls :meth:`draw` at flip time.
        """
        value = bool(value)
        to_draw = getattr(self.win, "_toDraw", None)
        depths = getattr(self.win, "_toDrawDepths", None)
        if to_draw is None or depths is None:
            if value:
                raise RuntimeError(
                    f"PyoMotion '{self.name}': autoDraw needs a PsychoPy window"
                )
            self._autoDraw = False
            return
        self._autoDraw = value
        drawn = any(stim is self for stim in to_draw)
        if value == drawn:
            return
        if value:
            index = next((i for i, d in enumerate(depths) if d < self.depth), len(to_draw))
            to_draw.insert(index, self)
            depths.insert(index, self.depth)
        else:
            index = next(i for i, stim in enumerate(to_draw) if stim is self)
            del to_draw[index]
            del depths[index]

    def _rgb(self, color) -> np.ndarray:
        """Convert a colour (rgb triple or any PsychoPy colour) to rgb [-1, 1]."""
        if isinstance(color, (list, tuple, np.ndarray)) and len(color) == 3:
            try:
                return np.asarray(color, dtype=np.float64)
            except (TypeError, ValueError):
                pass
        from psychopy.colors import Color
        return np.asarray(Color(color, "rgb").rgb, dtype=np.float64)

    def _marker_colors(self) -> np.ndarray:
        base = self._rgb(self.marker_color)
        rows = [
            np.asarray(self._color_map[n], dtype=np.float64) if n in self._color_map else base
            for n in self._get_marker_names()
        ]
        return np.vstack(rows) if rows else np.zeros((0, 3))

    def _make_array(self, n: int):
        from psychopy import visual

        mask = {"circle": "circle", "square": None, "cross": _cross_mask()}[self.marker_shape]
        return visual.ElementArrayStim(
            self.win,
            units=self._units(),
            nElements=n,
            xys=np.zeros((n, 2)),
            sizes=self.marker_size,
            colors=self._rgb(self.marker_color),
            colorSpace="rgb",
            opacities=self.opacity,
            elementTex=None,
            elementMask=mask,
            texRes=128,
            interpolate=True,
            autoLog=False,
        )

    def draw(self) -> None:
        """Draw the current frame's markers (and noise markers) to the window."""
        positions = self.get_frame_positions_2d()
        if positions is None:
            return

        n = positions.shape[0]
        if self._marker_array is None or self._marker_array.nElements != n:
            self._marker_array = self._make_array(n)
            self._colors_dirty = True
        if self._colors_dirty:
            self._marker_array.colors = self._marker_colors()
            if self._noise is not None:
                self._noise.colors = self._rgb(self.marker_color)
            self._colors_dirty = False
        missing = np.isnan(positions).any(axis=1)     # 'don't draw'
        self._marker_array.opacities = np.where(missing, 0.0, self.opacity)
        self._marker_array.xys = np.where(missing[:, None], 0.0, positions)
        self._marker_array.draw()

        noise = self.get_noise_positions_2d()
        if noise is not None:
            if self._noise is None or self._noise.nElements != noise.shape[0]:
                self._noise = self._make_array(noise.shape[0])
            self._noise.xys = noise
            self._noise.draw()
