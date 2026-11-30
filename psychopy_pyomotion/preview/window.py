"""The experiment window, described for the runtime instead of a real window.

The runtime only needs a window for its size, units and (for ``cm`` and
degrees) the monitor calibration; :class:`WindowSpec` provides exactly those,
so the preview gets the experiment's own geometry without opening a PsychoPy
window (V2 SRS AD-10, FR-111).
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field

from psychopy_pyomotion.runtime import window_height_in_units

DEFAULT_SIZE = (1024, 768)
DEFAULT_BG = (128, 128, 128)


@dataclass
class WindowSpec:
    """Size in PsychoPy ``pix`` units (as in *Window size*), units, colour."""

    size: tuple[int, int] = DEFAULT_SIZE
    units: str = "height"
    color255: tuple[int, int, int] = DEFAULT_BG
    monitor_name: str | None = None
    fullscreen: bool = False
    # ``size`` is already in 'pix' units, so the Retina factor never applies
    useRetina: bool = False
    _monitor: object = field(default=None, repr=False, compare=False)

    @property
    def monitor(self):
        """The calibrated monitor (needs PsychoPy; loaded on first use)."""
        if self._monitor is None:
            from psychopy import monitors
            self._monitor = monitors.Monitor(self.monitor_name or "testMonitor")
        return self._monitor

    @property
    def aspect(self) -> float:
        return float(self.size[0]) / float(self.size[1])

    def extent(self, units: str) -> tuple[float, float]:
        """Window width and height in *units* (raises ValueError if the
        monitor calibration can't convert them)."""
        try:
            height = window_height_in_units(self, units)
        except ZeroDivisionError:
            height = 0.0
        if not height or height != height or height == float("inf"):
            raise ValueError(
                f"can't convert {units!r}: check the monitor "
                f"'{self.monitor_name or 'testMonitor'}' in Monitor Center"
            )
        return height * self.aspect, height


def _setting(params, name, default=None):
    try:
        return params[name].val
    except Exception:
        return default


def _size(value) -> tuple[int, int] | None:
    if isinstance(value, str):
        try:
            value = ast.literal_eval(value.strip().lstrip("$"))
        except (ValueError, SyntaxError):
            return None
    try:
        w, h = (int(round(float(v))) for v in value)
    except (TypeError, ValueError):
        return None
    return (w, h) if w > 0 and h > 0 else None


def _color255(value, space) -> tuple[int, int, int]:
    """Background colour as 0-255 RGB (PsychoPy converts colour spaces)."""
    text = str(value).strip()
    try:
        from psychopy.colors import Color
        if text.startswith("$"):
            parsed = ast.literal_eval(text[1:])
        else:
            try:
                parsed = ast.literal_eval(text)
            except (ValueError, SyntaxError):
                parsed = text          # a name or hex string
        rgb = Color(parsed, str(space or "rgb")).rgb255
        return tuple(int(round(float(v))) for v in rgb[:3])
    except Exception:
        return DEFAULT_BG


def resolve_units(units) -> str:
    """Experiment units, with 'use prefs' looked up in the PsychoPy prefs."""
    units = str(units or "").strip()
    if units in ("", "use prefs", "None"):
        try:
            from psychopy import prefs
            return prefs.general.get("units", "norm") or "norm"
        except Exception:
            return "norm"
    return units


def window_from_settings(settings_params, screen_size=None) -> WindowSpec:
    """Describe the experiment window from *Experiment settings* params.

    *screen_size* is ``callable(screen_index) -> (w, h) | None`` (0-based);
    it gives the screen's resolution for a full-screen window.  Without it,
    or if it fails, the *Window size* setting is used.
    """
    fullscreen = str(_setting(settings_params, "Full-screen window", False)) in ("True", "1")
    size = _size(_setting(settings_params, "Window size (pixels)")) or DEFAULT_SIZE
    if fullscreen and screen_size is not None:
        try:
            screen = int(float(_setting(settings_params, "Screen", 1))) - 1
            size = _size(screen_size(max(screen, 0))) or size
        except Exception:
            pass
    return WindowSpec(
        size=size,
        units=resolve_units(_setting(settings_params, "Units")),
        color255=_color255(_setting(settings_params, "color", "$[0,0,0]"),
                           _setting(settings_params, "colorSpace", "rgb")),
        monitor_name=str(_setting(settings_params, "Monitor", "") or "") or None,
        fullscreen=fullscreen,
    )
