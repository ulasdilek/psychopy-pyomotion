"""The dialog controls in a real (hidden) Builder page.

Needs wxPython and the PsychoPy app package; skipped without them.  The page
is built the way PsychoPy builds a component dialog tab, so this also catches
changes in PsychoPy's dialog internals that would silently turn the checks off.
"""

from __future__ import annotations

import os
import sys
import threading
import types
from pathlib import Path

import pytest

if sys.platform.startswith("linux") and not (os.environ.get("DISPLAY")
                                            or os.environ.get("WAYLAND_DISPLAY")):
    pytest.skip("needs a display (run under xvfb-run)", allow_module_level=True)

wx = pytest.importorskip("wx")
pytest.importorskip("psychopy.experiment")
try:  # PsychoPy 2026.2: the app is the separate psychopy-app package
    from psychopy_app.builder import dialogs, validators
except ModuleNotFoundError:  # PsychoPy 2025.2
    dialogs = pytest.importorskip("psychopy.app.builder.dialogs")
    validators = pytest.importorskip("psychopy.app.builder.validators")

from psychopy import experiment  # noqa: E402

from psychopy_pyomotion.components.PyoMotion import BiologicalMotionComponent  # noqa: E402
from conftest import write_trc  # noqa: E402

SAMPLE = Path(__file__).resolve().parent.parent / "sample_data" / "07_11.c3d"


@pytest.fixture(scope="module")
def app():
    app = wx.App()
    yield app
    app.Destroy()


def make_page(app, categ, exp_units="pix", **values):
    """A component dialog tab; returns (page, warnings manager)."""
    exp = experiment.Experiment()
    exp.settings.params["Units"].val = exp_units
    exp.addRoutine("trial", experiment.routines.Routine("trial", exp))
    comp = BiologicalMotionComponent(exp, "trial", name="walker", mocapData=str(SAMPLE))
    for key, val in values.items():
        comp.params[key].val = val
    frame = wx.Frame(None)
    font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
    frame.app = types.SimpleNamespace(dpi=96, isDark=False, theme="light",
                                      _mainFont=font, _codeFont=font)
    warnings = validators.WarningManager(frame)
    dlg = types.SimpleNamespace(
        frame=types.SimpleNamespace(exp=exp), dpi=96, app=frame.app,
        warnings=warnings, exp=exp, element=comp,
    )
    host = wx.Panel(frame)
    host.element, host.exp, host.warnings, host.dlg = comp, exp, warnings, dlg
    params = {k: v for k, v in comp.params.items() if v.categ == categ}
    page = dialogs.ParamNotebook.CategoryPage(host, dlg, params, categ=categ)
    page.checkDepends()
    for row in page.ctrls.values():       # the dialog validates every field on open
        if hasattr(row, "valueCtrl"):     # (start/stop rows are built differently)
            row.valueCtrl.validate()
    return page, warnings


def ctrl(page, name):
    return page.ctrls[name].valueCtrl


def choose(page, name, value):
    ctrl(page, name).setValue(value)
    ctrl(page, name).onChange()


def type_into(page, name, value):
    ctrl(page, name).setValue(value)
    ctrl(page, name).onChange()


def messages(warnings):
    return [w.msg for w in warnings._warnings.values()]


def test_custom_controls_are_used(app):
    page, _ = make_page(app, "Layout")
    assert type(ctrl(page, "autoScale")).__name__ == "DependentChoiceCtrl"
    assert type(ctrl(page, "scale")).__name__ == "CheckedCtrl"


def test_auto_scale_rechecks_scale(app):
    page, warnings = make_page(app, "Layout", scale="")
    assert warnings.OK                          # all files: empty Scale = 1
    choose(page, "autoScale", "off")
    assert not warnings.OK
    assert any("Scale is required" in m for m in messages(warnings))
    choose(page, "autoScale", "per file")
    assert warnings.OK


def test_fit_height_disabled_when_auto_scale_off(app):
    page, warnings = make_page(app, "Layout", autoScale="off", scale="0.25")
    assert not ctrl(page, "autoScaleFraction").ctrl.IsEnabled()
    choose(page, "autoScale", "all files")
    page.checkDepends()
    assert ctrl(page, "autoScaleFraction").ctrl.IsEnabled()
    type_into(page, "autoScaleFraction", "0")
    assert not warnings.OK


