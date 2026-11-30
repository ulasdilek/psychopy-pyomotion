"""Shared test fixtures – small synthetic MoCap files for each format."""

from __future__ import annotations

import struct
from pathlib import Path

import numpy as np
import pytest

from psychopy_pyomotion.parsers.trc_parser import write_trc  # noqa: F401 (used by tests)

FIXTURES_DIR = Path(__file__).parent / "fixtures"

# ---------- Synthetic data used across all format fixtures ----------
# 3 markers, 5 frames, 120 Hz
MARKER_NAMES = ["Head", "LHand", "RHand"]
FRAME_RATE = 120.0
N_FRAMES = 5
N_MARKERS = 3

# Y-up, metres, right-handed (the normalised target convention)
# Simple linear motion: each marker moves along x over the 5 frames
EXPECTED_FRAMES_NORMALISED = np.zeros((N_FRAMES, N_MARKERS, 3), dtype=np.float64)
for _fi in range(N_FRAMES):
    EXPECTED_FRAMES_NORMALISED[_fi, 0] = [0.1 * _fi, 1.7, 0.0]     # Head
    EXPECTED_FRAMES_NORMALISED[_fi, 1] = [0.1 * _fi - 0.3, 1.0, 0.2]  # LHand
    EXPECTED_FRAMES_NORMALISED[_fi, 2] = [0.1 * _fi + 0.3, 1.0, -0.2] # RHand


@pytest.fixture
def trc_fixture(tmp_path: Path) -> Path:
    """A minimal TRC file with the shared synthetic data (metres, Y up)."""
    return write_trc(tmp_path / "test_mocap.trc", MARKER_NAMES, EXPECTED_FRAMES_NORMALISED)


@pytest.fixture
def bvh_fixture(tmp_path: Path) -> Path:
    """Create a minimal BVH fixture file with a simple hierarchy."""
    fp = tmp_path / "test_mocap.bvh"

    # For BVH: source convention is Y-up, cm, right-handed
    # So we multiply our expected metres by 100 to get cm values
    frames_cm = EXPECTED_FRAMES_NORMALISED * 100.0

    # Simple hierarchy: Root (Head) with two children (LHand, RHand)
    # Root has 6 channels (position + rotation), children have 3 (rotation only)
    # Children offsets relative to root
    bvh_text = f"""HIERARCHY
ROOT Head
{{
  OFFSET 0.0 0.0 0.0
  CHANNELS 6 Xposition Yposition Zposition Xrotation Yrotation Zrotation
  JOINT LHand
  {{
    OFFSET {-0.3 * 100:.4f} {(1.0 - 1.7) * 100:.4f} {0.2 * 100:.4f}
    CHANNELS 3 Xrotation Yrotation Zrotation
    End Site
    {{
      OFFSET 0.0 0.0 0.0
    }}
  }}
  JOINT RHand
  {{
    OFFSET {0.3 * 100:.4f} {(1.0 - 1.7) * 100:.4f} {-0.2 * 100:.4f}
    CHANNELS 3 Xrotation Yrotation Zrotation
    End Site
    {{
      OFFSET 0.0 0.0 0.0
    }}
  }}
}}
MOTION
Frames: {N_FRAMES}
Frame Time: {1.0 / FRAME_RATE:.8f}
"""
    # Each frame: root Xpos Ypos Zpos Xrot Yrot Zrot  LHand Xrot Yrot Zrot  RHand Xrot Yrot Zrot
    for fi in range(N_FRAMES):
        root = frames_cm[fi, 0]  # Head position in cm
        line = f"{root[0]:.4f} {root[1]:.4f} {root[2]:.4f} 0.0 0.0 0.0 0.0 0.0 0.0 0.0 0.0 0.0"
        bvh_text += line + "\n"

    fp.write_text(bvh_text, encoding="utf-8")
    return fp


@pytest.fixture
def c3d_fixture(tmp_path: Path) -> Path:
    """Create a minimal C3D fixture (Z-up, millimetres, as C3D files are)."""
    import c3d

    fp = tmp_path / "test_mocap.c3d"
    writer = c3d.Writer(point_rate=FRAME_RATE)
    writer.set_point_labels(MARKER_NAMES)
    frames = []
    for fi in range(N_FRAMES):
        pts = np.zeros((N_MARKERS, 5), dtype=np.float32)
        for mi in range(N_MARKERS):
            x, y_up, z = EXPECTED_FRAMES_NORMALISED[fi, mi]
            # normalised Y-up metres → raw: X=x, Y=z, Z=y_up, in mm
            pts[mi, :3] = [x * 1000.0, z * 1000.0, y_up * 1000.0]
        frames.append((pts, np.zeros((0, 0), dtype=np.float32)))
    writer.add_frames(frames)
    with open(fp, "wb") as f:
        writer.write(f)
    return fp
