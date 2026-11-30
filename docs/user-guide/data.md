# Timing and data

## Playback timing

Playback follows **real elapsed time**, not the number of screen refreshes:
in every frame the animation moves to the recording time that matches the
time since it started, multiplied by *Speed*. A dropped screen frame therefore
doesn't slow the motion down, and the animation plays at the recording's speed
on any monitor (60, 120 or 144 Hz).

- With **Sync timing with screen refresh** on (the default), the time used is
  the predicted time of the next screen flip, so each image shows the pose for
  the moment it appears on screen.
- The recording's frame rate sets how recording frames map to time (see
  {doc}`mocap-data`); a wrong rate makes the motion too fast or too slow.

## Start, stop and finishing

The component starts and stops like any Builder component (*Start* and *Stop*
settings). In addition:

- Without **Loop playback**, the component **finishes** when the animation
  ends, before its *Stop* time if that is later. Its status is then
  `FINISHED`, and `biomotion.stopped` is saved.
- With **Loop playback**, the animation starts again from *First frame* until
  the component's *Stop* time or the end of the Routine.
- With **Stop with Routine** unticked, the next Routine continues the animation
  where this one stopped, instead of starting again.

## Data saved

PyoMotion writes these columns to PsychoPy's data file (with the default
component name `biomotion`):

| Column | When | Content |
|--------|------|---------|
| `biomotion.started` | *Save onset/offset times* on | time the markers first appeared |
| `biomotion.stopped` | *Save onset/offset times* on | time they were removed |
| `biomotion.seed` | every trial | the random seed of the trial's scramble and noise |
| `biomotion.file` | *MoCap data* set every repeat | the file played |
| `biomotion.markers` | *Per-condition marker selection* | the trial's marker selection |

The `.stopped` time isn't saved when the Routine ends before the component
stops itself (for example after a key press). This is PsychoPy's standard
behaviour for all components.

## Errors when loading

A file that can't be loaded (missing, unreadable, a marker selection that isn't
in it, a frame range outside it) stops the experiment at the start with an
error that names the file and says what's wrong. The error goes to PsychoPy's
log and the Runner's output.
