"""Tests for spatial and temporal scramble algorithms (AD-5)."""

from __future__ import annotations

import numpy as np
import pytest

from psychopy_pyomotion.utils.scramble import (
    spatial_scramble,
    spatial_scramble_in_area,
    temporal_scramble,
    segment_lengths,
)


def _make_frames(n_frames: int = 20, n_markers: int = 3) -> np.ndarray:
    """Create simple synthetic MoCap frames for testing."""
    rng = np.random.default_rng(42)
    frames = np.zeros((n_frames, n_markers, 3))
    for mi in range(n_markers):
        # Each marker has a distinct trajectory
        frames[:, mi, 0] = np.linspace(0, 1, n_frames) + mi * 0.5
        frames[:, mi, 1] = 1.0 + mi * 0.3
        frames[:, mi, 2] = rng.uniform(-0.1, 0.1, n_frames)
    return frames


# ──────────────────────────────────────────────
#  Spatial scramble
# ──────────────────────────────────────────────

class TestSpatialScramble:
    def test_zero_amount_is_identity(self):
        frames = _make_frames()
        result = spatial_scramble(frames, 0.0)
        np.testing.assert_array_equal(result, frames)

    def test_full_scramble_changes_positions(self):
        frames = _make_frames()
        result = spatial_scramble(frames, 1.0, rng=np.random.default_rng(0))
        # Positions should have changed
        assert not np.allclose(result, frames)

    def test_trajectory_shape_preserved(self):
        """Spatial scramble displaces trajectories but preserves their shape."""
        frames = _make_frames()
        result = spatial_scramble(frames, 1.0, rng=np.random.default_rng(0))
        for mi in range(frames.shape[1]):
            # The differences between consecutive frames should be the same
            orig_diffs = np.diff(frames[:, mi, :], axis=0)
            scrambled_diffs = np.diff(result[:, mi, :], axis=0)
            np.testing.assert_allclose(orig_diffs, scrambled_diffs, atol=1e-10)

    def test_reproducible_with_same_seed(self):
        frames = _make_frames()
        r1 = spatial_scramble(frames, 0.7, rng=np.random.default_rng(123))
        r2 = spatial_scramble(frames, 0.7, rng=np.random.default_rng(123))
        np.testing.assert_array_equal(r1, r2)

    def test_different_seeds_give_different_results(self):
        frames = _make_frames()
        r1 = spatial_scramble(frames, 0.7, rng=np.random.default_rng(1))
        r2 = spatial_scramble(frames, 0.7, rng=np.random.default_rng(2))
        assert not np.allclose(r1, r2)

    def test_intermediate_amount_partial_displacement(self):
        frames = _make_frames()
        rng_seed = 42
        full = spatial_scramble(frames, 1.0, rng=np.random.default_rng(rng_seed))
        half = spatial_scramble(frames, 0.5, rng=np.random.default_rng(rng_seed))

        # Half scramble displacement should be ~half of full displacement
        full_displacement = np.abs(full - frames).mean()
        half_displacement = np.abs(half - frames).mean()
        assert half_displacement < full_displacement
        assert half_displacement > 0

    def test_does_not_modify_input(self):
        frames = _make_frames()
        original = frames.copy()
        spatial_scramble(frames, 1.0, rng=np.random.default_rng(0))
        np.testing.assert_array_equal(frames, original)


# ──────────────────────────────────────────────
#  Temporal scramble
# ──────────────────────────────────────────────

