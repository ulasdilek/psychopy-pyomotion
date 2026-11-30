# Sample data

One walking trial in each supported format, for trying the component and for the tests.

| File | Format | Contents |
|------|--------|----------|
| `07_11.c3d` | C3D | CMU subject 7, trial 11 (walk): 41 markers, 315 frames at 120 Hz, mm, Z up |
| `07_11.trc` | TRC | The same positions, Y up (as PyoMotion reads the C3D), mm |
| `07_11.txt` | BioMotion toolbox data3d | The same positions; the format has no marker names (`J1` … `J41`), units or frame rate (mm and 120 Hz are assumed) |
| `07_11.bvh` | BVH | The same trial as a 31-joint skeleton, 316 frames at 120 Hz, from Bruce Hahne's 2010 BVH conversion of the CMU database (unchanged; mirror: github.com/meshula/cmu-mocap, `data/007/07_11.bvh`) |

Marker indices are the same in the C3D, TRC and data3d files, so a *Marker selection* by index works with each. The BVH file has joints instead of markers (`Hips`, `LeftUpLeg`, …), and two things differ:

- **Units:** the conversion keeps CMU's skeleton unit, 1/0.45 inch (about 5.64 cm), but BVH files don't state units and PyoMotion assumes cm, so the figure is read as about 0.23 m tall. With *Auto scale* on (the default) this doesn't matter; with it off, take it into account in *Scale*.
- **Direction:** the figure walks along the depth axis (towards the viewer). Set *Rotation* to `(0, 0, 90)` to see it from the side, like the other files. The TRC and data3d files were converted from the C3D with PyoMotion's own reader and `write_trc`, rounded to 0.01 mm.

Data: [CMU Graphics Lab Motion Capture Database](http://mocap.cs.cmu.edu) (subject 7, trial 11). Free to use; please credit the database. CMU places no restrictions on the data, and the BVH conversion adds none.
