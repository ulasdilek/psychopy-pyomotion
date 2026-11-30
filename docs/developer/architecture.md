# Architecture

PyoMotion is a PsychoPy plugin: a Python package that PsychoPy discovers
through an entry point and that adds a Builder component. This page explains
how its parts fit together; the {doc}`../api/index` documents each module.

## Overview

```text
                 Builder (design time)                        Experiment (run time)
 ┌──────────────────────────────────────────────┐     ┌──────────────────────────────┐
 │ components.PyoMotion.BiologicalMotionComponent│     │ generated experiment script  │
 │   params, code generation ────────────────────┼────►│   PyoMotionStim(...)         │
 │ components.PyoMotion.ctrls  (dialog controls) │     │   .load() .begin_routine()   │
 │   └─ validation  (pure rules)                 │     │   .update(t) / autoDraw      │
 │ preview  (side panel, scene, canvas)          │     └──────────────┬───────────────┘
 │   └─ uses runtime.PyoMotionStim ──────────────┼──────────┐         │
 └──────────────────────────────────────────────┘          ▼         ▼
                                                 runtime.PyoMotionStim
                                                   ├─ parsers  (files → MoCapData)
                                                   └─ utils    (markers, scramble,
                                                                missing, projection)
```

- **The component** describes the Builder dialog's parameters and writes the
  experiment code.
- **The runtime** (`PyoMotionStim`) is what the generated code creates: it
  loads files, applies every setting and draws the markers.
- **The preview** in the dialog builds the same `PyoMotionStim` to compute
  positions, so the preview and the experiment can't disagree.
- **Parsers** turn each file format into one normalised representation.

## How PsychoPy finds the plugin

`pyproject.toml` registers the component as an entry point:

```toml
[project.entry-points."psychopy.experiment.components"]
BiologicalMotionComponent = "psychopy_pyomotion.components.PyoMotion:BiologicalMotionComponent"
```

When PsychoPy starts (or `psychopy.plugins.activatePlugins()` is called), it
loads the entry points of installed plugins and adds the component to the
Builder panel. Builder labels the button from the class name
(*Biological Motion*); new instances are called `biomotion`.

## PsychoPy is not a dependency

The plugin installs *into* PsychoPy, so PsychoPy isn't a package dependency,
and most of the code works without it:

- `runtime.py` imports PsychoPy lazily, only to draw, to convert units for
  auto-sizing and named colours, and to log.
- `parsers`, `utils`, `validation`, `conditions` and most of `preview` never
  import PsychoPy or wx.
- `components/__init__.py` imports the component lazily (`__getattr__`), since
  the component subclasses PsychoPy's `BaseComponent`.

This keeps the code testable without a window, and parsers usable on their
own.

## The component

{class}`~psychopy_pyomotion.components.PyoMotion.BiologicalMotionComponent`
defines every Builder parameter (with its tab, type, allowed values, update
types and tooltip) and the code-generation methods: `writeInitCode` (create and
load the stimulus at Begin Experiment), `writeRoutineStartCode` (per-trial
setters, `begin_routine()`), `writeFrameCode` (start/stop, `update(tThisFlip)`,
every-frame setters) and `writeRoutineEndCode` (data columns).

**Per-trial files.** When *MoCap data* is `$column` set every repeat, the
component reads that column from the enclosing Loop's conditions at
code-generation time ({mod}`psychopy_pyomotion.conditions`) and passes the list
to the runtime as `preload`, so every file is loaded and validated at Begin
Experiment. When the files can't be worked out, it falls back to loading on
demand and writes a warning into the script.

## The runtime

{class}`~psychopy_pyomotion.runtime.PyoMotionStim` holds the experiment-time
state:

1. **`load(seed)`** (Begin Experiment): parse every file through the parser
   registry, resolve the marker selection, check frame ranges, and draw the
   experiment's seed (from NumPy's global state unless given).
2. **`begin_routine()`** (each Routine): apply pending settings, draw the
   trial seed, and compute the trial's spatial scramble, temporal order and
   noise positions.
3. **`update(t)`** (each frame): advance by real elapsed time × speed, with
   looping and finishing.
4. **Geometry**: anchor → scale (auto or absolute, mirroring) → rotation →
   translation → orthographic projection
   ({mod}`psychopy_pyomotion.utils.projection`). The geometry is independent of
   drawing, which the preview relies on.
