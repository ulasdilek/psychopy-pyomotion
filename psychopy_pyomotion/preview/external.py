"""Exact preview in a real PsychoPy window, in a separate process (V2 SRS FR-150).

The dialog's preview is drawn with wx (AD-11).  For an exact check, the panel
can start this module in a new Python process, like Builder's Runner does for
experiments: it opens a PsychoPy window with the experiment's window settings
and draws the stimulus with the experiment's own code (``PyoMotionStim.draw``).
A failure there can't affect Builder.

Keys in the window: Space play / pause, R restart, N new random draw,
Escape (or closing the window) quits.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

LAUNCHER = (
    "import sys\n"
    "import psychopy  # first, so a standalone PsychoPy finds its plugins\n"
    "from psychopy_pyomotion.preview.external import main\n"
    "main(sys.argv[1])\n"
)


def _jsonable(value):
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if hasattr(value, "tolist"):
        return value.tolist()
    return value


def write_spec(folder, *, mocap_path, kwargs, window, screen=0, seed=1, frame=0) -> Path:
    """Everything the external process needs, as JSON."""
    spec = {
        "mocap_path": str(mocap_path),
        "kwargs": _jsonable(kwargs),
        "window": {"size": list(window.size), "fullscreen": bool(window.fullscreen),
                   "screen": int(screen), "units": window.units,
                   "color255": list(window.color255), "monitor": window.monitor_name},
        "seed": int(seed),
        "frame": int(frame),
    }
    path = Path(folder) / "pyomotion_preview.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path


def launch(cwd=None, **spec) -> subprocess.Popen:
    """Start the external preview; returns the process (terminate it to close)."""
    folder = Path(tempfile.mkdtemp(prefix="pyomotion-preview-"))
    spec_path = write_spec(folder, **spec)
    script = folder / "launch_preview.py"
    script.write_text(LAUNCHER, encoding="utf-8")
    return subprocess.Popen([sys.executable, str(script), str(spec_path)],
                            cwd=str(cwd) if cwd else None)


def _remove_launch_folder(folder: Path) -> None:
    """Delete the temporary folder made by :func:`launch` (spec and launcher
    script are read by now); only a folder it created."""
    if folder.name.startswith("pyomotion-preview-") and folder.parent == Path(tempfile.gettempdir()):
        shutil.rmtree(folder, ignore_errors=True)


def main(spec_path) -> None:  # pragma: no cover - runs in its own process with a window
    from psychopy import core, event, visual

    from psychopy_pyomotion.runtime import PyoMotionStim

    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    _remove_launch_folder(Path(spec_path).parent)
    w = spec["window"]
    win = visual.Window(size=w["size"], fullscr=w["fullscreen"], screen=w["screen"],
                        units=w["units"], color=w["color255"], colorSpace="rgb255",
                        monitor=w["monitor"] or "testMonitor", allowGUI=True,
                        winType="pyglet")
    stim = PyoMotionStim(win, name="preview", mocap_path=spec["mocap_path"],
                         verbose=False, **spec["kwargs"])
    seed = spec["seed"]
    stim.load(seed=seed)
    stim.begin_routine()
    stim.seek(spec["frame"])
    hint = visual.TextStim(win, "PyoMotion preview · Space play/pause · R restart · "
                           "N new random draw · Esc close",
                           units="norm", pos=(0, -0.95), height=0.04, color="grey")
    clock = core.Clock()
    playing = False
    while True:
        keys = event.getKeys()
        if "escape" in keys or getattr(win, "_closed", False):
            break
        if "space" in keys:
            playing = not playing
            stim._last_t = None
        if "r" in keys:
            stim.begin_routine()
            stim.seek(0)
        if "n" in keys:
            seed += 1
            stim.load(seed=seed)
            stim.begin_routine()
        if playing:
            stim.update(clock.getTime())
            if stim.is_finished:
                playing = False
        stim.draw()
        hint.draw()
        win.flip()
    win.close()
    core.quit()


if __name__ == "__main__":  # pragma: no cover
    main(sys.argv[1])
