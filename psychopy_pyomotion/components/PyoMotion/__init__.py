"""PyoMotion Builder Component (FR-02).

Subclasses PsychoPy's BaseComponent to add a point-light biological
motion stimulus to the Builder Components panel.  Code-generation methods
write Python code that uses the runtime :class:`PyoMotionStim` class.
"""

from __future__ import annotations

import logging
from pathlib import Path

from psychopy.experiment.components import BaseComponent, Param, getInitVals

from psychopy_pyomotion.conditions import column_values, variable_name
from psychopy_pyomotion.parsers.import_settings import FILE_UNITS, VERTICAL_AXES
from psychopy_pyomotion.runtime import ANCHORS
from psychopy_pyomotion.utils.missing import MISSING_MODES

from .ctrls import (
    CHOICE_INPUT_TYPE,
    BOOL_INPUT_TYPE,
    CHECK_INPUT_TYPE,
    CHECKED_INPUT_TYPE,
    COLORS_INPUT_TYPE,
    MOCAP_INPUT_TYPE,
    register as _register_ctrls,
)

_ALL_UPDATES = ["constant", "set every repeat", "set every frame"]
_REPEAT_UPDATES = ["constant", "set every repeat"]
_AUTO_SCALE = ["all files", "per file", "off"]
# Only square-pixel units are offered.  Visual-degree units are left out because
# the plugin can't know the monitor size and viewing distance they depend on;
# "norm" is left out because one norm unit is a different number of pixels
# horizontally and vertically, which would stretch the figure and the markers.
_UNITS = ["from exp settings", "cm", "pix", "height"]


def _input_type(custom: str, fallback: str) -> str:
    """Our validating Builder control when running in the GUI; PsychoPy's
    stock control otherwise (no validation on dialog close then)."""
    return custom if _register_ctrls() else fallback


def _auto_scale_mode(param) -> str:
    """'per file', 'all files' or 'off'.  Older experiments stored a checkbox
    (True/False): those map to 'per file' / 'off'."""
    val = str(param.val).strip().lower()
    if val in ("all files", "off", "per file"):
        return val
    return "off" if val in ("false", "0", "") else "per file"


def _empty(param) -> bool:
    return str(param.val).strip() in ("", "None")


