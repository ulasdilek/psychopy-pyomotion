# Troubleshooting

## The component doesn't appear in Builder

- Restart PsychoPy after installing.
- PyoMotion must be installed in the Python that PsychoPy runs on. In the
  standalone app, install it through **Tools → Plugins & Packages Manager**.
- Check the PsychoPy version: 2025.2 or later is needed.

## "markers not found in data"

Every entry of *Marker selection* must be a marker name exactly as in the file
(case matters) or an index from 0 to the number of markers − 1. The message
lists every marker of the file with its index. Leave the field empty to draw
all markers. With several files, use names: an index can mean a different
marker in each file.

## The figure is too big, too small or off-screen

- With *Auto scale* `off`, *Scale* is spatial units **per millimetre**: in
  `height` units a 1.7 m tall person at Scale `1` is 1700 window heights
  tall. Turn Auto scale on, or use a small Scale (e.g. `0.0003` in `height`).
- With *Anchor* `none`, the figure is drawn where it was recorded, which can be
  far from the screen centre. Use `center`.
- A walker travels across the screen with *Anchor* `center`; use
  `center, no travel` to keep it in place.
- Check *File units*: BVH and data3d files state none, and a wrong unit changes
  absolute sizes (not the size with Auto scale).

## The figure is upside down or lying down

- A single negative *Scale* (`-1`) flips every axis. Use `[-1, 1, 1]` to mirror
  left-right only.
- If the data is Z-up and read as Y-up (or the other way round), the figure
  lies down: set *Vertical axis*. TRC files don't state it; Y is assumed.

## The motion is too fast or too slow

Playback follows real time at the recording's frame rate. If the file states
no rate (data3d) or a wrong one, set *Frame rate*. *Speed* scales it.

## "... is code already: type ... without the $"

Number fields (Speed, Opacity, Spatial scramble, …) are code: type the
variable name without `$`. See {ref}`variables-and-dollar`.

## A warning about visual degrees

The experiment's units are degrees. They work, but sizes then depend on the
monitor's size and viewing distance in PsychoPy's Monitor Center. Choose
`height`, `cm` or `pix` as *Spatial units* for sizes independent of the
calibration.

## Files load during the experiment

A warning such as *"MoCap files will be loaded when each trial starts"* means
the files couldn't be worked out from the conditions before the experiment
(see {doc}`trials`). Use a plain `$column` for *MoCap data*, set every repeat,
in a Loop with a conditions file.

## A C3D file is refused

- *"No analog data found in file"* is a harmless warning of the `c3d` library.
- Files whose analog sample rate disagrees with the header are read when they
  have no analog channels (as in many CMU files). With analog channels, the
  message explains the problem; re-export the file without analog data.

## `No module named 'psychtoolbox'`

A PsychoPy warning, not a PyoMotion one: PsychoPy falls back to its own
keyboard handling.

## The preview panel is missing

PyoMotion adds it to Builder's dialog. If that fails, a **Preview** tab
appears instead, or the dialog works without it; the experiment is
unaffected. Please [report it](https://github.com/ulasdilek/psychopy-pyomotion/issues)
with your PsychoPy version.

## Known limitations

- No PsychoJS (online) version.
- The display is an orthographic projection: no perspective or depth cues.
- The dialog preview's marker edges can differ slightly from PsychoPy's
  rendering; the **PsychoPy window** button shows the exact rendering. Other
  components of the Routine aren't shown in the preview.
- Files chosen by an expression or a Code component can't be preloaded or
  previewed (a placeholder walker is shown).
- BVH end sites aren't drawn as markers.

## Getting help

Open an issue on [GitHub](https://github.com/ulasdilek/psychopy-pyomotion/issues)
with your PsychoPy version, operating system, the error message from the
Runner, and if possible the MoCap file.
