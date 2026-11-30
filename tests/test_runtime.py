"""Tests for the PyoMotionStim runtime class and projection utilities.

These run without a PsychoPy window: drawing is not exercised here, and
window-dependent features (automatic scale / marker size) use a fake window.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pytest

from psychopy_pyomotion.preview.window import WindowSpec
from conftest import write_trc
from psychopy_pyomotion.runtime import PyoMotionStim
from psychopy_pyomotion.utils.projection import (
    orthographic_project,
    rotation_matrix_euler,
    transform_points,
)


class FakeWin:
    """Minimal stand-in for a PsychoPy window (size in pixels, units and the
    autoDraw lists)."""

    def __init__(self, size=(800, 600), units="pix", useRetina=False):
        self.size = np.array(size)
        self.units = units
        self.useRetina = useRetina
        self._toDraw = []
        self._toDrawDepths = []


def make_stim(path: Path, **kwargs) -> PyoMotionStim:
    kwargs.setdefault("scale", 1.0)
    return PyoMotionStim(win=kwargs.pop("win", None), name="test",
                         mocap_path=str(path), **kwargs)


# ──────────────────────────────────────────────
#  Projection / transform tests
# ──────────────────────────────────────────────

class TestOrthographicProject:
    def test_discards_z(self):
        pts = np.array([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]])
        result = orthographic_project(pts)
        assert result.shape == (2, 2)
        np.testing.assert_array_equal(result, [[1.0, 2.0], [4.0, 5.0]])

    def test_returns_copy(self):
        pts = np.array([[1.0, 2.0, 3.0]])
        result = orthographic_project(pts)
        result[0, 0] = 999.0
        assert pts[0, 0] == 1.0


class TestRotationMatrix:
    def test_identity(self):
        rot = rotation_matrix_euler(0, 0, 0)
        np.testing.assert_allclose(rot, np.eye(3), atol=1e-10)

    def test_90_yaw(self):
        rot = rotation_matrix_euler(0, 0, 90)
        # Yaw 90° around Y: x→z, z→-x
        point = np.array([1.0, 0.0, 0.0])
        rotated = rot @ point
        np.testing.assert_allclose(rotated, [0.0, 0.0, -1.0], atol=1e-10)

    def test_orthogonal(self):
        rot = rotation_matrix_euler(30, 45, 60)
        np.testing.assert_allclose(rot.T @ rot, np.eye(3), atol=1e-10)


class TestTransformPoints:
    def test_identity_transform(self):
        pts = np.array([[1.0, 2.0, 3.0]])
        result = transform_points(pts)
        np.testing.assert_allclose(result, pts, atol=1e-10)

    def test_scale(self):
        pts = np.array([[1.0, 2.0, 3.0]])
        result = transform_points(pts, scale=(2, 3, 4))
        np.testing.assert_allclose(result, [[2.0, 6.0, 12.0]], atol=1e-10)

    def test_translation(self):
        pts = np.array([[0.0, 0.0, 0.0]])
        result = transform_points(pts, position=(1, 2, 3))
        np.testing.assert_allclose(result, [[1.0, 2.0, 3.0]], atol=1e-10)


# ──────────────────────────────────────────────
#  Loading
# ──────────────────────────────────────────────

class TestLoading:
    def test_load_csv(self, trc_fixture: Path):
        stim = make_stim(trc_fixture)
        stim.load(seed=42)
        assert stim._data.n_frames == 5
        assert stim._data.n_markers == 3

    def test_load_with_marker_selection(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, marker_selection="Head, LHand")
        stim.load(seed=42)
        assert stim._marker_indices == [0, 1]

    def test_marker_selection_by_index(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, marker_selection="2, Head")
        stim.load(seed=42)
        assert stim._marker_indices == [2, 0]

    def test_load_invalid_marker_raises(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, marker_selection="NonExistent")
        with pytest.raises(ValueError, match="markers not found"):
            stim.load(seed=42)

    def test_load_error_is_logged(self, trc_fixture: Path, caplog):
        stim = make_stim(trc_fixture, marker_selection="NonExistent")
        with caplog.at_level(logging.ERROR), pytest.raises(ValueError):
            stim.load(seed=42)
        assert any(r.levelno == logging.ERROR and "test" in r.getMessage()
                   for r in caplog.records)

    @pytest.mark.parametrize("limit,logged", [(10, True), (50 * 1024 * 1024, False)])
    def test_large_file_message(self, trc_fixture: Path, caplog, monkeypatch, limit, logged):
        monkeypatch.setattr("psychopy_pyomotion.runtime.LARGE_FILE_BYTES", limit)
        stim = make_stim(trc_fixture)
        with caplog.at_level(logging.INFO):
            stim.load(seed=42)
        assert any(r.levelno == logging.INFO and "large MoCap file" in r.getMessage()
                   for r in caplog.records) is logged

    def test_preload_summary_logged(self, trc_fixture: Path, caplog):
        stim = make_stim(trc_fixture)
        with caplog.at_level(logging.INFO):
            stim.load(seed=42)
        assert any("preloaded 1 MoCap file(s)" in r.getMessage() for r in caplog.records)

    def test_missing_file_raises(self, tmp_path: Path):
        stim = make_stim(tmp_path / "nope.trc")
        with pytest.raises(FileNotFoundError):
            stim.load(seed=42)

    def test_frame_range(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, frame_range=(1, 4))
        stim.load(seed=42)
        assert stim._data.n_frames == 3
        # first kept frame is original frame 1: Head x = 0.1
        assert stim._data.frames[0, 0, 0] == pytest.approx(0.1)

    def test_frame_range_open_stop(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, frame_range=(2, None))
        stim.load(seed=42)
        assert stim._data.n_frames == 3

    def test_frame_range_out_of_bounds_raises(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, frame_range=(2, 99))
        with pytest.raises(ValueError, match="frame_range"):
            stim.load(seed=42)

    def test_specific_marker_color_parsing(self, trc_fixture: Path):
        stim = make_stim(
            trc_fixture,
            specific_marker_color="Head = 1.0, 0.0, 0.0\nLHand = 0.0, 1.0, 0.0",
        )
        stim.load(seed=42)
        assert stim._color_map["Head"] == (1.0, 0.0, 0.0)
        assert stim._color_map["LHand"] == (0.0, 1.0, 0.0)

    def test_specific_color_unknown_marker_warns(self, trc_fixture: Path, caplog):
        stim = make_stim(trc_fixture, specific_marker_color="Tail = 1, 0, 0")
        with caplog.at_level(logging.WARNING):
            stim.load(seed=42)
        assert any("Tail" in r.getMessage() for r in caplog.records)

    def test_none_params_use_defaults(self, trc_fixture: Path):
        """Generated Builder code passes None for params updated every repeat/frame."""
        stim = make_stim(
            trc_fixture, position=None, rotation=None, marker_color=None,
            opacity=None, speed=None, spatial_scramble_amount=None,
            temporal_scramble=None, temporal_segments=None, noise_marker_count=None, marker_size=None,
        )
        assert stim.position == (0.0, 0.0, 0.0)
        assert stim.speed == 1.0
        assert stim.noise_marker_count == 0

    def test_temporal_flags_from_conditions_text(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, temporal_scramble="False", temporal_independent=1)
        assert stim.temporal_scramble is False and stim.temporal_independent is True
        with pytest.raises(ValueError, match="temporal_scramble"):
            stim.setTemporalScramble("maybe")

    @pytest.mark.parametrize("segments", [1, 6, 2.5])
    def test_temporal_segments_must_fit_the_played_frames(self, trc_fixture: Path, segments):
        stim = make_stim(trc_fixture, temporal_scramble=True, temporal_segments=segments)
        stim.load(seed=1)                          # 5 frames
        with pytest.raises(ValueError, match="temporal_segments"):
            stim.begin_routine()
        stim.setTemporalScramble(False)
        stim.begin_routine()                       # ignored while off

    def test_temporal_scramble_reorders_the_played_frames(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, temporal_scramble=True, temporal_segments=5)
        stim.load(seed=1)
        stim.begin_routine()
        original, shown = stim._data.frames, stim._frames
        assert not np.array_equal(shown, original)
        np.testing.assert_allclose(np.sort(shown, axis=0), np.sort(original, axis=0))

    def test_invalid_marker_shape_raises(self, trc_fixture: Path):
        with pytest.raises(ValueError, match="marker_shape"):
            make_stim(trc_fixture, marker_shape="star")

    @pytest.mark.parametrize("speed", [0, -1.0, float("nan")])
    def test_speed_must_be_positive(self, trc_fixture: Path, speed):
        # the dialog rejects these; scripts and $variables get the run-time check
        with pytest.raises(ValueError, match="speed"):
            make_stim(trc_fixture, speed=speed)
        stim = make_stim(trc_fixture)
        with pytest.raises(ValueError, match="speed"):
            stim.setSpeed(speed)
        assert stim.speed == 1.0

    @pytest.mark.parametrize("units,win_units,warned", [
        (None, "deg", True),            # from the window ("from exp settings")
        ("degFlat", "pix", True),
        ("pix", "deg", False),
        (None, "height", False),
    ])
    def test_degree_units_warning(self, trc_fixture: Path, caplog, units, win_units, warned):
        stim = make_stim(trc_fixture, win=FakeWin(units=win_units), units=units)
        with caplog.at_level(logging.WARNING):
            stim.load(seed=1)
        assert any("visual degrees" in r.getMessage() for r in caplog.records) is warned


# ──────────────────────────────────────────────
#  Scale (negative mirrors), auto-fit
# ──────────────────────────────────────────────

class TestScale:
    def test_scale_is_per_millimetre(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, scale=0.05, marker_selection="Head")
        stim.load(seed=42)
        stim.begin_routine()
        pos = stim.get_frame_positions_2d()
        # Head at frame 0 is (0.0, 1.7, 0.0) m = 1700 mm → 1700 * 0.05 = 85
        assert pos[0, 0] == pytest.approx(0.0)
        assert pos[0, 1] == pytest.approx(85.0)

    def test_scalar_and_vector_scale(self, trc_fixture: Path):
        assert make_stim(trc_fixture, scale=2.0).scale == (2.0, 2.0, 2.0)
        assert make_stim(trc_fixture, scale=[2.0]).scale == (2.0, 2.0, 2.0)
        assert make_stim(trc_fixture, scale=(1, 2, 3)).scale == (1.0, 2.0, 3.0)

    def test_negative_scale_mirrors_axes(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, scale=(-0.05, -0.05, 0.05), marker_selection="LHand")
        stim.load(seed=42)
        stim.begin_routine()
        pos = stim.get_frame_positions_2d()
        # LHand frame 0: (-0.3, 1.0, 0.2) m → (-15, 50) → mirrored (15, -50)
        np.testing.assert_allclose(pos[0], [15.0, -50.0])

    def test_auto_scale_fits_half_window_height(self, trc_fixture: Path):
        win = FakeWin(size=(800, 600), units="pix")
        stim = make_stim(trc_fixture, win=win, scale=None)
        stim.load(seed=42)
        # tallest frame: Head y 1.7 m − hands y 1.0 m = 700 mm → 300 px
        assert stim.scale[1] == pytest.approx(300.0 / 700.0)

    def test_auto_scale_on_retina_window(self, trc_fixture: Path):
        # PsychoPy 'pix' = 2 framebuffer pixels on Retina: a 1200x800 framebuffer
        # is a 400 'pix'-tall window, so half of it is 200 'pix'.
        win = FakeWin(size=(1600, 1200), units="pix", useRetina=True)
        stim = make_stim(trc_fixture, win=win, scale=None)
        stim.load(seed=42)
        assert stim.scale[1] == pytest.approx(300.0 / 700.0)  # 600 'pix' tall → 300
        assert stim.marker_size == pytest.approx(6.0)             # 1% of 600

    def test_auto_scale_in_height_units(self, trc_fixture: Path):
        win = FakeWin(size=(800, 600), units="height")
        stim = make_stim(trc_fixture, win=win, scale=None)  # units from window
        stim.load(seed=42)
        stim.begin_routine()
        pos = stim.get_frame_positions_2d()
        assert pos[:, 1].max() - pos[:, 1].min() == pytest.approx(0.5)

    def test_auto_scale_uses_max_per_frame_height_not_travel(self, tmp_path: Path):
        # Two markers 1 m apart vertically; the whole body rises 2 m over time.
        fp = write_trc(tmp_path / "jump.trc", ["A", "B"],
                       [[[0, 0.5 * f, 0], [0, 0.5 * f + 1.0, 0]] for f in range(5)])
        stim = make_stim(fp, win=FakeWin(size=(800, 600)), scale=None)
        stim.load(seed=1)
        # max per-frame height = 1000 mm → 300 px / 1000 mm
        assert stim.scale[1] == pytest.approx(0.3)

    def test_auto_scale_without_window_raises(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, scale=None)
        stim.load(seed=42)
        stim.begin_routine()
        with pytest.raises(RuntimeError, match="needs a window"):
            stim.get_frame_positions_2d()

    def test_set_scale_empty_means_auto(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, win=FakeWin(), scale=0.05)
        stim.load(seed=42)
        stim.setScale("")
        assert stim.scale[0] == pytest.approx(300.0 / 700.0)

    def test_fit_fraction(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, win=FakeWin(size=(800, 600)), scale=None,
                         auto_scale_fraction=0.8)
        stim.load(seed=1)
        assert stim.scale[1] == pytest.approx(0.8 * 600 / 700.0)
        assert make_stim(trc_fixture, auto_scale_fraction=None).auto_scale_fraction == 0.5
        with pytest.raises(ValueError, match="auto_scale_fraction"):
            make_stim(trc_fixture, auto_scale_fraction=0)

    def test_scale_factor_multiplies_and_mirrors_auto_scale(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, win=FakeWin(size=(800, 600)), scale=None,
                         scale_factor=(-2, 1, 1))
        stim.load(seed=1)
        fit = 300.0 / 700.0
        np.testing.assert_allclose(stim.scale, (-2 * fit, fit, fit))
        stim.setScaleFactor(None)
        np.testing.assert_allclose(stim.scale, (fit, fit, fit))

    def test_explicit_scale_ignores_mode_and_factor(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, win=FakeWin(), scale=0.05, scale_factor=3,
                         auto_scale="per file")
        stim.load(seed=1)
        assert stim.scale == (0.05, 0.05, 0.05)

    def test_invalid_auto_scale_mode_raises(self, trc_fixture: Path):
        with pytest.raises(ValueError, match="auto_scale"):
            make_stim(trc_fixture, auto_scale="off")   # 'off' = pass a scale instead

    def test_auto_marker_size(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, win=FakeWin(size=(800, 600)), marker_size=None)
        assert stim.marker_size == pytest.approx(6.0)  # 1% of 600 px
        stim.setMarkerSize(4)
        assert stim.marker_size == 4.0


# ──────────────────────────────────────────────
#  Playback
# ──────────────────────────────────────────────

class TestPlayback:
    def test_update_follows_real_time(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, loop=True)  # 120 Hz data
        stim.load(seed=42)
        stim.begin_routine()
        stim.update(10.0)          # first call: shows frame 0
        assert stim._current_frame == 0.0
        stim.update(10.0 + 1 / 60)  # one 60 Hz refresh later → 2 data frames
        assert stim._current_frame == pytest.approx(2.0)

    def test_update_speed(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, loop=True, speed=0.5)
        stim.load(seed=42)
        stim.begin_routine()
        stim.update(0.0)
        stim.update(1 / 60)
        assert stim._current_frame == pytest.approx(1.0)

    def test_dropped_frame_does_not_slow_playback(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, loop=True)
        stim.load(seed=42)
        stim.begin_routine()
        stim.update(0.0)
        stim.update(3 / 120)  # a long gap jumps ahead 3 data frames
        assert stim._current_frame == pytest.approx(3.0)

    def test_advance_past_end_without_loop(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, loop=False)
        stim.load(seed=42)
        stim.begin_routine()
        stim.advance_frame(10.0)
        assert stim.is_finished
        assert stim.get_frame_positions_2d() is None

    def test_advance_past_end_with_loop(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, loop=True)
        stim.load(seed=42)
        stim.begin_routine()
        stim.advance_frame(10.0)
        assert not stim.is_finished

    def test_stop_with_routine_restarts(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, loop=True)
        stim.load(seed=42)
        stim.begin_routine()
        stim.advance_frame(2 / 120)
        stim.begin_routine()
        assert stim._current_frame == 0.0

    def test_no_stop_with_routine_resumes(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, loop=True, stop_with_routine=False)
        stim.load(seed=42)
        stim.begin_routine()
        stim.advance_frame(2 / 120)
        stim.begin_routine()
        assert stim._current_frame == pytest.approx(2.0)

    def test_begin_routine_before_load_raises(self, trc_fixture: Path):
        stim = make_stim(trc_fixture)
        with pytest.raises(RuntimeError, match="load"):
            stim.begin_routine()


# ──────────────────────────────────────────────
#  Scrambling, noise and seeding
# ──────────────────────────────────────────────

class TestRandomness:
    def test_scramble_applied_per_routine(self, trc_fixture: Path):
        plain = make_stim(trc_fixture)
        plain.load(seed=42)
        plain.begin_routine()

        scrambled = make_stim(trc_fixture, spatial_scramble_amount=1.0)
        scrambled.load(seed=42)
        scrambled.begin_routine()
        first = scrambled._frames.copy()
        assert not np.allclose(plain._frames, first)

        scrambled.begin_routine()  # new trial → new scramble
        assert not np.allclose(first, scrambled._frames)

    def test_trial_seeds_reproducible(self, trc_fixture: Path):
        def seeds():
            s = make_stim(trc_fixture)
            s.load(seed=7)
            out = []
            for _ in range(3):
                s.begin_routine()
                out.append(s.trial_seed)
            return out

        a, b = seeds(), seeds()
        assert a == b
        assert len(set(a)) == 3

    def test_seed_derived_from_numpy_global_state(self, trc_fixture: Path):
        np.random.seed(123)
        s1 = make_stim(trc_fixture)
        s1.load()
        np.random.seed(123)
        s2 = make_stim(trc_fixture)
        s2.load()
        assert s1.seed == s2.seed

    def test_noise_markers_reproducible(self, trc_fixture: Path):
        def noise():
            s = make_stim(trc_fixture, noise_marker_count=10)
            s.load(seed=3)
            s.begin_routine()
            return s.get_noise_positions_2d()

        a, b = noise(), noise()
        assert a.shape == (10, 2)
        np.testing.assert_allclose(a, b)

    def test_setters_for_repeat_updates(self, trc_fixture: Path):
        stim = make_stim(trc_fixture)
        stim.load(seed=1)
        stim.setSpatialScramble(1.0)
        stim.setNoiseMarkerCount(4)
        stim.setSpeed(2.0)
        stim.setStartingCoord([1, 2, 3])
        stim.setRotationPRY(0)
        stim.begin_routine()
        assert stim.spatial_scramble_amount == 1.0
        assert stim.get_noise_positions_2d().shape == (4, 2)
        assert stim.speed == 2.0
        assert stim.position == (1.0, 2.0, 3.0)
        assert stim.rotation == (0.0, 0.0, 0.0)


# ──────────────────────────────────────────────
#  Scramble area (BioMotion's ScrambleWidth / ScrambleHeight)
# ──────────────────────────────────────────────

class TestScrambleArea:
    def _starts(self, trc_fixture, **kw):
        stim = make_stim(trc_fixture, spatial_scramble_amount=1.0, **kw)
        stim.load(seed=3)
        stim.begin_routine()
        return stim

    def test_area_in_spatial_units_via_scale(self, trc_fixture: Path):
        # 100 x 200 units at |0.5| units/mm = 0.2 x 0.4 m (a mirrored axis too)
        stim = self._starts(trc_fixture, scale=(0.5, -0.5, 1.0), scramble_area=[100, 200, 50])
        centre = stim._data.frames[0].mean(axis=0)
        offsets = np.abs(stim._frames[0] - centre)
        assert np.all(offsets <= np.array([0.1, 0.2, 0.025]) + 1e-12)

    def test_depth_defaults_to_motion_depth(self, trc_fixture: Path):
        stim = self._starts(trc_fixture, scale=1.0, scramble_area=[0, 0])
        centre = stim._data.frames[0].mean(axis=0)
        offsets = stim._frames[0] - centre
        np.testing.assert_allclose(offsets[:, :2], 0.0, atol=1e-12)
        assert np.all(np.abs(offsets[:, 2]) <= 0.2 + 1e-12)   # depth range 0.4 m

    def test_only_selected_markers_scrambled(self, trc_fixture: Path):
        stim = self._starts(trc_fixture, scale=1.0, scramble_area=[100, 100],
                            marker_selection="Head, LHand")
        np.testing.assert_allclose(stim._frames[:, 2], stim._data.frames[:, 2])
        assert not np.allclose(stim._frames[:, :2], stim._data.frames[:, :2])

    def test_works_with_auto_scale(self, trc_fixture: Path):
        stim = self._starts(trc_fixture, win=FakeWin(size=(800, 600)), scale=None,
                            scramble_area=[30, 60])
        mm = np.array([30, 60]) / np.abs(stim.scale[:2]) / 1000.0   # in metres
        centre = stim._data.frames[0].mean(axis=0)
        assert np.all(np.abs(stim._frames[0, :, :2] - centre[:2]) <= mm / 2 + 1e-12)

    @pytest.mark.parametrize("bad", [[100], [1, 2, 3, 4], [100, -1], ["a", 1]])
    def test_set_scramble_area_validates(self, trc_fixture: Path, bad):
        stim = make_stim(trc_fixture)
        with pytest.raises(ValueError, match="scramble_area"):
            stim.setScrambleArea(bad)

    def test_empty_area_is_default_scramble(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, scramble_area=[1, 2])
        stim.setScrambleArea("")
        assert stim.scramble_area is None


# ──────────────────────────────────────────────
#  Anchor
# ──────────────────────────────────────────────

def _frames_for(trc_fixture: Path, anchor: str, **kw) -> np.ndarray:
    stim = make_stim(trc_fixture, anchor=anchor, **kw)
    stim.load(seed=1)
    stim.begin_routine()
    return stim._frames


class TestAnchor:
    def test_invalid_anchor_raises(self, trc_fixture: Path):
        with pytest.raises(ValueError, match="anchor"):
            make_stim(trc_fixture, anchor="left")

    def test_none_leaves_data_unchanged(self, trc_fixture: Path):
        stim = make_stim(trc_fixture)
        stim.load(seed=1)
        stim.begin_routine()
        np.testing.assert_allclose(stim._frames, stim._data.frames)

    def test_center_puts_bounding_box_centre_at_origin(self, trc_fixture: Path):
        frames = _frames_for(trc_fixture, "center")
        pts = frames.reshape(-1, 3)
        np.testing.assert_allclose((pts.min(0) + pts.max(0)) / 2, 0.0, atol=1e-9)

    def test_center_keeps_travel(self, trc_fixture: Path):
        frames = _frames_for(trc_fixture, "center")
        # fixture moves 0.1 m/frame along x: still moving after centring
        assert frames[-1, 0, 0] - frames[0, 0, 0] == pytest.approx(0.4)

    def test_no_travel_removes_horizontal_motion(self, trc_fixture: Path):
        frames = _frames_for(trc_fixture, "center, no travel")
        # per-frame horizontal centroid is zero in every frame
        np.testing.assert_allclose(frames.mean(axis=1)[:, [0, 2]], 0.0, atol=1e-9)
        # relative layout within a frame is untouched
        raw = make_stim(trc_fixture)
        raw.load(seed=1)
        np.testing.assert_allclose(
            frames[:, 1, 0] - frames[:, 0, 0],
            raw._data.frames[:, 1, 0] - raw._data.frames[:, 0, 0],
        )

    def test_no_travel_keeps_vertical_motion(self, tmp_path: Path):
        fp = write_trc(tmp_path / "bounce.trc", ["A"],
                       [[[0.5 * f, 1.0 + 0.1 * f, 0]] for f in range(5)])
        frames = _frames_for(fp, "center, no travel")
        np.testing.assert_allclose(frames[:, 0, 0], 0.0, atol=1e-9)
        # y still rises 0.1 m per frame, centred on the vertical middle
        np.testing.assert_allclose(np.diff(frames[:, 0, 1]), 0.1)
        assert frames[:, 0, 1].mean() == pytest.approx(0.0, abs=1e-9)

    def test_anchor_uses_selected_markers_only(self, trc_fixture: Path):
        frames = _frames_for(trc_fixture, "center", marker_selection="Head")
        # Head alone: its own bounding box centre is the origin
        head = frames[:, 0, :]
        np.testing.assert_allclose((head.min(0) + head.max(0)) / 2, 0.0, atol=1e-9)

    def test_anchor_applies_after_scramble(self, trc_fixture: Path):
        frames = _frames_for(trc_fixture, "center", spatial_scramble_amount=1.0)
        pts = frames.reshape(-1, 3)
        np.testing.assert_allclose((pts.min(0) + pts.max(0)) / 2, 0.0, atol=1e-9)

    def test_set_anchor(self, trc_fixture: Path):
        stim = make_stim(trc_fixture, anchor=None)          # None = "none"
        assert stim.anchor == "none"
        stim.load(seed=1)
        stim.setAnchor("center")
        np.testing.assert_allclose(stim._frames, stim._data.frames)  # not yet
        stim.begin_routine()                                          # now
        pts = stim._frames.reshape(-1, 3)
        np.testing.assert_allclose((pts.min(0) + pts.max(0)) / 2, 0.0, atol=1e-9)
        stim.setAnchor("")
        assert stim.anchor == "none"
        with pytest.raises(ValueError, match="anchor"):
            stim.setAnchor("left")

    def test_no_travel_shrinks_noise_area(self, trc_fixture: Path):
        def noise_x_span(anchor):
            s = make_stim(trc_fixture, anchor=anchor, noise_marker_count=500)
            s.load(seed=1)
            s.begin_routine()
            n = s.get_noise_positions_2d()
            return n[:, 0].max() - n[:, 0].min()
        assert noise_x_span("center, no travel") < noise_x_span("none")


# ──────────────────────────────────────────────
#  Per-routine files and preloading
# ──────────────────────────────────────────────

@pytest.fixture
def two_files(tmp_path: Path):
    """Two files with different marker positions and lengths."""
    a = write_trc(tmp_path / "a.trc", ["M"], [[[0, 1, 0]]] * 4)
    b = write_trc(tmp_path / "b.trc", ["M"], [[[0, 2, 0]]] * 6)
    return a, b


class TestMultipleFiles:
    def test_set_mocap_data_switches_file_at_begin_routine(self, two_files):
        a, b = two_files
        stim = make_stim(a, preload=[str(b)])
        stim.load(seed=1)
        stim.begin_routine()
        assert stim._data.n_frames == 4
        stim.setMocapData(str(b))
        assert stim._data.n_frames == 4          # not yet: applied at begin_routine
        stim.begin_routine()
        assert stim._data.n_frames == 6
        assert stim.mocap_path == str(b)
        assert stim.get_frame_positions_2d()[0, 1] == pytest.approx(2000.0)

    def test_preload_loads_everything_up_front(self, two_files):
        a, b = two_files
        stim = make_stim(a, preload=[str(b)])
        stim.load(seed=1)
        assert set(stim._datasets) == {str(a), str(b)}

    def test_preload_glob_and_folder(self, two_files):
        a, b = two_files
        folder = make_stim(a, preload=str(a.parent))
        folder.load(seed=1)
        assert set(folder._datasets) == {str(a), str(b)}
        pattern = make_stim(a, preload=str(a.parent / "*.trc"))
        pattern.load(seed=1)
        assert set(pattern._datasets) == {str(a), str(b)}

    def test_preload_folder_skips_unsupported_files(self, two_files):
        a, b = two_files
        (a.parent / "notes.md").write_text("hello")
        stim = make_stim(a, preload=str(a.parent))
        stim.load(seed=1)
        assert str(a.parent / "notes.md") not in stim._datasets

    def test_no_initial_file_first_routine_uses_setter(self, two_files):
        a, b = two_files
        stim = make_stim(None, preload=[str(a), str(b)])
        stim.load(seed=1)
        stim.setMocapData(str(b))
        stim.begin_routine()
        assert stim._data.n_frames == 6

    def test_no_file_at_all_raises(self, two_files):
        stim = make_stim(None)
        stim.load(seed=1)
        with pytest.raises(RuntimeError, match="no MoCap file"):
            stim.begin_routine()

    def test_unpreloaded_file_loads_on_demand_with_warning(self, two_files, caplog):
        a, b = two_files
        stim = make_stim(a)
        stim.load(seed=1)
        stim.setMocapData(str(b))
        with caplog.at_level(logging.WARNING):
            stim.begin_routine()
        assert stim._data.n_frames == 6
        assert any("not preloaded" in r.getMessage() for r in caplog.records)

    def test_missing_preload_file_fails_at_load(self, two_files, caplog):
        a, b = two_files
        stim = make_stim(a, preload=[str(a.parent / "ghost.trc")])
        with caplog.at_level(logging.ERROR), pytest.raises(FileNotFoundError):
            stim.load(seed=1)
        assert any("ghost.trc" in r.getMessage() for r in caplog.records)

    def test_marker_selection_checked_for_every_preloaded_file(self, two_files, tmp_path):
        a, b = two_files
        other = write_trc(tmp_path / "other.trc", ["X"], [[[0, 0, 0]]])
        stim = make_stim(a, preload=[str(other)], marker_selection="M")
        with pytest.raises(ValueError, match="markers not found"):
            stim.load(seed=1)

    def test_all_files_scale_uses_tallest_file(self, tmp_path):
        tall = write_trc(tmp_path / "tall.trc", ["A", "B"], [[[0, 0, 0], [0, 2, 0]]])
        short = write_trc(tmp_path / "short.trc", ["A", "B"], [[[0, 0, 0], [0, 1, 0]]])
        stim = make_stim(short, preload=[str(tall)], win=FakeWin(size=(800, 600)),
                         scale=None, auto_scale="all files")
        stim.load(seed=1)
        stim.begin_routine()                     # the short file plays ...
        assert stim.scale[1] == pytest.approx(300.0 / 2000.0)   # ... at the tall one's scale

    def test_auto_scale_follows_active_file(self, tmp_path):
        tall = write_trc(tmp_path / "tall.trc", ["A", "B"], [[[0, 0, 0], [0, 2, 0]]])
        short = write_trc(tmp_path / "short.trc", ["A", "B"], [[[0, 0, 0], [0, 1, 0]]])
        stim = make_stim(tall, preload=[str(short)], win=FakeWin(size=(800, 600)), scale=None,
                         auto_scale="per file")
        stim.load(seed=1)
        stim.begin_routine()
        assert stim.scale[1] == pytest.approx(300.0 / 2000.0)
        stim.setMocapData(str(short))
        stim.begin_routine()
        assert stim.scale[1] == pytest.approx(300.0 / 1000.0)

    def test_set_mocap_data_empty_is_ignored(self, two_files):
        a, b = two_files
        stim = make_stim(a)
        stim.load(seed=1)
        stim.setMocapData("")
        stim.setMocapData(None)
        stim.begin_routine()
        assert stim.mocap_path == str(a)


# ──────────────────────────────────────────────
#  autoDraw (drawing order follows the Component order)
# ──────────────────────────────────────────────

class TestAutoDraw:
    def test_ordered_by_depth_like_psychopy(self, trc_fixture: Path):
        win = FakeWin()
        top, middle, bottom = (make_stim(trc_fixture, win=win, depth=d) for d in (0, -1, -2))
        middle.setAutoDraw(True)
        bottom.setAutoDraw(True)
        top.autoDraw = True
        middle.setAutoDraw(True)                  # no duplicate
        # drawn first = lowest layer: the first Component in the Routine
        assert win._toDraw == [top, middle, bottom]
        assert win._toDrawDepths == [0, -1, -2]
        middle.setAutoDraw(False)
        assert win._toDraw == [top, bottom] and win._toDrawDepths == [0, -2]
        assert top.autoDraw and not middle.autoDraw

    def test_needs_a_window(self, trc_fixture: Path):
        stim = make_stim(trc_fixture)              # no window
        stim.setAutoDraw(False)                    # harmless
        with pytest.raises(RuntimeError, match="autoDraw"):
            stim.setAutoDraw(True)


class TestMarkerSelectionModes:
    @staticmethod
    def _files(tmp_path):
        paths = []
        for name, markers in (("a", "Head,Foot"), ("b", "Hand,Head")):
            path = write_trc(tmp_path / f"{name}.trc", markers.split(","),
                             [[[0, 2, 0], [1, 0, 0]]], rate=100)
            paths.append(str(path))
        return paths

    @pytest.mark.parametrize("selection", ["Foot", "Foot, Head", "Head, 7"])
    def test_shared_selection_must_be_in_every_file(self, tmp_path, selection):
        a, b = self._files(tmp_path)
        with pytest.raises(ValueError, match="markers not found"):
            PyoMotionStim(None, mocap_path=a, preload=[b], marker_selection=selection).load(seed=1)

    def test_per_condition(self, tmp_path):
        a, b = self._files(tmp_path)
        stim = PyoMotionStim(WindowSpec(size=(800, 600), units="height"), mocap_path=a,
                             preload=[b], per_condition_selection=True, anchor="center")
        stim.load(seed=1)
        stim.setMarkerSelection("Foot")
        stim.begin_routine()
        assert stim._get_marker_names() == ["Foot"]
        scale, foot = stim.scale, stim.get_frame_positions_2d()[0]
        stim.setMarkerSelection(["Head", 1])          # a list, an index
        stim.begin_routine()
        assert stim._get_marker_names() == ["Head", "Foot"]
        # neither the scale nor the anchor moves with the selection
        np.testing.assert_array_equal(stim.scale, scale)
        np.testing.assert_allclose(stim.get_frame_positions_2d()[1], foot)
        stim.setMocapData(b)                          # b has no Foot
        stim.setMarkerSelection("Foot")
        with pytest.raises(ValueError, match="markers not found"):
            stim.begin_routine()
        stim.setMarkerSelection(float("nan"))         # empty cell: all markers
        stim.begin_routine()
        assert len(stim._get_marker_names()) == 2

    def test_changing_it_needs_per_condition(self, trc_fixture: Path):
        with pytest.raises(ValueError, match="Per-condition"):
            make_stim(trc_fixture).setMarkerSelection("Head")