5. **Drawing**: one `ElementArrayStim` for the markers and one for the noise
   markers, created once and updated per frame; `setAutoDraw` follows
   PsychoPy's depth rule so Component order decides what is on top.

Load errors are logged and re-raised, which stops the experiment at the start.

## Parsers

```text
file ──► Parser.read() ──► RawData ──► import_settings.finalize() ──► MoCapData
          (format-specific)  (as stored)   (units, axis, rate, notes)    (metres, Y up)
```

- Each parser subclasses
  {class}`~psychopy_pyomotion.parsers.base_parser.BaseMoCapParser` and
  implements `read()`, returning
  {class}`~psychopy_pyomotion.parsers.import_settings.RawData`: positions as
  stored, what the file states (units, axis, rate) and the format's defaults.
- {func}`~psychopy_pyomotion.parsers.import_settings.finalize` applies the
  component's *File units*, *Vertical axis* and *Frame rate*, converts to metres
  and Y up, and records where each value came from (`ImportInfo`), which the
  dialog shows.
- The registry in {mod}`psychopy_pyomotion.parsers` maps extensions to parser
  instances; `parse_file()` is the entry point used by the runtime.
- Missing samples are `NaN` throughout;
  {mod}`psychopy_pyomotion.utils.missing` implements the *Missing data* modes.

C3D's Y↔Z swap gives a left-handed system, as in the BioMotion toolbox; this is
kept on purpose so stimuli match MATLAB experiments.

## Dialog validation

- {mod}`psychopy_pyomotion.validation` holds the pure rules: the MoCap path,
  every numeric field (`FIELD_RULES`, keyed by parameter name, with
  `RULE_DEPENDENTS` for fields re-checked together), marker selections and
  specific-colour lines. It has no wx or PsychoPy imports.
- {mod}`psychopy_pyomotion.components.PyoMotion.ctrls` defines Builder controls
  that call those rules and set PsychoPy's *not allowed* warnings, which
  disable OK. They register only when wx is loaded and import Builder's
  control module from `psychopy_app` (2026.2) or `psychopy.app` (2025.2);
  without either, the component falls back to the stock controls.

## The dialog panel

The *MoCap data* control schedules
{func}`psychopy_pyomotion.preview.panel.attach` with `wx.CallAfter`. It inserts
a `PreviewPanel` to the right of the dialog's notebook by restructuring the
dialog's sizer; it falls back to a *Preview* tab, and otherwise leaves the
dialog unchanged. Failures are logged at DEBUG and never raise.

The panel listens to `EVT_PARAM_CHANGED` on the dialog (debounced) and reads
the controls' current values; it never writes the component's parameters. Its
pure-Python parts are testable without wx:

| Module | Role |
|--------|------|
| {mod}`~psychopy_pyomotion.preview.window` | `WindowSpec`, a stand-in for a PsychoPy window (size, units, monitor) |
| {mod}`~psychopy_pyomotion.preview.values` | preview values: a restricted evaluator over conditions columns (no code execution) |
| {mod}`~psychopy_pyomotion.preview.source` | which file is previewed: the selected one, or the placeholder walker |
| {mod}`~psychopy_pyomotion.preview.info` | file descriptions, a thread-safe cache, a background loader |
| {mod}`~psychopy_pyomotion.preview.scene` | the stimulus keyword arguments (mirroring the generated code) and the `Scene` computed with the runtime |
| {mod}`~psychopy_pyomotion.preview.canvas` | paints a `Scene` with wx |
| {mod}`~psychopy_pyomotion.preview.panel` | layout, loading, playback, marker list, file checks |
| {mod}`~psychopy_pyomotion.preview.external` | the exact preview in a PsychoPy window, in a separate process |

A test compiles Builder experiments and checks that the preview's positions
equal the generated code's.

## Package layout

```text
psychopy_pyomotion/
├── components/PyoMotion/   component, dialog controls, icons
├── runtime.py              PyoMotionStim
├── parsers/                C3D, TRC, BVH, data3d; import settings; registry
├── utils/                  markers, scramble, missing data, projection
├── preview/                dialog panel
├── validation.py           dialog rules
├── conditions.py           files from a Loop's conditions
└── assets/                 placeholder walker (TRC)
```
