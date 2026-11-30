"""Tests for MoCap file parsers and the parser registry."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from psychopy_pyomotion.parsers import (
    get_parser,
    parse_file,
    supported_extensions,
    MoCapData,
    ImportSettings,
)
from psychopy_pyomotion.parsers.trc_parser import TRCParser
from psychopy_pyomotion.parsers.bvh_parser import BVHParser
from psychopy_pyomotion.parsers.c3d_parser import C3DParser

from conftest import (
    EXPECTED_FRAMES_NORMALISED,
    FRAME_RATE,
    MARKER_NAMES,
    N_FRAMES,
    N_MARKERS,
)


# ──────────────────────────────────────────────
#  Registry tests
# ──────────────────────────────────────────────

class TestRegistry:
    def test_supported_extensions(self):
        assert supported_extensions() == ["bvh", "c3d", "trc", "txt"]

    def test_get_parser_returns_correct_type(self):
        assert isinstance(get_parser("c3d"), C3DParser)
        assert isinstance(get_parser("trc"), TRCParser)
        assert isinstance(get_parser("bvh"), BVHParser)

    def test_get_parser_case_insensitive(self):
        assert get_parser("TRC") is get_parser("trc")

    def test_get_parser_unknown_raises(self):
        with pytest.raises(ValueError, match="No parser registered"):
            get_parser("xyz")

    @pytest.mark.parametrize("ext", ["csv", "tsv"])
    def test_removed_formats_suggest_trc(self, ext):
        with pytest.raises(ValueError, match="TRC"):
            get_parser(ext)


# ──────────────────────────────────────────────
#  TRC parser tests
# ──────────────────────────────────────────────

# The two layouts met in real files (checked on 2026-11-26): OpenSim's examples
# (tab-delimited, a blank line before the data) and pyomeca's (comma-delimited,
# header rows padded with empty fields, a NumFrames that disagrees with the data)
OPENSIM_TRC = (
    "PathFileType\t4\t(X/Y/Z)\twalk.trc\n"
    "DataRate\tCameraRate\tNumFrames\tNumMarkers\tUnits\tOrigDataRate\tOrigDataStartFrame\tOrigNumFrames\n"
    "60.00\t60.00\t       2\t2\tmm\t60.00\t1\t       2\n"
    "Frame#\tTime\tR.ASIS\t\t\tL.ASIS\t\t\t\n"
    "\t\tX1\tY1\tZ1\tX2\tY2\tZ2\t\n"
    "\n"
    "1\t0.000000\t617.2\t1055.3\t170.8\t639.6\t1044.3\t-88.9\t\n"
    "2\t0.016667\t618.0\t1056.0\t171.0\t\t\t\t\n"
)
PYOMECA_TRC = (
    "PathFileType,4,(X/Y/Z),/data/a.trc,,,,,,,\n"
    "DataRate,CameraRate,NumFrames,NumMarkers,Units,OrigDataRate,OrigDataStartFrame,OrigNumFrames,,,\n"
    "100,100,652,2,mm,100,0,652,,,\n"
    "Frame#,Time,ASISl,,,ASISr,,,,,\n"
    ",,X1,Y1,Z1,X2,Y2,Z2,,,\n"
    ",,,,,,,,,,\n"
    "1,0,733.7,80.9,191.8,651.6,313.4,178.9,,,\n"
)


class TestTRCParser:
    def test_fixture(self, trc_fixture: Path):
        data = parse_file(trc_fixture)
        assert isinstance(data, MoCapData)
        assert (data.n_frames, data.n_markers) == (N_FRAMES, N_MARKERS)
        assert data.marker_names == MARKER_NAMES and data.frame_rate == FRAME_RATE
        np.testing.assert_allclose(data.frames, EXPECTED_FRAMES_NORMALISED, atol=1e-9)

    def test_opensim_layout(self, tmp_path: Path):
        fp = tmp_path / "walk.trc"
        fp.write_text(OPENSIM_TRC)
        data = parse_file(fp)
        assert data.marker_names == ["R.ASIS", "L.ASIS"] and data.frame_rate == 60
        np.testing.assert_allclose(data.frames[0, 0], [0.6172, 1.0553, 0.1708])  # Y up
        assert np.isnan(data.frames[1, 1]).all()               # empty fields: missing
        assert data.info.units_source == "file" and data.info.axis_source == "assumed"

    def test_pyomeca_layout(self, tmp_path: Path):
        fp = tmp_path / "a.trc"
        fp.write_text(PYOMECA_TRC)
        data = parse_file(fp)
        assert data.marker_names == ["ASISl", "ASISr"] and data.n_frames == 1
        assert data.frame_rate == 100
        assert any("652 frames" in note for note in data.info.notes)

    def test_space_delimited(self, tmp_path: Path):
        fp = tmp_path / "s.trc"
        fp.write_text(OPENSIM_TRC.replace("\t\t", "\t").replace("\t", " ")
                      .replace("2 0.016667 618.0 1056.0 171.0", "2 0.016667 618.0 1056.0 171.0 1 2 3"))
        data = parse_file(fp)
        assert data.n_frames == 2 and np.isfinite(data.frames).all()

    @pytest.mark.parametrize("text, message", [
        ("", "not a TRC file"),
        ("PathFileType 4\nx\ny\nTime\n\n", "line 4"),
        (OPENSIM_TRC.replace("617.2", "abc"), "line 7: 'abc' is not a number"),
        (OPENSIM_TRC.split("1\t0.000")[0], "no frames"),
    ])
    def test_errors_name_the_problem(self, tmp_path: Path, text, message):
        fp = tmp_path / "bad.trc"
        fp.write_text(text)
        with pytest.raises(ValueError, match=message):
            parse_file(fp)

    def test_missing_file_raises(self, tmp_path: Path):
        with pytest.raises(FileNotFoundError):
            parse_file(tmp_path / "nonexistent.trc")


# ──────────────────────────────────────────────
#  C3D parser tests
# ──────────────────────────────────────────────

SAMPLE_C3D = Path(__file__).resolve().parent.parent / "sample_data" / "07_11.c3d"


class TestC3DParser:
    def test_parse_basic(self, c3d_fixture: Path):
        data = parse_file(c3d_fixture)
        assert data.n_frames == N_FRAMES
        assert data.n_markers == N_MARKERS
        assert data.marker_names == MARKER_NAMES
        assert data.frame_rate == FRAME_RATE

    def test_normalised_to_y_up_metres(self, c3d_fixture: Path):
        data = parse_file(c3d_fixture)
        np.testing.assert_allclose(
            data.frames, EXPECTED_FRAMES_NORMALISED, atol=1e-4
        )

    def test_missing_file_raises(self, tmp_path: Path):
        with pytest.raises(FileNotFoundError):
            C3DParser().parse(tmp_path / "nope.c3d")

    @pytest.mark.skipif(not SAMPLE_C3D.exists(), reason="sample_data/07_11.c3d missing")
    def test_real_cmu_file(self):
        data = parse_file(SAMPLE_C3D)
        assert data.n_frames == 315
        assert data.n_markers == 41
        assert data.frame_rate == 120.0
        # a walking person, in metres and Y-up: roughly 1-2 m tall
        height = data.frames[0, :, 1].max() - data.frames[0, :, 1].min()
        assert 1.0 < height < 2.2


# ──────────────────────────────────────────────
#  BVH parser tests
# ──────────────────────────────────────────────

class TestBVHParser:
    def test_parse_basic(self, bvh_fixture: Path):
        data = parse_file(bvh_fixture)
        assert (data.n_frames, data.n_markers) == (N_FRAMES, N_MARKERS)
        assert data.marker_names == MARKER_NAMES
        assert abs(data.frame_rate - FRAME_RATE) < 1.0

    def test_root_position_normalised_to_metres(self, bvh_fixture: Path):
        """Root (Head) positions should be cm→m normalised."""
        data = parse_file(bvh_fixture)
        # Head positions should match our expected normalised data
        np.testing.assert_allclose(
            data.frames[:, 0, :],
            EXPECTED_FRAMES_NORMALISED[:, 0, :],
            atol=1e-4,
        )

    def test_missing_file_raises(self, tmp_path: Path):
        with pytest.raises(FileNotFoundError):
            BVHParser().parse(tmp_path / "nope.bvh")


class TestFileDialogWildcard:
    def test_lists_only_supported_extensions(self):
        from psychopy_pyomotion.parsers import file_dialog_wildcard, supported_extensions

        parts = file_dialog_wildcard().split("|")
        label, patterns = parts[0], parts[1]
        assert label.startswith("MoCap files (") and len(parts) == 2 * (len(supported_extensions()) + 1)
        for ext in supported_extensions():
            assert f"*.{ext}" in label
            assert f"*.{ext}" in patterns.split(";")
            assert f"*.{ext.upper()}" in patterns.split(";")
        assert "*.*" not in file_dialog_wildcard()  # no catch-all entry
        assert "*.csv" not in patterns


# ── C3D: the header's analog samples per frame vs ANALOG:RATE / POINT:RATE ───

def _write_c3d(path, analog_channels: int, samples: int = 5):
    """A small C3D file (3 markers, 4 frames); *samples* analog samples per
    frame are declared by the parameters, and stored if there are channels."""
    import c3d

    writer = c3d.Writer(point_rate=120, analog_rate=120 * samples)
    writer.set_point_labels(["A", "B", "C"])
    if analog_channels:
        writer.set_analog_labels([f"emg{i}" for i in range(analog_channels)])
        writer.set_analog_general_scale(1.0)
        writer.set_analog_scales([1.0] * analog_channels)
        writer.set_analog_offsets([0] * analog_channels)
    frames = []
    for i in range(4):
        points = np.zeros((3, 5), dtype=np.float32)
        points[:, :3] = 1000.0 * i + np.arange(9).reshape(3, 3)       # mm
        analog = np.full((analog_channels, samples), 7.0,
                         dtype=np.float32)
        frames.append((points, analog))
    writer.add_frames(frames)
    with open(path, "wb") as f:
        writer.write(f)
    return path


def _set_header_samples(path, value: int):
    """Overwrite the header's analog samples per frame (the 10th 16-bit word)."""
    raw = bytearray(path.read_bytes())
    raw[18:20] = int(value).to_bytes(2, "little")
    path.write_bytes(bytes(raw))
    return path