class BiologicalMotionComponent(BaseComponent):
    """PsychoPy Builder component for biological-motion point-light stimuli."""

    plugin = "psychopy-pyomotion"
    targets = ["PsychoPy"]
    categories = ["Stimuli"]
    iconFile = Path(__file__).parent / "PyoMotion.png"
    tooltip = "Play biological-motion point-light animations from MoCap data"
    # earliest PsychoPy version this component works with (not the plugin version)
    version = "2025.2.0"
    beta = False

    def __init__(
        self,
        exp,
        parentName,
        # Basic
        name="biomotion",
        startType="time (s)",
        startVal="0",
        stopType="duration (s)",
        stopVal="",
        startEstim="",
        durationEstim="",
        # Basic – MoCap
        mocapData="",
        frameStart="0",
        frameStop="",
        fileUnits="from file",
        verticalAxis="from file",
        frameRate="",
        # Layout
        units="from exp settings",
        anchor="center",
        autoScale="all files",
        autoScaleFraction="0.5",
        scale="",
        startingCoord="(0, 0, 0)",
        rotationPRY="(0, 0, 0)",
        # Appearance
        perConditionSelection=False,
        markerSelection="",
        markerColor="(1, 1, 1)",
        specificMarkerColor="",
        opacity="1",
        markerSize="",
        markerShape="circle",
        missingData="don't draw",
        missingPosition="(0, 0)",
        # Playback
        loopPlayback=False,
        stopWithRoutine=True,
        speed="1.0",
        spatialScramble="0",
        scrambleArea="",
        temporalScramble="False",
        temporalSegments="10",
        temporalIndependent="False",
        temporalAllowUnchanged="False",
        noiseMarkerCount="0",
        # Data (built-in BaseComponent params; FR-50 / FR-51)
        saveStartStop=True,
        syncScreenRefresh=True,
        disabled=False,
    ):
        super().__init__(
            exp, parentName, name=name,
            startType=startType, startVal=startVal,
            stopType=stopType, stopVal=stopVal,
            startEstim=startEstim, durationEstim=durationEstim,
            saveStartStop=saveStartStop, syncScreenRefresh=syncScreenRefresh,
            disabled=disabled,
        )
        self.type = "BiologicalMotion"

        # ── Basic tab ──
        self.order += ["mocapData", "frameStart", "frameStop",
                       "fileUnits", "verticalAxis", "frameRate"]

        self.params["mocapData"] = Param(
            mocapData, valType="file", inputType=_input_type(MOCAP_INPUT_TYPE, "file"),
            categ="Basic",
            updates="constant", allowedUpdates=_REPEAT_UPDATES,
            label="MoCap data",
            hint=(
                "Path to the motion-capture data file: C3D (.c3d), TRC (.trc), BVH (.bvh), or BioMotion toolbox data3d (.txt; .txt means only this format). "
                "Set every repeat with $column (e.g. $trial_file) to change the "
                "file per Routine. Every file in that column of the Loop's "
                "conditions file is loaded and checked at Begin Experiment, so "
                "nothing is loaded during a trial."
            ),
        )
        self.params["frameStart"] = Param(
            frameStart, valType="code", inputType=_input_type(CHECKED_INPUT_TYPE, "single"), categ="Basic",
            label="First frame",
            hint="First MoCap frame to play (0-based).",
        )
        self.params["frameStop"] = Param(
            frameStop, valType="code", inputType=_input_type(CHECKED_INPUT_TYPE, "single"), categ="Basic",
            label="Stop frame",
            hint=(
                "Frame to stop before (0-based, exclusive, like a Python slice). "
                "Empty = play to the end of the file."
            ),
        )
        # How the files are read (V3 SRS AD-20); 'from file' = what each file
        # states, or the format's default (the dialog says when it assumes)
        self.params["fileUnits"] = Param(
            fileUnits, valType="str", inputType="choice", categ="Basic",
            allowedVals=list(FILE_UNITS),
            label="File units",
            hint="Units of the positions in the file(s). 'from file' = what the "
                 "file states (C3D, TRC), else the format's default (BVH: cm, "
                 "BioMotion .txt: mm).",
        )
        self.params["verticalAxis"] = Param(
            verticalAxis, valType="str", inputType="choice", categ="Basic",
            allowedVals=list(VERTICAL_AXES),
            label="Vertical axis",
            hint="The file's up axis. 'from file' = the format's convention "
                 "(C3D: Z; BVH, TRC, BioMotion .txt: Y).",
        )
        self.params["frameRate"] = Param(
            frameRate, valType="code", inputType=_input_type(CHECKED_INPUT_TYPE, "single"),
            categ="Basic",
            label="Frame rate (Hz)",
            hint="Recording frame rate. Empty = the file's (BioMotion .txt files "
                 "state none: 120 Hz is assumed).",
        )

        # ── Layout tab ──
        self.order += [
            "units", "anchor", "autoScale", "autoScaleFraction", "scale",
            "startingCoord", "rotationPRY",
        ]

        self.params["units"] = Param(
            units, valType="str",
            inputType=_input_type(CHOICE_INPUT_TYPE, "choice"), categ="Layout",
            allowedVals=_UNITS,
            label="Spatial units",
            hint=(
                "Units for scale, starting coord and marker size. Scale is "
                "'<unit> per mm' of MoCap data (e.g. pix: px/mm); starting "
                "coord and marker size are in the unit itself. With 'from exp "
                "settings', a warning is shown if those are visual degrees."
            ),
        )
        self.params["anchor"] = Param(
            anchor, valType="str", inputType="choice", categ="Layout",
            allowedVals=list(ANCHORS),
            label="Anchor",
            hint=(
                "Where the figure sits before scale / position / rotation. "
                "none = coordinates as recorded; center = figure centred on the "
                "origin (still travels); center, no travel = centred and walks "
                "in place."
            ),
        )
        self.params["autoScale"] = Param(
            autoScale, valType="str",
            inputType=_input_type(CHOICE_INPUT_TYPE, "choice"), categ="Layout",
            allowedVals=_AUTO_SCALE,
            label="Auto scale",
            hint=(
                "Fit the figure to a share of the window height (Fit height). "
                "all files: the tallest frame over all the files sets one "
                "scale, so relative sizes are kept; per file: each file's "
                "tallest frame (every file ends up equally tall); off: use the "
                "Scale below as units per mm."
            ),
        )
        self.params["autoScaleFraction"] = Param(
            autoScaleFraction, valType="num",
            inputType=_input_type(CHECKED_INPUT_TYPE, "single"), categ="Layout",
            label="Fit height",
            hint=(
                "Auto scale: the share of the window height that the tallest "
                "frame fills (0.5 = half, 1 = full height). Empty = 0.5. "
                "Not used when Auto scale is off."
            ),
        )
        self.depends.append({
            "dependsOn": "autoScale",
            "condition": "== 'off'",
            "param": "autoScaleFraction",
            "true": "disable",
            "false": "enable",
        })
        self.params["scale"] = Param(
            scale, valType="list",
            inputType=_input_type(CHECKED_INPUT_TYPE, "single"), categ="Layout",
            updates="constant", allowedUpdates=_ALL_UPDATES,
            label="Scale [x, y, z]",
            hint=(
                "One number or [x, y, z]. Auto scale off: spatial units per "
                "millimetre of MoCap data (e.g. 0.05 with pix units = 0.05 "
                "px/mm). Auto scale on: a multiplier on the automatic scale "
                "(empty or 1 = unchanged, 2 = twice as big). "
                "NEGATIVE values MIRROR the figure along that axis: x = -1 "
                "flips left-right, [1, -1, 1] flips upside down, [1, 1, -1] "
                "flips front-back (depth; only visible after rotating). "
                "Mirroring is about the figure's centre when Anchor is not "
                "'none'."
            ),
        )
        self.params["startingCoord"] = Param(
            startingCoord, valType="list", inputType=_input_type(CHECKED_INPUT_TYPE, "single"), categ="Layout",
            updates="constant", allowedUpdates=_ALL_UPDATES,
            label="Starting coord [x, y, z]",
            hint="Translation offset in spatial units, applied after scaling.",
        )
        self.params["rotationPRY"] = Param(
            rotationPRY, valType="list", inputType=_input_type(CHECKED_INPUT_TYPE, "single"), categ="Layout",
            updates="constant", allowedUpdates=_ALL_UPDATES,
            label="Rotation [pitch, roll, yaw]",
            hint=(
                "Rotation in degrees. Z-axis values affect the orthographic "
                "projection; depth rendering is not available in v1."
            ),
        )

        # ── Appearance tab ──
        self.order += [
            "perConditionSelection", "markerSelection", "markerColor", "specificMarkerColor",
            "opacity", "markerSize", "markerShape", "missingData", "missingPosition",
        ]

        self.params["perConditionSelection"] = Param(
            perConditionSelection, valType="bool", inputType=_input_type(CHECK_INPUT_TYPE, "bool"),
            categ="Appearance",
            label="Per-condition marker selection",
            hint=(
                "On: Marker selection can be set every repeat (e.g. $markers from "
                "a conditions file), and every marker selected for a trial must be "
                "in its file; scale and anchor then use all markers, so they don't "
                "change with the selection. Off: one selection for every file, and "
                "every selected marker must be in all of them."
            ),
        )
        self.params["markerSelection"] = Param(
            markerSelection, valType="str", inputType=_input_type(CHECKED_INPUT_TYPE, "single"),
            categ="Appearance",
            updates="constant", allowedUpdates=_REPEAT_UPDATES,
            label="Marker selection",
            hint=(
                "Markers to render, comma-separated: names (labels) and/or "
                "indices counted from 0, e.g. liu:RSHO, 3, 7. Empty = all "
                "markers. Warning: large files (60+ markers) may impact frame "
                "timing."
            ),
        )
        self.params["markerColor"] = Param(
            markerColor, valType="color", inputType="color",
            categ="Appearance",
            updates="constant", allowedUpdates=_ALL_UPDATES,
            label="Marker color",
            hint="Global colour applied to all rendered markers.",
        )
        self.params["specificMarkerColor"] = Param(
            specificMarkerColor, valType="str",
            inputType=_input_type(COLORS_INPUT_TYPE, "multi"),
            categ="Appearance",
            label="Specific marker color",
            hint=(
                "Per-marker colour overrides. One per line: "
                "MarkerName = R, G, B (floats in [-1, 1])."
            ),
        )
        self.params["opacity"] = Param(
            opacity, valType="num", inputType=_input_type(CHECKED_INPUT_TYPE, "single"), categ="Appearance",
            updates="constant", allowedUpdates=_ALL_UPDATES,
            label="Opacity",
            hint="Marker opacity (0 = transparent, 1 = opaque).",
        )
        self.params["markerSize"] = Param(
            markerSize, valType="code", inputType=_input_type(CHECKED_INPUT_TYPE, "single"), categ="Appearance",
            updates="constant", allowedUpdates=_ALL_UPDATES,
            label="Marker size",
            hint="Marker diameter in spatial units. Empty = 1% of the window height.",
        )
        self.params["markerShape"] = Param(
            markerShape, valType="str", inputType="choice", categ="Appearance",
            allowedVals=["circle", "square", "cross"],
            label="Marker shape",
            hint="Shape of each point-light marker.",
        )

        # ── Playback tab ──
        self.order += [
            "loopPlayback", "stopWithRoutine", "speed",
            "spatialScramble", "scrambleArea", "temporalScramble", "temporalSegments",
            "temporalIndependent", "temporalAllowUnchanged", "noiseMarkerCount",
        ]

        self.params["missingData"] = Param(
            missingData, valType="str", inputType=_input_type(BOOL_INPUT_TYPE, "choice"),
            categ="Appearance", allowedVals=list(MISSING_MODES),
            updates="constant", allowedUpdates=_REPEAT_UPDATES,
            label="Missing data",
            hint="Markers without a position in a frame (gaps in the recording): "
                 "don't draw them, interpolate linearly between the recorded "
                 "positions, or draw them at the Missing position.",
        )
        self.params["missingPosition"] = Param(
            missingPosition, valType="list", inputType=_input_type(CHECKED_INPUT_TYPE, "single"),
            categ="Appearance", updates="constant", allowedUpdates=_ALL_UPDATES,
            label="Missing position [x, y]",
            hint="Screen position (spatial units) for missing markers with "
                 "Missing data = draw at position.",
        )
        self.depends.append({
            "dependsOn": "missingData",
            "condition": "in (\"don't draw\", 'interpolate')",
            "param": "missingPosition",
            "true": "disable",
            "false": "enable",
        })
        self.params["loopPlayback"] = Param(
            loopPlayback, valType="bool", inputType="bool", categ="Playback",
            label="Loop playback",
            hint="Restart animation from beginning when it ends.",
        )
        self.params["stopWithRoutine"] = Param(
            stopWithRoutine, valType="bool", inputType="bool", categ="Playback",
            label="Stop with Routine",
            hint=(
                "Restart the animation at every Routine. If unchecked, playback "
                "resumes where the previous Routine left off."
            ),
        )
        self.params["speed"] = Param(
            speed, valType="num", inputType=_input_type(CHECKED_INPUT_TYPE, "single"), categ="Playback",
            updates="constant", allowedUpdates=_ALL_UPDATES,
            label="Speed",
            hint="Playback speed multiplier (1.0 = original speed).",
        )
        self.params["spatialScramble"] = Param(
            spatialScramble, valType="num", inputType=_input_type(CHECKED_INPUT_TYPE, "single"), categ="Playback",
            updates="constant", allowedUpdates=_REPEAT_UPDATES,
            label="Spatial scramble",
            hint="Degree of spatial scrambling [0–1]. Re-drawn every Routine.",
        )
        self.params["scrambleArea"] = Param(
            scrambleArea, valType="list",
            inputType=_input_type(CHECKED_INPUT_TYPE, "single"), categ="Playback",
            updates="constant", allowedUpdates=_REPEAT_UPDATES,
            label="Scramble area [w, h]",
            hint=(
                "Box for spatial scrambling, in spatial units: [width, height] "
                "or [width, height, depth]. Each marker starts at a random point in "
                "this box (centred on the figure) and keeps its own motion, as "
                "BioMotion's ScrambleWidth / ScrambleHeight. Empty = markers are "
                "shifted by up to the size of the whole motion (incl. its travel)."
            ),
        )
        self.params["temporalScramble"] = Param(
            temporalScramble, valType="code", inputType=_input_type(BOOL_INPUT_TYPE, "single"),
            categ="Playback", updates="constant", allowedUpdates=_REPEAT_UPDATES,
            label="Temporal scramble",
            hint=(
                "Cut the played frames into time segments and play them in a "
                "random order. Re-drawn every Routine."
            ),
        )
        self.params["temporalSegments"] = Param(
            temporalSegments, valType="num", inputType=_input_type(CHECKED_INPUT_TYPE, "single"), categ="Playback",
            updates="constant", allowedUpdates=_REPEAT_UPDATES,
            label="Time segments",
            hint=(
                "Number of segments, from 2 to the number of played frames. If "
                "the frames don't divide evenly, some segments are one frame "
                "longer; every frame plays exactly once."
            ),
        )
        self.params["temporalIndependent"] = Param(
            temporalIndependent, valType="code", inputType=_input_type(BOOL_INPUT_TYPE, "single"),
            categ="Playback", updates="constant", allowedUpdates=_REPEAT_UPDATES,
            label="Shuffle each marker separately",
            hint=(
                "Off: all markers share one segment order, so poses stay intact. "
                "On: every marker gets its own order."
            ),
        )
        self.params["temporalAllowUnchanged"] = Param(
            temporalAllowUnchanged, valType="code", inputType=_input_type(BOOL_INPUT_TYPE, "single"),
            categ="Playback", updates="constant", allowedUpdates=_REPEAT_UPDATES,
            label="Allow unchanged order",
            hint=(
                "On: a random order may be the original one. Off: it is drawn "
                "again until it differs."
            ),
        )
        for dependent in ("temporalSegments", "temporalIndependent", "temporalAllowUnchanged"):
            self.depends.append({
                "dependsOn": "temporalScramble",
                "condition": "in (False, 'False', 'false', '0')",
                "param": dependent,
                "true": "disable",
                "false": "enable",
            })
        self.params["noiseMarkerCount"] = Param(
            noiseMarkerCount, valType="num", inputType=_input_type(CHECKED_INPUT_TYPE, "single"), categ="Playback",
            updates="constant", allowedUpdates=_REPEAT_UPDATES,
            label="Noise marker count",
            hint="Number of random noise markers rendered alongside the animation.",
        )

    # ────────────────────────────────────────────────
    #  Files to preload (per-trial MoCap file)
    # ────────────────────────────────────────────────

    def _enclosing_loops(self) -> list:
        """Loops (outermost first) around this component's Routine."""
        found, stack = [], []
        for entry in self.exp.flow:
            kind = type(entry).__name__
            if kind == "LoopInitiator":
                stack.append(entry.loop)
            elif kind == "LoopTerminator":
                if stack:
                    stack.pop()
            elif getattr(entry, "name", None) == self.parentName:
                found.extend(loop for loop in stack if loop not in found)
        return found

    def _preload_files(self) -> list[str]:
        """Files to load at Begin Experiment when *MoCap data* changes every
        repeat: the values of the ``$column`` in the enclosing Loops'
        conditions.  Empty when not derivable (a warning is written)."""
        p = self.params["mocapData"]
        if p.updates != "set every repeat":
            return []
        column = variable_name(p.val)
        if column is None:
            self._warn_no_preload(
                "MoCap data is not a plain $column, so the files can't be "
                "read from the Loop's conditions"
            )
            return []

        rows_by_loop, problems = self.loop_conditions()
        for problem in problems:
            self._warn_no_preload(problem)
        files: list[str] = []
        for rows in rows_by_loop:
            for value in column_values(rows, column):
                if value not in files:
                    files.append(value)
        if not files:
            self._warn_no_preload(
                f"no '{column}' column found in the conditions of the Loop around "
                f"Routine '{self.parentName}'"
            )
        return files

    def experiment_folder(self) -> Path:
        """Folder that relative paths are resolved against."""
        filename = getattr(self.exp, "filename", None)
        if filename and Path(filename).is_absolute():
            return Path(filename).parent
        return Path.cwd()

    def loop_conditions(self) -> tuple[list[list[dict]], list[str]]:
        """Conditions rows of each enclosing Loop (outermost first), and the
        problems met reading them.  Used for preloading and by the preview."""
        root = self.experiment_folder()
        rows_by_loop, problems = [], []
        for loop in self._enclosing_loops():
            rows = []
            inline = loop.params["conditions"].val if "conditions" in loop.params else None
            if isinstance(inline, list):
                rows = inline
            cond_file = str(loop.params["conditionsFile"].val).strip() if "conditionsFile" in loop.params else ""
            if cond_file and not cond_file.startswith("$"):
                path = Path(cond_file)
                path = path if path.is_absolute() else root / path
                try:
                    from psychopy.data import importConditions
                    rows = importConditions(str(path))
                except Exception as exc:
                    problems.append(f"could not read conditions file {cond_file}: {exc}")
                    continue
            rows_by_loop.append(list(rows or []))
        return rows_by_loop, problems

    def _warn_no_preload(self, reason: str) -> None:
        logging.getLogger(__name__).warning(
            "PyoMotion '%s': files will be loaded when each trial starts (%s)",
            self.params["name"].val, reason,
        )
        try:
            from psychopy import logging as psychopy_logging
            psychopy_logging.warning(
                f"PyoMotion '{self.params['name'].val}': MoCap files will be "
                f"loaded when each trial starts ({reason})"
            )
        except ImportError:  # pragma: no cover
            pass

    # ────────────────────────────────────────────────
    #  Code generation methods
    # ────────────────────────────────────────────────

    def writeInitCode(self, buff):
        """Begin Experiment: import runtime module, create stimulus, load data.

        Params that update every repeat/frame may come through as ``None``
        (from ``getInitVals``); the runtime treats ``None`` as its default,
        and the real value is set by the update code before first use.
        """
        inits = getInitVals(self.params)
        p = self.params

        inits["unitsCode"] = (
            "None" if p["units"].val == "from exp settings" else repr(p["units"].val)
        )
        auto_mode = _auto_scale_mode(p["autoScale"])
        inits["autoScaleCode"] = repr("per file" if auto_mode == "per file" else "all files")
        if auto_mode != "off":
            # Scale is a multiplier on the automatic fit (empty = 1)
            inits["scaleCode"] = "None"
            inits["scaleFactorCode"] = "None" if _empty(p["scale"]) else str(inits["scale"])
        elif _empty(p["scale"]):
            raise ValueError(
                f"PyoMotion '{p['name'].val}': Auto scale is off but Scale is empty"
            )
        else:
            inits["scaleCode"] = str(inits["scale"])
            inits["scaleFactorCode"] = "None"
        if str(p["markerSelection"].updates).startswith("set ") and not p["perConditionSelection"]:
            raise ValueError(
                f"PyoMotion '{p['name'].val}': tick Per-condition marker selection "
                "to set Marker selection every repeat"
            )
        inits["fractionCode"] = (
            "None" if _empty(p["autoScaleFraction"]) else str(inits["autoScaleFraction"])
        )
        # Drawing order with autoDraw, as PsychoPy's visual components
        inits["depthCode"] = f"{-self.getPosInRoutine():.1f}"
        inits["scrambleAreaCode"] = (
            "None" if _empty(p["scrambleArea"]) else str(inits["scrambleArea"])
        )
        inits["markerSizeCode"] = "None" if _empty(p["markerSize"]) else str(inits["markerSize"])
        for key in ("temporalScramble", "temporalSegments", "temporalIndependent",
                    "temporalAllowUnchanged"):
            inits[f"{key}Code"] = "None" if _empty(p[key]) else str(inits[key])
        inits["frameRateCode"] = "None" if _empty(p["frameRate"]) else str(inits["frameRate"])
        start = "0" if _empty(p["frameStart"]) else str(p["frameStart"].val)
        stop = "None" if _empty(p["frameStop"]) else str(p["frameStop"].val)
        inits["frameRangeCode"] = f"({start}, {stop})"
        files = self._preload_files()
        inits["preloadCode"] = repr(files) if files else "None"

        code = (
            "# --- PyoMotion: Begin Experiment ---\n"
            "from psychopy_pyomotion.runtime import PyoMotionStim\n"
            "\n"
            "%(name)s = PyoMotionStim(\n"
            "    win=win,\n"
            "    name='%(name)s',\n"
            "    mocap_path=%(mocapData)s,\n"
            "    preload=%(preloadCode)s,\n"
            "    frame_range=%(frameRangeCode)s,\n"
            "    units=%(unitsCode)s,\n"
            "    anchor=%(anchor)s,\n"
            "    scale=%(scaleCode)s,\n"
            "    scale_factor=%(scaleFactorCode)s,\n"
            "    auto_scale=%(autoScaleCode)s,\n"
            "    auto_scale_fraction=%(fractionCode)s,\n"
            "    position=%(startingCoord)s,\n"
            "    rotation=%(rotationPRY)s,\n"
            "    marker_selection=%(markerSelection)s,\n"
            "    per_condition_selection=%(perConditionSelection)s,\n"
            "    marker_color=%(markerColor)s,\n"
            "    specific_marker_color=%(specificMarkerColor)s,\n"
            "    opacity=%(opacity)s,\n"
            "    marker_size=%(markerSizeCode)s,\n"
            "    marker_shape=%(markerShape)s,\n"
            "    loop=%(loopPlayback)s,\n"
            "    stop_with_routine=%(stopWithRoutine)s,\n"
            "    speed=%(speed)s,\n"
            "    spatial_scramble_amount=%(spatialScramble)s,\n"
            "    scramble_area=%(scrambleAreaCode)s,\n"
            "    temporal_scramble=%(temporalScrambleCode)s,\n"
            "    temporal_segments=%(temporalSegmentsCode)s,\n"
            "    temporal_independent=%(temporalIndependentCode)s,\n"
            "    temporal_allow_unchanged=%(temporalAllowUnchangedCode)s,\n"
            "    noise_marker_count=%(noiseMarkerCount)s,\n"
            "    missing_data=%(missingData)s,\n"
            "    missing_position=%(missingPosition)s,\n"
            "    file_units=%(fileUnits)s,\n"
            "    vertical_axis=%(verticalAxis)s,\n"
            "    frame_rate=%(frameRateCode)s,\n"
            "    depth=%(depthCode)s,\n"
            ")\n"
            "# Seed is drawn from NumPy's global random state; seed that (e.g.\n"
            "# np.random.seed(n) in a Begin Experiment code component) to make\n"
            "# scrambling and noise markers reproducible.\n"
            "%(name)s.load()\n"
        )
        buff.writeIndentedLines(code % inits)

    def writeParamUpdate(self, buff, compName, paramName, val, updateType,
                         params=None, target="PsychoPy"):
        """With Auto scale on, the Scale field is a multiplier: its updates
        call ``setScaleFactor`` instead of ``setScale``."""
        if paramName == "scale" and _auto_scale_mode(self.params["autoScale"]) != "off":
            log = ", log=False" if updateType == "set every frame" else ""
            buff.writeIndented(f"{compName}.setScaleFactor({val}{log})\n")
            return
        super().writeParamUpdate(
            buff, compName, paramName, val, updateType, params=params, target=target
        )

    def writeRoutineStartCode(self, buff):
        """Begin Routine: apply per-repeat updates, then reset playback."""
        buff.writeIndentedLines("# --- PyoMotion: Begin Routine ---\n")
        # Updates first so new scramble / noise values apply to this routine
        self.writeParamUpdates(buff, updateType="set every repeat")
        code = (
            "%(name)s.begin_routine()\n"
            "%(name)s.tStart = None\n"
            "%(name)s.tStop = None\n"
        )
        buff.writeIndentedLines(code % self.params)

    def writeFrameCode(self, buff):
        """Each Frame: advance animation by real elapsed time.

        The markers are drawn by the window at flip time (autoDraw), so the
        Component's position in the Routine sets what it is drawn above or
        below, as for PsychoPy's own visual components.
        """
        # --- Start test ---
        dedent = self.writeStartTestCode(buff)
        if dedent:
            code = (
                "%(name)s.tStart = t\n"
                "%(name)s.status = STARTED\n"
                "%(name)s.setAutoDraw(True)\n"
            )
            buff.writeIndentedLines(code % self.params)
            buff.setIndentLevel(-dedent, relative=True)

        # --- Active test ---
        dedent = self.writeActiveTestCode(buff)
        if dedent:
            # (writeActiveTestCode already wrote the 'set every frame' updates)
            params = dict(self.params)
            # Advance to the predicted flip time when syncing to the screen
            # refresh, otherwise to the current routine time.
            params["timeVar"] = (
                "tThisFlip" if self.params["syncScreenRefresh"].val else "t"
            )
            code = (
                "%(name)s.update(%(timeVar)s)  # drawn at the flip (autoDraw)\n"
                "if %(name)s.is_finished:\n"
                "    # animation reached its last frame (no looping)\n"
                "    %(name)s.setAutoDraw(False)\n"
                "    %(name)s.tStop = t\n"
                "    %(name)s.tStopRefresh = tThisFlipGlobal\n"
                "    %(name)s.frameNStop = frameN\n"
                "    %(name)s.status = FINISHED\n"
            )
            if self.params["saveStartStop"].val:
                code += "    thisExp.addData('%(name)s.stopped', t)\n"
            buff.writeIndentedLines(code % params)
            buff.setIndentLevel(-dedent, relative=True)

        # --- Stop test ---
        dedent = self.writeStopTestCode(buff)
        if dedent:
            code = (
                "%(name)s.tStop = t\n"
                "%(name)s.status = FINISHED\n"
                "%(name)s.setAutoDraw(False)\n"
            )
            buff.writeIndentedLines(code % self.params)
            buff.setIndentLevel(-dedent, relative=True)

    def writeRoutineEndCode(self, buff):
        """End Routine: record the trial seed used for scrambling / noise."""
        code = (
            "# --- PyoMotion: End Routine ---\n"
            "thisExp.addData('%(name)s.seed', %(name)s.trial_seed)\n"
        )
        if self.params["mocapData"].updates == "set every repeat":
            code += "thisExp.addData('%(name)s.file', %(name)s.mocap_path)\n"
        if self.params["markerSelection"].updates == "set every repeat":
            code += "thisExp.addData('%(name)s.markers', %(name)s.marker_selection_str)\n"
        buff.writeIndentedLines(code % self.params)
