"""Abstract base class and data structures for MoCap file parsers.

Parsers read a file into :class:`~.import_settings.RawData` (positions as
stored, plus what the file states); :meth:`BaseMoCapParser.parse` converts that
to :class:`MoCapData` in PyoMotion's coordinates (metres, Y up) with the
component's import settings (V3 SRS AD-18, AD-20).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .import_settings import ImportInfo, ImportSettings, RawData, finalize


@dataclass
class MoCapData:
    """Motion-capture data in PyoMotion's coordinates.

    Attributes
    ----------
    frames : np.ndarray
        Shape ``(n_frames, n_markers, 3)``: x, y, z per marker per frame, in
        metres with Y up.  Missing samples are NaN.
    marker_names : list[str]
        One name per marker (axis 1 of *frames*).
    frame_rate : float
        Frames per second.
    info : ImportInfo
        The format and how units, vertical axis and frame rate were decided.
    """

    frames: np.ndarray
    marker_names: list[str]
    frame_rate: float
    info: ImportInfo = field(default_factory=ImportInfo)

    @property
    def n_frames(self) -> int:
        return self.frames.shape[0]

    @property
    def n_markers(self) -> int:
        return self.frames.shape[1]


class BaseMoCapParser(ABC):
    """Abstract base for all MoCap format parsers.

    Subclasses set ``supported_extensions`` (lower case, without the dot) and
    implement :meth:`read`, which returns the file's contents as
    :class:`RawData` without converting them.
    """

    supported_extensions: list[str] = []
    format_name: str = ""

    @abstractmethod
    def read(self, filepath: Path) -> RawData:
        """Read *filepath*; raise ``FileNotFoundError`` or ``ValueError``
        (naming the file and what was wrong)."""

    def parse(self, filepath: str | Path, settings: ImportSettings | None = None) -> MoCapData:
        """Read *filepath* and convert it to metres, Y up."""
        filepath = Path(filepath)
        if not filepath.exists():
            raise FileNotFoundError(f"{self.format_name or 'MoCap'} file not found: {filepath}")
        return finalize(self.read(filepath), settings, filepath.name)