def test_first_frame_rechecks_stop_frame(app):
    page, warnings = make_page(app, "Basic", frameStart="0", frameStop="10")
    assert warnings.OK
    type_into(page, "frameStart", "20")
    assert not warnings.OK
    assert any("greater than First frame" in m for m in messages(warnings))


def test_degrees_from_experiment_settings_warn_but_allow_ok(app):
    page, warnings = make_page(app, "Layout", exp_units="deg")
    assert any("visual degrees" in m.lower() for m in messages(warnings))
    assert warnings.OK                          # a note, not an error
    choose(page, "units", "pix")
    assert not any("visual degrees" in m.lower() for m in messages(warnings))


# ── V2: the side panel in a real component dialog (TR-104, TR-105) ──────────

import time  # noqa: E402

import numpy as np  # noqa: E402


def pump(seconds=0.4):
    """Run a real (nested) event loop for *seconds*, as the modal dialog does.

    wx.Yield() doesn't deliver wx.Timer events on Windows, and the panel's
    debounce and playback are timers; the loop is ended from a thread so it
    doesn't depend on a timer itself."""
    loop = wx.GUIEventLoop()
    stop = threading.Timer(seconds, lambda: wx.CallAfter(loop.Exit))
    stop.start()
    try:
        loop.Run()
    finally:
        stop.cancel()


def open_dialog(app, **params):
    """A real DlgComponentProperties (testing=True shows it without blocking)."""
    exp = experiment.Experiment()
    exp.settings.params["Full-screen window"].val = False
    exp.settings.params["Window size (pixels)"].val = "[1280, 720]"
    routine = experiment.routines.Routine("trial", exp)
    exp.addRoutine("trial", routine)
    exp.flow.addRoutine(routine, 0)
    comp = BiologicalMotionComponent(exp, "trial", name="walker", mocapData=str(SAMPLE))
    for key, val in params.items():
        comp.params[key].val = val
    routine.addComponent(comp)
    frame = wx.Frame(None)
    font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
    frame.app = types.SimpleNamespace(dpi=96, isDark=False, theme="light",
                                      _mainFont=font, _codeFont=font)
    frame.exp = exp
    dlg = dialogs.DlgComponentProperties(frame, comp, exp, editing=True, testing=True)
    pump_until(lambda: _settled(dlg))            # attach + background loading
    return dlg, frame


def _settled(dlg) -> bool:
    """The preview panel is attached, has shown its information (not
    "loading") and has no load or redraw waiting. An invalid setting may
    leave no picture, so the picture itself isn't required."""
    panel = getattr(dlg, "_pyomotion_preview", None)
    if not panel or panel._pending or panel._debounce.IsRunning():
        return False
    info = panel.info.GetLabel()
    return bool(info.strip()) and "loading" not in info


def pump_until(condition, timeout=15.0, step=0.1):
    """Pump the event loop until *condition()* holds (slow CI runners need
    more than a fixed wait for the first file load); never fails itself."""
    end = time.time() + timeout
    while time.time() < end:
        pump(step)
        if condition():
            pump(0.2)                           # let follow-up events settle
            return True
    return False


@pytest.fixture
def dialog(app, request):
    params = getattr(request, "param", {})
    dlg, frame = open_dialog(app, **params)
    yield dlg
    if dlg:
        dlg.Destroy()
    frame.Destroy()
    pump(0.1)


def test_side_panel_beside_the_tabs(dialog):
    panel = dialog._pyomotion_preview
    assert panel.hosting == "side"
    row = panel.GetContainingSizer()
    assert [item.GetWindow() for item in row.GetChildren()] == [dialog.ctrls, panel]
    assert panel.canvas.scene is not None and len(panel.canvas.scene.positions) == 41
    assert "315 frames @ 120 Hz" in panel.info.GetLabel()


def test_change_on_another_tab_redraws(dialog):
    panel = dialog._pyomotion_preview
    before = panel.canvas.scene.positions.copy()
    ctrl = dialog.paramCtrls["startingCoord"].valueCtrl      # Layout tab
    ctrl.setValue("(0.1, 0, 0)")
    ctrl.onChange()
    pump(0.5)
    shift = panel.canvas.scene.positions - before
    np.testing.assert_allclose(shift, [[0.1, 0.0]] * len(shift), atol=1e-9)
    assert dialog.ctrls.element.params["startingCoord"].val == "(0, 0, 0)"   # not saved (FR-141)


