"""Missing marker samples (V3 SRS AD-21).

Parsers return a sample that wasn't recorded as NaN.  The *Missing data*
setting decides how the runtime shows it:

- ``don't draw``: the marker is left out in that frame (the default);
- ``interpolate``: gaps are filled linearly between the marker's nearest
  recorded samples (see :func:`interpolate_gaps`);
- ``draw at position``: the marker is drawn at a fixed screen position.
"""

from __future__ import annotations

import warnings

import numpy as np

DONT_DRAW = "don't draw"
INTERPOLATE = "interpolate"
AT_POSITION = "draw at position"
MISSING_MODES = (DONT_DRAW, INTERPOLATE, AT_POSITION)


def interpolate_gaps(frames: np.ndarray) -> np.ndarray:
    """Fill NaN samples linearly, per marker and axis, between the nearest
    recorded samples.  Gaps at the start or end hold the nearest recorded
    sample; a marker that is never recorded stays NaN.  Recorded samples are
    returned unchanged."""
    frames = np.asarray(frames, dtype=np.float64)
    missing = np.isnan(frames).any(axis=2)              # (n_frames, n_markers)
    if not missing.any():
        return frames
    out = frames.copy()
    t = np.arange(frames.shape[0])
    for m in np.flatnonzero(missing.any(axis=0)):
        ok = ~missing[:, m]
        if not ok.any():
            continue
        for axis in range(3):
            out[~ok, m, axis] = np.interp(t[~ok], t[ok], frames[ok, m, axis])
    return out


def first_recorded(frames: np.ndarray) -> np.ndarray:
    """Each marker's first recorded position, (n_markers, 3); NaN for a
    marker that is never recorded."""
    ok = ~np.isnan(frames).any(axis=2)
    first = ok.argmax(axis=0)
    out = frames[first, np.arange(frames.shape[1])].copy()
    out[~ok.any(axis=0)] = np.nan
    return out


def figure_height(frames: np.ndarray) -> float:
    """Tallest single-frame vertical extent (Y) of *frames*, ignoring missing
    samples; 0 if nothing is recorded."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)       # all-NaN frames
        heights = np.nanmax(frames[:, :, 1], axis=1) - np.nanmin(frames[:, :, 1], axis=1)
    heights = heights[np.isfinite(heights)]
    return float(heights.max()) if heights.size else 0.0


def nan_bounds(points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per-axis min and max of (..., 3) points, ignoring NaN (zeros if none)."""
    flat = points.reshape(-1, 3)
    flat = flat[~np.isnan(flat).any(axis=1)]
    if not len(flat):
        return np.zeros(3), np.zeros(3)
    return flat.min(axis=0), flat.max(axis=0)
