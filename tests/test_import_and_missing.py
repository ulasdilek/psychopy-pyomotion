"""Import settings and missing data (V3 SRS AD-18, AD-20, AD-21; TR-200, TR-203)."""

from __future__ import annotations

import numpy as np
import pytest

from psychopy_pyomotion.parsers import ImportSettings, parse_file
from psychopy_pyomotion.parsers.import_settings import (
    SOURCE_ASSUMED, SOURCE_FILE, SOURCE_FORMAT, SOURCE_SETTINGS, RawData, finalize,
)
from psychopy_pyomotion.preview.window import WindowSpec
from psychopy_pyomotion.runtime import PyoMotionStim
from psychopy_pyomotion.utils.missing import figure_height, first_recorded, interpolate_gaps

NAN = np.nan


# ── finalize: where units, axis and rate come from ────────────────────────────

def _raw(**kw):
    positions = np.array([[[1.0, 2.0, 3.0]]])
    return RawData(format="X", positions=positions, marker_names=["A"], **kw)


class TestFinalize:
    def test_from_the_file(self):
        data = finalize(_raw(units="mm", vertical_axis="Z", frame_rate=100), None, "f")
        np.testing.assert_allclose(data.frames[0, 0], [0.001, 0.003, 0.002])  # Z up -> Y up
        info = data.info
        assert (info.units_source, info.axis_source, info.frame_rate_source) == (SOURCE_FILE,) * 3
        assert data.frame_rate == 100 and info.notes == []

    def test_settings_override_the_file(self):
        settings = ImportSettings.make("cm", "Y", 50)
        data = finalize(_raw(units="mm", vertical_axis="Z", frame_rate=100), settings, "f")
        np.testing.assert_allclose(data.frames[0, 0], [0.01, 0.02, 0.03])
        assert data.frame_rate == 50
        assert {data.info.units_source, data.info.axis_source,
                data.info.frame_rate_source} == {SOURCE_SETTINGS}

    def test_defaults_and_notes(self):
        data = finalize(_raw(default_units="in", default_units_source=SOURCE_ASSUMED,
                             default_axis="Y"), None, "walker.txt")
        np.testing.assert_allclose(data.frames[0, 0], np.array([1, 2, 3]) * 0.0254)
        assert data.info.axis_source == SOURCE_FORMAT                  # no note
        assert data.frame_rate == 120 and data.info.frame_rate_source == SOURCE_ASSUMED
        assert data.info.notes == ["walker.txt states no units; in assumed.",
                                   "walker.txt states no frame rate; 120 Hz assumed."]

    def test_required_rate(self):
        with pytest.raises(ValueError, match="no frame rate"):
            finalize(_raw(rate_required=True), None, "f")
        assert finalize(_raw(rate_required=True), ImportSettings.make(frame_rate=30),
                        "f").frame_rate == 30

    @pytest.mark.parametrize("kwargs", [dict(units="furlong"), dict(vertical_axis="X"),
                                        dict(frame_rate=0), dict(frame_rate="fast")])
    def test_invalid_settings(self, kwargs):
        with pytest.raises(ValueError):
            ImportSettings.make(**kwargs)

    def test_from_file_means_none(self):
        assert ImportSettings.make("from file", "from file", "") == ImportSettings()


# ── C3D: units and gaps ───────────────────────────────────────────────────────

def _write_c3d(path, units="mm", invalid=()):
    """3 markers, 4 frames; marker m at x = 100 * (m + 1) in the file's units;
    (frame, marker) pairs in *invalid* are not recorded."""
    import c3d

    writer = c3d.Writer(point_rate=100)
    writer.set_point_labels(["A", "B", "C"])
    frames = []
    for f in range(4):
        points = np.zeros((3, 5), dtype=np.float32)
        points[:, 0] = [100.0, 200.0, 300.0]
        points[:, 2] = 1000.0 + f                    # Z (up)
        for frame, marker in invalid:
            if frame == f:
                points[marker, 3] = -1               # residual < 0: not recorded
        frames.append((points, np.zeros((0, 0), dtype=np.float32)))
    writer.add_frames(frames)
    writer.point_group.add_str("UNITS", "", units, len(units))
    with open(path, "wb") as f:
        writer.write(f)
    return path


class TestC3D:
    def test_units_from_the_file(self, tmp_path):
        data = parse_file(_write_c3d(tmp_path / "m.c3d", units="m"))
        assert data.frames[0, 0, 0] == pytest.approx(100.0)            # metres already
        assert data.info.units == "m" and data.info.units_source == SOURCE_FILE

    def test_unknown_units_assumed_mm(self, tmp_path):
        data = parse_file(_write_c3d(tmp_path / "u.c3d", units="parsecs"))
        assert data.frames[0, 0, 0] == pytest.approx(0.1)
        assert data.info.units_source == SOURCE_ASSUMED
        assert any("POINT:UNITS" in n for n in data.info.notes)

    def test_invalid_samples_are_nan(self, tmp_path):
        data = parse_file(_write_c3d(tmp_path / "g.c3d", invalid=[(1, 0), (2, 2)]))
        missing = np.isnan(data.frames).any(axis=2)
        assert missing.tolist() == [[False] * 3, [True, False, False],
                                    [False, False, True], [False] * 3]


# ── missing-data helpers ──────────────────────────────────────────────────────