@pytest.mark.parametrize("dialog", [{"markerSelection": "liu:RSHO, Tail"}], indirect=True)
def test_markers_checked_against_the_file(dialog):
    assert not dialog.OKbtn.IsEnabled()
    assert any("Tail" in w.msg for w in dialog.warnings._warnings.values())
    assert dialog.warnings.output.GetForegroundColour() == wx.RED
    dialog._pyomotion_preview.set_field("markerSelection", "liu:RSHO, 3")
    pump(0.5)
    assert dialog.OKbtn.IsEnabled()


def test_playback_and_close(dialog):
    panel = dialog._pyomotion_preview
    panel.on_play()
    pump(0.4)
    assert panel._player.IsRunning() and panel.slider.GetValue() > 0
    dialog.Destroy()
    pump(0.2)
    assert not panel                              # destroyed; its timers stopped


def test_fallback_tab_and_no_dialog(app):
    exp = experiment.Experiment()
    exp.addRoutine("trial", experiment.routines.Routine("trial", exp))
    comp = BiologicalMotionComponent(exp, "trial", name="walker", mocapData=str(SAMPLE))
    from psychopy_pyomotion.preview.panel import attach
    frame = wx.Frame(None)
    try:
        assert attach(frame, comp) is None        # not a component dialog: v1 dialog
        dlg = wx.Dialog(frame)                    # a notebook but no main sizer
        dlg.ctrls = wx.Notebook(dlg)
        dlg.ctrls.element = comp
        panel = attach(dlg, comp)
        assert panel.hosting == "tab" and dlg.ctrls.GetPageText(0) == "Preview"
    finally:
        frame.Destroy()
        pump(0.1)


def test_canvas_render(app):
    from psychopy_pyomotion.preview.canvas import PreviewCanvas
    from psychopy_pyomotion.preview.scene import Scene

    frame = wx.Frame(None)
    try:
        canvas = PreviewCanvas(frame)

        def render(shape, opacity=1.0, x=0.0):
            canvas.set_scene(Scene(
                width=1.0, height=1.0, units="height", background=(0, 0, 0),
                positions=np.array([[x, 0.0]]), colors=np.array([[1.0, -1.0, -1.0]]),
                opacity=opacity, marker_size=0.4, marker_shape=shape))
            image = canvas.render((212, 212)).ConvertToImage()   # window 200 px + margins
            return lambda px, py: (image.GetRed(px, py), image.GetGreen(px, py), image.GetBlue(px, py))

        pixel = render("circle")
        assert pixel(106, 106) == (255, 0, 0)          # marker centre
        assert pixel(106 + 35, 106 + 35) == (0, 0, 0)  # outside the circle (r = 40 px)
        assert pixel(15, 106) == (0, 0, 0)             # window background
        assert render("square")(106 + 35, 106 + 35) == (255, 0, 0)
        cross = render("cross")
        assert cross(106 + 35, 106) == (255, 0, 0) and cross(106 + 30, 106 + 30) == (0, 0, 0)
        red = render("circle", opacity=0.5)(106, 106)[0]
        assert 120 <= red <= 135                       # half opacity over black
        partly = render("circle", x=0.6)               # centre just outside the window
        assert partly(204, 106) == (255, 0, 0)         # the part inside is drawn ...
        assert partly(209, 106) != (255, 0, 0)         # ... and clipped at the window edge
    finally:
        frame.Destroy()


def test_marker_list_ticks_write_marker_selection(dialog):
    panel = dialog._pyomotion_preview
    names = panel._list_names
    assert len(names) == 41 and panel._list_editable
    assert all(panel.markers.IsItemChecked(i) for i in range(41))     # empty = all drawn
    selection = dialog.paramCtrls["markerSelection"].valueCtrl
    panel.markers.CheckItem(3, False)
    panel.on_marker_checked(None)
    pump(0.5)
    assert selection.getValue() == ", ".join(n for i, n in enumerate(names) if i != 3)
    assert len(panel.canvas.scene.positions) == 40
    panel.markers.CheckItem(3, True)
    panel.on_marker_checked(None)
    pump(0.5)
    assert selection.getValue() == ""                                  # all ticked again


