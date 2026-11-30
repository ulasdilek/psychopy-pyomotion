"""File information and the parse cache (V2 SRS FR-100-FR-103, AD-16, TR-102)."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np

from conftest import write_trc
import pytest

import psychopy_pyomotion.preview.info as info
from psychopy_pyomotion.preview.info import DataCache, Loader, describe

SAMPLE = Path(__file__).resolve().parent.parent / "sample_data" / "07_11.c3d"


class TestDescribe:
    def test_fixture(self, trc_fixture):
        data = DataCache().get(trc_fixture)
        s = describe(trc_fixture, data, 1, 4, "Head, 2")
        assert s.status == info.OK and s.format == "TRC" and s.size_bytes > 0
        assert (s.n_frames, s.frame_rate, s.n_markers) == (5, 120.0, 3)
        assert (s.first, s.stop, s.played_frames) == (1, 4, 3)
        assert s.played_duration == pytest.approx(3 / 120)
        assert s.selected == [0, 2]
        assert s.height_mm == pytest.approx(700.0)     # Head 1.7 m - RHand 1.0 m

    @pytest.mark.skipif(not SAMPLE.exists(), reason="sample data missing")
    def test_real_file(self):
        s = describe(SAMPLE, DataCache().get(SAMPLE), 27, 312,
                     "1, 2, 3, 6, 8, 15, 16, 17, 23, 28, 29, 34, 35, 37")
        assert (s.n_frames, s.n_markers, len(s.selected)) == (315, 41, 14)
        assert s.played_duration == pytest.approx(285 / 120)
        assert 1400 < s.height_mm < 1800 and s.missing == {}

    def test_missing_data_counted(self, tmp_path):
        nan = float("nan")
        fp = write_trc(tmp_path / "gap.trc", ["A", "B"],
                       [[[0, 0, 0], [0, 1, 0]], [[nan] * 3, [0, 1, 0]], [[0, 0, 0], [0, 1, 0]]])
        s = describe(fp, DataCache().get(fp))
        assert s.missing == {0: 1}

    def test_statuses(self, trc_fixture, tmp_path):
        data = DataCache().get(trc_fixture)
        assert describe(trc_fixture, data, selection="Tail").status == info.MARKERS_NOT_FOUND
        assert describe(trc_fixture, data, 2, 99).status == info.RANGE_OUT_OF_BOUNDS
        assert describe(tmp_path / "nope.c3d", None).status == info.MISSING
        bad = tmp_path / "bad.trc"
        bad.write_text("")
        assert describe(bad, None, error=ValueError("empty")).status == info.UNREADABLE

    def test_code_selection_is_not_checked(self, trc_fixture):
        data = DataCache().get(trc_fixture)
        assert describe(trc_fixture, data, selection="$markers").selected == [0, 1, 2]


class TestCache:
    def test_parses_once_and_peeks(self, trc_fixture, monkeypatch):
        calls = []
        real = info.parse_file
        monkeypatch.setattr(info, "parse_file", lambda p, s=None: calls.append(p) or real(p))
        cache = DataCache()
        assert cache.peek(trc_fixture) is None
        first = cache.get(trc_fixture)
        assert cache.get(trc_fixture) is first and cache.peek(trc_fixture) is first
        assert len(calls) == 1

    def test_changed_file_is_parsed_again(self, trc_fixture):
        cache = DataCache()
        first = cache.get(trc_fixture)
        st = os.stat(trc_fixture)
        os.utime(trc_fixture, ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))
        assert cache.get(trc_fixture) is not first

    def test_bounded(self, tmp_path):
        cache = DataCache(max_files=2)
        paths = []
        for i in range(3):
            fp = write_trc(tmp_path / f"f{i}.trc", ["A"], [[[i, 0, 0]]])
            paths.append(fp)
            cache.get(fp)
        assert len(cache) == 2 and cache.peek(paths[0]) is None

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            DataCache().get(tmp_path / "nope.trc")

    def test_background_loader(self, trc_fixture):
        loader = Loader(DataCache())
        try:
            data = loader.submit(trc_fixture).result(timeout=10)
            assert data.n_frames == 5
            assert isinstance(data.frames, np.ndarray)
        finally:
            loader.shutdown()