class TestHelpers:
    def test_interpolate(self):
        x = np.array([NAN, 1.0, NAN, NAN, 4.0, NAN])
        frames = np.stack([np.stack([x, x * 2, x * 3], axis=1),
                           np.full((6, 3), NAN)], axis=1)               # marker 1: never
        out = interpolate_gaps(frames)
        np.testing.assert_allclose(out[:, 0, 0], [1, 1, 2, 3, 4, 4])   # edges held
        np.testing.assert_allclose(out[:, 0, 1], [2, 2, 4, 6, 8, 8])
        assert np.isnan(out[:, 1]).all()
        assert np.isnan(frames[0, 0, 0])                               # input untouched

    def test_first_recorded_and_height(self):
        frames = np.array([[[NAN, NAN, NAN], [0, 0, 0]],
                           [[1, 5, 1], [NAN, NAN, NAN]]], dtype=float)
        np.testing.assert_allclose(first_recorded(frames), [[1, 5, 1], [0, 0, 0]])
        assert figure_height(frames) == 0.0           # one marker per frame: no extent
        assert figure_height(np.full((2, 2, 3), NAN)) == 0.0


# ── runtime ───────────────────────────────────────────────────────────────────

def _gappy(tmp_path):
    """Two markers 1 m apart vertically; the head is missing in frame 1 and
    the C3D 'gap at the origin' would have been far below the figure."""
    return _write_c3d(tmp_path / "gap.c3d", invalid=[(1, 0)])


WINDOW = WindowSpec(size=(800, 600), units="height")


def _stim(path, **kw):
    stim = PyoMotionStim(WINDOW, mocap_path=str(path), anchor="none", **kw)
    stim.load(seed=1)
    stim.begin_routine()
    return stim


class TestRuntimeMissing:
    def test_dont_draw_is_the_default(self, tmp_path):
        stim = _stim(_gappy(tmp_path), scale=0.001)
        stim.seek(1)
        positions = stim.get_frame_positions_2d()
        assert np.isnan(positions[0]).all() and np.isfinite(positions[1:]).all()

    def test_interpolate(self, tmp_path):
        stim = _stim(_gappy(tmp_path), scale=0.001, missing_data="interpolate")
        positions = []
        for frame in range(3):
            stim.seek(frame)
            positions.append(stim.get_frame_positions_2d()[0])
        assert np.isfinite(positions[1]).all()
        np.testing.assert_allclose(positions[1], (positions[0] + positions[2]) / 2)

    def test_draw_at_position(self, tmp_path):
        stim = _stim(_gappy(tmp_path), scale=0.001, missing_data="draw at position",
                     missing_position=(0.3, -0.4), position=(5, 5, 0))
        stim.seek(1)
        np.testing.assert_allclose(stim.get_frame_positions_2d()[0], [0.3, -0.4])

    def test_auto_scale_ignores_gaps(self, tmp_path):
        """A gap no longer counts as a point at the origin: the 'figure'
        (one frame, all at x = 100..300 mm, z = 1000 mm) is 0 mm tall, and with
        gaps at (0, 0, 0) it was 1 m tall."""
        stim = _stim(_write_c3d(tmp_path / "flat.c3d", invalid=[(0, 1)]))
        assert stim._active.height_mm("don't draw") == 0.0

    @pytest.mark.parametrize("value", ["sometimes", None])
    def test_invalid_mode(self, tmp_path, value):
        stim = _stim(_gappy(tmp_path), scale=0.001)
        with pytest.raises(ValueError, match="missing_data"):
            stim.setMissingData(value)
        with pytest.raises(ValueError, match="missing_position"):
            stim.setMissingPosition((1, 2, 3))

    def test_scramble_area_with_a_marker_missing_at_the_start(self, tmp_path):
        stim = _stim(_write_c3d(tmp_path / "late.c3d", invalid=[(0, 0)]), scale=0.001,
                     spatial_scramble_amount=1, scramble_area=(0.1, 0.1))
        stim.seek(2)
        assert np.isfinite(stim.get_frame_positions_2d()).all()

    def test_import_settings_reach_the_parser(self, tmp_path):
        stim = _stim(_write_c3d(tmp_path / "s.c3d"), scale=0.001, file_units="cm",
                     vertical_axis="Y", frame_rate=25)
        assert stim._data.frame_rate == 25
        assert stim._data.frames[0, 0, 0] == pytest.approx(1.0)       # 100 cm
        with pytest.raises(ValueError, match="frame rate"):
            PyoMotionStim(WINDOW, mocap_path="x.c3d", frame_rate=-1)


def test_names_are_unique_and_non_empty():
    raw = RawData(format="X", positions=np.zeros((1, 5, 3)),
                  marker_names=["A", "", "A", "A#2", "A"])
    data = finalize(raw, ImportSettings.make("m", "Y", 100), "f")
    assert data.marker_names == ["A", "unnamed_1", "A#2", "A#2#2", "A#3"]
    assert any("repeated marker names" in n for n in data.info.notes)


def test_files_of_different_formats_in_one_component(tmp_path):
    """FR-207: a C3D and a TRC file side by side, at one 'all files' scale."""
    from psychopy_pyomotion.parsers.trc_parser import write_trc
    c3d = _write_c3d(tmp_path / "a.c3d")                       # mm, Z up
    trc = write_trc(tmp_path / "b.trc", ["A", "B"], [[[0, 0, 0], [0, 2000, 0]]], units="mm")
    stim = PyoMotionStim(WINDOW, mocap_path=str(c3d), preload=[str(trc)], verbose=False)
    stim.load(seed=1)
    assert {ds.data.info.format for ds in stim._datasets.values()} == {"C3D", "TRC"}
    assert stim._auto_scale_height_mm() == pytest.approx(2000)   # the TRC figure is tallest
