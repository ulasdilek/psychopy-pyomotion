"""One frame of the stimulus, built with the runtime itself (V2 SRS AD-10).

:func:`make_stim` turns preview values (see :mod:`values`) into a
:class:`~psychopy_pyomotion.runtime.PyoMotionStim` exactly as the generated
experiment code would, with the experiment window described by a
:class:`~psychopy_pyomotion.preview.window.WindowSpec`.  :func:`snapshot`
reads the current frame from it as a :class:`Scene` in experiment units,
which the wx canvas paints (or tests inspect).  The positions are therefore
the runtime's own (NFR-102).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from psychopy_pyomotion.preview.source import PreviewSource
from psychopy_pyomotion.preview.values import EMPTY
from psychopy_pyomotion.preview.window import WindowSpec
from psychopy_pyomotion.runtime import PyoMotionStim
from psychopy_pyomotion.utils.markers import as_selection, split_selection

PREVIEW_NAME = "preview"

PARAMS = (
    "mocapData", "frameStart", "frameStop", "units", "anchor", "autoScale",
    "autoScaleFraction", "scale", "startingCoord", "rotationPRY",
    "perConditionSelection", "markerSelection", "markerColor", "specificMarkerColor", "opacity",
    "markerSize", "markerShape", "loopPlayback", "speed", "spatialScramble",
    "scrambleArea", "temporalScramble", "temporalSegments", "temporalIndependent",
    "temporalAllowUnchanged", "noiseMarkerCount", "missingData", "missingPosition",
    "fileUnits", "verticalAxis", "frameRate",
)


class SceneError(Exception):
    """The settings can't be previewed (message is shown in the panel)."""


@dataclass
class Scene:
    """What the canvas draws, in experiment units (origin at the centre, y up)."""

    width: float                       # window extent in units
    height: float
    units: str
    background: tuple[int, int, int]   # 0-255
    positions: np.ndarray              # (n, 2) markers, None when finished
    colors: np.ndarray                 # (n, 3) rgb in [-1, 1]
    opacity: float
    marker_size: float                    # diameter, units
    marker_shape: str
    noise: np.ndarray | None = None    # (m, 2)
    noise_color: np.ndarray | None = None
    frame: int = 0                     # within the played range
    n_frames: int = 0
    frame_rate: float = 0.0
    speed: float = 1.0
    finished: bool = False
    notes: list[str] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)   # "index: name" per marker
    names: list[str] = field(default_factory=list)    # marker name per marker

    @property
    def time(self) -> float:
        """Time of this frame in the Routine, at the current speed."""
        return self.frame / (self.frame_rate * self.speed) if self.frame_rate else 0.0

    def _outside(self, pts) -> np.ndarray:
        if pts is None or not len(pts):
            return np.zeros(0, dtype=bool)
        return (np.abs(pts[:, 0]) > self.width / 2) | (np.abs(pts[:, 1]) > self.height / 2)

    @property
    def offscreen_markers(self) -> np.ndarray:
        """Per drawn marker (same order as ``positions`` / ``labels``): centre
        outside the window."""
        return self._outside(self.positions)

    @property
    def offscreen_noise(self) -> int:
        """Noise markers whose centre is outside the window."""
        return int(np.count_nonzero(self._outside(self.noise)))

    @property
    def offscreen(self) -> int:
        """Markers (MoCap and noise) whose centre is outside the window."""
        return int(np.count_nonzero(self.offscreen_markers)) + self.offscreen_noise


def _opt(values, name, default=None):
    v = values.get(name, EMPTY)
    return default if v is EMPTY or v is None else v


def auto_scale_mode(value) -> str:
    text = str(value).strip().lower()
    if text in ("off", "false", "0", ""):
        return "off"
    if text in ("per file", "true", "1"):
        return "per file"
    return "all files"


def placeholder_selection(selection, names: list[str]) -> tuple[str, str | None]:
    """Keep the marker *names* in *selection* that the placeholder has.

    Indices are left out: they count the real files' markers, which are in a
    different order.  Returns (selection, note); an empty selection shows
    all the placeholder's markers.
    """
    text = str(selection or "").strip()
    if not text or text.startswith("$"):
        return "", None
    items = split_selection(text)
    kept = [i for i in items if i in names]
    if len(kept) == len(items):
        return ", ".join(kept), None
    if not kept:
        return "", ("Marker selection doesn't name any of the placeholder's markers "
                    "(indices refer to the real files), so all its markers are shown.")
    return ", ".join(kept), (f"Marker selection: {len(kept)} of {len(items)} entries are "
                             "placeholder markers; the others are left out.")


