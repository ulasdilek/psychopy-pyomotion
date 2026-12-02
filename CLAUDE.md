# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

**PyoMotion** is a PsychoPy plugin that adds a Builder component, **Biological Motion** (class `BiologicalMotionComponent`; Builder labels the button from the class name), for playing back motion-capture (MoCap) data in experiments. It distributes as `psychopy-pyomotion` on PyPI and imports as `psychopy_pyomotion`. Python 3.11 is the development version (the package supports >=3.9; tested 3.9 to 3.12).

## Commands

```bash
# Create / activate the virtual environment
python3.11 -m venv --system-site-packages .venv && source .venv/bin/activate

# Install in editable mode with test dependencies
pip install -e '.[tests]'

# Run all tests
pytest

# Run a single test file
pytest tests/test_parsers.py

# Run a single test class or function
pytest tests/test_parsers.py::TestTRCParser
pytest tests/test_parsers.py::TestTRCParser::test_opensim_layout

# Build the sdist and wheel into dist/ (pip install build twine first)
python -m build && twine check --strict dist/*
```

After changing entry points or the version in `pyproject.toml`, run `pip install -e .` again (the version is read from the installed metadata). PsychoPy's log prints load errors at exit, so read pytest's summary line, not the end of the output. `tests/test_parsers.py` and most dialog, preview and code-generation tests use the real CMU file `sample_data/07_11.c3d`; the other samples in `sample_data/` (same trial as TRC, BVH, data3d) are checked by `tests/test_samples.py`.

Local-only (in `.gitignore`, not in the repository): `plan/` (specs, handoff, `TODO.md` with the project status), `sample_experiment.py`, `benchmarks/`, `tools/`, `builder_test/`. Files mentioned below from these folders exist only on the maintainer's machine; tracked files must not point to them.

## CI and releases

- `.github/workflows/tests.yml` runs the whole suite on macOS, Windows and Linux × {PsychoPy 2025.2.4 on Python 3.10, PsychoPy 2026.2 + `psychopy-app` on Python 3.11}, plus PsychoPy 2025.2.4 on Python 3.9 on Linux (push to `main` except `*.md`, pull requests, manual). Linux installs wxPython from wxPython's Ubuntu 24.04 wheels and runs under `xvfb-run`. PsychoPy 2025.2.4 pins `setuptools==70.3.0`, so the wheel-building tests (`tests/test_packaging.py`, needs setuptools>=77) skip there; don't add setuptools to the `tests` extra. macOS minutes are expensive on the private repository: avoid needless pushes of code.
- `.github/workflows/pypi.yml` runs on a push to the `release` branch (releases are made by fast-forwarding `release` to `main`: `git push origin main:release`; pushes to `main` never publish). If `project.version` isn't tagged yet it builds, uploads with trusted publishing to **TestPyPI unless** the version is not a pre-release **and** the repository variable `PUBLISH_TO_PYPI` is `true`, then creates the tag (bare version) and the GitHub release with the `CHANGELOG.md` section as notes; an already-tagged version publishes nothing. A PyPI upload is public and permanent: only on the user's explicit decision. 1.0.0 (2026-11-30), 1.0.1 (2026-12-01) and 1.0.2 (2026-12-02) are on PyPI; a version number can never be reused on PyPI or TestPyPI. The publish job runs in the `pypi` environment (deploys only from the `release` branch; the PyPI publisher names it). The environment requires the maintainer's approval in the Actions tab before each upload. The repository is public (since 2026-11-30) with secret scanning, push protection and private vulnerability reporting on. `main` and `release` are protected (no force-push or deletion, linear history) and version tags can't be moved or deleted (ruleset).
- `tests/test_packaging.py` checks the wheel's exact file list (only `psychopy_pyomotion`, icons, placeholder, LICENSE) and installs it into a fresh venv; `tests/test_entry_points.py` loads the entry point as PsychoPy's Plugin Manager does.
- Supported PsychoPy: 2025.2 and later. The component's `version` attribute is that minimum (`"2025.2.0"`), not the plugin version; `beta = False` since 1.0.0 (0.9.0 on TestPyPI was the last beta).

## Documentation site

`docs/` is a Sphinx site (MyST Markdown guides, autodoc API reference, Furo theme), published to GitHub Pages at <https://ulasdilek.github.io/psychopy-pyomotion/> by `.github/workflows/docs.yml` on pushes to `main` that touch `docs/`, the package, `CHANGELOG.md` or `pyproject.toml`. Build locally with `pip install -e '.[docs]'` and `sphinx-build -W -b html docs docs/_build/html` (CI fails on warnings). PsychoPy and wx are mocked in `docs/conf.py`. The guide's figures are drawn with the runtime by `docs/_scripts/make_figures.py` (committed PNGs in `docs/_static/figures/`). When behaviour or a parameter changes, update the matching user's-guide page; the README is the short version.

