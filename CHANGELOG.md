# Changelog

All notable changes to PyoMotion (`psychopy-pyomotion`) are recorded here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed
- Python 3.9 is supported (was 3.10 or later); tested with Python 3.9 to 3.12.

### Documentation
- Which PsychoPy versions work, from a compatibility test of PsychoPy 2022.2 to
  2026.2 on Linux, macOS and Windows: 2025.2 and later fully; 2024.2 and 2025.1
  run experiments without the dialog's information panel, preview and checks;
  2024.1 and older aren't supported.

### Tests
- Hostile-value test cases have short names (Windows limits environment
  variables, where pytest stores the test name, to 32,767 characters).
- The entry-point test also works with PsychoPy versions whose `PluginStub` is
  in `psychopy.tools.pkgtools` or doesn't exist.
- CI also tests PsychoPy 2025.2 on Python 3.9 (Linux).

## [1.0.1] - 2026-12-01

### Fixed
- Number fields (Fit height, Opacity, Speed, Spatial scramble, Time
  segments, Noise marker count) refuse a leading `$` in the dialog: they are
  code already, and PsychoPy wrote `$name` into the script as a syntax error.

### Documentation
- A documentation site with a user's guide and the code documentation:
  <https://ulasdilek.github.io/psychopy-pyomotion/>.
- README: mirroring the walking direction needs `[mirror, 1, 1]`; a single
  negative Scale flips every axis.

## [1.0.0] - 2026-11-30

First public release, on PyPI. Same features as 0.9.0 (the last beta,
TestPyPI only), with the security fixes below. The component is no longer
marked beta.

### Security
- The dialog preview's restricted evaluator bounds the size of numbers and
  the nesting of expressions, so a hostile experiment or conditions file
  can't freeze Builder.
- The external preview removes its temporary folder.
- Workflow actions are pinned to commit hashes; checkouts don't keep the
  job token.

## [0.9.0] - 2026-11-30 (TestPyPI only)

First packaged version, published to TestPyPI only. It gathers all development so far
(v1, V2 and V3 of the specification), none of which was released before.
Requires PsychoPy 2025.2 or later and Python 3.10 or later. The component is
marked beta until 1.0.0.

### Biological Motion component (v1)
- Builder component **Biological Motion** (Stimuli) that plays point-light
  animations from motion-capture files, drawn with one `ElementArrayStim`
  and timed by real elapsed time (the predicted flip time when *sync to
  screen refresh* is on).
- Marker selection by name or 0-based index; frame range (first frame, stop
  frame); speed, looping, *stop with Routine* (resume where the previous
  Routine stopped).
- Spatial units, anchor (`none`, `center`, `center, no travel`), position,
  rotation and scale; negative scale values mirror. Auto scale (*all files*,
  *per file*, *off*) fits the tallest frame to *Fit height* of the window.
- Marker colour, opacity, size and shape (circle, square, cross); colours
  for specific markers; noise markers.
- Spatial scrambling (optionally inside a *Scramble area*) and temporal
  scrambling by time segments, seeded per trial; the trial seed is saved.
- Per-trial MoCap files from a conditions column, preloaded and checked at
  Begin Experiment.
- Values that can be set every repeat or every frame; draw order follows
  the Routine's component order.
- Dialog validation of every field; errors disable OK.

### MoCap information and preview in the dialog (V2)
- Side panel in the component dialog (or a *Preview* tab as a fallback):
  file information, marker list, per-file status table, missing data.
- Live still preview and animation computed by the runtime itself, so
  positions equal those in the experiment; preview condition selector; a
  placeholder walker (CMU 07_11) when files are chosen by code.
- *PsychoPy window* button for an exact preview in a separate process.

### File formats and import settings (V3)
- Formats: C3D (`.c3d`), TRC (`.trc`), BVH (`.bvh`, vectorised forward
  kinematics) and BioMotion toolbox data3d (`.txt` only). CSV and TSV were
  removed.
- *File units*, *Vertical axis* and *Frame rate* import settings, with
  notes when a value is assumed.
- *Missing data*: don't draw (default), interpolate, or draw at a position;
  C3D gaps are read as missing instead of the origin.
- C3D files whose header and `ANALOG:RATE` disagree (many CMU files) and
  files with more than 255 markers are read.

### Packaging and release
- Version defined once in `pyproject.toml`; the wheel contains only the
  plugin package (icons, placeholder walker, licence); MIT licence.
- Component metadata as in PsychoPy's plugin template: the `version`
  attribute is the earliest supported PsychoPy (2025.2.0); beta until 1.0.0.
- Dependencies: `numpy` and `c3d>=0.6.0,<0.7`; PsychoPy is not a dependency.
- Tests for the wheel's contents, a clean install and the entry point (the
  path PsychoPy's Plugin Manager uses).
- Continuous integration on macOS, Windows and Linux with PsychoPy 2025.2.4
  (Python 3.10) and 2026.2 (Python 3.11).
- Publishing from a GitHub Release with trusted publishing; TestPyPI by
  default.
- Checked after installing from TestPyPI in PsychoPy 2026.2 and the
  standalone 2025.2.4 app: the component appears, each format runs in an
  experiment and opens in the dialog with the preview.

### Sample data
- One walking trial (CMU subject 7, trial 11) in every format: C3D, TRC and
  BioMotion data3d with the same markers, and BVH from Bruce Hahne's
  conversion of the CMU database.