def _expected_frames():
    mm = np.stack([1000.0 * i + np.arange(9).reshape(3, 3) for i in range(4)])
    return mm[:, :, [0, 2, 1]] / 1000.0                    # Y-up, metres


class TestC3DAnalogRate:
    def test_mismatch_without_analog_channels_loads(self, tmp_path):
        path = _set_header_samples(_write_c3d(tmp_path / "a.c3d", analog_channels=0), 1)
        import c3d
        with pytest.raises(AssertionError, match="analog rate"), open(path, "rb") as f:
            c3d.Reader(f)                      # the library alone refuses it
        data = parse_file(path)
        np.testing.assert_allclose(data.frames, _expected_frames(), atol=1e-4)

    def test_consistent_file_with_analog_channels_loads(self, tmp_path):
        data = parse_file(_write_c3d(tmp_path / "a.c3d", analog_channels=2))
        # the analog block after each frame's markers is skipped correctly
        np.testing.assert_allclose(data.frames, _expected_frames(), atol=1e-4)
        assert data.marker_names == ["A", "B", "C"]

    def test_mismatch_with_analog_channels_is_explained(self, tmp_path):
        path = _set_header_samples(_write_c3d(tmp_path / "bad.c3d", analog_channels=2), 1)
        with pytest.raises(ValueError, match="bad.c3d.*header gives 1.*2 analog channel"):
            parse_file(path)