def test_new_random_draw_on_every_change(dialog):
    panel = dialog._pyomotion_preview
    seed = panel.seed
    panel.set_field("noiseMarkerCount", "10")
    pump(0.5)
    assert panel.seed > seed and len(panel.canvas.scene.noise) == 10
    panel.on_slider()                                                  # scrubbing: same draw
    assert panel.seed > seed and not hasattr(panel, "reroll")


def test_offscreen_markers_follow_the_frame(dialog):
    panel = dialog._pyomotion_preview
    panel.set_field("anchor", "none")          # the recorded walk crosses the window
    panel.set_field("startingCoord", "(-0.9, 0, 0)")
    pump(0.5)
    seen = set()
    for frame in range(0, 315, 20):
        panel.slider.SetValue(frame)
        panel.on_slider()
        seen.add(frozenset(panel._offscreen))
        listed = {panel.markers.GetItemText(i, 1) for i in range(panel.markers.GetItemCount())
                  if panel.markers.GetItemText(i, 2) == "⚠"}
        assert listed == panel._offscreen
    assert len(seen) > 1                       # changes along the animation
    assert "off screen" not in panel.notes.GetLabel()   # markers are flagged in the list


def test_time_segment_fields_follow_the_checkbox(dialog):
    ctrls = dialog.paramCtrls
    dependents = ("temporalSegments", "temporalIndependent", "temporalAllowUnchanged")
    scramble = ctrls["temporalScramble"].valueCtrl
    assert type(scramble).__name__ == "BoolCodeCtrl"
    assert not any(ctrls[n].valueCtrl.IsEnabled() for n in dependents)
    scramble.setValue("True")
    scramble.onChange()
    dialog.ctrls.checkDepends()
    pump(0.5)
    assert all(ctrls[n].valueCtrl.IsEnabled() for n in dependents)
    panel = dialog._pyomotion_preview
    segments = ctrls["temporalSegments"].valueCtrl

    def set_segments(text):
        segments.setValue(text)
        segments.onChange()
        pump(0.5)
        return [w.msg for w in dialog.warnings._warnings.values() if "segments" in w.msg]

    assert "315 frames: 5 of 32, 5 of 31" in set_segments("10")[0]       # a note
    orange = wx.Colour(200, 120, 0)
    assert segments.ctrl.GetForegroundColour() == orange
    assert dialog.warnings.output.GetForegroundColour() == orange
    assert dialog.OKbtn.IsEnabled() and "10 time segments" in panel.info.GetLabel()
    assert set_segments("9") == []                                     # 315 = 9 x 35
    assert set_segments("400") and not dialog.OKbtn.IsEnabled()
    assert dialog.warnings.output.GetForegroundColour() == wx.RED
    assert segments.ctrl.GetForegroundColour() != orange
    scramble.setValue("False")
    scramble.onChange()
    pump(0.5)
    assert dialog.OKbtn.IsEnabled()


def test_temporal_settings_accept_variables(dialog):
    ctrls = dialog.paramCtrls
    for name in ("temporalScramble", "temporalSegments", "temporalIndependent",
                 "temporalAllowUnchanged"):
        assert "set every repeat" in ctrls[name].updateCtrl._choices, name
    scramble = ctrls["temporalScramble"]
    scramble.valueCtrl.setValue("shuffle_on")
    scramble.valueCtrl.onChange()
    dialog.ctrls.checkDepends()
    assert ctrls["temporalSegments"].valueCtrl.IsEnabled()     # may be on in a trial
    assert any("looks like a variable" in w.msg for w in dialog.warnings._warnings.values())
    scramble.updateCtrl.SetSelection(scramble.updateCtrl._choices.index("set every repeat"))
    scramble.onChangeUpdate(None)
    pump(0.3)
    assert not any("looks like a variable" in w.msg for w in dialog.warnings._warnings.values())
    scramble.valueCtrl.setValue("not a name")
    scramble.valueCtrl.onChange()
    assert not dialog.OKbtn.IsEnabled()