class TestTemporalScramble:
    @staticmethod
    def _numbered(n_frames=47, n_markers=6):
        """Frames whose values are their own frame number."""
        return np.repeat(np.arange(n_frames, dtype=float)[:, None, None], n_markers, 1).repeat(3, 2)

    def test_segment_lengths(self):
        assert segment_lengths(30, 3) == [10, 10, 10]
        assert segment_lengths(32, 5) == [7, 7, 6, 6, 6]

    @pytest.mark.parametrize("independent", [False, True])
    @pytest.mark.parametrize("n_segments", [2, 5, 10, 47])
    def test_every_frame_used_exactly_once(self, independent, n_segments):
        frames = self._numbered()
        result = temporal_scramble(frames, n_segments, independent,
                                   rng=np.random.default_rng(3))
        for marker in range(frames.shape[1]):
            np.testing.assert_array_equal(np.sort(result[:, marker, 0]), np.arange(47))

    def test_segments_stay_whole(self):
        result = temporal_scramble(self._numbered(30), 3, rng=np.random.default_rng(0))
        for start in range(0, 30, 10):
            block = result[start:start + 10, 0, 0]
            assert block[0] % 10 == 0 and np.all(np.diff(block) == 1)

    def test_shared_or_separate_order(self):
        frames = self._numbered()
        shared = temporal_scramble(frames, 10, False, rng=np.random.default_rng(0))
        assert np.all(shared == shared[:, :1, :])          # poses stay intact
        separate = temporal_scramble(frames, 10, True, rng=np.random.default_rng(0))
        assert not np.all(separate == separate[:, :1, :])

    @pytest.mark.parametrize("independent", [False, True])
    def test_unchanged_order_only_when_allowed(self, independent):
        frames = self._numbered(10, 4)
        unchanged = {False: 0, True: 0}
        for allow in (False, True):
            for seed in range(60):                          # 2 segments: 50 % by chance
                result = temporal_scramble(frames, 2, independent, allow,
                                           np.random.default_rng(seed))
                unchanged[allow] += sum(
                    np.array_equal(result[:, m], frames[:, m]) for m in range(4))
        assert unchanged[False] == 0 and unchanged[True] > 0

    @pytest.mark.parametrize("n_segments", [0, 1, 11])
    def test_segment_count_limits(self, n_segments):
        with pytest.raises(ValueError, match="time segments"):
            temporal_scramble(self._numbered(10), n_segments)

    def test_reproducible_and_input_untouched(self):
        frames = self._numbered()
        original = frames.copy()
        r1 = temporal_scramble(frames, 8, True, rng=np.random.default_rng(99))
        r2 = temporal_scramble(frames, 8, True, rng=np.random.default_rng(99))
        np.testing.assert_array_equal(r1, r2)
        np.testing.assert_array_equal(frames, original)


# ──────────────────────────────────────────────
#  Spatial scramble inside a fixed box (BioMotion's ScrambleWidth/Height)
# ──────────────────────────────────────────────

class TestSpatialScrambleInArea:
    AREA = np.array([0.4, 1.0, 0.2])

    def test_starts_inside_box_around_first_frame_centre(self):
        frames = _make_frames(n_markers=50)
        result = spatial_scramble_in_area(frames, 1.0, self.AREA, np.random.default_rng(0))
        centre = frames[0].mean(axis=0)
        offsets = result[0] - centre
        assert np.all(np.abs(offsets) <= self.AREA / 2 + 1e-12)
        # the starts really are spread over the box, not left in place
        assert np.all(offsets.max(axis=0) - offsets.min(axis=0) > self.AREA / 2)

    def test_each_marker_keeps_its_own_motion(self):
        frames = _make_frames()
        result = spatial_scramble_in_area(frames, 1.0, self.AREA, np.random.default_rng(0))
        np.testing.assert_allclose(result - result[0], frames - frames[0], atol=1e-12)

    def test_amount_interpolates(self):
        frames = _make_frames()
        full = spatial_scramble_in_area(frames, 1.0, self.AREA, np.random.default_rng(5))
        half = spatial_scramble_in_area(frames, 0.5, self.AREA, np.random.default_rng(5))
        np.testing.assert_allclose(half, (frames + full) / 2, atol=1e-12)
        np.testing.assert_array_equal(
            spatial_scramble_in_area(frames, 0.0, self.AREA), frames
        )
