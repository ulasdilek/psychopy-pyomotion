"""Orthographic projection and 3D coordinate transforms (AD-2, AD-6).

PyoMotion v1 uses 2D rendering only.  All three axes are retained for
transform calculations; the z-component is then projected out via
orthographic projection before drawing.
"""

from __future__ import annotations

import numpy as np


def rotation_matrix_euler(pitch: float, roll: float, yaw: float) -> np.ndarray:
    """Build a 3×3 rotation matrix from Euler angles (degrees).

    Order: yaw (Y) → pitch (X) → roll (Z), matching the convention
    used in the Layout tab (FR-22).

    Parameters
    ----------
    pitch : float
        Rotation around the X axis in degrees.
    roll : float
        Rotation around the Z axis in degrees.
    yaw : float
        Rotation around the Y axis in degrees.

    Returns
    -------
    np.ndarray
        3×3 rotation matrix.
    """
    p = np.radians(pitch)
    r = np.radians(roll)
    y = np.radians(yaw)

    cp, sp = np.cos(p), np.sin(p)
    cr, sr = np.cos(r), np.sin(r)
    cy, sy = np.cos(y), np.sin(y)

    # Ry * Rx * Rz
    rot = np.array([
        [cy * cr + sy * sp * sr,  -cy * sr + sy * sp * cr, sy * cp],
        [cp * sr,                  cp * cr,                -sp],
        [-sy * cr + cy * sp * sr,  sy * sr + cy * sp * cr, cy * cp],
    ])
    return rot


def transform_points(
    points: np.ndarray,
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
    position: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> np.ndarray:
    """Apply scale, rotation, and translation to a set of 3D points.

    Parameters
    ----------
    points : np.ndarray
        Shape ``(n_markers, 3)`` or ``(n_frames, n_markers, 3)``.
    scale : tuple
        (sx, sy, sz) scale factors.
    position : tuple
        (tx, ty, tz) translation offset.
    rotation : tuple
        (pitch, roll, yaw) in degrees.

    Returns
    -------
    np.ndarray
        Transformed points, same shape as input.
    """
    s = np.array(scale, dtype=np.float64)
    t = np.array(position, dtype=np.float64)
    rot = rotation_matrix_euler(*rotation)

    scaled = points * s
    # Apply rotation: (…, 3) @ (3, 3)^T
    rotated = scaled @ rot.T
    translated = rotated + t
    return translated


def orthographic_project(points_3d: np.ndarray) -> np.ndarray:
    """Project 3D points to 2D via orthographic projection (discard z).

    Parameters
    ----------
    points_3d : np.ndarray
        Shape ``(…, 3)`` – last dimension is (x, y, z).

    Returns
    -------
    np.ndarray
        Shape ``(…, 2)`` – (x, y) only.
    """
    return points_3d[..., :2].copy()
