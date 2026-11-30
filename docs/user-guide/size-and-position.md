# Size, position and orientation

How a recording becomes dots on the screen: each frame's marker positions (in
metres, Y up; see {doc}`mocap-data`) are **anchored**, **scaled**, **rotated**,
**moved** by the Starting coord, and **projected** onto the screen by
discarding depth.

## Spatial units

*Spatial units* (Layout tab) apply to Scale, Starting coord, Marker size,
Scramble area and Missing position. The choices are `cm`, `pix`, `height` and
`from exp settings` (the experiment's units).

- `height` is the easiest: the window is 1 unit tall, so sizes don't depend on
  the screen.
- Visual degrees (`deg`, `degFlat`, `degFlatPos`) aren't offered, because they
  depend on the monitor's size and the viewing distance. If the experiment's
  units are degrees, they still work through the monitor calibration, and the
  dialog and the log show a warning.
- `norm` isn't offered: its x and y units differ on a non-square window,
  which would stretch the figure and make round markers oval.

## Size: Auto scale, Fit height and Scale

With **Auto scale** on (the default), PyoMotion measures the figure's height in
every frame and fits the **tallest** frame to *Fit height* of the window
(`0.5` = half the window height). One scale is kept for the whole animation,
so the figure never changes size while it moves.

| Auto scale | Meaning |
|------------|---------|
| `all files` | The tallest frame over **all** the files sets one scale. Relative sizes between files are kept: a child stays smaller than an adult. |
| `per file` | Each file's tallest frame fills *Fit height*, so every figure is equally tall. |
| `off` | No fitting: **Scale** is spatial units per millimetre of the recording (e.g. `0.05` with `pix` = 0.05 px/mm, as in the BioMotion toolbox). |

With Auto scale on, **Scale** is a *multiplier* on the automatic size: empty
or `1` = unchanged, `2` = twice as big, `[1, 1.5, 1]` = 1.5 times taller.

With *all files*, a file that couldn't be loaded at the start (see
{doc}`trials`) can change the shared scale when it loads later; the log warns
when that happens.

**Marker size** is the dot diameter in spatial units; empty = 1% of the window
height.

## Mirroring

Negative Scale values mirror the figure along that axis:

| Scale | Effect |
|-------|--------|
| `[-1, 1, 1]` | left-right (reverses the walking direction) |
| `[1, -1, 1]` | upside down |
| `[1, 1, -1]` | front-back (only visible after rotating in depth) |
| `-1` | **all three axes**: upside down *and* left-right |

A single number applies to all three axes, so use `[mirror, 1, 1]` with a
conditions column `mirror` of `1` / `-1` to counterbalance walking direction.

## Rotation

**Rotation [pitch, roll, yaw]** is in degrees, about the figure's centre when
Anchor isn't `none`:

| Angle | Axis | Effect on a walker seen from the side |
|-------|------|---------------------------------------|
| pitch | X (horizontal, in the screen plane) | tips it towards or away from you |
| roll | Z (depth, towards you) | turns it in the screen plane, like a clock hand |
| yaw | Y (vertical) | turns it around its body axis: `90` shows a side view as a front view and vice versa |

The rotation matrix is R = R<sub>y</sub>(yaw) · R<sub>x</sub>(pitch) ·
R<sub>z</sub>(roll): in the figure's own axes it turns by yaw, then pitch,
then roll (equivalently, about the fixed screen axes: roll, then pitch, then
yaw). Angles aren't limited (`360` is a full turn); positive roll turns the
figure anticlockwise.

## Position: Anchor and Starting coord

**Anchor** decides where the figure is before the Starting coord moves it:

| Anchor | Position |
|--------|----------|
| `none` | as recorded: the recording's origin is the screen centre, so the figure can be anywhere, even off-screen |
| `center` (default) | the centre of the figure's bounding box over the whole animation is at the screen centre; the figure still travels as recorded |
| `center, no travel` | the figure is centred in every frame and walks in place (horizontal travel removed) |

```{image} ../_static/figures/anchor.png
:alt: The three Anchor settings, each showing the start, middle and end of a walk
```

The anchor is fixed for the experiment in the dialog. To change it per trial,
call `biomotion.setAnchor('center')` in a Code component's *Begin Routine* tab;
it applies from the next Routine start.

**Starting coord [x, y, z]** then moves the figure, in spatial units, after
scaling and rotation: `(0.3, 0, 0)` in `height` units moves it right by 30% of
the window height.

## Outside the window

Markers outside the window are simply not visible, as with any PsychoPy
stimulus. The dialog's marker list flags markers that are outside the window
in the frame shown (⚠), so a figure that walks off-screen is easy to spot.

## Drawing order

The markers are drawn at each screen flip in Component order, like PsychoPy's
own visual components: a Component **lower** in the Routine is drawn **on
top**. To show a fixation cross over the walker, put the Text component below
the Biological Motion component.