def test_file_table_selects_the_previewed_file(app, tmp_path):
    import csv
    for name, height in (("a", 1.0), ("b", 2.0)):
        write_trc(tmp_path / f"{name}.trc", ["Head", "Foot"],
                  [[[0.2, height, 0], [0, 0, 0]]] * 3, rate=100)
    with open(tmp_path / "conds.csv", "w", newline="") as f:
        a, b = str(tmp_path / "a.trc"), str(tmp_path / "b.trc")
        csv.writer(f).writerows([["f", "op"], [a, "1.0"], [b, "0.25"], [a, "0.5"], [b, "0.75"]])
    exp = experiment.Experiment()
    routine = experiment.routines.Routine("trial", exp)
    exp.addRoutine("trial", routine)
    exp.flow.addRoutine(routine, 0)
    exp.flow.addLoop(experiment.loops.TrialHandler(
        exp, "trials", conditionsFile=str(tmp_path / "conds.csv")), 0, 1)
    comp = BiologicalMotionComponent(exp, "trial", name="walker", mocapData="$f", opacity="op")
    comp.params["mocapData"].updates = "set every repeat"
    comp.params["opacity"].updates = "set every repeat"
    routine.addComponent(comp)
    frame = wx.Frame(None)
    font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
    frame.app = types.SimpleNamespace(dpi=96, isDark=False, theme="light",
                                      _mainFont=font, _codeFont=font)
    frame.exp = exp
    dlg = dialogs.DlgComponentProperties(frame, comp, exp, editing=True, testing=True)
    try:
        pump(1.5)
        panel = dlg._pyomotion_preview
        assert panel.files.GetItemCount() == 2 and panel.files.GetFirstSelected() == 0
        assert panel.source.path.endswith("a.trc") and not panel.source.is_placeholder
        assert panel.canvas.scene.opacity == 1.0
        assert not panel.index_note.IsShown()               # same marker order in both
        tall_a = np.ptp(panel.canvas.scene.positions[:, 1])
        panel.files.Select(1)
        pump(0.6)
        assert panel.source.path.endswith("b.trc") and panel.files.GetFirstSelected() == 1
        assert panel.canvas.scene.opacity == 0.25                      # its conditions row
        assert "b.trc" in panel.info.GetLabel()
        assert panel.row.GetValue() == 2                    # the condition followed the file
        # one scale for all files: b is twice as tall as a
        assert np.ptp(panel.canvas.scene.positions[:, 1]) == pytest.approx(2 * tall_a)
        panel.set_field("markerSize", "0.02")                         # a change keeps the file
        pump(0.5)
        assert panel.source.path.endswith("b.trc")

        def step(row):                                       # as the arrows / typing do
            panel.row.SetValue(row)
            panel.on_row()
            pump(0.4)
            return (panel.row.GetValue(), panel.source.path[-5], panel.canvas.scene.opacity,
                    panel.files.GetFirstSelected())

        assert panel.only_file.IsShown() and not panel.only_file.GetValue()
        assert step(3) == (3, "a", 0.5, 0)                  # the file followed the condition
        assert step(4) == (4, "b", 0.75, 1)
        panel.files.Select(0)                               # row 4 isn't a's: first of a
        pump(0.6)
        assert panel.row.GetValue() == 1
        panel.only_file.SetValue(True)
        panel.on_only_file()
        assert step(2) == (3, "a", 0.5, 0)                  # up skips b's row
        assert "2 of 2 for this file" in panel.row_count.GetLabel()
        assert step(4) == (3, "a", 0.5, 0)                  # no further row of a
        assert step(2) == (1, "a", 1.0, 0)                  # down
        panel.files.Select(1)
        pump(0.6)
        assert panel.row.GetValue() == 2 and step(3) == (4, "b", 0.75, 1)
    finally:
        dlg.Destroy()
        frame.Destroy()
        pump(0.1)


