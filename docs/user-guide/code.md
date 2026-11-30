# Using PyoMotion from code

## In a Builder Code component

The Biological Motion component creates a
{class}`~psychopy_pyomotion.runtime.PyoMotionStim` with the component's name
(`biomotion` by default). A Code component in the same Routine can use it:

```python
# Each Frame: end the trial when a non-looping animation has finished
if biomotion.is_finished:
    continueRoutine = False
```

```python
# Each Frame: the current 2D marker positions (n_markers x 2, spatial units)
positions = biomotion.get_frame_positions_2d()
```

```python
# Begin Routine: change settings for this trial (applied from this Routine)
biomotion.setSpeed(0.5)
biomotion.setAnchor('center, no travel')
```

Useful members:

| Member | Meaning |
|--------|---------|
| `is_finished` | `True` once a non-looping animation has ended |
| `get_frame_positions_2d()` | positions of the drawn markers in the current frame |
| `get_noise_positions_2d()` | positions of the noise markers |
| `trial_seed` | the current trial's random seed |
| `mocap_path` | the file being played |
| `setScale()`, `setScaleFactor()`, `setRotationPRY()`, `setStartingCoord()`, `setSpeed()`, `setOpacity()`, `setMarkerColor()`, `setMarkerSize()`, `setSpatialScramble()`, `setScrambleArea()`, `setTemporalScramble()`, `setNoiseMarkerCount()`, `setMarkerSelection()`, `setMissingData()`, `setMocapData()`, `setAnchor()` | change a setting; settings that are drawn at random (scrambles, noise) and the file or selection apply from the next Routine start |

The full list is in the {doc}`../api/runtime` reference.

## In a PsychoPy script (Coder)

`PyoMotionStim` works without Builder:

```python
from psychopy import core, event, visual

from psychopy_pyomotion.runtime import PyoMotionStim

win = visual.Window(size=(1280, 720), units="height", color="black")

walker = PyoMotionStim(
    win,
    name="walker",
    mocap_path="07_11.c3d",
    frame_range=(27, 312),                      # first frame, stop frame
    marker_selection="1, 2, 3, 6, 8, 15, 16, 17, 23, 28, 29, 34, 35, 37",
    anchor="center, no travel",
    loop=True,
    spatial_scramble_amount=0.0,
)
walker.load(seed=42)          # read and check the file; seed the random draws

for trial in range(3):
    walker.begin_routine()    # start of a trial: new scramble, first frame
    clock = core.Clock()
    while clock.getTime() < 2.0:
        walker.update(clock.getTime())   # advance by real elapsed time
        walker.draw()                    # or walker.setAutoDraw(True) once
        win.flip()
        if event.getKeys(["escape"]):
            core.quit()

win.close()
```

The script's defaults differ from Builder's in two places: `anchor` is
`"none"` and `units` is the window's. Every keyword is described in the
{class}`~psychopy_pyomotion.runtime.PyoMotionStim` reference.

To read files without drawing, use the parsers directly:

```python
from psychopy_pyomotion.parsers import parse_file

data = parse_file("07_11.c3d")
data.frames.shape      # (frames, markers, 3), metres, Y up; NaN = missing
data.marker_names, data.frame_rate
```
