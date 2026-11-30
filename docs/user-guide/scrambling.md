# Scrambling and noise

Point-light studies often need **control stimuli** with the same local motion
as a walker but without its body structure, or a walker hidden among noise
dots. PyoMotion has three tools: spatial scrambling, temporal scrambling and
noise markers.

```{image} ../_static/figures/manipulations.png
:alt: The walker unchanged, spatially scrambled, scrambled in an area, mirrored, rotated, and with noise markers
```

## Spatial scrambling

Each marker keeps its own recorded motion, but starts from a different place,
so the figure's shape is lost while every dot's local motion is kept.

**Spatial scramble** (Playback tab) is the amount, from `0` (none) to `1`
(full). There are two ways to choose the new places:

**Without a Scramble area** (empty field)
: Each marker's whole trajectory is moved by a random offset drawn from the
  bounding box of all the marker positions, scaled by the amount: `1` moves a
  marker by up to the box's full size.

**With a Scramble area** `[w, h]` or `[w, h, d]`
: Each marker's starting point is moved to a random point in a box of that
  size (in spatial units), centred on the figure's first-frame centre, and
  the marker then follows its own motion from there. This is the BioMotion
  toolbox's method (`ScrambleWidth`, `ScrambleHeight`, `ScrambleDepth`); the
  depth defaults to the motion's depth range. The figure's travel is kept;
  only the spatial layout is lost.

## Temporal scrambling

**Temporal scramble** cuts the played frames (after First / Stop frame) into
segments and plays them in a random order. Its three settings are greyed out
until it is `True`:

| Setting | Meaning |
|---------|---------|
| **Time segments** | Number of segments, from 2 to the number of played frames. If the frames don't divide evenly, some segments are one frame longer (the dialog says so); every frame still plays exactly once. |
| **Shuffle each marker separately** | `False`: all markers share one order, so every pose stays intact and only the order of poses changes. `True`: each marker gets its own order, which breaks the body's coordination. |
| **Allow unchanged order** | `True`: a shuffle may come out in the original order. `False`: it is drawn again until it differs. |

Positions are moved in time exactly as recorded, travel included. With a
travelling figure and one shared order, the figure jumps between places at
segment boundaries; with separate orders the markers spread over the path
travelled, even with *Anchor: center, no travel*.

## Noise markers

**Noise marker count** adds dots at random places, drawn like the figure's
markers: the global *Marker color* (not the specific colours), *Marker size*,
*Opacity* and *Marker shape*. They are spread over the figure's
area, following the Anchor setting, so with `center, no travel` they cluster
around the walker rather than the whole path.

## When the random draws happen

Scrambles and noise are drawn again at the **start of every Routine**, so
every trial gets a new random layout, while the layout stays the same during a
trial.

## Reproducibility

PsychoPy has no experiment-wide random seed. PyoMotion takes its seed from
NumPy's global random state at Begin Experiment, so to make scrambles and
noise reproducible, seed NumPy before the component:

1. Add a Code component **above** the Biological Motion component.
2. In its *Begin Experiment* tab: `np.random.seed(1234)`.

Each trial's seed is saved to the data file as `biomotion.seed`, so the exact
layout of any trial can be reproduced later.
