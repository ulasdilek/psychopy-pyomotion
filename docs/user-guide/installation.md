# Installation

## Requirements

- **PsychoPy 2025.2 or later**: the standalone app or a pip installation.
- **Python 3.9 or later** (the standalone apps include their own).

| PsychoPy | Support |
|----------|---------|
| 2025.2, 2026.1, 2026.2 | full: experiments, the dialog's information and preview panel, value checks |
| 2024.2, 2025.1 | experiments run, but the dialog is PsychoPy's standard one: no information panel, preview or value checks |
| 2024.1 and older | not supported: settings that change every repeat generate code that fails |

These were tested on Linux, macOS and Windows with Python 3.9 to 3.12 (Python 3.8
isn't possible: the `c3d` library needs 3.9). On Windows the tests pass; running
experiments was checked on macOS and Linux only, because the CI machines have no
graphics driver.

Installing PyoMotion also installs [`numpy`](https://numpy.org) and
[`c3d`](https://pypi.org/project/c3d/). It does **not** install PsychoPy: it is a
plugin, installed *into* the Python that PsychoPy runs on.

## Install

Choose one of these:

**Plugins & Packages Manager** (recommended for the standalone app)
: In PsychoPy, open **Tools → Plugins & Packages Manager**, go to the
  **Packages** tab, search for `psychopy-pyomotion` and install it. Restart
  PsychoPy.

**pip**
: In a terminal where `python` is PsychoPy's Python (for example the Python of
  your PsychoPy virtual environment):

  ```bash
  python -m pip install psychopy-pyomotion
  ```

**From a wheel file**
: Download `psychopy_pyomotion-<version>-py3-none-any.whl` (for example from a
  [GitHub release](https://github.com/ulasdilek/psychopy-pyomotion/releases)),
  then in the Plugins & Packages Manager choose **Packages → Install from file**.
  Restart PsychoPy.

## Check the installation

After restarting PsychoPy, open Builder: the **Biological Motion** component is
in the **Stimuli** section of the Components panel. Add it to a Routine and
open it: a side panel with information about the selected file appears next to
the parameter tabs.

The names you will see:

| Name | Where |
|------|-------|
| **PyoMotion** | the plugin |
| `psychopy-pyomotion` | the package on PyPI (what you install) |
| `psychopy_pyomotion` | the Python module (what you import in code) |
| **Biological Motion** | the Builder component |
| `biomotion` | the default name of a new component |

## Update or remove

- **Update:** in the Packages tab, or `python -m pip install --upgrade psychopy-pyomotion`.
- **Remove:** uninstall `psychopy-pyomotion` in the Packages tab, or
  `python -m pip uninstall psychopy-pyomotion`.

## Sample data

The [`sample_data`](https://github.com/ulasdilek/psychopy-pyomotion/tree/main/sample_data)
folder of the repository holds one walking trial (CMU subject 7, trial 11) in
every supported format, for trying the component. It is not part of the
installed package; download the files from GitHub. See {doc}`mocap-data`.

## Online experiments

PyoMotion is for **local** experiments run with PsychoPy (Python). There is no
PsychoJS version, so experiments that use it can't run online (for example on
Pavlovia).
