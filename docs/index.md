# PyoMotion

**PyoMotion** is a [PsychoPy](https://www.psychopy.org/) plugin for experiments with
**point-light biological motion**. It adds a **Biological Motion** component to
PsychoPy Builder that plays motion-capture (MoCap) recordings as moving dots,
frame by frame and in real time, with the manipulations perception studies
need: marker selection, mirroring and rotation, spatial and temporal
scrambling, and noise dots.

```{image} _static/figures/walk_cycle.png
:alt: Five frames of a point-light walker
```

- **Formats:** C3D, TRC, BVH and the MATLAB BioMotion toolbox's data3d text files.
- **In Builder:** a side panel in the component dialog shows the file's
  information and a live preview drawn with the experiment's own code.
- **Per trial:** a different file, marker selection, scale, rotation or
  scramble in every trial, from a conditions file.
- **Requires** PsychoPy 2025.2 or later. Local experiments only (no PsychoJS).

```bash
python -m pip install psychopy-pyomotion   # with PsychoPy's Python
```

or search for `psychopy-pyomotion` in PsychoPy's **Tools → Plugins & Packages
Manager → Packages**. See {doc}`user-guide/installation`.

## Where to start

- New to PyoMotion? Install it, then follow {doc}`user-guide/tutorial`.
- Looking for a setting? See {doc}`user-guide/component`.
- Coming from the MATLAB BioMotion toolbox? See {doc}`user-guide/biomotion-toolbox`.
- Want to change or extend the code? Start with {doc}`developer/architecture`.

```{toctree}
:caption: User's guide
:maxdepth: 2

user-guide/installation
user-guide/tutorial
user-guide/mocap-data
user-guide/component
user-guide/size-and-position
user-guide/dialog
user-guide/trials
user-guide/scrambling
user-guide/data
user-guide/code
user-guide/biomotion-toolbox
user-guide/troubleshooting
```

```{toctree}
:caption: Code documentation
:maxdepth: 2

developer/architecture
developer/extending
developer/contributing
api/index
```

```{toctree}
:caption: About
:maxdepth: 1

changelog
about
```
