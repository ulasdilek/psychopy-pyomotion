"""BVH (Biovision Hierarchy) format parser.

A BVH file has a HIERARCHY section (joints, their offsets from the parent and
their channels) and a MOTION section (``Frames:``, ``Frame Time:`` and one line
of channel values per frame).  Joint positions are computed by forward
kinematics, vectorised over frames: each joint's rotation channels are applied
in the order the file lists them (``CHANNELS 3 Zrotation Xrotation Yrotation``
means R = Rz · Rx · Ry), and position channels replace the joint's offset.

Y is up by convention.  BVH states no units: cm is assumed (with a note) unless
*File units* is set.  The frame rate is ``1 / Frame Time``; a file without it is
refused unless *Frame rate* is set.  End sites are not markers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .base_parser import BaseMoCapParser
from .import_settings import SOURCE_ASSUMED, RawData


@dataclass
class _Joint:
    name: str
    parent: int                      # index into the joint list, -1 for a root
    end_site: bool = False
    offset: np.ndarray = field(default_factory=lambda: np.zeros(3))
    channels: list[str] = field(default_factory=list)
    first_channel: int = 0


_AXES = {"X": 0, "Y": 1, "Z": 2}


def _rotations(axis: str, degrees: np.ndarray) -> np.ndarray:
    """(n, 3, 3) rotation matrices about *axis* for each angle."""
    rad = np.radians(degrees)
    c, s = np.cos(rad), np.sin(rad)
    out = np.zeros((len(rad), 3, 3))
    i = _AXES[axis]
    j, k = [a for a in range(3) if a != i]
    out[:, i, i] = 1.0
    out[:, j, j] = c
    out[:, k, k] = c
    # right-handed: X rotates y->z, Y rotates z->x, Z rotates x->y
    if axis == "Y":
        out[:, k, j], out[:, j, k] = -s, s
    else:
        out[:, k, j], out[:, j, k] = s, -s
    return out


class BVHParser(BaseMoCapParser):
    """Read BVH files: joint positions by forward kinematics (cm assumed, Y up)."""

    supported_extensions = ["bvh"]
    format_name = "BVH"

    def read(self, filepath: Path) -> RawData:
        name = filepath.name
        lines = filepath.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        joints, n_channels, motion_line = _hierarchy(lines, name)
        frame_time, values, notes = _motion(lines, motion_line, n_channels, name)
        positions = _forward_kinematics(joints, values)
        keep = [i for i, j in enumerate(joints) if not j.end_site]
        return RawData(
            format="BVH", positions=positions[:, keep],
            marker_names=[joints[i].name for i in keep],
            frame_rate=1.0 / frame_time if frame_time else None,
            default_units="cm", default_units_source=SOURCE_ASSUMED,
            default_axis="Y", rate_required=True, notes=notes,
        )


def _hierarchy(lines: list[str], name: str) -> tuple[list[_Joint], int, int]:
    """Joints (parents before children), the number of channels, and the
    index of the MOTION line."""
    joints: list[_Joint] = []
    stack: list[int] = []
    n_channels = 0
    started = False
    for number, line in enumerate(lines):
        tokens = line.split()
        if not tokens:
            continue
        key = tokens[0].upper()
        where = f"{name}, line {number + 1}"
        if not started:
            if key != "HIERARCHY":
                raise ValueError(f"{where}: a BVH file starts with HIERARCHY")
            started = True
            continue
        if key == "MOTION":
            if stack:
                raise ValueError(f"{where}: MOTION before the hierarchy's last '}}'")
            if not joints:
                raise ValueError(f"{name}: the hierarchy has no joints")
            return joints, n_channels, number
        if key in ("ROOT", "JOINT"):
            label = " ".join(tokens[1:]) or f"joint{len(joints)}"
            joints.append(_Joint(label, stack[-1] if stack else -1))
        elif key == "END":
            parent = stack[-1] if stack else -1
            joints.append(_Joint(f"{joints[parent].name} end" if parent >= 0 else "end",
                                 parent, end_site=True))
        elif key == "{":
            if not joints:
                raise ValueError(f"{where}: '{{' without a joint")
            stack.append(len(joints) - 1)
        elif key == "}":
            if not stack:
                raise ValueError(f"{where}: unmatched '}}'")
            stack.pop()
        elif key == "OFFSET":
            try:
                joints[stack[-1]].offset = np.array([float(v) for v in tokens[1:4]])
            except (ValueError, IndexError):
                raise ValueError(f"{where}: OFFSET needs three numbers") from None
        elif key == "CHANNELS":
            try:
                count = int(tokens[1])
            except (ValueError, IndexError):
                raise ValueError(f"{where}: CHANNELS needs a count") from None
            channels = tokens[2:2 + count]
            if len(channels) != count:
                raise ValueError(f"{where}: CHANNELS {count} lists {len(channels)} channels")
            for ch in channels:
                if ch[:1].upper() not in _AXES or ch[1:].lower() not in ("position", "rotation"):
                    raise ValueError(f"{where}: unknown channel '{ch}'")
            joint = joints[stack[-1]]
            joint.channels, joint.first_channel = channels, n_channels
            n_channels += count
    raise ValueError(f"{name}: no MOTION section")


def _motion(lines, start: int, n_channels: int, name: str):
    frame_time, stated, rows, notes = None, None, [], []
    for number in range(start + 1, len(lines)):
        text = lines[number].strip()
        if not text:
            continue
        lower = text.lower()
        if lower.startswith("frames:"):
            try:
                stated = int(text.split(":", 1)[1])
            except ValueError:
                pass
            continue
        if lower.startswith("frame time:"):
            try:
                frame_time = float(text.split(":", 1)[1])
            except ValueError:
                raise ValueError(f"{name}, line {number + 1}: bad Frame Time") from None
            if not (frame_time > 0 and np.isfinite(frame_time)):
                frame_time = None
            continue
        fields = text.split()
        if len(fields) != n_channels:
            raise ValueError(f"{name}, line {number + 1}: {len(fields)} values, expected "
                             f"{n_channels} (one per channel)")
        try:
            rows.append([float(v) for v in fields])
        except ValueError:
            bad = next(v for v in fields if not _is_number(v))
            raise ValueError(f"{name}, line {number + 1}: '{bad}' is not a number") from None
    if not rows:
        raise ValueError(f"{name} contains no frames")
    if stated is not None and stated != len(rows):
        notes.append(f"{name}: 'Frames: {stated}' but the file has {len(rows)}; "
                     "the file's frames are used.")
    return frame_time, np.array(rows, dtype=np.float64), notes


def _forward_kinematics(joints: list[_Joint], values: np.ndarray) -> np.ndarray:
    """World positions (n_frames, n_joints, 3) of every joint."""
    n = len(values)
    rot = np.empty((len(joints), n, 3, 3))
    pos = np.empty((len(joints), n, 3))
    eye = np.broadcast_to(np.eye(3), (n, 3, 3))
    for i, joint in enumerate(joints):
        local_pos = np.broadcast_to(joint.offset, (n, 3)).copy()
        local_rot = eye
        for k, channel in enumerate(joint.channels):
            column = values[:, joint.first_channel + k]
            axis, kind = channel[0].upper(), channel[1:].lower()
            if kind == "position":
                local_pos[:, _AXES[axis]] = column
            else:
                local_rot = local_rot @ _rotations(axis, column)
        if joint.parent < 0:
            rot[i], pos[i] = local_rot, local_pos
        else:
            parent_rot = rot[joint.parent]
            pos[i] = pos[joint.parent] + np.einsum("fij,fj->fi", parent_rot, local_pos)
            rot[i] = parent_rot @ local_rot
    return pos.transpose(1, 0, 2)


def _is_number(text: str) -> bool:
    try:
        float(text)
    except ValueError:
        return False
    return True