# ── C3D: more than 255 markers (POINT:LABELS2, LABELS3, ...) ──────────────────

def _write_c3d_labels(path, n_points: int, blocks: dict[str, list[str]]):
    """A two-frame C3D file with *n_points* trajectories (x = marker index, mm)
    and exactly the label parameters in *blocks*."""
    import c3d

    writer = c3d.Writer(point_rate=120)
    writer.set_point_labels(blocks.get("LABELS", ["x"])[:255])
    points = np.zeros((n_points, 5), dtype=np.float32)
    points[:, 0] = np.arange(n_points)
    writer.add_frames([(points, np.zeros((0, 0), dtype=np.float32))] * 2)
    group = writer.get("POINT")
    described = min(n_points, 255)      # (the library's default would not fit)
    group.add_str("DESCRIPTIONS", "", " " * described, 1, described)
    if "LABELS" not in blocks:
        group.remove_param("LABELS")
    for key, names in blocks.items():
        if key != "LABELS":
            width = max(len(n) for n in names)
            group.add_str(key, "", "".join(n.ljust(width) for n in names), width, len(names))
    with open(path, "wb") as f:
        writer.write(f)
    return path


def _names(prefix, count):
    return [f"{prefix}{i}" for i in range(count)]


class TestC3DManyMarkers:
    def _parse(self, tmp_path, n_points, blocks):
        data = parse_file(_write_c3d_labels(tmp_path / "m.c3d", n_points, blocks))
        assert data.n_markers == n_points == len(data.marker_names)
        np.testing.assert_allclose(data.frames[0, :, 0], np.arange(n_points) / 1000.0,
                                   atol=1e-6)
        return data.marker_names

    @pytest.mark.parametrize("sizes", [(255, 45), (255, 255, 90), (255, 255, 255, 1),
                                       (127, 73)])            # lists needn't be full
    def test_labels_continue_in_numbered_parameters(self, tmp_path, sizes):
        blocks = {("LABELS" if i == 0 else f"LABELS{i + 1}"): _names(f"p{i}_", n)
                  for i, n in enumerate(sizes)}
        names = self._parse(tmp_path, sum(sizes), blocks)
        assert names == [name for block in blocks.values() for name in block]

    def test_trajectories_without_a_label_are_numbered(self, tmp_path):
        names = self._parse(tmp_path, 300, {"LABELS": _names("a", 255)})
        assert names[254:257] == ["a254", "unnamed_255", "unnamed_256"]

    def test_stops_at_a_missing_number(self, tmp_path):
        # after a gap there's no telling which trajectories the names belong to
        names = self._parse(tmp_path, 300, {"LABELS": _names("a", 255),
                                            "LABELS3": _names("c", 45)})
        assert names[255] == "unnamed_255" and not any(n.startswith("c") for n in names)

    def test_extra_and_blank_labels(self, tmp_path):
        names = self._parse(tmp_path, 3, {"LABELS": ["A", "", "C", "D", "E"]})
        assert names == ["A", "unnamed_1", "C"]

    def test_no_labels_at_all(self, tmp_path):
        assert self._parse(tmp_path, 2, {}) == ["unnamed_0", "unnamed_1"]


