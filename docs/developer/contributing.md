# Development

## Set up

PyoMotion is developed with Python 3.11 and a PsychoPy installed in the same
Python (it supports Python 3.9 or later and PsychoPy 2025.2 or later).

```bash
git clone https://github.com/ulasdilek/psychopy-pyomotion.git
cd psychopy-pyomotion

# a virtual environment that can see a system-wide PsychoPy...
python3.11 -m venv --system-site-packages .venv
# ...or a plain one, then: pip install psychopy psychopy-app
source .venv/bin/activate

pip install -e '.[tests]'      # quotes for zsh
```

After changing entry points or the version in `pyproject.toml`, run
`pip install -e .` again: the version is read from the installed metadata.

## Tests

```bash
pytest                                                    # everything
pytest tests/test_parsers.py                              # one file
pytest tests/test_parsers.py::TestTRCParser::test_opensim_layout   # one test
```

| Tests | Need |
|-------|------|
| parsers, utils, runtime, validation, conditions, preview logic | numpy and c3d only (a stand-in window replaces PsychoPy's) |
| code generation (`test_component.py`), entry points, geometry (preview = generated code) | PsychoPy |
| dialogs (`test_dialog.py`) | PsychoPy's Builder (`psychopy-app` or `psychopy.app`) and a display |
| wheel contents and a clean install (`test_packaging.py`) | a git checkout and setuptools 77 or later |

Tests skip cleanly when what they need is missing. The real CMU file
`sample_data/07_11.c3d` is used by many tests; other test data is written by
the tests themselves. PsychoPy prints its log after the summary, so read the
`passed` / `failed` line.

Conventions in the tests:

- Import `PyoMotionStim` from `psychopy_pyomotion.runtime`, never through the
  `components` package (which needs PsychoPy).
- To compile a `.psyexp` outside Builder, call
  `psychopy.plugins.activatePlugins()` before `Experiment().loadFromXML(...)`;
  otherwise the component is dropped.
- Dialog tests open real (hidden) Builder dialogs and run a nested event loop;
  `wx.Yield()` doesn't deliver timer events on Windows.

## Continuous integration

`.github/workflows/tests.yml` runs the whole suite on macOS, Windows and Linux,
with PsychoPy 2025.2.4 on Python 3.10 and PsychoPy 2026.2 on Python 3.11, plus
PsychoPy 2025.2.4 on Python 3.9 on Linux (the oldest supported Python), for
every push to `main` and every pull request. Linux installs wxPython's
prebuilt Ubuntu wheels and runs under a virtual display. PsychoPy 2025.2.4 pins
setuptools 70.3, so the wheel tests skip there.

## Documentation

This site is built with Sphinx from `docs/`:

```bash
pip install -e '.[docs]'
sphinx-build -b html docs docs/_build/html     # then open docs/_build/html/index.html
python docs/_scripts/make_figures.py            # redraw the user's guide figures
```

The user's guide pages are Markdown (MyST); the API reference is generated from
the docstrings (NumPy style). PsychoPy and wx are mocked, so the docs build
without them. `.github/workflows/docs.yml` builds the site on every push to
`main` that changes the docs or the package and publishes it to GitHub Pages.

## Releasing

Releases are made from the `release` branch; pushes to `main` never publish.

1. On `main`, raise the version in `pyproject.toml` (semantic versioning: a
   parameter renamed or removed is a breaking change) and add a
   `## [x.y.z] - date` section to `CHANGELOG.md`.
2. Push to `main` and wait for the tests to pass.
3. Fast-forward `release` to `main` and push it:

   ```bash
   git push origin main:release
   ```

   `.github/workflows/pypi.yml` builds and checks the sdist and wheel, uploads
   them with PyPI trusted publishing after a maintainer approves the `pypi`
   environment's deployment, then creates the tag (the bare version, e.g.
   `1.0.2`) and the GitHub release, with the changelog section as notes and
   the files attached. A version that is tagged already publishes nothing.
4. A pre-release version (e.g. `1.1.0rc1`), or any version while the
   repository variable `PUBLISH_TO_PYPI` isn't `true`, goes to TestPyPI
   instead.

`main` and `release` are protected (no force-push or deletion, linear
history), and version tags can't be moved or deleted. A version number can
never be reused on PyPI, even after deleting a release.

## Reporting problems

Bugs and questions: [GitHub issues](https://github.com/ulasdilek/psychopy-pyomotion/issues).
Security problems: please use GitHub's private vulnerability reporting
(*Security → Report a vulnerability*) rather than a public issue.
