"""Paint a :class:`~psychopy_pyomotion.preview.scene.Scene` with wx (V2 SRS AD-11).

The experiment window is drawn as a rectangle with its aspect ratio and
background colour, scaled to fit the panel; markers are clipped to it like in
the experiment.  Positions come from the runtime, so only the anti-aliasing
and marker edges can differ from PsychoPy's own rendering.
"""

from __future__ import annotations

import numpy as np
import wx

from psychopy_pyomotion.preview.scene import Scene

MARGIN = 6
CROSS_BAR = 0.3     # bar width as a fraction of the marker size (runtime's cross mask)


def to_pixels(points: np.ndarray, scene: Scene, rect: tuple[float, float, float, float]) -> np.ndarray:
    """Experiment units (origin centre, y up) → canvas pixels inside *rect*."""
    x, y, w, h = rect
    k = h / scene.height
    out = np.empty_like(np.asarray(points, dtype=float))
    out[:, 0] = x + w / 2 + points[:, 0] * k
    out[:, 1] = y + h / 2 - points[:, 1] * k
    return out


def window_rect(size: tuple[int, int], scene: Scene) -> tuple[float, float, float, float]:
    """The largest rectangle with the window's aspect that fits *size*."""
    cw, ch = max(size[0] - 2 * MARGIN, 1), max(size[1] - 2 * MARGIN, 1)
    aspect = scene.width / scene.height
    w, h = (cw, cw / aspect) if cw / ch < aspect else (ch * aspect, ch)
    return (MARGIN + (cw - w) / 2, MARGIN + (ch - h) / 2, w, h)


def _colour(rgb, opacity) -> wx.Colour:
    r, g, b = (int(round((float(c) + 1.0) / 2.0 * 255)) for c in rgb[:3])
    clamp = lambda v: max(0, min(255, v))  # noqa: E731
    return wx.Colour(clamp(r), clamp(g), clamp(b), clamp(int(round(opacity * 255))))


