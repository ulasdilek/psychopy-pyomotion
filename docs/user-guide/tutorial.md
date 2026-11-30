# Tutorial: a first experiment

This tutorial builds a small walking-direction experiment in PsychoPy Builder:
a point-light walker appears for 2 seconds, walking left or right, and the
participant presses the left or right arrow key. Half of the trials show an
intact walker, half a spatially scrambled one as a control.

You need PyoMotion installed ({doc}`installation`) and the sample file
[`07_11.c3d`](https://github.com/ulasdilek/psychopy-pyomotion/raw/main/sample_data/07_11.c3d)
(CMU subject 7, trial 11: a person walking).

## 1. Set up the experiment folder

1. Create a folder, for example `walker_experiment/`, and put `07_11.c3d` in it.
2. In Builder, save a new experiment into that folder, e.g. `walker.psyexp`.

Paths in Builder are relative to the experiment's folder, so `07_11.c3d`
is enough as a file name.

## 2. Show a walker

1. In the **trial** Routine, add a **Biological Motion** component
   (Components panel → **Stimuli**).
2. In the **Basic** tab:
   - **MoCap data:** `07_11.c3d` (or use the browse button; it lists only
     supported files).
   - **Stop:** duration 2 s.
3. Look at the side panel: it shows that the file has 41 markers, 315 frames at
   120 Hz (2.62 s), and a preview of the first frame. Press **▶** to play it.

The file has 41 markers, more than a classic point-light walker. Use the 14
joints of the walker used in many studies:

4. In the **Appearance** tab, set **Marker selection** to
   `1, 2, 3, 6, 8, 15, 16, 17, 23, 28, 29, 34, 35, 37`
   (indices counted from 0), or tick those markers in the side panel's list.
5. Back in **Basic**, set **First frame** `27` and **Stop frame** `312` to skip
   the start and end of the recording.
6. In the **Layout** tab, set **Anchor** to `center, no travel`: the walker
   walks in place in the middle of the screen. With the default `center` it
   travels across the screen as in the recording.

Run the experiment: the walker appears for 2 seconds.

```{image} ../_static/figures/walk_cycle.png
:alt: Five frames of the walker, walking in place
```

## 3. Vary the trials with a conditions file

Create `conditions.csv` in the experiment folder:

```text
mirror,scramble,correct
1,0,right
-1,0,left
1,1,right
-1,1,left
```

- `mirror` flips the walker left-right: the recording walks to the right, so
  `-1` makes it walk to the left.
- `scramble` is the amount of spatial scrambling: `0` = intact walker,
  `1` = scrambled control.
- `correct` is the key that matches the walking direction.

Then:

1. In the Flow panel, **Insert Loop** around the trial Routine, choose
   `conditions.csv`, and set **nReps** to e.g. `5` (20 trials, random order).
2. In the component's **Layout** tab, set **Scale** to `[mirror, 1, 1]` and
   its update to **set every repeat**. Negative values mirror the figure
   along that axis; with *Auto scale* on, Scale is a multiplier on the
   automatic size, so `1` keeps the size. (A single `mirror` would flip every
   axis and turn the walker upside down too.)
3. In the **Playback** tab, set **Spatial scramble** to `scramble`, **set every
   repeat**.

Fields with a **$** next to them, like Scale and Spatial scramble, are code
already: type the column name without a `$`. Text fields without the $ sign,
like *MoCap data*, need a leading `$` (`$trial_file`). See
{ref}`variables-and-dollar`.

The side panel now has a **Preview condition** selector: step through the rows
to see each condition. A scrambled walker keeps every marker's motion but
loses the body's shape:

```{image} ../_static/figures/manipulations.png
:alt: The walker unchanged, scrambled, scrambled in an area, mirrored, rotated, and with noise markers
```

Scrambling is drawn again in every trial. To make it reproducible, see
{doc}`scrambling`.

## 4. Record a response

1. Add a **Keyboard** component to the trial Routine with **Allowed keys**
   `'left', 'right'`, **Store correct** ticked and **Correct answer**
   `$correct`.
2. To end the trial on a key press, keep the Keyboard's *Force end of Routine*
   ticked.

## 5. Run it and look at the data

Run the experiment. The data file has one row per trial, including:

| Column | Meaning |
|--------|---------|
| `mirror`, `scramble`, `correct` | the condition |
| `biomotion.started`, `biomotion.stopped` | when the walker appeared and disappeared |
| `biomotion.seed` | the random seed of that trial's scramble |
| `key_resp.keys`, `key_resp.corr`, `key_resp.rt` | the response |

See {doc}`data` for all the columns PyoMotion writes.

## Next steps

- Use your own recordings: {doc}`mocap-data`.
- Every setting explained: {doc}`component` and {doc}`size-and-position`.
- A different file per trial, or per-condition marker selections: {doc}`trials`.
- Temporal scrambling and noise markers: {doc}`scrambling`.
