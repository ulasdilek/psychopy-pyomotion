"""The built wheel holds only the plugin package and installs cleanly (TR-210, FR-270).

The wheel is built from a copy of the files git would commit (tracked plus
untracked, not ignored), with setuptools' backend and no network access, so
nothing from the developer's machine (egg-info, build/, caches) can leak in.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import venv
import zipfile
from importlib.metadata import version
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = "psychopy_pyomotion"
DIST_INFO = f"{PACKAGE}-{version('psychopy-pyomotion')}.dist-info"
PACKAGE_SUFFIXES = {".py", ".png", ".trc"}
DIST_INFO_FILES = {"METADATA", "WHEEL", "RECORD", "entry_points.txt", "top_level.txt"}


def _source_files() -> list[str]:
    if shutil.which("git") is None or not (ROOT / ".git").exists():
        pytest.skip("needs a git checkout")
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=ROOT, capture_output=True, check=True,
    ).stdout.decode()
    return [f for f in out.split("\0") if f and (ROOT / f).is_file()]


@pytest.fixture(scope="session")
def source_files() -> list[str]:
    return _source_files()


@pytest.fixture(scope="session")
def wheel(tmp_path_factory, source_files) -> Path:
    # the build uses this environment's setuptools (no network); PsychoPy
    # 2025.2 pins setuptools 70.3, which can't read the licence fields
    setuptools = pytest.importorskip("setuptools")
    if int(setuptools.__version__.split(".")[0]) < 77:
        pytest.skip(f"needs setuptools>=77 to build the wheel (have {setuptools.__version__})")
    src = tmp_path_factory.mktemp("src")
    for f in source_files:
        (src / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / f, src / f)
    out = tmp_path_factory.mktemp("dist")
    code = ("import sys, setuptools.build_meta as b; "
            "print(b.build_wheel(sys.argv[1]))")
    subprocess.run([sys.executable, "-c", code, str(out)], cwd=src,
                   check=True, capture_output=True)
    (whl,) = out.glob("*.whl")
    return whl


def test_wheel_contains_only_the_package(wheel, source_files):
    names = set(zipfile.ZipFile(wheel).namelist())
    expected = {f for f in source_files
                if f.startswith(PACKAGE + "/") and Path(f).suffix in PACKAGE_SUFFIXES}
    expected |= {f"{DIST_INFO}/{n}" for n in DIST_INFO_FILES}
    expected |= {f"{DIST_INFO}/licenses/LICENSE"} if (ROOT / "LICENSE").exists() else set()
    assert names == expected


def test_wheel_has_icons_and_placeholder(wheel):
    names = set(zipfile.ZipFile(wheel).namelist())
    comp = f"{PACKAGE}/components/PyoMotion"
    for theme in ("light", "dark", "classic"):
        assert f"{comp}/{theme}/PyoMotion.png" in names
        assert f"{comp}/{theme}/PyoMotion@2x.png" in names
    assert f"{PACKAGE}/assets/placeholder_walker.trc" in names


def test_wheel_metadata(wheel):
    zf = zipfile.ZipFile(wheel)
    meta = zf.read(f"{DIST_INFO}/METADATA").decode()
    assert "Name: psychopy-pyomotion" in meta
    # complete metadata (FR-274)
    assert "License-Expression: MIT" in meta
    assert "Author-email: ulasdilek <ulas.dilek@bilkent.edu.tr>" in meta
    assert "Requires-Python: >=3.10" in meta
    for kw in ("psychopy", "plugin", "motion capture", "biological motion", "point-light"):
        assert kw in meta.split("Keywords: ", 1)[1].splitlines()[0]
    for url in ("homepage", "repository", "issues", "changelog"):
        assert f"Project-URL: {url}, https://github.com/ulasdilek/psychopy-pyomotion" in meta
    assert "Project-URL: documentation, https://ulasdilek.github.io/psychopy-pyomotion/" in meta
    assert "Description-Content-Type: text/markdown" in meta
    # PsychoPy is never a required dependency (the plugin installs into it)
    requires = [line for line in meta.splitlines() if line.startswith("Requires-Dist:")]
    assert not [r for r in requires if "psychopy" in r and "extra ==" not in r]
    eps = zf.read(f"{DIST_INFO}/entry_points.txt").decode()
    assert "[psychopy.experiment.components]" in eps
    assert ("BiologicalMotionComponent = "
            "psychopy_pyomotion.components.PyoMotion:BiologicalMotionComponent") in eps


def test_wheel_installs_into_fresh_venv(wheel, tmp_path):
    """Install without dependencies or network; check what an installed copy sees."""
    env = tmp_path / "venv"
    venv.create(env, with_pip=False, system_site_packages=False)
    py = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    subprocess.run([sys.executable, "-m", "pip", "--python", str(py), "install",
                    "--quiet", "--no-deps", "--no-index", str(wheel)],
                   check=True, capture_output=True)
    check = (
        "import importlib.metadata as m, importlib.resources as r, sys\n"
        "d = m.distribution('psychopy-pyomotion')\n"
        "eps = [(e.group, e.name, e.value) for e in d.entry_points]\n"
        "assert eps == [('psychopy.experiment.components', 'BiologicalMotionComponent',"
        " 'psychopy_pyomotion.components.PyoMotion:BiologicalMotionComponent')], eps\n"
        "pkg = r.files('psychopy_pyomotion')\n"
        "assert (pkg / 'assets' / 'placeholder_walker.trc').is_file()\n"
        "assert (pkg / 'components' / 'PyoMotion' / 'light' / 'PyoMotion.png').is_file()\n"
        "print(d.version)\n"
    )
    # run outside the repository so the source tree can't shadow the install
    out = subprocess.run([str(py), "-I", "-c", check], cwd=tmp_path,
                         check=True, capture_output=True, text=True).stdout
    assert out.strip() == version("psychopy-pyomotion")
