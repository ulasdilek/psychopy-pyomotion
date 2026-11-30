"""MoCap file information and the parse cache (V2 SRS FR-100-FR-103, AD-16).

:class:`DataCache` parses each file once per Builder session (keyed by path,
size and modification time, bounded by NFR-104) and is thread safe, so files
can be parsed on a worker thread (:class:`Loader`) while the dialog stays
responsive.  :func:`describe` turns parsed data plus the current settings
into the numbers the information panel shows.
"""

from __future__ import annotations

import os
import threading
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from psychopy_pyomotion.parsers import ImportInfo, ImportSettings, MoCapData, parse_file
from psychopy_pyomotion.utils.markers import match_selection

MAX_FILES = 64          # MoCap files are small in memory (07_11: ~0.3 MB)
MAX_BYTES = 500 * 1024 * 1024
LARGE_FILE_BYTES = 50 * 1024 * 1024

OK = "ok"
MISSING = "missing"
UNREADABLE = "unreadable"
MARKERS_NOT_FOUND = "marker selection not found"
RANGE_OUT_OF_BOUNDS = "frame range out of bounds"


def _key(path: str, settings: ImportSettings | None = None):
    st = os.stat(path)
    return (os.path.abspath(path), st.st_size, st.st_mtime_ns, settings or ImportSettings())


class DataCache:
    """Thread-safe LRU cache of parsed MoCap files."""

    def __init__(self, max_files: int = MAX_FILES, max_bytes: int = MAX_BYTES):
        self.max_files, self.max_bytes = max_files, max_bytes
        self._items: OrderedDict = OrderedDict()
        self._lock = threading.Lock()
        self._parsing: dict = {}

    def peek(self, path, settings: ImportSettings | None = None) -> MoCapData | None:
        """The parsed data if it is cached (never parses)."""
        try:
            key = _key(str(path), settings)
        except OSError:
            return None
        with self._lock:
            data = self._items.get(key)
            if data is not None:
                self._items.move_to_end(key)
            return data

    def get(self, path, settings: ImportSettings | None = None) -> MoCapData:
        """Parsed data for *path* read with *settings*, parsing it if needed
        (blocking).  Usable as the runtime's ``parser``."""
        path = str(path)
        key = _key(path, settings)                       # FileNotFoundError if missing
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
                return self._items[key]
            event = self._parsing.get(key)
            owner = event is None
            if owner:
                event = self._parsing[key] = threading.Event()
        if not owner:                            # another thread is parsing it
            event.wait()
            return self.get(path, settings)
        try:
            data = parse_file(path, settings)
        finally:
            with self._lock:
                self._parsing.pop(key, None)
            event.set()
        with self._lock:
            self._items[key] = data
            self._trim()
        return data

    def _trim(self) -> None:
        while len(self._items) > 1 and (
            len(self._items) > self.max_files
            or sum(d.frames.nbytes for d in self._items.values()) > self.max_bytes
        ):
            self._items.popitem(last=False)

    def __len__(self) -> int:
        return len(self._items)


class Loader:
    """Parses files on a background thread through a :class:`DataCache`."""

    def __init__(self, cache: DataCache, workers: int = 2):
        self.cache = cache
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="pyomotion-load")

    def submit(self, path, settings: ImportSettings | None = None) -> Future:
        return self._pool.submit(self.cache.get, str(path), settings)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)


# One cache for the whole Builder session (dialogs come and go).
SESSION_CACHE = DataCache()


@dataclass
class FileSummary:
    """What the information panel shows for one file with the current settings."""

    path: str
    name: str
    status: str = OK
    error: str = ""
    format: str = ""
    size_bytes: int = 0
    n_frames: int = 0
    frame_rate: float = 0.0
    n_markers: int = 0
    marker_names: list[str] = field(default_factory=list)
    selected: list[int] = field(default_factory=list)     # marker indices drawn
    unknown: list[str] = field(default_factory=list)      # selected, not in this file
    first: int = 0
    stop: int = 0
    height_mm: float = 0.0                                # tallest selected frame
    missing: dict[int, int] = field(default_factory=dict)  # marker -> frames missing
    missing_share: float = 0.0                            # of the played, drawn samples
    never_recorded: list[int] = field(default_factory=list)  # drawn markers with no data
    import_info: ImportInfo | None = None                 # how the file was read

    @property
    def duration(self) -> float:
        return self.n_frames / self.frame_rate if self.frame_rate else 0.0

    @property
    def played_frames(self) -> int:
        return max(self.stop - self.first, 0)

    @property
    def played_duration(self) -> float:
        return self.played_frames / self.frame_rate if self.frame_rate else 0.0

    @property
    def large(self) -> bool:
        return self.size_bytes > LARGE_FILE_BYTES


def _int_or(value, default):
    try:
        if value is None or str(value).strip() in ("", "None"):
            return default
        return int(float(value))
    except (TypeError, ValueError):
        return default


def describe(path, data: MoCapData | None, frame_start=0, frame_stop=None,
             selection: str = "", error: Exception | None = None) -> FileSummary:
    """Summarise *data* (or the *error* that loading *path* raised) with the
    current First / Stop frame and Marker selection."""
    path = str(path)
    p = Path(path)
    summary = FileSummary(path=path, name=p.name,
                          format=p.suffix.lstrip(".").upper())
    try:
        summary.size_bytes = p.stat().st_size
    except OSError:
        summary.status, summary.error = MISSING, f"No file named {path}"
        return summary
    if error is not None or data is None:
        summary.status = UNREADABLE
        summary.error = str(error) if error is not None else "not loaded"
        return summary

    summary.import_info = data.info
    if data.info.format:
        summary.format = data.info.format
    summary.n_frames, summary.frame_rate = data.n_frames, float(data.frame_rate)
    summary.n_markers, summary.marker_names = data.n_markers, list(data.marker_names)

    first = _int_or(frame_start, 0)
    stop = _int_or(frame_stop, data.n_frames)
    summary.first, summary.stop = first, stop
    if not 0 <= first < stop <= data.n_frames:
        summary.status = RANGE_OUT_OF_BOUNDS
        summary.error = (f"frames {first}-{stop} are outside the file "
                         f"(0-{data.n_frames})")
        first, stop = 0, data.n_frames

    text = str(selection or "").strip()
    if text and not text.startswith("$"):
        summary.selected, summary.unknown = match_selection(text, data.marker_names)
        if summary.unknown:
            summary.status = MARKERS_NOT_FOUND
            summary.error = "not in the file: " + ", ".join(summary.unknown)
            summary.selected = list(range(data.n_markers))
    else:
        summary.selected = list(range(data.n_markers))

    frames = data.frames[first:stop][:, summary.selected]
    if frames.size:
        heights = np.nanmax(frames[:, :, 1], axis=1) - np.nanmin(frames[:, :, 1], axis=1)
        if np.any(np.isfinite(heights)):
            summary.height_mm = float(np.nanmax(heights)) * 1000.0
        gaps = np.isnan(frames).any(axis=2).sum(axis=0)
        summary.missing = {m: int(n) for m, n in zip(summary.selected, gaps) if n}
        summary.missing_share = float(gaps.sum()) / gaps.size / frames.shape[0] if gaps.size else 0.0
        summary.never_recorded = [m for m, n in zip(summary.selected, gaps) if n == frames.shape[0]]
    return summary
