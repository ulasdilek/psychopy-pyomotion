"""The preview draws what the experiment draws (V2 SRS NFR-102, TR-103).

For a grid of settings, the preview's marker positions must equal those of a
stimulus built from the *generated experiment code* (the PyoMotionStim(...)
call Builder writes), with the same window and seed.
"""

from __future__ import annotations

import ast
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("psychopy.experiment")

from psychopy import experiment  # noqa: E402

from psychopy_pyomotion.components.PyoMotion import BiologicalMotionComponent  # noqa: E402
from psychopy_pyomotion.parsers import parse_file  # noqa: E402
from psychopy_pyomotion.preview.scene import (  # noqa: E402
    PARAMS, SceneError, build_scene, placeholder_selection, stim_kwargs,
)
from psychopy_pyomotion.preview.source import choose_source  # noqa: E402
from psychopy_pyomotion.preview.values import ParamState, resolve  # noqa: E402
from psychopy_pyomotion.preview.window import WindowSpec, window_from_settings  # noqa: E402
from psychopy_pyomotion.runtime import PyoMotionStim  # noqa: E402
from conftest import write_trc  # noqa: E402

SAMPLE = Path(__file__).resolve().parent.parent / "sample_data" / "07_11.c3d"
SEED, FRAME = 7, 40
SELECT14 = "1, 2, 3, 6, 8, 15, 16, 17, 23, 28, 29, 34, 35, 37"

SETTINGS = {
    "defaults": {},
    "pix, absolute, mirrored": dict(units="pix", autoScale="off", scale="[-0.25, 0.25, -0.25]",
                                    anchor="none", startingCoord="[24.7, -206.6, 0]"),
    "per file, fit 0.8": dict(autoScale="per file", autoScaleFraction="0.8"),
    "multiplier and rotation": dict(scale="[-1, 1, 1]", rotationPRY="(10, 0, 45)"),
    "anchor no travel": dict(anchor="center, no travel", markerSelection="liu:RSHO, 3, 7"),
    "frame range and indices": dict(frameStart="27", frameStop="312", markerSelection=SELECT14),
    "scramble area": dict(units="pix", autoScale="off", scale="0.25", spatialScramble="1",
                          scrambleArea="[100, 400]", markerSelection=SELECT14),
    "bounding-box scramble": dict(spatialScramble="0.6", temporalScramble="True",
                                  temporalSegments="4", temporalIndependent="True"),
    "cm units": dict(units="cm", markerSize="0.3"),
}


def component(**params):
    exp = experiment.Experiment()
    routine = exp.addRoutine("trial", experiment.routines.Routine("trial", exp))
    exp.flow.addRoutine(routine, 0)
    comp = BiologicalMotionComponent(exp, "trial", name="walker", mocapData=str(SAMPLE))
    for key, val in params.items():
        comp.params[key].val = val
    routine.addComponent(comp)
    return exp, comp


def generated_kwargs(exp) -> dict:
    """Keyword arguments of the generated PyoMotionStim(...) call."""
    script = exp.writeScript(target="PsychoPy")
    tree = ast.parse(script)
    call = next(node for node in ast.walk(tree)
                if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "PyoMotionStim")
    return {kw.arg: ast.literal_eval(kw.value) for kw in call.keywords if kw.arg != "win"}


@pytest.mark.skipif(not SAMPLE.exists(), reason="sample data missing")
@pytest.mark.parametrize("name", list(SETTINGS))
def test_preview_equals_generated_experiment(name):
    exp, comp = component(**SETTINGS[name])
    window = WindowSpec(size=(1280, 720), units="height", monitor_name="testMonitor")

    # what the experiment does
    stim = PyoMotionStim(win=window, **generated_kwargs(exp))
    stim.load(seed=SEED)
    stim.begin_routine()
    stim.seek(FRAME)
    expected = stim.get_frame_positions_2d()

    # what the preview does with the dialog's values
    states = {n: ParamState(p.val, p.updates, p.valType)
              for n, p in comp.params.items() if n in PARAMS and n != "mocapData"}
    values, used = resolve(states, {})
    assert used == []
    source = choose_source(str(SAMPLE), "constant", None)
    scene = build_scene(values, source, window, parse_file, seed=SEED, frame=FRAME)

    np.testing.assert_array_equal(scene.positions, expected)
    assert scene.marker_size == pytest.approx(stim.marker_size)


def test_absolute_scale_needs_a_value():
    with pytest.raises(SceneError, match="Scale is required"):
        stim_kwargs({"autoScale": "off"}, choose_source("x.c3d", "constant", None))


