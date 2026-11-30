# Motion-capture data

PyoMotion plays marker positions recorded with motion capture. Each file holds
a number of **markers** (points on the body, or joints of a skeleton), each with
an x, y, z position in every **frame**, recorded at a **frame rate**.

## Supported formats

| Format | Extension | Names | Units | Vertical axis | Frame rate | Gaps |
|--------|-----------|-------|-------|---------------|------------|------|
| C3D | `.c3d` | `POINT:LABELS` | `POINT:UNITS` | Z (convention) | header / `POINT:RATE` | negative residual |
| TRC | `.trc` | marker row | `Units` | Y (assumed) | `DataRate` | empty fields |
| BVH | `.bvh` | joint names | none (cm assumed) | Y (convention) | `Frame Time` | none |
| BioMotion toolbox data3d | `.txt` | none (`J1` … `Jn`) | none (mm assumed) | Y | none (120 Hz assumed) | `NaN` |

The format is chosen by the file extension. CSV and TSV are **not** supported:
they come in too many layouts to read reliably; export TRC or C3D instead.
In PyoMotion, `.txt` always means BioMotion toolbox data3d; any other `.txt`
file is refused.

### C3D

The standard binary format of motion-capture systems (Vicon, Qualisys, …) and
of the [CMU Graphics Lab Motion Capture Database](http://mocap.cs.cmu.edu).

- Units come from `POINT:UNITS`, the frame rate from the header.
- C3D is Z-up; PyoMotion swaps Y and Z, as the BioMotion toolbox does (see
  [](#coordinate-system)).
- Samples with a negative residual are gaps (missing data).
- Files with more than 255 markers (`POINT:LABELS2`, `LABELS3`, …) are read;
  trajectories without a label are named `unnamed_<index>`.
- Many CMU files state an analog rate in the header that disagrees with
  `ANALOG:RATE`. When the file has no analog channels, PyoMotion reads it
  anyway; when it has, it explains the problem.

### TRC

The marker format of Motion Analysis and OpenSim, in the common
"PathFileType 4" layout, tab-, comma- or space-delimited:

```text
PathFileType  4  (X/Y/Z)  walk.trc
DataRate  CameraRate  NumFrames  NumMarkers  Units  OrigDataRate  OrigDataStartFrame  OrigNumFrames
60.00     60.00       151        41          mm     60.00         1                   151
Frame#  Time   R.ASIS                L.ASIS                ...
               X1     Y1      Z1     X2     Y2      Z2     ...

1       0.000  617.2  1055.3  170.8  639.6  1044.3  -88.9  ...
```

- The frame rate comes from `DataRate`, the units from `Units`.
- TRC doesn't say which axis is up: **Y** is assumed (OpenSim's convention)
  and the dialog notes it. Set *Vertical axis* to `Z` for Z-up files.
- Empty fields and `NaN` are missing samples.
- If the header's frame or marker count disagrees with the data, the data is
  used and the dialog says so.

To convert data from another tool, write a TRC file from an array with
{func}`psychopy_pyomotion.parsers.trc_parser.write_trc`:

```python
from psychopy_pyomotion.parsers.trc_parser import write_trc

# positions: (n_frames, n_markers, 3), Y up, in millimetres; NaN = missing
write_trc("walk.trc", marker_names, positions, rate=120.0, units="mm")
```

### BVH

Skeleton animation (joint rotations), common in animation and in converted
motion-capture databases.

- Joint positions are computed by forward kinematics, with each joint's
  rotations in its own channel order. Every joint is a marker; **end sites
  are not**.
- BVH files state no units: **cm** is assumed. Check *File units* if absolute
  sizes matter. Conversions differ: the 2010 CMU conversion, for example,
  uses CMU's skeleton unit of about 5.64 cm, so its figures are read as about
  0.23 m tall. With *Auto scale* (the default) this doesn't matter.
- The frame rate comes from `Frame Time`.
- Repeated joint names get a suffix (`#2`, `#3`, …), as in every format.

### BioMotion toolbox data3d (`.txt`)

The text format of the MATLAB [BioMotion toolbox](https://doi.org/10.1167/13.12.7)
(van Boxtel & Lu, 2013), the one `BioMotion.SaveData3D` writes:

- a number matrix with **one column per marker and three rows per frame**
  (x, y, z of frame 1, then of frame 2, …), separated by spaces or tabs;
- y is up; `NaN` is a missing sample;
- no marker names: the markers are called `J1` … `Jn`, after the toolbox's
  1-based joint numbers;
- no units and no frame rate: PyoMotion assumes **mm** and **120 Hz** and says
  so in the dialog. Set *File units* and *Frame rate* to the right values.

See {doc}`biomotion-toolbox` for moving experiments from the toolbox.

## Import settings

Three settings in the component's **Basic** tab say how to read the files when
they don't state something, or state it wrongly:

| Setting | `from file` means | Choices |
|---------|-------------------|---------|
| **File units** | what the file states (C3D, TRC), else the format's default (BVH: cm, data3d: mm) | `mm`, `cm`, `m`, `in` |
| **Vertical axis** | the format's convention (C3D: Z; others: Y) | `Y`, `Z` |
| **Frame rate (Hz)** | what the file states (empty field) | any positive number |

Whenever a value is assumed rather than stated, the dialog shows an orange
note (OK stays enabled), and the information panel marks each value as
*from file*, *set*, *format* or *assumed*.

**Units** only matter for absolute sizes: with *Auto scale* on, the figure is
fitted to the window whatever the units. They matter when Auto scale is off
(Scale is in spatial units per millimetre) and for *Scramble area*.

**The frame rate** sets the playback speed: playback follows real time, so a
wrong rate makes the motion too fast or too slow.

(coordinate-system)=
## Coordinate system

When a file is loaded, its positions are converted to **metres, with Y up**:

| Format | Axes | Units |
|--------|------|-------|
| C3D | Z-up → Y-up by swapping Y and Z | from `POINT:UNITS` → m |
| TRC | Y-up (assumed; *Vertical axis* to change it) | from `Units` → m |
| BVH | Y-up | cm (assumed) → m |
| data3d | Y-up | mm (assumed) → m |

Swapping two axes turns a right-handed coordinate system into a left-handed
one, so the depth (Z) of C3D data has the opposite sign of a right-handed
Y-up system. This matches the BioMotion toolbox, so stimuli look the same as
in MATLAB experiments; it only shows when the figure is rotated in depth
(pitch or yaw).

The display is an **orthographic projection**: depth (Z) is discarded after
rotation, so there is no perspective.

## Missing data

Markers are sometimes not seen by the cameras for a few frames. These gaps are
read as *missing* (C3D: negative residual; TRC: empty field or `NaN`; data3d:
`NaN`). The **Missing data** setting (Appearance tab) decides what to draw:

| Setting | Behaviour |
|---------|-----------|
| `don't draw` (default) | the marker is left out in the frames where it is missing |
| `interpolate` | each gap is filled linearly between the recorded positions before and after it; a gap at the start or end holds the nearest recorded position; a marker never recorded is not drawn |
| `draw at position` | missing markers are drawn at *Missing position* (screen coordinates in spatial units, whatever the figure's position, scale and rotation) |

Gaps never count towards Auto scale, Anchor or the scramble box, so a gap
can't change the figure's size or place. The information panel lists missing
data per marker.

## Loading

Files are loaded and checked at **Begin Experiment**, so nothing is read from
disk during a trial. With a different file per trial, every file of the
conditions is loaded then (see {doc}`trials`).

A file that can't be loaded (missing, unreadable, a marker selection that
isn't in it, a frame range outside it) stops the experiment at the start with
an error message naming the file and the problem. Files larger than 50 MB are
reported in the log, since they take a moment to load.

## Sample data

The repository's [`sample_data`](https://github.com/ulasdilek/psychopy-pyomotion/tree/main/sample_data)
folder has one walking trial (CMU subject 7, trial 11) in every format:

| File | Contents |
|------|----------|
| `07_11.c3d` | 41 markers, 315 frames at 120 Hz, mm, Z up |
| `07_11.trc` | the same positions as TRC, Y up, mm |
| `07_11.txt` | the same positions as data3d (`J1` … `J41`) |
| `07_11.bvh` | the same trial as a 31-joint skeleton (Bruce Hahne's BVH conversion), 316 frames |

Marker indices are the same in the C3D, TRC and data3d files. The BVH figure
walks along the depth axis; set *Rotation* to `(0, 0, 90)` to see it from the
side.

Data: [CMU Graphics Lab Motion Capture Database](http://mocap.cs.cmu.edu).
The database asks publications to acknowledge: *"The data used in this
project was obtained from mocap.cs.cmu.edu. The database was created with
funding from NSF EIA-0196217."*