## Key constraint

PsychoPy is **not** a package dependency (the plugin installs into PsychoPy). The dev venv sees it via system site-packages (Homebrew Python 3.11, PsychoPy 2026.2.x), but the code must keep working without it:
- `psychopy_pyomotion.components.PyoMotion.__init__` imports `BaseComponent`, so it needs PsychoPy. `tests/test_component.py` (code-generation tests) uses `pytest.importorskip("psychopy.experiment")`.
- `components/__init__.py` uses `__getattr__` lazy import to avoid triggering the PsychoPy dependency.
- `psychopy_pyomotion/runtime.py` has no top-level PsychoPy imports; it imports PsychoPy lazily only to draw, convert units for auto-sizing, convert named colours, and log errors. `tests/test_runtime.py` runs without a window (uses a `FakeWin` for auto-sizing and the autoDraw lists). `tests/test_dialog.py` builds real (hidden) Builder dialogs with either `psychopy_app` (2026.2) or `psychopy.app` (2025.2), and is skipped without wx or (on Linux) a display. Its `pump()` runs a nested `wx.GUIEventLoop`: `wx.Yield()` doesn't deliver `wx.Timer` events on Windows, and the panel's debounce and playback are timers.
- Tests import `PyoMotionStim` from `psychopy_pyomotion.runtime`, never through the `components` package.
- To compile a `.psyexp` outside Builder, call `psychopy.plugins.activatePlugins()` before `Experiment().loadFromXML(...)`, otherwise the component is dropped ("Alert 7105"). A loaded component's `type` is `BiologicalMotion` (no `Component` suffix).

## Architecture

### How the plugin connects to PsychoPy

`pyproject.toml` registers the component via an entry point:
```
[project.entry-points."psychopy.experiment.components"]
BiologicalMotionComponent = "psychopy_pyomotion.components.PyoMotion:BiologicalMotionComponent"
```
PsychoPy discovers this on startup and adds the component to the Builder panel.

### Component (`components/PyoMotion/`)

`__init__.py` exports `BiologicalMotionComponent`, a subclass of PsychoPy's `BaseComponent` (requires PsychoPy at import time — the `components/__init__.py` uses lazy import to avoid this in testing). The component class defines all Builder dialog params and code-generation methods (`writeInitCode`, `writeRoutineStartCode`, `writeFrameCode`, `writeRoutineEndCode`).

### Runtime (`runtime.py`)

`PyoMotionStim` lives in `psychopy_pyomotion/runtime.py` (separate from the component to avoid PsychoPy dependency during testing). This is the class instantiated by the generated experiment code. It handles MoCap loading, marker selection, color mapping, scrambling, frame advancement, and 2D projection. The generated code imports it via `from psychopy_pyomotion.runtime import PyoMotionStim`.

Per-trial files: when *MoCap data* is `$column` set every repeat, `conditions.py` reads that column from the enclosing Loop's conditions at code-generation time, and the component passes the list to the runtime, which loads and validates every file at Begin Experiment (anything else falls back to loading on demand, with a warning). The preview's file table uses the same helpers.

Refer to `psychopy-plugin-template/psychopy_plugin_template/components/exampleComponent/__init__.py` for the full PsychoPy component pattern.

### Dialog validation (`validation.py`, `components/PyoMotion/ctrls.py`)