def test_hidden_indices_are_explained(app, tmp_path):
    for name, header in (("a", "Head,Foot"), ("b", "Foot,Head")):
        write_trc(tmp_path / f"{name}.trc", header.split(","), [[[0, 1, 0], [0, 0, 0]]], rate=100)
    (tmp_path / "conds.csv").write_text(
        f"f\n{tmp_path / 'a.trc'}\n{tmp_path / 'b.trc'}\n")
    exp = experiment.Experiment()
    routine = experiment.routines.Routine("trial", exp)
    exp.addRoutine("trial", routine)
    exp.flow.addRoutine(routine, 0)
    exp.flow.addLoop(experiment.loops.TrialHandler(
        exp, "trials", conditionsFile=str(tmp_path / "conds.csv")), 0, 1)
    comp = BiologicalMotionComponent(exp, "trial", name="walker", mocapData="$f")
    comp.params["mocapData"].updates = "set every repeat"
    routine.addComponent(comp)
    frame = wx.Frame(None)
    font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
    frame.app = types.SimpleNamespace(dpi=96, isDark=False, theme="light",
                                      _mainFont=font, _codeFont=font)
    frame.exp = exp
    dlg = dialogs.DlgComponentProperties(frame, comp, exp, editing=True, testing=True)
    try:
        pump(1.5)
        panel = dlg._pyomotion_preview
        assert panel.index_note.IsShown() and "differ between files" in panel.index_note.GetLabel()
        assert [panel.markers.GetItemText(i, 0).strip() for i in range(2)] == ["", ""]
    finally:
        dlg.Destroy()
        frame.Destroy()
        pump(0.1)


