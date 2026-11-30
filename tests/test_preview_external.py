"""The spec handed to the exact preview's separate process (V2 SRS FR-150).

The PsychoPy window itself is not opened here; the spec must round-trip
through JSON into a working PyoMotionStim.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from psychopy_pyomotion.preview.external import LAUNCHER, write_spec
from psychopy_pyomotion.preview.scene import stim_kwargs
from psychopy_pyomotion.preview.source import choose_source
from psychopy_pyomotion.preview.window import WindowSpec
from psychopy_pyomotion.runtime import PyoMotionStim


def test_spec_round_trip(tmp_path, trc_fixture):
    window = WindowSpec(size=(800, 600), units="pix", color255=(100, 100, 100))
    source = choose_source(str(trc_fixture), "constant", None)
    kwargs, _ = stim_kwargs({"autoScale": "off", "scale": (0.05, 0.05, 0.05),
                             "startingCoord": np.array([1.0, 2.0, 0.0])}, source)
    path = write_spec(tmp_path, mocap_path=source.path, kwargs=kwargs, window=window,
                      seed=3, frame=2)
    spec = json.loads(path.read_text())
    assert spec["window"]["size"] == [800, 600] and spec["seed"] == 3
    stim = PyoMotionStim(window, mocap_path=spec["mocap_path"], **spec["kwargs"])
    stim.load(seed=spec["seed"])
    stim.begin_routine()
    stim.seek(spec["frame"])
    assert stim.get_frame_positions_2d().shape == (3, 2)
    assert stim.position == (1.0, 2.0, 0.0)


def test_launcher_imports_psychopy_first():
    lines = LAUNCHER.splitlines()
    assert lines.index("import psychopy  # first, so a standalone PsychoPy finds its plugins") \
        < next(i for i, line in enumerate(lines) if "psychopy_pyomotion" in line)


def test_launch_folder_is_removed_only_if_it_is_ours(tmp_path):
    import tempfile

    from psychopy_pyomotion.preview.external import _remove_launch_folder

    ours = Path(tempfile.mkdtemp(prefix="pyomotion-preview-"))
    (ours / "pyomotion_preview.json").write_text("{}")
    _remove_launch_folder(ours)
    assert not ours.exists()
    other = tmp_path / "pyomotion-preview-elsewhere"   # right name, wrong place
    other.mkdir()
    _remove_launch_folder(other)
    assert other.exists()
