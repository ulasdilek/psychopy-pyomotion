"""PyoMotion – A PsychoPy Builder plugin for biological motion stimuli from MoCap data."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("psychopy-pyomotion")  # defined once, in pyproject.toml
except PackageNotFoundError:  # running from a source tree that isn't installed
    __version__ = "0+unknown"
