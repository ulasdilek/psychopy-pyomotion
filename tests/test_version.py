"""The version is defined once, in pyproject.toml (FR-273)."""

import re
from importlib.metadata import version
from pathlib import Path

import pytest

import psychopy_pyomotion

PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"


def test_version_comes_from_metadata():
    tomllib = pytest.importorskip("tomllib")  # Python 3.11+
    declared = tomllib.loads(PYPROJECT.read_text())["project"]["version"]
    assert psychopy_pyomotion.__version__ == version("psychopy-pyomotion") == declared


def test_semantic_version():
    assert re.fullmatch(r"\d+\.\d+\.\d+((a|b|rc)\d+)?", psychopy_pyomotion.__version__)
