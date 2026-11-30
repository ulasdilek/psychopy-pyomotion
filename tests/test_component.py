"""Tests for the Builder component's code generation.

These need PsychoPy (for BaseComponent and the experiment writer) and are
skipped when it isn't installed.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

pytest.importorskip("psychopy.experiment")

from psychopy import experiment  # noqa: E402

from psychopy_pyomotion.components.PyoMotion import BiologicalMotionComponent  # noqa: E402

SAMPLE = Path(__file__).resolve().parent.parent / "sample_data" / "07_11.c3d"


def generate(**params) -> str:
    """Build a one-routine experiment containing the component; return the script."""
    updates = params.pop("updates", {})
    exp = experiment.Experiment()
    routine = exp.addRoutine("trial", experiment.routines.Routine("trial", exp))
    exp.flow.addRoutine(routine, 0)
    comp = BiologicalMotionComponent(exp, "trial", name="walker", mocapData=str(SAMPLE))
    for key, val in params.items():
        comp.params[key].val = val
    for key, val in updates.items():
        comp.params[key].updates = val
    routine.addComponent(comp)
    script = exp.writeScript(target="PsychoPy")
    ast.parse(script)  # must be valid Python
    return script


def init_block(script: str) -> str:
    match = re.search(r"walker = PyoMotionStim\((.*?)\n\s*\)\n", script, re.S)
    assert match, "PyoMotionStim(...) not found in generated script"
    return match.group(1)


class TestInstantiation:
    def test_component_params(self):
        exp = experiment.Experiment()
        comp = BiologicalMotionComponent(exp, "trial")
        for key in ("units", "anchor", "scale", "autoScale",
                    "frameStart", "frameStop", "markerShape"):
            assert key in comp.params
        assert "formatOverride" not in comp.params
        assert "preloadFiles" not in comp.params  # derived from the Loop conditions
        # Removed duplicates of built-in params
        assert "saveOnsetOffset" not in comp.params
        assert "syncTiming" not in comp.params
        assert comp.params["saveStartStop"].val is True
        assert comp.params["syncScreenRefresh"].val is True

    def test_class_attributes(self):
        """As the plugin template defines them (FR-278)."""
        cls = BiologicalMotionComponent
        assert cls.plugin == "psychopy-pyomotion"
        assert cls.targets == ["PsychoPy"]
        assert cls.categories == ["Stimuli"]
        icon = Path(cls.iconFile)  # PsychoPy looks it up per theme folder
        for theme in ("light", "dark", "classic"):
            for name in (icon.name, f"{icon.stem}@2x{icon.suffix}"):
                assert (icon.parent / theme / name).is_file()
        # earliest PsychoPy version, not the plugin's own version (OQ-V3-11)
        assert cls.version == "2025.2.0"
        assert cls.beta is False  # beta ended with 1.0.0 (OQ-V3-15)


class TestCodeGeneration:
    def test_defaults(self):
        block = init_block(generate())
        assert "units=None" in block           # from exp settings
        assert "scale=None" in block           # auto-fit
        assert "marker_size=None" in block        # auto
        assert "frame_range=(0, None)" in block
        assert "format_override" not in block
        assert "anchor='center'" in block
        assert "preload=None" in block
        assert "auto_scale='all files'" in block
        assert "scale_factor=None" in block
        assert "auto_scale_fraction=0.5" in block
        assert "scramble_area=None" in block

    def test_custom_values(self):
        block = init_block(generate(
            units="pix", autoScale="off", scale="0.25", frameStart="27", frameStop="312",
            markerSize="6", markerShape="cross",
        ))
        assert "units='pix'" in block
        assert "scale=[0.25]" in block
        assert "frame_range=(27, 312)" in block
        assert "marker_size=6" in block
        assert "marker_shape='cross'" in block

    def test_frame_code_uses_real_time_and_autodraw(self):
        script = generate(stopVal="2")
        assert "walker.update(tThisFlip)" in script
        assert "monitorFramePeriod" not in script
        # drawn by the window at flip time, in Component order (not walker.draw())
        assert "walker.draw()" not in script
        assert script.index("walker.setAutoDraw(True)") < script.index("walker.update(")
        # turned off when the animation ends and at the stop time
        assert script.count("walker.setAutoDraw(False)") == 2

    def test_no_sync_uses_routine_time(self):
        script = generate(syncScreenRefresh=False)
        assert "walker.update(t)" in script

    def test_repeat_updates_written_before_begin_routine(self):
        script = generate(spatialScramble="0.5",
                          updates={"spatialScramble": "set every repeat"})
        i_set = script.index("walker.setSpatialScramble(0.5)")
        i_begin = script.index("walker.begin_routine()")
        assert i_set < i_begin
        # init passes None for it; real value arrives via the setter
        assert "spatial_scramble_amount=None" in init_block(script)

    def test_frame_updates_written_once(self):
        script = generate(speed="2", updates={"speed": "set every frame"})
        assert script.count("walker.setSpeed(2.0, log=False)") == 1

    def test_anchor_passed_through(self):
        assert "anchor='center, no travel'" in init_block(generate(anchor="center, no travel"))

    def test_anchor_is_a_plain_constant_choice(self):
        # changed per Routine only from code (walker.setAnchor), not in the dialog
        anchor = BiologicalMotionComponent(experiment.Experiment(), "trial").params["anchor"]
        assert anchor.inputType == "choice"
        assert not anchor.allowedUpdates

    def test_depth_follows_position_in_routine(self):
        from psychopy.experiment.components.text import TextComponent
        exp = experiment.Experiment()
        routine = exp.addRoutine("trial", experiment.routines.Routine("trial", exp))
        exp.flow.addRoutine(routine, 0)
        routine.addComponent(TextComponent(exp, "trial", name="fixation"))
        routine.addComponent(BiologicalMotionComponent(exp, "trial", name="walker",
                                                mocapData=str(SAMPLE)))
        # second Component: depth -1, so it is drawn on top of the fixation
        assert "depth=-1.0" in init_block(exp.writeScript(target="PsychoPy"))

    def test_scramble_area(self):
        script = generate(scrambleArea="[100, 400]")
        assert "scramble_area=[100, 400]" in init_block(script)
        script = generate(scrambleArea="$area", updates={"scrambleArea": "set every repeat"})
        assert "walker.setScrambleArea(area)" in script
        assert "scramble_area=None" in init_block(script)

    def test_per_repeat_file(self):
        script = generate(mocapData="$trial_file",
                          updates={"mocapData": "set every repeat"})
        assert "walker.setMocapData(trial_file)" in script
        assert script.index("walker.setMocapData(") < script.index("walker.begin_routine()")
        assert "mocap_path=None" in init_block(script)
        assert "thisExp.addData('walker.file', walker.mocap_path)" in script

    def test_file_not_logged_when_constant(self):
        assert "walker.file" not in generate()

    def test_seed_logged_each_routine(self):
        assert "thisExp.addData('walker.seed', walker.trial_seed)" in generate()


# ── Per-trial file: preload list derived from the Loop's conditions ──────────

def generate_in_loop(tmp_path, rows, mocap="$trial_file", updates="set every repeat",
                     inline=False, loop=True):
    """Experiment with the component in a Routine inside a Loop whose conditions
    come from a CSV (or inline) holding *rows*; returns the script."""
    from psychopy.experiment.loops import TrialHandler

    exp = experiment.Experiment()
    exp.filename = str(tmp_path / "exp.psyexp")
    routine = exp.addRoutine("trial", experiment.routines.Routine("trial", exp))
    exp.flow.addRoutine(routine, 0)
    comp = BiologicalMotionComponent(exp, "trial", name="walker", mocapData=mocap)
    comp.params["mocapData"].updates = updates
    routine.addComponent(comp)
    if loop:
        if inline:
            handler = TrialHandler(exp, "trials", conditions=rows)
        else:
            csv_path = tmp_path / "conds.csv"
            header = list(rows[0]) if rows else ["trial_file"]
            csv_path.write_text("\n".join(
                [",".join(header)] + [",".join(str(r[h]) for h in header) for r in rows]
            ) + "\n")
            handler = TrialHandler(exp, "trials", conditionsFile="conds.csv")
        exp.flow.addLoop(handler, 0, 1)
    script = exp.writeScript(target="PsychoPy")
    ast.parse(script)
    return script


class TestPreloadFromConditions:
    ROWS = [{"trial_file": "a.c3d"}, {"trial_file": "b.c3d"}, {"trial_file": "a.c3d"}]

    def test_files_read_from_conditions_file(self, tmp_path):
        block = init_block(generate_in_loop(tmp_path, self.ROWS))
        assert "preload=['a.c3d', 'b.c3d']" in block   # distinct, in order

    def test_inline_conditions(self, tmp_path):
        block = init_block(generate_in_loop(tmp_path, self.ROWS, inline=True))
        assert "preload=['a.c3d', 'b.c3d']" in block

    def test_constant_file_not_preloaded(self, tmp_path):
        block = init_block(generate_in_loop(tmp_path, self.ROWS, mocap="x.c3d",
                                            updates="constant"))
        assert "preload=None" in block

    def test_expression_falls_back_to_on_demand(self, tmp_path, caplog):
        with caplog.at_level("WARNING"):
            block = init_block(generate_in_loop(tmp_path, self.ROWS,
                                                mocap="$'dir/' + trial_file"))
        assert "preload=None" in block
        assert any("loaded when each trial starts" in r.getMessage() for r in caplog.records)

    def test_missing_column_falls_back(self, tmp_path, caplog):
        with caplog.at_level("WARNING"):
            block = init_block(generate_in_loop(tmp_path, [{"other": "1"}]))
        assert "preload=None" in block
        assert any("no 'trial_file' column" in r.getMessage() for r in caplog.records)

    def test_no_loop_falls_back(self, tmp_path):
        assert "preload=None" in init_block(generate_in_loop(tmp_path, self.ROWS, loop=False))

    def test_unreadable_conditions_file_falls_back(self, tmp_path, caplog):
        script_rows = self.ROWS
        generate_in_loop(tmp_path, script_rows)  # writes conds.csv
        (tmp_path / "conds.csv").unlink()
        from psychopy.experiment.loops import TrialHandler
        exp = experiment.Experiment()
        exp.filename = str(tmp_path / "exp.psyexp")
        routine = exp.addRoutine("trial", experiment.routines.Routine("trial", exp))
        exp.flow.addRoutine(routine, 0)
        comp = BiologicalMotionComponent(exp, "trial", name="walker", mocapData="$trial_file")
        comp.params["mocapData"].updates = "set every repeat"
        routine.addComponent(comp)
        exp.flow.addLoop(TrialHandler(exp, "trials", conditionsFile="conds.csv"), 0, 1)
        with caplog.at_level("WARNING"):
            assert comp._preload_files() == []
        assert any("could not read conditions file" in r.getMessage() for r in caplog.records)


# ── Auto scale / Scale / Fit height ─────────────────────────────────────────

class TestAutoScale:
    @pytest.mark.parametrize("mode", ["all files", "per file"])
    def test_on_scale_is_a_multiplier(self, mode):
        block = init_block(generate(autoScale=mode, scale="[-1, 1, 1]"))
        assert "scale=None" in block
        assert "scale_factor=[-1, 1, 1]" in block
        assert f"auto_scale='{mode}'" in block

    def test_off_scale_is_absolute(self):
        block = init_block(generate(autoScale="off", scale="0.25"))
        assert "scale=[0.25]" in block
        assert "scale_factor=None" in block

    def test_off_with_empty_scale_raises(self):
        with pytest.raises(ValueError, match="Scale is empty"):
            generate(autoScale="off", scale="")

    @pytest.mark.parametrize("old,mode", [(True, "per file"), (False, "off")])
    def test_old_checkbox_values(self, old, mode):
        block = init_block(generate(autoScale=old, scale="0.25"))
        if mode == "off":
            assert "scale=[0.25]" in block
        else:
            assert "auto_scale='per file'" in block and "scale=None" in block

    @pytest.mark.parametrize("mode,setter", [("all files", "setScaleFactor"),
                                             ("off", "setScale")])
    def test_scale_updates_use_matching_setter(self, mode, setter):
        script = generate(autoScale=mode, scale="$s", updates={"scale": "set every repeat"})
        assert f"walker.{setter}(s)" in script
        other = {"setScale": "setScaleFactor", "setScaleFactor": "setScale"}[setter]
        assert f"walker.{other}(" not in script

    def test_fit_height(self):
        assert "auto_scale_fraction=0.8" in init_block(generate(autoScaleFraction="0.8"))
        assert "auto_scale_fraction=None" in init_block(generate(autoScaleFraction=""))

    def test_fit_height_disabled_when_auto_scale_off(self):
        comp = BiologicalMotionComponent(experiment.Experiment(), "trial")
        rule = next(d for d in comp.depends if d["param"] == "autoScaleFraction")
        assert rule["dependsOn"] == "autoScale"
        assert rule["condition"] == "== 'off'" and rule["true"] == "disable"


def test_temporal_settings_from_variables():
    names = ("temporalScramble", "temporalSegments", "temporalIndependent",
             "temporalAllowUnchanged")
    exp_values = dict(zip(names, ("on_col", "k_col", "sep_col", "same_col")))
    exp = experiment.Experiment()
    exp.addRoutine("trial", experiment.routines.Routine("trial", exp))
    exp.flow.addRoutine(exp.routines["trial"], 0)
    comp = BiologicalMotionComponent(exp, "trial", name="walker", mocapData="a.c3d", **exp_values)
    for name in names:
        comp.params[name].updates = "set every repeat"
    exp.routines["trial"].addComponent(comp)
    script = exp.writeScript(target="PsychoPy")
    compile(script, "generated", "exec")
    init = script[script.index("walker = PyoMotionStim("):script.index("walker.load()")]
    assert not any(column in init for column in exp_values.values())   # not defined yet
    begin = script[:script.index("walker.begin_routine()")]
    for setter, column in [("setTemporalScramble", "on_col"), ("setTemporalSegments", "k_col"),
                           ("setTemporalIndependent", "sep_col"),
                           ("setTemporalAllowUnchanged", "same_col")]:
        assert f"walker.{setter}({column}" in begin


def test_temporal_defaults_in_generated_code():
    init = init_block(generate())
    assert "temporal_scramble=False," in init and "temporal_segments=10.0," in init


def test_per_condition_marker_selection():
    exp = experiment.Experiment()
    exp.addRoutine("trial", experiment.routines.Routine("trial", exp))
    exp.flow.addRoutine(exp.routines["trial"], 0)
    comp = BiologicalMotionComponent(exp, "trial", name="walker", mocapData="a.c3d",
                              perConditionSelection=True, markerSelection="$markers")
    comp.params["markerSelection"].updates = "set every repeat"
    exp.routines["trial"].addComponent(comp)
    script = exp.writeScript(target="PsychoPy")
    compile(script, "generated", "exec")
    init = script[script.index("walker = PyoMotionStim("):script.index("walker.load()")]
    assert "per_condition_selection=True," in init and "markers," not in init.split(
        "marker_selection=")[1].splitlines()[0]
    assert "walker.setMarkerSelection(markers" in script
    assert "thisExp.addData('walker.markers', walker.marker_selection_str)" in script


def test_every_repeat_selection_without_per_condition_fails():
    exp = experiment.Experiment()
    exp.addRoutine("trial", experiment.routines.Routine("trial", exp))
    exp.flow.addRoutine(exp.routines["trial"], 0)
    comp = BiologicalMotionComponent(exp, "trial", name="walker", mocapData="a.c3d",
                              markerSelection="$markers")
    comp.params["markerSelection"].updates = "set every repeat"
    exp.routines["trial"].addComponent(comp)
    with pytest.raises(ValueError, match="Per-condition"):
        exp.writeScript(target="PsychoPy")


def test_selection_saved_before_it_had_an_update_type():
    exp = experiment.Experiment()
    exp.addRoutine("trial", experiment.routines.Routine("trial", exp))
    exp.flow.addRoutine(exp.routines["trial"], 0)
    comp = BiologicalMotionComponent(exp, "trial", name="walker", mocapData="a.c3d")
    comp.params["markerSelection"].updates = "None"          # as older files have it
    exp.routines["trial"].addComponent(comp)
    assert "per_condition_selection=False," in exp.writeScript(target="PsychoPy")


def test_missing_data_and_import_settings_in_generated_code():
    exp = experiment.Experiment()
    exp.addRoutine("trial", experiment.routines.Routine("trial", exp))
    exp.flow.addRoutine(exp.routines["trial"], 0)
    comp = BiologicalMotionComponent(exp, "trial", name="walker", mocapData="a.c3d",
                              fileUnits="cm", verticalAxis="Z", frameRate="60",
                              missingData="$gap_mode", missingPosition="gap_pos")
    comp.params["missingData"].updates = "set every repeat"
    comp.params["missingPosition"].updates = "set every repeat"
    exp.routines["trial"].addComponent(comp)
    script = exp.writeScript(target="PsychoPy")
    compile(script, "generated", "exec")
    init = init_block(script)
    for expected in ("file_units='cm',", "vertical_axis='Z',", "frame_rate=60,",
                     "missing_data=None,", "missing_position=None,"):
        assert expected in init, expected
    assert "walker.setMissingData(gap_mode" in script
    assert "walker.setMissingPosition(gap_pos" in script


def test_import_defaults_in_generated_code():
    init = init_block(generate())
    for expected in ("file_units='from file',", "vertical_axis='from file',",
                     "frame_rate=None,", "missing_data=\"don't draw\",",
                     "missing_position=(0, 0),"):
        assert expected in init, expected
