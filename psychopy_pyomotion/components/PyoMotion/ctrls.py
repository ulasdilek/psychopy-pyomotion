"""Builder GUI controls for the PyoMotion dialog.

PsychoPy's stock controls neither filter the file browser nor let a plugin
block the OK button on bad input.  This module defines control subclasses
(registered by ``inputType`` when the class is created):

* ``mocapFile``    – file picker limited to supported MoCap extensions; the
  field is required, must have a supported extension and must exist (FR-16).
* ``mocapChecked`` – single-line field checked by the rule registered for its
  parameter name in :data:`psychopy_pyomotion.validation.FIELD_RULES` (frame
  range, scale, starting coord, rotation, opacity, marker size, speed,
  scrambles, noise count, marker selection).
* ``mocapColors``  – specific marker colours, one ``Name = R, G, B`` per line
  (FR-32), with line-level error messages.
* ``mocapChoice``  – drop-down that re-checks the fields that depend on it
  (Auto scale → Scale); on *Spatial units* it shows a warning (OK stays
  enabled) when the units are, or resolve to, visual degrees.

Errors are raised as *not allowed* warnings: the message is shown in the
dialog and OK is disabled until the field is fixed.  The rules themselves
live in :mod:`psychopy_pyomotion.validation`.

Only usable inside the Builder app (needs wxPython and PsychoPy's app
package); :func:`register` reports whether it worked so the component can
fall back to the stock controls otherwise.
"""

from __future__ import annotations

import importlib
import logging
import sys

from psychopy_pyomotion.parsers import file_dialog_wildcard
from psychopy_pyomotion.validation import (
    FIELD_RULES,
    WARNING_RGB,
    is_off,
    is_true,
    RULE_DEPENDENTS,
    units_warning,
    validate_marker_colors,
    validate_mocap_path,
)

MOCAP_INPUT_TYPE = "mocapFile"
CHECKED_INPUT_TYPE = "mocapChecked"
COLORS_INPUT_TYPE = "mocapColors"
CHOICE_INPUT_TYPE = "mocapChoice"
BOOL_INPUT_TYPE = "mocapBool"
CHECK_INPUT_TYPE = "mocapCheck"
_ALL_TYPES = (
    MOCAP_INPUT_TYPE, CHECKED_INPUT_TYPE, COLORS_INPUT_TYPE,
    CHOICE_INPUT_TYPE, BOOL_INPUT_TYPE, CHECK_INPUT_TYPE,
)

logger = logging.getLogger(__name__)

# Where PsychoPy keeps its param controls: a separate ``psychopy_app``
# package in recent releases, ``psychopy.app`` in older ones.
_CTRL_MODULES = (
    "psychopy_app.builder.dialogs.paramCtrls",
    "psychopy.app.builder.dialogs.paramCtrls",
)


def _find_param_ctrls():
    for name in _CTRL_MODULES:
        try:
            return importlib.import_module(name)
        except ImportError as exc:
            logger.debug("PyoMotion: cannot import %s: %s", name, exc)
    return None


def _sibling_value(ctrl, name):
    """Current value of another field on the same dialog page (live, i.e. what
    the user has typed, not yet saved to the parameter); falls back to the
    saved parameter value."""
    try:
        return ctrl.parent.ctrls[name].getValue()
    except Exception:
        pass
    try:
        return ctrl.element.params[name].val
    except Exception:
        return None


def _experiment_units(ctrl):
    """The experiment's window units (Experiment settings → Screen), if known."""
    try:
        return ctrl.element.exp.settings.params["Units"].val
    except Exception:
        return None


def _schedule_preview(ctrl) -> None:
    """Add the V2 side panel once the dialog is built (V2 SRS AD-12).

    Runs after the current event, i.e. when the dialog exists in full.  Any
    failure keeps the v1 dialog (FR-140).
    """
    import wx

    def attach():
        try:
            if not ctrl:
                return
            from psychopy_pyomotion.preview.panel import attach as attach_panel
            attach_panel(ctrl.GetTopLevelParent(), ctrl.element)
        except Exception as exc:  # pragma: no cover - never break the dialog
            logger.debug("PyoMotion: preview not attached: %s", exc)

    wx.CallAfter(attach)


def _file_check(ctrl):
    """(message, allowed) from checking the field against the loaded MoCap
    file(s) (V2 SRS FR-104), or (None, True)."""
    try:
        from psychopy_pyomotion.preview.panel import panel_of
        panel = panel_of(ctrl)
        if not panel:
            return None, True
        return panel.check_field(ctrl.field, ctrl.getValue(),
                                 lambda name: _sibling_value(ctrl, name))
    except Exception as exc:  # pragma: no cover
        logger.debug("PyoMotion: file check failed: %s", exc)
        return None, True


def _recheck_dependents(ctrl) -> None:
    """Re-validate the fields whose rule depends on *ctrl*'s field."""
    for name in RULE_DEPENDENTS.get(ctrl.field, ()):
        try:
            other = ctrl.parent.ctrls[name].valueCtrl
            other.validate()
            other.styleValid()
            if other.warnings is not None:
                other.warnings.showWarning()
        except Exception:  # sibling not on this page / older PsychoPy: skip
            continue


