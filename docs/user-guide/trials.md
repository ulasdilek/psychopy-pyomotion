# Changing the stimulus between trials

Most settings can take their value from a **conditions file** (a Loop's
CSV or Excel file), so each trial can show a different file, selection, size,
direction or scramble.

(variables-and-dollar)=
## Variables and the `$` sign

As everywhere in PsychoPy Builder:

- Fields with a **$ sign next to them** (numbers and lists such as Scale,
  Speed, Spatial scramble, Rotation) are **code already**: type the column name
  as it is, `mirror` or `[mirror, 1, 1]`. Don't add a `$`; the dialog refuses
  it in number fields, where PsychoPy would otherwise write it into the script
  as an error.
- Text fields **without the $ sign** (MoCap data, Marker selection) are text:
  start with `$` to make them code, `$trial_file`.
- Drop-downs that accept a variable: **Missing data** needs `$` and the
  variable (`$missing_mode`); the True / False drop-downs of temporal
  scrambling take the column name with or without `$`.

Then set the field's update type next to it:

| Update | When the value is read |
|--------|------------------------|
| constant | once, at the start of the experiment |
| set every repeat | at the start of every Routine (trial) |
| set every frame | at every screen refresh (only some settings) |

| Can be set every repeat | Can also be set every frame |
|-------------------------|-----------------------------|
| MoCap data, Marker selection (with *Per-condition marker selection*), Missing data, Spatial scramble, Scramble area, Temporal scramble and its three settings, Noise marker count | Scale, Starting coord, Rotation, Marker color, Opacity, Marker size, Speed |

The True / False drop-downs of temporal scrambling also accept a variable: a
conditions column holding `True` / `False` or `1` / `0`.

## A different file in every trial

Put the file names in a conditions column:

```text
trial_file,correct
stimuli/walk_01.c3d,right
stimuli/run_03.c3d,left
stimuli/jump_02.trc,up
```

and set **MoCap data** to `$trial_file`, **set every repeat**.

PyoMotion then reads that column when the experiment is compiled and loads and
checks **every** file listed at Begin Experiment, so nothing is read from disk
during a trial, and a missing or broken file stops the experiment before the
first trial rather than in the middle. The file played in each trial is saved
to the data as `biomotion.file`.

Preloading needs a plain `$column` of a Loop around the Routine. If the files
can't be worked out (an expression such as `$'stimuli/' + name + '.c3d'`, no
Loop, a conditions file given as a variable, or a Code component choosing the
file), a warning is logged and each file is loaded when its first trial starts.
That still works, but loading happens during the experiment.

The dialog shows all the files of the column in a table, and checks each one;
see {doc}`dialog`.

## Marker selection per trial

By default one *Marker selection* applies to every file, and every selected
marker must be in all of them. To draw different markers in different trials:

1. Set **Per-condition marker selection** to `True` (Appearance tab).
2. Set **Marker selection** to `$markers`, **set every repeat**, with a
   conditions column `markers` holding names and/or indices (an empty cell =
   all markers).

Every marker selected for a trial must be in that trial's file. *Auto scale*
and *Anchor* then use **all** the markers, so the figure keeps its size and
place when the selection changes. Each trial's selection is saved as
`biomotion.markers`.

## Examples

Counterbalance walking direction (see {doc}`size-and-position`):

| Field | Value | Update |
|-------|-------|--------|
| Scale | `[mirror, 1, 1]` | set every repeat |

with `mirror` = `1` or `-1`.

Intact versus scrambled walkers (see {doc}`scrambling`):

| Field | Value | Update |
|-------|-------|--------|
| Spatial scramble | `scramble` | set every repeat |

with `scramble` = `0` or `1`.

Show the walker at different orientations:

| Field | Value | Update |
|-------|-------|--------|
| Rotation | `[0, 0, angle]` | set every repeat |

with `angle` in degrees (yaw: turns the figure about its vertical axis).

Upright versus inverted walkers (the inversion effect):

| Field | Value | Update |
|-------|-------|--------|
| Scale | `[1, flip, 1]` | set every repeat |

with `flip` = `1` or `-1`.

## Changing settings from code

Every *set every repeat* setting has a method on the stimulus, which a Code
component can call in its *Begin Routine* tab, for example
`biomotion.setSpeed(2)` or `biomotion.setAnchor('center, no travel')`. See
{doc}`code`.