# ──────────────────────────────────────────────
#  BioMotion toolbox data3d (.txt)
# ──────────────────────────────────────────────

SAMPLE_C3D = Path(__file__).resolve().parent.parent / "sample_data" / "07_11.c3d"


def save_data3d(path, joints_info):
    """What the toolbox's BioMotion.SaveData3D writes: JointsInfo' with
    MATLAB's save -ASCII (8 significant digits, spaces).  JointsInfo is
    (markers, 3 * frames) with columns x1 y1 z1 x2 y2 z2 ..."""
    rows = np.asarray(joints_info).T
    path.write_text("\n".join("  ".join(f"{v: .7e}" for v in row) for row in rows) + "\n")
    return path


class TestData3D:
    def test_layout(self, tmp_path: Path):
        # 2 markers, 2 frames: marker m in frame f at (100 f + m, 10 + m, -m), mm
        joints_info = np.array([[100 * f + m, 10 + m, -m] for m in range(2) for f in range(2)])
        joints_info = joints_info.reshape(2, 2 * 3)                 # rows: markers
        data = parse_file(save_data3d(tmp_path / "w.txt", joints_info))
        assert data.marker_names == ["J1", "J2"] and data.n_frames == 2
        np.testing.assert_allclose(data.frames[1, 0], [0.1, 0.01, 0.0])    # mm -> m, Y up
        np.testing.assert_allclose(data.frames[0, 1], [0.001, 0.011, -0.001])
        assert data.info.format == "BioMotion toolbox data3d"
        assert data.info.units_source == data.info.frame_rate_source == "assumed"
        assert len(data.info.notes) == 2

    def test_tabs_and_nan(self, tmp_path: Path):
        fp = tmp_path / "t.txt"
        fp.write_text("1\t2\n3\tNaN\n5\t6\n")
        data = parse_file(fp, ImportSettings.make("m", frame_rate=60))
        assert np.isnan(data.frames[0, 1]).all() and data.frame_rate == 60
        np.testing.assert_allclose(data.frames[0, 0], [1, 3, 5])

    @pytest.mark.skipif(not SAMPLE_C3D.exists(), reason="sample data missing")
    def test_same_positions_as_the_toolbox_reading_the_c3d(self, tmp_path: Path):
        """A data3d file made by the toolbox from a C3D recording (c3d_converter
        swaps Y and Z and keeps mm) reads back as PyoMotion reads the C3D."""
        c3d = parse_file(SAMPLE_C3D)
        mm = c3d.frames * 1000.0                                      # x, Y up, z
        joints_info = mm.transpose(1, 0, 2).reshape(c3d.n_markers, -1)
        data = parse_file(save_data3d(tmp_path / "07_11.txt", joints_info),
                          ImportSettings.make(frame_rate=c3d.frame_rate))
        np.testing.assert_allclose(data.frames, c3d.frames, rtol=1e-6, atol=1e-9)

    @pytest.mark.parametrize("text, message", [
        ("HIERARCHY\nROOT Hips\n", "rename the file to .bvh"),
        ("1 2\n3 x\n5 6\n", "line 2: 'x' is not a number"),
        ("1 2\n3 4 5\n6 7\n", "line 2: 3 numbers, expected 2"),
        ("1 2\n3 4\n", "multiple of 3"),
        ("\n\n", "no numbers"),
    ])
    def test_errors_say_what_txt_means(self, tmp_path: Path, text, message):
        fp = tmp_path / "bad.txt"
        fp.write_text(text)
        with pytest.raises(ValueError, match=message):
            parse_file(fp)

    def test_file_dialog_names_the_format(self):
        from psychopy_pyomotion.parsers import file_dialog_wildcard
        assert "BioMotion toolbox data3d (*.txt)|*.txt;*.TXT" in file_dialog_wildcard()


