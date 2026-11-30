# Information and preview in the dialog

The Biological Motion component's dialog has a side panel next to its tabs.
It stays visible on every tab and updates about 0.2 s after you stop typing.
It never changes the experiment: **Cancel** discards everything, including
markers ticked in its list, and the generated code is the same with or
without it.

## Information

For the selected file:

- name, format, size, number of frames, frame rate and duration;
- units and vertical axis, each marked *from file*, *set*, *format* or
  *assumed*;
- the played range (First / Stop frame) with its duration, and how many
  markers are drawn;
- the figure's height, and any missing data.

A **marker list** shows every marker with its index and name. Tick markers to
draw them: *Marker selection* is filled in for you, keeping its order (all
ticked = empty = all markers). A ⚠ next to a marker means it is outside the
window in the frame shown; it follows playback and the slider.

## Preview

One frame of the animation, as it will appear in the experiment:

- the experiment window's size (or the screen's, when full-screen), units and
  background colour;
- the markers with their colour, opacity, size and shape;
- marker positions computed by the same code the experiment runs, so they
  match exactly;
- markers outside the window clipped, as in the experiment;
- scramble and noise drawn again after every change, as in a new trial.

Controls:

| Control | What it does |
|---------|--------------|
| **▶ Play** | plays the animation in real time at the set Speed; follows *Loop playback* |
| **slider** | picks a frame |
| **PsychoPy window** | opens the settings in a real PsychoPy window, rendered exactly as in the experiment, in a separate process (Space play/pause, R restart, N new random draw, Esc close) |
| **Hide** | folds the panel away |

The preview is drawn with wx, so marker edges and anti-aliasing can differ
slightly from PsychoPy's rendering; use **PsychoPy window** for an exact
check. Other components of the Routine (a fixation cross, for example) aren't
shown.

## Several files

When *MoCap data* is a `$column` set every repeat and the Loop's conditions
list several files, a **table** shows each file with its frames, rate,
markers, figure height and status (ok, missing, unreadable, marker selection
not found, frame range out of bounds).

- **Select a file in the table to preview it.** It is drawn with the values of
  the preview condition, and with *Auto scale: all files* at the scale all the
  files share. The information and ⚠ flags are for that file.
- The marker list holds the markers **all** the files share; an index is shown
  only if it is the same in every file, and an orange note says so when some
  are hidden.
- With *Per-condition marker selection*, the list holds the selected file's
  markers, ticked as the preview condition selects them; the ticks can't be
  changed when the selection comes from a variable.

## Preview condition

When the Routine is in a Loop with conditions, the **Preview condition**
selector chooses the conditions row whose values the preview uses.

- With several files, the file table follows it: choosing a row selects that
  row's file, and selecting a file moves to a row that uses it.
- Tick **only for selected file** to step through just that file's rows.
- With nested Loops, it steps through the Loop that names the files (otherwise
  the innermost one), using the first row of the others.

Values such as `scale_x` or `[scale_x, 0.25, scale_x]` are taken from the
preview condition. Other code (for example a variable set in a Code component)
can't be known before the experiment runs: the preview uses the setting's
default instead, and lists which ones it did.

## Placeholder walker

When the files are chosen by code, for example `$'stimuli/' + name + '.c3d'`
or a variable from a Code component, the dialog can't know which file will
play. The preview then shows a **placeholder walker**: one gait cycle of CMU
walk 07_11 with the 14 joints of a typical point-light walker. Marker
selection applies to it by name; indices are ignored, because they count the
real files' markers.

## Checks against the file

Once the files have loaded, the dialog also checks the settings against them:

- a First / Stop frame outside a file disables OK, naming the file;
- a selected marker missing from any file (with *Per-condition marker
  selection*: from the file of the condition that selects it) disables OK;
- a *Specific marker color* name that isn't in the file gives a warning only.

## If the panel doesn't appear

The panel is added to Builder's dialog by the plugin. If that ever fails (for
example after a PsychoPy update changed the dialog), PyoMotion adds a
**Preview** tab instead, and if that fails too, the dialog works as a normal
component dialog without information and preview. The experiment itself is
unaffected either way.