def stim_kwargs(values: dict, source: PreviewSource, placeholder_names=None,
                preload=None) -> tuple[dict, list[str]]:
    """PyoMotionStim keyword arguments for *values* (mirrors the generated
    Begin Experiment code).  *preload* lists the experiment's other files, which
    set the 'all files' scale.  Returns (kwargs, notes)."""
    notes: list[str] = []
    mode = auto_scale_mode(_opt(values, "autoScale", "all files"))
    scale = _opt(values, "scale")
    if mode == "off":
        if scale is None:
            raise SceneError("Scale is required when Auto scale is off.")
        scale_kw = {"scale": scale, "scale_factor": None, "auto_scale": "all files"}
    else:
        scale_kw = {"scale": None, "scale_factor": scale, "auto_scale": mode}

    units = _opt(values, "units", "from exp settings")
    selection = as_selection(_opt(values, "markerSelection", ""))
    frame_range = (_opt(values, "frameStart", 0), _opt(values, "frameStop"))
    if source.is_placeholder:
        selection, note = placeholder_selection(selection, placeholder_names or [])
        if note:
            notes.append(note)
        frame_range = None                 # First/Stop frame belong to the real files
        # One file: 'all files' and 'per file' both fit the placeholder itself,
        # which is how the tallest real file would look (V2 SRS FR-125).
        if mode != "off":
            scale_kw["auto_scale"] = "per file"
    elif selection.startswith("$"):
        selection = ""

    kwargs = dict(
        frame_range=frame_range,
        units=None if units == "from exp settings" else units,
        anchor=_opt(values, "anchor", "none"),
        auto_scale_fraction=_opt(values, "autoScaleFraction"),
        position=_opt(values, "startingCoord", (0.0, 0.0, 0.0)),
        rotation=_opt(values, "rotationPRY", (0.0, 0.0, 0.0)),
        marker_selection=selection,
        per_condition_selection=bool(_opt(values, "perConditionSelection", False)),
        marker_color=_opt(values, "markerColor", (1.0, 1.0, 1.0)),
        specific_marker_color=_opt(values, "specificMarkerColor", ""),
        opacity=_opt(values, "opacity", 1.0),
        marker_size=_opt(values, "markerSize"),
        marker_shape=_opt(values, "markerShape", "circle"),
        loop=bool(_opt(values, "loopPlayback", False)),
        speed=_opt(values, "speed", 1.0),
        spatial_scramble_amount=_opt(values, "spatialScramble", 0.0),
        scramble_area=_opt(values, "scrambleArea"),
        temporal_scramble=_opt(values, "temporalScramble", False),
        temporal_segments=_opt(values, "temporalSegments", 10),
        temporal_independent=_opt(values, "temporalIndependent", False),
        temporal_allow_unchanged=_opt(values, "temporalAllowUnchanged", False),
        noise_marker_count=_opt(values, "noiseMarkerCount", 0),
        **scale_kw,
    )
    kwargs.update(
        missing_data=_opt(values, "missingData", "don't draw"),
        missing_position=_opt(values, "missingPosition", (0.0, 0.0)),
        file_units=None if source.is_placeholder else _opt(values, "fileUnits"),
        vertical_axis=None if source.is_placeholder else _opt(values, "verticalAxis"),
        frame_rate=None if source.is_placeholder else _opt(values, "frameRate"),
    )
    if preload:
        kwargs["preload"] = list(preload)
    if not isinstance(kwargs["specific_marker_color"], str):
        kwargs["specific_marker_color"] = ""
    return kwargs, notes


def make_stim(values: dict, source: PreviewSource, window: WindowSpec, parser,
              seed: int = 1, placeholder_names=None,
              preload=None) -> tuple[PyoMotionStim, list[str]]:
    """A loaded stimulus at the start of a Routine, as in the experiment."""
    if source.path is None:
        raise SceneError(source.note or "No MoCap file to preview.")
    kwargs, notes = stim_kwargs(values, source, placeholder_names, preload)
    try:
        stim = PyoMotionStim(win=window, name=PREVIEW_NAME, mocap_path=source.path,
                             parser=parser, verbose=False, **kwargs)
        stim.load(seed=seed)
        stim.begin_routine()
    except (ValueError, TypeError, RuntimeError, OSError) as exc:
        raise SceneError(_clean(exc)) from None
    return stim, notes


def _clean(exc: Exception) -> str:
    return str(exc).replace(f"PyoMotion '{PREVIEW_NAME}': ", "")


def snapshot(stim: PyoMotionStim, window: WindowSpec, notes=()) -> Scene:
    """The stimulus' current frame as a :class:`Scene`."""
    units = stim.units or window.units
    try:
        width, height = window.extent(units)
        positions = stim.get_frame_positions_2d()
        noise = stim.get_noise_positions_2d()
        colors = stim._marker_colors()
        noise_color = stim._rgb(stim.marker_color)
        marker_size = stim.marker_size
    except (ValueError, TypeError, RuntimeError) as exc:
        raise SceneError(_clean(exc)) from None
    data = stim._data
    return Scene(
        width=width, height=height, units=units, background=window.color255,
        positions=positions, colors=colors, opacity=float(stim.opacity),
        marker_size=float(marker_size), marker_shape=stim.marker_shape,
        noise=noise, noise_color=noise_color,
        frame=int(stim._current_frame), n_frames=data.n_frames,
        frame_rate=float(data.frame_rate), speed=float(stim.speed),
        finished=stim.is_finished, notes=list(notes),
        labels=[f"{i}: {n}" for i, n in zip(stim._marker_indices, stim._get_marker_names())],
        names=list(stim._get_marker_names()),
    )


def build_scene(values: dict, source: PreviewSource, window: WindowSpec, parser,
                seed: int = 1, frame: int = 0, placeholder_names=None,
                preload=None) -> Scene:
    """One still frame (default: the first played frame, FR-113)."""
    stim, notes = make_stim(values, source, window, parser, seed, placeholder_names, preload)
    stim.seek(frame)
    return snapshot(stim, window, notes)