def test_placeholder_matches_names_only():
    names = ["liu:RSHO", "liu:LSHO", "liu:RELB"]
    assert placeholder_selection("liu:RSHO, liu:LSHO", names) == ("liu:RSHO, liu:LSHO", None)
    kept, note = placeholder_selection("liu:RSHO, 3, Tail", names)
    assert kept == "liu:RSHO" and "1 of 3" in note
    kept, note = placeholder_selection("1, 2", names)          # indices: real files' order
    assert kept == "" and "all its markers" in note


class _P:
    def __init__(self, val):
        self.val = val


def test_window_from_settings():
    params = {"Window size (pixels)": _P("[1280, 720]"), "Full-screen window": _P(False),
              "Units": _P("pix"), "color": _P("$[100, 100, 100]"), "colorSpace": _P("rgb255"),
              "Monitor": _P("testMonitor"), "Screen": _P(1)}
    win = window_from_settings(params)
    assert (win.size, win.units, win.color255) == ((1280, 720), "pix", (100, 100, 100))
    assert win.extent("pix") == (1280.0, 720.0)
    assert win.extent("height") == pytest.approx((1280 / 720, 1.0))
    params["Full-screen window"] = _P(True)
    assert window_from_settings(params, lambda i: (1920, 1080)).size == (1920, 1080)
    params["Units"] = _P("use prefs")
    assert window_from_settings(params).units in ("norm", "height", "pix", "deg", "cm")


def test_offscreen_per_marker():
    from psychopy_pyomotion.preview.scene import Scene
    scene = Scene(width=2.0, height=1.0, units="height", background=(0, 0, 0),
                  positions=np.array([[0.0, 0.0], [1.2, 0.0], [0.0, -0.6]]),
                  colors=np.zeros((3, 3)), opacity=1.0, marker_size=0.1, marker_shape="circle",
                  noise=np.array([[5.0, 0.0], [0.1, 0.1]]), names=["a", "b", "c"])
    assert scene.offscreen_markers.tolist() == [False, True, True]
    assert scene.offscreen_noise == 1 and scene.offscreen == 3


def test_selected_file_of_several_uses_the_common_scale(tmp_path):
    """With 'all files', a file picked in the table is drawn at the experiment's
    scale (set by the tallest of all the files), not fitted on its own."""
    paths = []
    for name, height in (("small", 1.0), ("tall", 2.0)):
        path = write_trc(tmp_path / f"{name}.trc", ["a", "b"],
                         [[[0, 0, 0], [0.5, height, 0]]] * 2, rate=100)
        paths.append(str(path))
    rows = [{"f": "small.trc"}, {"f": "tall.trc"}]
    source = choose_source("$f", "set every repeat", rows, tmp_path, selected=paths[0])
    window = WindowSpec(size=(1280, 720), units="height")
    values = {"autoScale": "all files", "anchor": "center"}
    scene = build_scene(values, source, window, parse_file, preload=paths)
    experiment_stim = PyoMotionStim(window, mocap_path=None, preload=paths, anchor="center")
    experiment_stim.load(seed=1)
    experiment_stim.setMocapData(paths[0])
    experiment_stim.begin_routine()
    np.testing.assert_allclose(scene.positions, experiment_stim.get_frame_positions_2d())
    assert np.ptp(scene.positions[:, 1]) == pytest.approx(0.25)    # half of Fit height 0.5


@pytest.mark.parametrize("fmt", ["trc", "txt", "bvh"])
def test_preview_equals_generated_experiment_for_every_format(tmp_path, fmt, bvh_fixture):
    """TR-207: the same check as above for the other formats."""
    if fmt == "bvh":
        path = bvh_fixture
    else:
        data = parse_file(SAMPLE)
        frames = data.frames[27:90, :14] * 1000.0                   # mm, Y up
        path = tmp_path / f"walk.{fmt}"
        if fmt == "trc":
            write_trc(path, data.marker_names[:14], frames, rate=120, units="mm")
        else:
            rows = frames.transpose(0, 2, 1).reshape(-1, 14)      # 3 rows per frame
            path.write_text("\n".join(" ".join(f"{v:.6f}" for v in r) for r in rows))
    exp, comp = component(anchor="center", frameRate="60", rotationPRY="(10, 20, 30)")
    comp.params["mocapData"].val = str(path)
    window = WindowSpec(size=(1280, 720), units="height", monitor_name="testMonitor")
    stim = PyoMotionStim(win=window, **generated_kwargs(exp))
    stim.load(seed=SEED)
    stim.begin_routine()
    stim.seek(2)
    states = {n: ParamState(p.val, p.updates, p.valType)
              for n, p in comp.params.items() if n in PARAMS and n != "mocapData"}
    values, _ = resolve(states, {})
    scene = build_scene(values, choose_source(str(path), "constant", None), window,
                        parse_file, seed=SEED, frame=2)
    np.testing.assert_array_equal(scene.positions, stim.get_frame_positions_2d())
    assert stim._data.frame_rate == 60