def _colour_messages(manager) -> None:
    """Show the dialog's message line in orange while it only holds notes
    (OK stays enabled); PsychoPy's red is kept for errors."""
    if manager is None or getattr(manager, "_pyomotion_colours", False):
        return
    show = manager.showWarning

    def show_coloured(*args, **kwargs):
        show(*args, **kwargs)
        try:
            import wx
            manager.output.SetForegroundColour(
                wx.Colour(*WARNING_RGB) if manager.OK else wx.RED)
            manager.output.Refresh()
        except Exception:  # pragma: no cover - cosmetic only
            pass

    manager.showWarning = show_coloured
    manager._pyomotion_colours = True


def _colour_note(ctrl, widget) -> bool:
    """Colour *widget*'s text orange if its warning is only a note."""
    warning = ctrl.getWarning()
    if warning is None or not warning.allowed:
        return False
    import wx
    widget.SetForegroundColour(wx.Colour(*WARNING_RGB))
    widget.Refresh()
    return True


# Minimum width of a field.  Without it a text field asks for the width of its
# whole content (on macOS), so a long Marker selection or file path widens the
# tab and the dialog; with it the field still stretches to the space there is.
FIELD_MIN_WIDTH = 160


def _content_free_width(widget) -> None:
    """Size *widget* by the dialog, not by its content."""
    try:
        widget.SetMinSize((widget.FromDIP(FIELD_MIN_WIDTH), -1))
    except Exception:  # pragma: no cover - cosmetic only
        pass