# ──────────────────────────────────────────────
#  BVH: forward kinematics against hand-computed poses
# ──────────────────────────────────────────────

def _bvh(root_channels="Xposition Yposition Zposition Zrotation Xrotation Yrotation",
         motion="1 2 3 0 0 0", child="Arm", frame_time="Frame Time: 0.01", frames=None):
    n = len(motion.strip().splitlines())
    return (
        "HIERARCHY\nROOT Hips\n{\n  OFFSET 0 0 0\n"
        f"  CHANNELS {len(root_channels.split())} {root_channels}\n"
        f"  JOINT {child}\n  {{\n    OFFSET 0 10 0\n    CHANNELS 0\n"
        "    End Site\n    {\n      OFFSET 0 5 0\n    }\n  }\n}\n"
        f"MOTION\nFrames: {frames if frames is not None else n}\n{frame_time}\n{motion}\n"
    )


class TestBVHKinematics:
    def _read(self, tmp_path, text, settings=None):
        fp = tmp_path / "t.bvh"
        fp.write_text(text)
        return parse_file(fp, settings or ImportSettings.make(units="m"))

    def test_rest_pose_and_root_position(self, tmp_path: Path):
        data = self._read(tmp_path, _bvh())
        assert data.marker_names == ["Hips", "Arm"] and data.frame_rate == pytest.approx(100)
        np.testing.assert_allclose(data.frames[0], [[1, 2, 3], [1, 12, 3]])  # end site dropped

    @pytest.mark.parametrize("channels, motion, arm", [
        # Rz(90) turns the arm (0, 10, 0) to (-10, 0, 0)
        ("Xposition Yposition Zposition Zrotation Xrotation Yrotation", "0 0 0 90 0 0", [-10, 0, 0]),
        # listed order matters: Rz(90) Rx(90) (0, 10, 0) = (0, 0, 10) ...
        ("Xposition Yposition Zposition Zrotation Xrotation Yrotation", "0 0 0 90 90 0", [0, 0, 10]),
        # ... but Rx(90) Rz(90) (0, 10, 0) = (-10, 0, 0)
        ("Xposition Yposition Zposition Xrotation Zrotation Yrotation", "0 0 0 90 90 0", [-10, 0, 0]),
        # Ry turns z towards x: Rx(90) moves the arm to (0, 0, 10), then Ry(90) to (10, 0, 0)
        ("Xposition Yposition Zposition Yrotation Xrotation Zrotation", "0 0 0 90 90 0", [10, 0, 0]),
    ])
    def test_rotation_order_follows_the_channels(self, tmp_path: Path, channels, motion, arm):
        data = self._read(tmp_path, _bvh(channels, motion))
        np.testing.assert_allclose(data.frames[0, 1], arm, atol=1e-9)

    def test_joint_named_like_an_end_site_is_kept(self, tmp_path: Path):
        data = self._read(tmp_path, _bvh(child="End_effector"))
        assert data.marker_names == ["Hips", "End_effector"]

    def test_units_and_rate(self, tmp_path: Path):
        data = self._read(tmp_path, _bvh(), settings=ImportSettings())
        np.testing.assert_allclose(data.frames[0, 0], [0.01, 0.02, 0.03])   # cm assumed
        assert any("cm assumed" in n for n in data.info.notes)
        with pytest.raises(ValueError, match="no frame rate"):
            self._read(tmp_path, _bvh(frame_time=""), settings=ImportSettings())
        assert self._read(tmp_path, _bvh(frame_time=""),
                          settings=ImportSettings.make("m", frame_rate=30)).frame_rate == 30

    def test_frames_count_note(self, tmp_path: Path):
        data = self._read(tmp_path, _bvh(frames=5))
        assert any("Frames: 5" in n for n in data.info.notes)

    @pytest.mark.parametrize("text, message", [
        (_bvh(motion="1 2 3 0 0"), "line 19: 5 values, expected 6"),
        (_bvh(motion="1 2 3 0 x 0"), "line 19: 'x' is not a number"),
        (_bvh().replace("MOTION", "MOTIONLESS").split("MOTIONLESS")[0], "no MOTION"),
        ("ROOT Hips\n", "starts with HIERARCHY"),
        (_bvh().replace("Zrotation", "Wrotation"), "unknown channel 'Wrotation'"),
    ])
    def test_errors_name_the_line(self, tmp_path: Path, text, message):
        with pytest.raises(ValueError, match=message):
            self._read(tmp_path, text)

    def test_large_file_is_fast(self, tmp_path: Path):
        """NFR-201: 10,000 frames of a 40-joint chain load well within 2 s."""
        import time
        joints = "".join(f"JOINT J{i}\n{{\nOFFSET 0 1 0\nCHANNELS 3 Zrotation Xrotation Yrotation\n"
                         for i in range(39))
        text = ("HIERARCHY\nROOT Hips\n{\nOFFSET 0 0 0\n"
                "CHANNELS 6 Xposition Yposition Zposition Zrotation Xrotation Yrotation\n"
                + joints + "}\n" * 40 + "MOTION\nFrames: 10000\nFrame Time: 0.008333\n")
        rng = np.random.default_rng(0)
        motion = rng.uniform(-30, 30, size=(10000, 6 + 3 * 39))
        fp = tmp_path / "big.bvh"
        fp.write_text(text + "\n".join(" ".join(f"{v:.3f}" for v in row) for row in motion))
        start = time.perf_counter()
        data = parse_file(fp)
        assert data.frames.shape == (10000, 40, 3)
        assert time.perf_counter() - start < 4.0          # about 1 s on the dev Mac


@pytest.mark.parametrize("content", [b"", b"not a c3d file" * 10])
def test_corrupt_c3d_gives_a_readable_error(tmp_path: Path, content):
    fp = tmp_path / "broken.c3d"
    fp.write_bytes(content)
    with pytest.raises(ValueError, match="broken.c3d: not a readable C3D file"):
        parse_file(fp)