- `validation.py` holds the pure-Python rules (MoCap path; every numeric field via `FIELD_RULES`, keyed by parameter name, with `RULE_DEPENDENTS` for cross-field re-checks such as Stop frame vs First frame and Auto scale → Scale; specific-marker-colour lines; `units_warning` for visual degrees). No wx or PsychoPy imports; the runtime reuses `parse_marker_color_line`.
- `ctrls.py` defines Builder GUI controls (`mocapFile`, `mocapChecked` for single-line fields, `mocapColors`, `mocapChoice` (Auto scale and Spatial units drop-downs), `mocapBool` (editable drop-down of False/True or the param's `allowedVals`, accepting a variable: temporal scramble settings, Missing data), `mocapCheck` (checkbox that re-checks dependents); fields get a fixed minimum width so long values don't widen the dialog) that call those rules and set a *not allowed* warning, which disables OK (the visual-degrees note on Spatial units is an *allowed* warning). They register lazily (only when wx is loaded) and try `psychopy_app...` then `psychopy.app...` for older PsychoPy; otherwise the component falls back to the stock controls (no dialog validation).

### In-dialog information and preview (`preview/`, V2)

Spec: `plan/pyomotion_v2_srs.html` (git-ignored folder; v1 is `pyomotion_srs_v03.html`, V3 is `pyomotion_v3_srs.html`). The `MoCapFileCtrl` in `ctrls.py` schedules `preview.panel.attach()` with `wx.CallAfter`; it inserts a `PreviewPanel` to the right of the dialog's notebook (`dlg.mainSizer`), falls back to a *Preview* tab, and otherwise leaves the v1 dialog. Any failure is logged at DEBUG only. The panel listens to `EVT_PARAM_CHANGED` on the dialog (debounced) and never writes the component's params (`read_states()` reads the controls).
- Pure Python (testable without wx): `window.py` (`WindowSpec` stands in for a PsychoPy window: size in pix, units, monitor), `values.py` (preview values; restricted AST evaluator over conditions columns), `source.py` (which file is previewed: the one picked in the file table, or the placeholder when files are chosen by code; `row_for_file` gives the conditions values; AD-13), `info.py` (`describe()`, thread-safe `DataCache` `SESSION_CACHE`, `Loader`), `scene.py` (`stim_kwargs()` mirrors the generated Begin Experiment code; `make_stim()` / `snapshot()` build a `Scene` with the runtime itself, so positions equal the experiment's: `tests/test_preview_geometry.py` checks this against the generated code).
- wx: `canvas.py` (paints a `Scene`; `render()` → bitmap for tests), `panel.py` (layout, loading, playback timer, marker picker, file checks used by `CheckedCtrl` / `MarkerColorsCtrl` via `panel_of()`), `external.py` (exact preview in a PsychoPy window in a separate process).
- Runtime hooks used by the preview: `PyoMotionStim(parser=..., verbose=False)` and `seek(frame)`. The component's `loop_conditions()` / `experiment_folder()` are shared by preloading and the preview.
- Placeholder walker: `psychopy_pyomotion/assets/placeholder_walker.trc` (package data; one gait cycle of CMU 07_11, regenerated by the local `tools/make_placeholder.py`).

### Parser subsystem (`parsers/`)

- Parsers implement `read()` → `RawData` (positions as stored, what the file states, the format's defaults); `BaseMoCapParser.parse(path, settings)` calls `import_settings.finalize()`, which applies the component's *File units* / *Vertical axis* / *Frame rate* (`ImportSettings`), converts to metres Y-up and records sources and notes in `MoCapData.info` (`ImportInfo`). Missing samples are NaN; `utils/missing.py` handles the *Missing data* modes (the runtime's `_Dataset.frames(mode)` / `height_mm(mode)`). The preview's `DataCache` keys on (file, settings).
- `base_parser.py` defines the `BaseMoCapParser` ABC and the `MoCapData` dataclass (the normalized output all parsers must produce: Y-up, metres; C3D's Y↔Z swap actually gives a left-handed system, as in the BioMotion toolbox; see V3 SRS).
- `__init__.py` maintains the parser registry `{extension: parser instance}` (`register_parser`, `get_parser`, `parse_file`, `file_dialog_wildcard`); the runtime loads files through `parse_file`.
- Each format parser (`c3d_parser.py`, `trc_parser.py`, `bvh_parser.py`, `txt_parser.py` (BioMotion toolbox data3d only)) implements `BaseMoCapParser` and handles source-convention normalization internally (e.g. C3D is Z-up, mm).
- `c3d_parser.py` wraps `c3d.Reader` (`_Reader`) to accept the header/ANALOG:RATE mismatch of many CMU files when there are no analog channels (it overrides the library's private `_check_metadata`), and joins `POINT:LABELS`, `LABELS2`, … for files with more than 255 markers.
- Formats (V3 SRS `plan/pyomotion_v3_srs.html`): `.c3d`, `.trc`, `.bvh`, `.txt` = BioMotion toolbox data3d only. CSV/TSV were removed (`REMOVED_FORMATS` gives a message). Test fixtures and the placeholder walker are TRC (`trc_parser.write_trc`).

### Utilities (`utils/`)

- `markers.py` — marker selection by name and/or 0-based index (`resolve_selection`), used by the runtime.
- `scramble.py` — spatial and temporal scrambling of MoCap data (used for control conditions).
- `projection.py` — orthographic projection and coordinate transforms applied before rendering (*Rotation* is `(pitch about X, roll about Z, yaw about Y)` in degrees, applied yaw → pitch → roll).
- `missing.py` — the *Missing data* modes (interpolate, don't draw, draw at a position).

### Reference material

`psychopy-plugin-template/` is an upstream template repo checked out locally. Consult it when unsure how PsychoPy plugin conventions work, but do not modify it.
