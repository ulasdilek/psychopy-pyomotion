"""Spatial and temporal scrambling of MoCap data (AD-5).

Scramble algorithms follow conventions from Troje (2002) and
Vanrie & Verfaillie (2004) for point-light display research.
"""

from __future__ import annotations

import warnings

import numpy as np

from .missing import first_recorded, nan_bounds


def spatial_scramble(
    frames: np.ndarray,
    amount: float,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """Apply spatial scramble to marker trajectories.

    At *amount* = 1.0 each marker's trajectory is displaced by a random
    vector drawn from a uniform distribution over the bounding box of the
    original motion, such that no marker retains its original relative
    position to the body centre.  Intermediate values linearly interpolate
    the displacement magnitude.

    Parameters
    ----------
    frames : np.ndarray
        Shape ``(n_frames, n_markers, 3)``.
    amount : float
        Scramble intensity in [0, 1].
    rng : numpy.random.Generator or None
        Random generator for reproducibility.  If *None*, a default
        generator is created.

    Returns
    -------
    np.ndarray
        Scrambled copy of *frames*, same shape.
    """
    if amount <= 0.0:
        return frames.copy()

    amount = min(amount, 1.0)
    if rng is None:
        rng = np.random.default_rng()

    n_frames, n_markers, _ = frames.shape

    # Bounding box across all frames and markers (missing samples ignored)
    mins, maxs = nan_bounds(frames)
    bbox_size = maxs - mins

    # One random displacement per marker (constant across time so the
    # trajectory shape is preserved, only the spatial layout is scrambled)
    displacements = rng.uniform(-0.5, 0.5, size=(n_markers, 3)) * bbox_size

    result = frames.copy()
    result += amount * displacements[np.newaxis, :, :]
    return result


def spatial_scramble_in_area(
    frames: np.ndarray,
    amount: float,
    area: np.ndarray,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """Scramble by re-placing each marker's *start* inside a fixed box.

    This is the BioMotion toolbox's scramble (``ScrambleWidth``,
    ``ScrambleHeight``, ``ScrambleDepth``): every marker keeps its own motion
    relative to its first frame, but starts at a random point drawn uniformly
    from a box of size *area* centred on the figure's first-frame centre.  The
    figure's travel is kept (it is part of every marker's motion), only the
    spatial layout is replaced.  Intermediate *amount* values move each marker
    linearly from its original to its scrambled trajectory.

    Parameters
    ----------
    frames : np.ndarray
        Shape ``(n_frames, n_markers, 3)``; only the markers to scramble.
    amount : float
        Scramble intensity in [0, 1].
    area : array-like
        Box size ``(width, height, depth)`` in the same units as *frames*.
    rng : numpy.random.Generator or None
        Random generator for reproducibility.

    Returns
    -------
    np.ndarray
        Scrambled copy of *frames*, same shape.
    """
    if amount <= 0.0:
        return frames.copy()
    amount = min(amount, 1.0)
    if rng is None:
        rng = np.random.default_rng()

    # each marker's start: its first recorded position (it may be missing in
    # frame 0); a marker never recorded stays missing
    start = first_recorded(frames)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        centre = np.nanmean(start, axis=0)
    centre = np.nan_to_num(centre)
    offsets = rng.uniform(-0.5, 0.5, size=(frames.shape[1], 3)) * np.asarray(area, dtype=np.float64)
    shift = centre + offsets - start          # per marker, constant over time
    return frames + amount * shift[np.newaxis, :, :]


def segment_lengths(n_frames: int, n_segments: int) -> list[int]:
    """Lengths of the time segments, as equal as possible (they differ by at
    most one frame; the longer ones come first)."""
    length, longer = divmod(n_frames, n_segments)
    return [length + 1] * longer + [length] * (n_segments - longer)


def temporal_scramble(
    frames: np.ndarray,
    n_segments: int,
    independent: bool = False,
    allow_unchanged: bool = False,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """Cut the recording into time segments and play them in a random order.

    The segments are as equal as possible (see :func:`segment_lengths`) and
    whole segments are reordered, so every frame is used exactly once.

    Parameters
    ----------
    frames : np.ndarray
        Shape ``(n_frames, n_markers, 3)``.
    n_segments : int
        Number of segments, from 2 to ``n_frames``.
    independent : bool
        False: all markers share one segment order, so every pose is kept and
        only the order of the poses changes.  True: each marker gets its own
        order.
    allow_unchanged : bool
        Whether a random order may be the original one.  If False, an order is
        drawn again until it differs (for each marker when *independent*).
    rng : numpy.random.Generator or None
        Random generator for reproducibility.

    Returns
    -------
    np.ndarray
        Scrambled copy of *frames*, same shape.
    """
    n_frames, n_markers, _ = frames.shape
    if not 2 <= n_segments <= n_frames:
        raise ValueError(
            f"temporal scramble needs 2 to {n_frames} time segments "
            f"(the number of frames), got {n_segments}"
        )
    if rng is None:
        rng = np.random.default_rng()

    segments = np.split(np.arange(n_frames),
                        np.cumsum(segment_lengths(n_frames, n_segments))[:-1])
    unchanged = np.arange(n_segments)

    def new_frame_order() -> np.ndarray:
        order = rng.permutation(n_segments)
        while not allow_unchanged and np.array_equal(order, unchanged):
            order = rng.permutation(n_segments)
        return np.concatenate([segments[i] for i in order])

    if not independent:
        return frames[new_frame_order()]
    result = frames.copy()
    for marker in range(n_markers):
        result[:, marker, :] = frames[new_frame_order(), marker, :]
    return result