def two_file_dialog(tmp_path, rows, **params):
    """A dialog whose files come from a conditions file; a and b share only Head,
    at different indices."""
    for name, header in (("a", "Head,Foot"), ("b", "Hand,Head")):
        write_trc(tmp_path / f"{name}.trc", header.split(","), [[[0, 1, 0], [0, 0, 0]]], rate=100)
    import csv
    with open(tmp_path / "conds.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["f", "markers"])
        writer.writerows([[str(tmp_path / f"{name}.trc"), m] for name, m in rows])
    exp = experiment.Experiment()
    routine = experiment.routines.Routine("trial", exp)
    exp.addRoutine("trial", routine)
    exp.flow.addRoutine(routine, 0)
    exp.flow.addLoop(experiment.loops.TrialHandler(
        exp, "trials", conditionsFile=str(tmp_path / "conds.csv")), 0, 1)
    comp = BiologicalMotionComponent(exp, "trial", name="walker", mocapData="$f")
    comp.params["mocapData"].updates = "set every repeat"
    for key, val in params.items():
        comp.params[key].val = val
        if key == "markerSelection" and val.startswith("$"):
            comp.params[key].updates = "set every repeat"
    routine.addComponent(comp)
    frame = wx.Frame(None)
    font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
    frame.app = types.SimpleNamespace(dpi=96, isDark=False, theme="light",
                                      _mainFont=font, _codeFont=font)
    frame.exp = exp
    dlg = dialogs.DlgComponentProperties(frame, comp, exp, editing=True, testing=True)
    pump(1.5)
    return dlg, frame


def listed(panel):
    return [(panel.markers.GetItemText(i, 0).strip(), panel.markers.GetItemText(i, 1),
             panel.markers.IsItemChecked(i)) for i in range(panel.markers.GetItemCount())]


def test_per_condition_selection_in_the_dialog(app, tmp_path):
    dlg, frame = two_file_dialog(tmp_path, [("a", "Foot"), ("b", "Hand, Head")],
                                 perConditionSelection=True, markerSelection="$markers")
    try:
        panel = dlg._pyomotion_preview
        assert dlg.OKbtn.IsEnabled()            # each row only has to fit its own file
        assert listed(panel) == [("0", "Head", False), ("1", "Foot", True)]
        assert not panel.index_note.IsShown() and not panel._list_editable
        panel.files.Select(1)
        pump(0.6)
        assert listed(panel) == [("0", "Hand", True), ("1", "Head", True)]
        panel.set_field("markerSelection", "Foot")            # not in b
        pump(0.5)
        assert not dlg.OKbtn.IsEnabled()
        assert any("condition 2" in w.msg and "Foot" in w.msg
                   for w in dlg.warnings._warnings.values())
    finally:
        dlg.Destroy()
        frame.Destroy()
        pump(0.1)


def test_shared_selection_must_be_in_every_file(app, tmp_path):
    dlg, frame = two_file_dialog(tmp_path, [("a", ""), ("b", "")],
                                 markerSelection="Foot, Head")
    try:
        assert not dlg.OKbtn.IsEnabled()             # b has no Foot
        assert any("b.trc (Foot)" in w.msg for w in dlg.warnings._warnings.values())
        panel = dlg._pyomotion_preview
        assert [name for _, name, _ in listed(panel)] == ["Head"]
        panel.set_field("markerSelection", "Head")
        pump(0.5)
        assert dlg.OKbtn.IsEnabled()
    finally:
        dlg.Destroy()
        frame.Destroy()
        pump(0.1)


def test_every_repeat_selection_needs_the_checkbox(app, tmp_path):
    dlg, frame = two_file_dialog(tmp_path, [("a", "Head"), ("b", "Head")],
                                 markerSelection="$markers")
    try:
        assert not dlg.OKbtn.IsEnabled()
        box = dlg.paramCtrls["perConditionSelection"].valueCtrl
        box.setValue(True)
        box.onChange()
        pump(0.5)
        assert dlg.OKbtn.IsEnabled()
    finally:
        dlg.Destroy()
        frame.Destroy()
        pump(0.1)


def test_missing_position_follows_missing_data(dialog):
    page_ctrls = dialog.paramCtrls
    mode, position = page_ctrls["missingData"].valueCtrl, page_ctrls["missingPosition"].valueCtrl
    assert type(mode).__name__ == "BoolCodeCtrl" and not position.IsEnabled()
    for value, enabled in (("draw at position", True), ("interpolate", False),
                           ("$gap_mode", True)):
        mode.setValue(value)
        mode.onChange()
        dialog.ctrls.checkDepends()
        assert position.IsEnabled() == enabled, value
    mode.setValue("sometimes")                          # not a listed value, no $
    mode.onChange()
    assert not dialog.OKbtn.IsEnabled()


def test_assumed_values_are_noted(app, tmp_path, bvh_fixture):
    dlg, frame = open_dialog(app, mocapData=str(bvh_fixture))
    try:
        notes = [w for w in dlg.warnings._warnings.values() if "assumed" in w.msg]
        assert notes and notes[0].allowed and dlg.OKbtn.IsEnabled()
        assert "states no units; cm assumed" in notes[0].msg
        assert "cm (assumed)" in dlg._pyomotion_preview.info.GetLabel()
        dlg.paramCtrls["fileUnits"].valueCtrl.setValue("m")
        dlg.paramCtrls["fileUnits"].valueCtrl.onChange()
        pump(0.6)
        assert "m (set)" in dlg._pyomotion_preview.info.GetLabel()
        assert not any("assumed" in w.msg for w in dlg.warnings._warnings.values())
    finally:
        dlg.Destroy()
        frame.Destroy()
        pump(0.1)


LONG_SELECTION = ", ".join(f"liu:{m}" for m in (
    "LFHD RFHD LSHO RSHO LELB RELB LWRA RWRA LFWT RFWT LKNE RKNE LANK RANK".split()))


@pytest.mark.parametrize("dialog", [{"markerSelection": LONG_SELECTION}], indirect=True)
def test_long_values_do_not_widen_the_dialog(dialog):
    """A long Marker selection (or path) must not make the tab wider than the
    dialog, which would need a horizontal scroll bar."""
    ctrls = dialog.paramCtrls
    field = ctrls["markerSelection"].valueCtrl.ctrl
    if sys.platform == "darwin":  # only Cocoa sizes a text field to its content
        assert field.GetBestSize()[0] > 600              # the content alone would need this
    assert field.GetEffectiveMinSize()[0] < 300
    # compared with the same dialog without the long value (on GTK, PsychoPy
    # 2026.2's Basic tab is a few pixels wider than its client area anyway)
    plain, frame = open_dialog(wx.GetApp())
    try:
        widths = {plain.ctrls.GetPage(i).categ: plain.ctrls.GetPage(i).GetVirtualSize()[0]
                  for i in range(plain.ctrls.GetPageCount())}
        plain_size = plain.GetSize()[0]
    finally:
        plain.Destroy()
        frame.Destroy()
        pump(0.1)
    for i in range(dialog.ctrls.GetPageCount()):
        page = dialog.ctrls.GetPage(i)
        assert page.GetVirtualSize()[0] <= widths[page.categ] + 1, page.categ
        if sys.platform == "darwin":  # and no horizontal scroll bar at all
            assert page.GetVirtualSize()[0] <= page.GetClientSize()[0] + 1, page.categ
    assert dialog.GetSize()[0] <= plain_size + 1
    assert dialog.GetSize()[0] < 1400


def test_default_instance_name():
    exp = experiment.Experiment()
    exp.addRoutine("trial", experiment.routines.Routine("trial", exp))
    assert BiologicalMotionComponent(exp, "trial").params["name"].val == "biomotion"
