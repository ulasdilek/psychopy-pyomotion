# Component reference

Every setting of the **Biological Motion** component, by dialog tab. Settings
marked *every repeat* or *every frame* can change during the experiment; see
{doc}`trials`. Spatial values use the component's **Spatial units**; see
{doc}`size-and-position` for how size and position work.

Besides the tabs below, the component has PsychoPy's usual **Name**, **Start**
and **Stop** settings, and the dialog has an information and preview panel
({doc}`dialog`).

## Basic

| Setting | Default | Description |
|---------|---------|-------------|
| **MoCap data** | *(required)* | The MoCap file: `.c3d`, `.trc`, `.bvh` or BioMotion data3d `.txt`. The browse button lists only these. *Every repeat*: `$column` from a conditions file plays a different file in each trial; see {doc}`trials`. |
| **First frame** | `0` | First frame to play, counted from 0. |
| **Stop frame** | *(empty = end)* | Frame to stop before (counted from 0, not played), like a Python slice. MATLAB `28:312` is First frame `27`, Stop frame `312`. |
| **File units** | `from file` | Units of the file's positions: `mm`, `cm`, `m`, `in`. See {doc}`mocap-data`. |
| **Vertical axis** | `from file` | The file's up axis, `Y` or `Z`. |
| **Frame rate (Hz)** | *(empty = from file)* | The recording's frame rate, if the file's is wrong or missing. |

## Layout

| Setting | Default | Description |
|---------|---------|-------------|
| **Spatial units** | `from exp settings` | Units for Scale, Starting coord, Marker size, Scramble area and Missing position: `cm`, `pix`, `height`, or the experiment's units. |
| **Anchor** | `center` | Where the figure sits: `none` (as recorded), `center` (centred; still travels) or `center, no travel` (walks in place). |
| **Auto scale** | `all files` | Fit the figure to *Fit height* of the window: `all files` (one scale for every file), `per file` (each file fills it), or `off` (Scale is absolute). |
| **Fit height** | `0.5` | The share of the window height that the tallest frame fills. Auto scale only. |
| **Scale [x, y, z]** | *(empty)* | Auto scale on: a multiplier on the automatic size (empty = 1). Auto scale off: spatial units per millimetre (required). Negative values mirror. *Every repeat or frame.* |
| **Starting coord [x, y, z]** | `(0, 0, 0)` | Position offset, applied after scaling and rotation. *Every repeat or frame.* |
| **Rotation [pitch, roll, yaw]** | `(0, 0, 0)` | Rotation in degrees about the X, Z and Y axes. *Every repeat or frame.* |

## Appearance

| Setting | Default | Description |
|---------|---------|-------------|
| **Per-condition marker selection** | `False` | `True` lets *Marker selection* change per trial; see {doc}`trials`. |
| **Marker selection** | *(empty = all)* | Markers to draw, comma-separated: names (`liu:RSHO`) and/or indices counted from 0 (`3, 7`). A name wins over an index. Use names when several files are played; indices can mean different markers in different files. |
| **Marker color** | `(1, 1, 1)` (white) | Colour of all markers (PsychoPy RGB, −1 to 1, or a colour name). *Every repeat or frame.* |
| **Specific marker color** | *(empty)* | Colours for single markers, one per line: `Name = R, G, B` (each −1 to 1). |
| **Opacity** | `1` | `0` transparent to `1` opaque. *Every repeat or frame.* |
| **Marker size** | *(empty = auto)* | Diameter in spatial units. Empty = 1% of the window height. *Every repeat or frame.* |
| **Marker shape** | `circle` | `circle`, `square` or `cross`. |
| **Missing data** | `don't draw` | Markers missing in a frame: `don't draw`, `interpolate`, or `draw at position`. See {doc}`mocap-data`. *Every repeat* (type `$` and a variable). |
| **Missing position [x, y]** | `(0, 0)` | Where `draw at position` puts missing markers, in spatial units. |

Specific marker colours, for example:

```text
Head = 1.0, -1.0, -1.0
LHand = -1.0, 1.0, -1.0
RHand = -1.0, -1.0, 1.0
```

The dialog rejects malformed lines (OK stays disabled until they are fixed).
A name that isn't in the file gives a warning, and that marker keeps the
global colour.

## Playback

| Setting | Default | Description |
|---------|---------|-------------|
| **Loop playback** | `False` | Start again from the first frame at the end. Without looping, the component finishes when the animation ends. |
| **Stop with Routine** | `True` | Start from the first frame in every Routine. Unticked: carry on where the previous Routine stopped. |
| **Speed** | `1.0` | Playback speed: `2` twice as fast, `0.5` half speed. Greater than 0. *Every repeat or frame.* |
| **Spatial scramble** | `0` | Amount of spatial scrambling, `0` to `1`. *Every repeat.* |
| **Scramble area [w, h]** | *(empty)* | Box for spatial scrambling, `[w, h]` or `[w, h, d]` in spatial units. *Every repeat.* |
| **Temporal scramble** | `False` | Play the frames in shuffled time segments. *Every repeat.* |
| **Time segments** | `10` | Number of segments (2 to the number of played frames). *Every repeat.* |
| **Shuffle each marker separately** | `False` | One shared order (`False`) or one order per marker (`True`). *Every repeat.* |
| **Allow unchanged order** | `False` | Whether a shuffle may come out in the original order. *Every repeat.* |
| **Noise marker count** | `0` | Number of randomly placed noise markers. *Every repeat.* |

See {doc}`scrambling` for what the scramble settings do.

## Data

PyoMotion uses PsychoPy's standard **Save onset/offset times** and **Sync timing
with screen refresh** options, both on by default. See {doc}`data` for what is
saved.

## Values the dialog checks

The dialog checks every field as you type and disables **OK** until errors are
fixed: required fields, numbers and their ranges (for example Opacity between
0 and 1, Speed greater than 0, whole numbers for frames and counts), vectors of
the right length, marker-selection syntax and specific-colour lines. Once the
file is loaded it also checks the frame range and the marker selection against
the file. Values given as variables are checked when the experiment runs.

Warnings that don't block OK are shown in orange: assumed units, axis or frame
rate, and *Spatial units* that are visual degrees (they work, but depend on the
monitor calibration).