class PreviewCanvas(wx.Panel):
    """Shows one scene, an optional banner (placeholder) and messages."""

    def __init__(self, parent, min_size=(360, 225)):
        super().__init__(parent, style=wx.FULL_REPAINT_ON_RESIZE)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.SetMinSize(min_size)
        self.scene: Scene | None = None
        self.message = ""
        self.banner = ""
        self.labels: list[str] = []
        self._markers_px = None
        self.Bind(wx.EVT_PAINT, self._on_paint)
        self.Bind(wx.EVT_MOTION, self._on_motion)

    # -- state ---------------------------------------------------------------
    def set_scene(self, scene: Scene | None) -> None:
        self.scene, self.message = scene, ""
        self.labels = list(scene.labels) if scene is not None else []
        self.Refresh()

    def set_message(self, message: str) -> None:
        """Text over the canvas: an error keeps the last picture under it."""
        self.message = message
        self.Refresh()

    def set_banner(self, text: str) -> None:
        self.banner = text
        self.Refresh()

    # -- painting ------------------------------------------------------------
    def render(self, size=None) -> wx.Bitmap:
        """The canvas painted into a bitmap (also used by the render tests)."""
        w, h = size or self.GetClientSize()
        bmp = wx.Bitmap(max(int(w), 1), max(int(h), 1))
        dc = wx.MemoryDC(bmp)
        self._paint(dc, (w, h))
        dc.SelectObject(wx.NullBitmap)
        return bmp

    def _on_paint(self, _evt) -> None:
        dc = wx.AutoBufferedPaintDC(self)
        self._paint(dc, tuple(self.GetClientSize()))

    def _paint(self, dc, size) -> None:
        dc.SetBackground(wx.Brush(self.GetParent().GetBackgroundColour()))
        dc.Clear()
        gc = wx.GraphicsContext.Create(dc)
        if gc is None:
            return
        scene = self.scene
        self._markers_px = None
        if scene is not None:
            rect = window_rect(size, scene)
            x, y, w, h = rect
            gc.SetPen(wx.NullPen)
            gc.SetBrush(wx.Brush(wx.Colour(*scene.background)))
            gc.DrawRectangle(x, y, w, h)
            gc.Clip(x, y, w, h)
            k = h / scene.height
            d = max(scene.marker_size * k, 1.0)
            if scene.noise is not None and len(scene.noise):
                colour = _colour(scene.noise_color, scene.opacity)
                self._draw_markers(gc, to_pixels(scene.noise, scene, rect), d, scene.marker_shape,
                           [colour] * len(scene.noise))
            if scene.positions is not None and len(scene.positions):
                px = to_pixels(scene.positions, scene, rect)
                self._markers_px = (px, d)
                colours = [_colour(c, scene.opacity) for c in scene.colors]
                self._draw_markers(gc, px, d, scene.marker_shape, colours)
            gc.ResetClip()
            gc.SetPen(wx.Pen(wx.Colour(128, 128, 128), 1))
            gc.SetBrush(wx.TRANSPARENT_BRUSH)
            gc.DrawRectangle(x, y, w, h)
            self._text(gc, f"{scene.width:.4g} × {scene.height:.4g} {scene.units}",
                       x + 4, y + h - 16, small=True)
        if self.banner:
            self._box(gc, self.banner, MARGIN + 4, MARGIN + 4)
        if self.message:
            self._box(gc, self.message, MARGIN + 4, size[1] / 2 - 10, warn=True)

    @staticmethod
    def _draw_markers(gc, px, d, shape, colours) -> None:
        r = d / 2
        for (cx, cy), colour in zip(px, colours):
            if not (np.isfinite(cx) and np.isfinite(cy)):
                continue                       # missing marker data
            gc.SetBrush(wx.Brush(colour))
            if shape == "square":
                gc.DrawRectangle(cx - r, cy - r, d, d)
            elif shape == "cross":
                bar = d * CROSS_BAR
                gc.DrawRectangle(cx - r, cy - bar / 2, d, bar)
                gc.DrawRectangle(cx - bar / 2, cy - r, bar, d)
            else:
                gc.DrawEllipse(cx - r, cy - r, d, d)

    def _text(self, gc, text, x, y, small=False) -> None:
        font = self.GetFont()
        if small:
            font = font.Smaller()
        gc.SetFont(font, wx.Colour(200, 200, 200))
        gc.DrawText(text, x, y)

    def _box(self, gc, text, x, y, warn=False) -> None:
        font = self.GetFont().Smaller()
        gc.SetFont(font, wx.Colour(255, 255, 255))
        lines = text.splitlines() or [""]
        widths = [gc.GetTextExtent(line)[0] for line in lines]
        line_h = gc.GetTextExtent("Ag")[1]
        w, h = max(widths) + 10, line_h * len(lines) + 8
        gc.SetPen(wx.NullPen)
        gc.SetBrush(wx.Brush(wx.Colour(160, 40, 30, 220) if warn else wx.Colour(30, 30, 30, 200)))
        gc.DrawRoundedRectangle(x, y, w, h, 3)
        for i, line in enumerate(lines):
            gc.DrawText(line, x + 5, y + 4 + i * line_h)

    # -- hover (FR-120) --------------------------------------------------------
    def marker_at(self, x, y) -> int | None:
        """Index (in the drawn order) of the marker under canvas point x, y."""
        if self._markers_px is None:
            return None
        px, d = self._markers_px
        dist = np.hypot(px[:, 0] - x, px[:, 1] - y)
        if not len(dist) or not np.isfinite(dist).any():
            return None
        i = int(np.nanargmin(dist))
        return i if dist[i] <= d / 2 + 3 else None

    def _on_motion(self, evt) -> None:
        i = self.marker_at(*evt.GetPosition())
        tip = self.labels[i] if i is not None and i < len(self.labels) else ""
        if (self.GetToolTipText() or "") != tip:
            self.SetToolTip(tip)
        evt.Skip()
