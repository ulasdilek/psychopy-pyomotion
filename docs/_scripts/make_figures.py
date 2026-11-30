"""Draw the figures of the user's guide with PyoMotion's own runtime.

The positions come from ``PyoMotionStim`` itself (with a stand-in window), so
the figures show exactly what an experiment draws. Data: CMU Graphics Lab
Motion Capture Database, subject 7 trial 11 (``sample_data/07_11.c3d``), with
the 14 joints and frames 28-312 of a typical point-light walker.

Usage (from the repository root):  python docs/_scripts/make_figures.py
Writes PNG files to docs/_static/figures/.
"""

from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from psychopy_pyomotion.runtime import PyoMotionStim  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "sample_data" / "07_11.c3d"
OUT = ROOT / "docs" / "_static" / "figures"

JOINTS = "1, 2, 3, 6, 8, 15, 16, 17, 23, 28, 29, 34, 35, 37"   # 0-based indices
FRAMES = (27, 312)                                           # MATLAB 28:312
BACKGROUND = "#1e1e1e"
MARKER = "#f2f2f2"
NOISE = "#9ecbff"


class Window:
    """Stand-in for a PsychoPy window: size in pixels, units and autoDraw lists."""

    def __init__(self, size=(600, 600), units="height"):
        self.size = np.array(size)
        self.units = units
        self.useRetina = False
        self._toDraw = []
        self._toDrawDepths = []


def stimulus(frame=0, seed=3, size=(600, 600), **kwargs) -> tuple[np.ndarray, np.ndarray | None]:
    """2D marker and noise positions (height units) of one frame."""
    kwargs.setdefault("anchor", "center")
    stim = PyoMotionStim(Window(size), name="walker", mocap_path=str(SAMPLE),
                         frame_range=FRAMES, units="height",
                         marker_selection=kwargs.pop("marker_selection", JOINTS),
                         verbose=False, **kwargs)
    stim.load(seed=seed)
    stim.begin_routine()
    stim.seek(frame)
    return stim.get_frame_positions_2d(), stim.get_noise_positions_2d()


def panel(ax, markers, noise=None, title="", size=28):
    ax.set_facecolor(BACKGROUND)
    if noise is not None and len(noise):
        ax.scatter(noise[:, 0], noise[:, 1], s=size, c=NOISE, linewidths=0)
    if markers is not None:
        ax.scatter(markers[:, 0], markers[:, 1], s=size, c=MARKER, linewidths=0)
    ax.set_xlim(-0.5, 0.5)
    ax.set_ylim(-0.5, 0.5)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_color("#555555")
    ax.set_title(title, fontsize=10)


def grid(name, cells, columns=3):
    rows = -(-len(cells) // columns)
    fig, axes = plt.subplots(rows, columns, figsize=(3.0 * columns, 3.25 * rows))
    for ax, (title, (markers, noise)) in zip(np.ravel(axes), cells):
        panel(ax, markers, noise, title)
    for ax in np.ravel(axes)[len(cells):]:
        ax.axis("off")
    fig.tight_layout()
    fig.savefig(OUT / f"{name}.png", dpi=110, facecolor="white")
    plt.close(fig)
    print("wrote", OUT / f"{name}.png")


def main() -> None:
    logging.disable(logging.WARNING)
    OUT.mkdir(parents=True, exist_ok=True)

    # A gait cycle, walking in place
    grid("walk_cycle", [(f"frame {f}", stimulus(f, anchor="center, no travel"))
                        for f in (0, 15, 30, 45, 60)], columns=5)

    # Spatial manipulations and noise, all at the same frame, walking in place
    grid("manipulations", [(title, stimulus(20, anchor="center, no travel", **kw))
                           for title, kw in MANIPULATIONS])

    # Anchor: where the figure is at the start, middle and end of the walk,
    # in a 2:1 window (height units: x from -1 to 1)
    fig, axes = plt.subplots(3, 1, figsize=(8, 7.2))
    shades = ("#6f6f6f", "#b4b4b4", "#ffffff")
    for ax, anchor in zip(axes, ("none", "center", "center, no travel")):
        ax.set_facecolor(BACKGROUND)
        for frame, shade in zip((0, 140, 280), shades):
            pos, _ = stimulus(frame, anchor=anchor, size=(1200, 600))
            ax.scatter(pos[:, 0], pos[:, 1], s=22, c=shade, linewidths=0)
        ax.set_xlim(-1, 1)
        ax.set_ylim(-0.5, 0.5)
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_title(f"Anchor: {anchor}  (frames 0, 140, 280: dark to light)", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "anchor.png", dpi=110, facecolor="white")
    plt.close(fig)
    print("wrote", OUT / "anchor.png")

MANIPULATIONS = [
    ("default", {}),
    ("Spatial scramble 1", {"spatial_scramble_amount": 1.0}),
    ("Scramble area [0.4, 0.8]", {"spatial_scramble_amount": 1.0, "scramble_area": (0.4, 0.8)}),
    ("Scale (-1, 1, 1): mirrored", {"scale_factor": (-1.0, 1.0, 1.0)}),
    ("Rotation (0, 0, 60): yaw", {"rotation": (0.0, 0.0, 60.0)}),
    ("Noise marker count 40", {"noise_marker_count": 40}),
]


if __name__ == "__main__":
    main()
