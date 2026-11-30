"""The sample files in sample_data/ hold the same walker (CMU 07_11) in every format.

07_11.trc and 07_11.txt were converted from 07_11.c3d (rounded to 0.01 mm), so they must load with the same positions.
"""

from pathlib import Path

import numpy as np
import pytest

from psychopy_pyomotion.parsers import parse_file

SAMPLES = Path(__file__).resolve().parent.parent / "sample_data"


@pytest.fixture(scope="module")
def reference():
    return parse_file(SAMPLES / "07_11.c3d")


@pytest.mark.parametrize("name", ["07_11.trc", "07_11.txt"])
def test_sample_matches_the_c3d(reference, name):
    data = parse_file(SAMPLES / name)
    assert data.frames.shape == reference.frames.shape == (315, 41, 3)
    np.testing.assert_allclose(data.frames, reference.frames, atol=0.006e-3)  # 0.01 mm rounding
    assert data.frame_rate == 120.0
    if name.endswith(".trc"):
        assert data.marker_names == reference.marker_names
    else:
        assert data.marker_names == [f"J{i + 1}" for i in range(41)]  # data3d has no names


def test_bvh_sample():
    """CMU's BVH conversion of the same trial: a 31-joint skeleton, unchanged."""
    data = parse_file(SAMPLES / "07_11.bvh")
    assert data.frames.shape == (316, 31, 3)
    assert data.frame_rate == pytest.approx(120.0, rel=1e-5)
    assert data.marker_names[:2] == ["Hips", "LHipJoint"]
    assert data.info.notes == ["07_11.bvh states no units; cm assumed."]
    # CMU's unit (about 5.64 cm) read as cm: the figure is about 0.23 m tall
    height = np.ptp(data.frames[0, :, 1])
    assert 0.2 < height < 0.27
