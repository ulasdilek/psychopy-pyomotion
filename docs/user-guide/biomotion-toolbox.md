# Coming from the BioMotion toolbox

The MATLAB [BioMotion toolbox](https://doi.org/10.1167/13.12.7)
(van Boxtel & Lu, 2013) is widely used for point-light experiments with
Psychtoolbox. PyoMotion was designed so that toolbox experiments can be
rebuilt in PsychoPy with the same stimuli.

## What carries over

- **Data files:** C3D files work directly; the toolbox's own data3d text files
  are read as `.txt` (see {doc}`mocap-data`).
- **Coordinates:** C3D data is turned Y-up by swapping Y and Z, exactly as the
  toolbox does, including the mirrored depth axis, so rotated figures look the
  same as in MATLAB.
- **Scale:** with *Auto scale* `off`, *Scale* is spatial units per millimetre,
  as the toolbox's `Scale` (e.g. `0.05` with `pix` units).
- **Scrambling:** *Scramble area* uses the toolbox's method.

## Settings

| BioMotion toolbox | PyoMotion |
|-------------------|-----------|
| `BioMotion('walker.c3d')` | *MoCap data* `walker.c3d` |
| `'SelectJoints', [2 3 4]` (1-based) | *Marker selection* `1, 2, 3` (0-based indices), or names; for data3d files `J2, J3, J4` |
| `'SelectFrames', 28:312` (1-based, inclusive) | *First frame* `27`, *Stop frame* `312` (0-based, stop not included) |
| `'Anchor', 'none'` | *Anchor* `none` |
| `bm.Scale = 0.05` | *Auto scale* `off`, *Scale* `0.05`, *Spatial units* `pix` |
| `ScrambleWidth`, `ScrambleHeight`, `ScrambleDepth` | *Spatial scramble* `1`, *Scramble area* `[w, h]` or `[w, h, d]` |
| one frame per loop iteration, `SecondsBetweenFrames` | *Frame rate* and *Speed*: playback follows real time |
| drawing order of `Screen` calls | Component order in the Routine (lower = on top) |

## Frame timing

The toolbox shows one recording frame per loop iteration, so its playback
speed depends on the loop. PyoMotion plays by **real time**: it shows the pose
that matches the time since the animation started, at the recording's frame
rate times *Speed*. Set *Frame rate* to the recording's rate (data3d files
don't state it; 120 Hz is assumed), and use *Speed* to play faster or slower.

## data3d files

`BioMotion.SaveData3D` writes the toolbox's joint matrix as text, one column
per joint and three rows (x, y, z) per frame. PyoMotion reads it as `.txt`:

- joints are named `J1` … `Jn` after the toolbox's 1-based numbers, so
  `SelectJoints 2` is marker `J2` (index `1`);
- the file has no units or frame rate: mm and 120 Hz are assumed, with a note
  in the dialog. Set *File units* and *Frame rate* if they differ.

A BVH file saved with a `.txt` extension (as in one toolbox demo) is refused
with a message: rename it to `.bvh`.
