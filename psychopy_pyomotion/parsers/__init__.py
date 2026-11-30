"""Parser registry: maps file extensions to parser classes.

New formats can be added by creating a ``BaseMoCapParser`` subclass and
registering it here (or calling ``register_parser`` at import time).
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from .base_parser import BaseMoCapParser, MoCapData
from .import_settings import ImportInfo, ImportSettings
from .bvh_parser import BVHParser
from .c3d_parser import C3DParser
from .trc_parser import TRCParser
from .txt_parser import Data3DParser

if TYPE_CHECKING:
    pass

# Formats that were supported once, with a message instead (V3 SRS FR-230, FR-260)
REMOVED_FORMATS = ("csv", "tsv")

# extension (lowercase, no marker) → parser instance
_registry: dict[str, BaseMoCapParser] = {}


def register_parser(parser: BaseMoCapParser) -> None:
    """Register a parser instance for its declared extensions."""
    for ext in parser.supported_extensions:
        _registry[ext.lower()] = parser


def get_parser(extension: str) -> BaseMoCapParser:
    """Look up a parser by file extension.

    Parameters
    ----------
    extension : str
        File extension without leading marker (e.g. ``"c3d"``).

    Raises
    ------
    ValueError
        If no parser is registered for *extension*.
    """
    ext = extension.lower().lstrip(".")
    if ext in REMOVED_FORMATS:
        raise ValueError(
            f".{ext} files are not supported: CSV and TSV come in too many layouts "
            "to read reliably. Export the marker positions as TRC (.trc) or C3D "
            f"instead. Supported: {', '.join('.' + e for e in supported_extensions())}"
        )
    if ext not in _registry:
        raise ValueError(
            f"No parser registered for extension '.{ext}'. "
            f"Supported: {list(_registry.keys())}"
        )
    return _registry[ext]


def supported_extensions() -> list[str]:
    """Return a sorted list of all registered extensions."""
    return sorted(_registry.keys())


def file_dialog_wildcard() -> str:
    """Wildcard string for a file-open dialog (wx format): all MoCap files,
    then one entry per format named after it (so it is explicit that ``.txt``
    means BioMotion toolbox data3d), e.g.
    ``"MoCap files (*.bvh, *.c3d, ...)|*.bvh;*.BVH;...|BVH (*.bvh)|*.bvh;*.BVH|..."``.

    Upper-case variants are included because wx matches patterns
    case-sensitively on some platforms.
    """
    def patterns(ext):
        return f"*.{ext};*.{ext.upper()}"

    exts = supported_extensions()
    entries = ["MoCap files (" + ", ".join(f"*.{e}" for e in exts) + ")",
               ";".join(patterns(e) for e in exts)]
    for ext in exts:
        entries += [f"{_registry[ext].format_name or ext.upper()} (*.{ext})", patterns(ext)]
    return "|".join(entries)


def parse_file(filepath: str | Path, settings: ImportSettings | None = None) -> MoCapData:
    """Parse a MoCap file (format from its extension) into metres, Y up,
    with the component's import *settings* (None = everything from the file)."""
    filepath = Path(filepath)
    parser = get_parser(filepath.suffix)
    return parser.parse(filepath, settings)


# Auto-register built-in parsers
register_parser(C3DParser())
register_parser(BVHParser())
register_parser(TRCParser())
register_parser(Data3DParser())

__all__ = [
    "BaseMoCapParser",
    "MoCapData",
    "ImportInfo",
    "ImportSettings",
    "register_parser",
    "get_parser",
    "supported_extensions",
    "file_dialog_wildcard",
    "parse_file",
]