def _define_ctrls(pc) -> None:
    """Create the control classes (once) in PsychoPy's registry."""
    import wx

    def reject(ctrl, message):
        if message:
            ctrl.setWarning(message, allowed=False)

    if MOCAP_INPUT_TYPE not in pc.inputTypes:
        class MoCapFileCtrl(pc.FileCtrl):
            inputType = MOCAP_INPUT_TYPE
            dlgWildcard = file_dialog_wildcard()

            def __init__(self, *args, **kwargs):
                pc.FileCtrl.__init__(self, *args, **kwargs)
                _content_free_width(self.ctrl)
                _schedule_preview(self)

            def validate(self):
                value = str(self.getValue())
                if value.strip().startswith("$"):
                    return pc.FileCtrl.validate(self)  # code: syntax check
                pc.BaseParamCtrl.validate(self)
                reject(self, validate_mocap_path(value, self.rootDir))

        pc.inputTypes.setdefault(MOCAP_INPUT_TYPE, MoCapFileCtrl)

    if CHECKED_INPUT_TYPE not in pc.inputTypes:
        class CheckedCtrl(pc.SingleLineCtrl):
            inputType = CHECKED_INPUT_TYPE

            def makeCtrls(self):
                pc.SingleLineCtrl.makeCtrls(self)
                _content_free_width(self.ctrl)

            def styleValid(self):
                if not _colour_note(self, self.ctrl):
                    pc.SingleLineCtrl.styleValid(self)

            def validate(self):
                _colour_messages(self.warnings)
                pc.SingleLineCtrl.validate(self)  # code syntax first
                rule = FIELD_RULES.get(self.field)
                if rule is not None and self.getWarning() is None:
                    reject(self, rule(
                        self.getValue(), lambda name: _sibling_value(self, name)
                    ))
                if self.field == "markerSelection" and str(self.param.updates).startswith("set ") \
                        and not is_true(_sibling_value(self, "perConditionSelection")):
                    reject(self, "Tick Per-condition marker selection to set Marker "
                                 "selection every repeat.")
                if self.getWarning() is None:
                    message, allowed = _file_check(self)
                    if message:
                        self.setWarning(message, allowed=allowed)

            def onChange(self, evt=None):
                pc.SingleLineCtrl.onChange(self, evt)
                _recheck_dependents(self)

        pc.inputTypes.setdefault(CHECKED_INPUT_TYPE, CheckedCtrl)

    if COLORS_INPUT_TYPE not in pc.inputTypes:
        class MarkerColorsCtrl(pc.MultiLineCtrl):
            inputType = COLORS_INPUT_TYPE

            def makeCtrls(self):
                pc.MultiLineCtrl.makeCtrls(self)
                self.ctrl.SetMinSize((self.ctrl.FromDIP(FIELD_MIN_WIDTH), self.ctrl.GetMinSize()[1]))

            def styleValid(self):
                if not _colour_note(self, self.ctrl):
                    pc.MultiLineCtrl.styleValid(self)

            def validate(self):
                _colour_messages(self.warnings)
                pc.MultiLineCtrl.validate(self)
                if self.getWarning() is None:
                    reject(self, validate_marker_colors(self.getValue()))
                if self.getWarning() is None:
                    message, allowed = _file_check(self)
                    if message:
                        self.setWarning(message, allowed=allowed)

        pc.inputTypes.setdefault(COLORS_INPUT_TYPE, MarkerColorsCtrl)

    if CHOICE_INPUT_TYPE not in pc.inputTypes:
        class DependentChoiceCtrl(pc.ChoiceCtrl):
            inputType = CHOICE_INPUT_TYPE

            def validate(self):
                _colour_messages(self.warnings)
                pc.ChoiceCtrl.validate(self)
                if self.field == "units":
                    # a note only: degrees are allowed (OK stays enabled)
                    note = units_warning(self.getValue(), _experiment_units(self))
                    if note:
                        self.setWarning(note, allowed=True)

            def onChange(self, evt=None):
                pc.ChoiceCtrl.onChange(self, evt)
                _recheck_dependents(self)

        pc.inputTypes.setdefault(CHOICE_INPUT_TYPE, DependentChoiceCtrl)

    if CHECK_INPUT_TYPE not in pc.inputTypes:
        class DependentCheckCtrl(pc.BoolCtrl):
            inputType = CHECK_INPUT_TYPE

            def onChange(self, evt=None):
                pc.BoolCtrl.onChange(self, evt)
                _recheck_dependents(self)

        pc.inputTypes.setdefault(CHECK_INPUT_TYPE, DependentCheckCtrl)

    if BOOL_INPUT_TYPE not in pc.inputTypes:
        class BoolCodeCtrl(pc.BaseParamCtrl):
            """A drop-down of fixed values (True / False, or the param's
            ``allowedVals``) that also accepts typed code (a conditions
            variable), so the setting can be updated every repeat."""

            inputType = BOOL_INPUT_TYPE

            def makeCtrls(self):
                # True / False fields are code (a variable needs no $); text
                # options are text, and code is typed with a leading $
                if not self.param.allowedVals:
                    dollar = wx.StaticText(self, label="$")
                    self.sizer.Add(dollar, border=6, flag=wx.CENTER | wx.RIGHT)
                self.options = [str(v) for v in (self.param.allowedVals or ["False", "True"])]
                self.ctrl = wx.ComboBox(self, value=str(self.param.val),
                                        choices=self.options,
                                        style=wx.CB_DROPDOWN, name=self.field)
                self.sizer.Add(self.ctrl, proportion=1, flag=wx.EXPAND)
                _content_free_width(self.ctrl)
                self.ctrl.Bind(wx.EVT_TEXT, self.onChange)
                self.ctrl.Bind(wx.EVT_COMBOBOX, self.onChange)
                self.validate()

            def getValue(self):
                return self.ctrl.GetValue()

            def setValue(self, value):
                self.ctrl.SetValue(str(value))

            def validate(self):
                _colour_messages(self.warnings)
                pc.BaseParamCtrl.validate(self)
                label = self.param.label
                if self.param.allowedVals:      # text values: code needs a $
                    raw = str(self.getValue()).strip()
                    if raw in self.options:
                        return
                    if not raw.startswith("$"):
                        reject(self, f"{label}: choose one of the listed values, or type "
                                     "$ and a variable.")
                        return
                    text = raw[1:].strip()
                    try:
                        compile(text, "<param>", "eval")
                    except (SyntaxError, ValueError):
                        reject(self, f"{label}: '{text}' isn't valid code.")
                        return
                    if self.param.updates == "constant":
                        self.setWarning(f"{label}: '{text}' looks like a variable; set "
                                        "it to update every repeat.", allowed=True)
                    return
                text = str(self.getValue()).strip().lstrip("$")
                try:
                    compile(text, "<param>", "eval")
                except (SyntaxError, ValueError):
                    reject(self, f"{label}: choose True or False, or type a variable.")
                    return
                literal = is_off(text) or text.lower() in ("true", "1")
                if not literal and self.param.updates == "constant":
                    self.setWarning(f"{label}: '{text}' looks like a variable; set it "
                                    "to update every repeat.", allowed=True)

            def styleValid(self):
                if _colour_note(self, self.ctrl):
                    return
                colour = wx.RED if self.getWarning() is not None else \
                    wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT)
                self.ctrl.SetForegroundColour(colour)
                self.ctrl.Refresh()

            def onChange(self, evt=None):
                pc.BaseParamCtrl.onChange(self, evt)
                _recheck_dependents(self)

        pc.inputTypes.setdefault(BOOL_INPUT_TYPE, BoolCodeCtrl)


def register() -> bool:
    """Define and register the controls if the Builder GUI is available.

    Returns True if all control types are (now) known to PsychoPy.
    """
    if "wx" not in sys.modules:  # not running inside the GUI: don't import it
        return False

    pc = _find_param_ctrls()
    needed = ("FileCtrl", "SingleLineCtrl", "MultiLineCtrl", "ChoiceCtrl", "BoolCtrl",
              "BaseParamCtrl")
    if pc is None or not all(hasattr(pc, n) for n in needed):
        logger.debug("PyoMotion: PsychoPy param controls not found; using stock ones")
        return False

    try:
        _define_ctrls(pc)
    except Exception as exc:  # never break the Builder over a cosmetic control
        logger.debug("PyoMotion: could not define controls: %s", exc)
        return False

    ok = all(t in pc.inputTypes for t in _ALL_TYPES)
    if ok:
        logger.debug("PyoMotion: dialog controls registered (%s)", pc.__name__)
    return ok
