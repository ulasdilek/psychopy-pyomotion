# Extending PyoMotion

## A parser for another file format

A parser reads one file format into a
{class}`~psychopy_pyomotion.parsers.import_settings.RawData`: the positions as
the file stores them, plus whatever the file states about units, vertical axis
and frame rate. PyoMotion does the rest (unit conversion, axis swap, the import
settings, notes in the dialog).

```python
import numpy as np

from psychopy_pyomotion.parsers import register_parser
from psychopy_pyomotion.parsers.base_parser import BaseMoCapParser
from psychopy_pyomotion.parsers.import_settings import RawData


class MyFormatParser(BaseMoCapParser):
    supported_extensions = ["myf"]      # lower case, without the dot
    format_name = "My format"

    def read(self, filepath) -> RawData:
        # ... read the file ...
        positions = np.zeros((n_frames, n_markers, 3))   # NaN = missing sample
        return RawData(
            format="My format",
            positions=positions,          # as stored, in the file's units/axes
            marker_names=names,
            frame_rate=120.0,             # None if the file doesn't say
            units="mm",                   # None if the file doesn't say
            vertical_axis="Z",            # None if the file doesn't say
            default_units="mm",           # used when the file doesn't say
            default_axis="Y",
        )


register_parser(MyFormatParser())
```

Guidelines, as the built-in parsers follow them:

- Raise `ValueError` with a message that names the file and, where possible,
  the line and what was expected; the dialog and the experiment show it to the
  user.
- Return `NaN` for missing samples rather than zeros.
- Keep the parser free of PsychoPy and wx imports, so it can be tested alone.
- Write the test data in the test itself (see the TRC writer
  {func}`~psychopy_pyomotion.parsers.trc_parser.write_trc` and the C3D fixture
  in `tests/conftest.py`).

**Using it in an experiment.** The registry lives in the experiment's Python
process, so register the parser before the component loads its files: in a
Code component placed **above** the Biological Motion component, in its
*Begin Experiment* tab. The dialog's browse button and checks only know the
built-in formats; to add a format permanently, contribute the parser (see
{doc}`contributing`).

## Using the runtime elsewhere

{class}`~psychopy_pyomotion.runtime.PyoMotionStim` is an ordinary class that
needs only a PsychoPy window (and only to draw): see {doc}`../user-guide/code`.
Two hooks exist for tools built on it:

- `parser=`: a callable `(path, settings) -> MoCapData` used instead of the
  registry, for example a caching reader (the dialog preview uses one).
- `verbose=False`: silence log messages (errors are still raised).

Geometry without drawing: `load()`, `begin_routine()`, `seek(frame)` and
`get_frame_positions_2d()` work with any object that has the window's `size`,
`units` and `useRetina` attributes, which is how the tests and the
documentation figures run without a screen.
