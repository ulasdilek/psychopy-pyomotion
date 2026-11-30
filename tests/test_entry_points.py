"""Every entry point loads once PsychoPy activates plugins (FR-279).

Adapted from the plugin template's tests/test_entry_points.py: this is the path
PsychoPy's Plugin Manager uses, so a failure here means the component wouldn't
appear in Builder.
"""

import importlib
import importlib.metadata

import pytest

pytest.importorskip("psychopy.plugins")

# the template imports PluginStub from psychopy.tools.pkgtools; since 2025.2 at
# least it lives in psychopy.plugins
from psychopy.plugins import PluginStub, activatePlugins  # noqa: E402


def test_entry_points():
    activatePlugins()
    eps = list(importlib.metadata.distribution("psychopy-pyomotion").entry_points)
    assert eps, "no entry points registered (reinstall with pip install -e .)"
    for ep in eps:
        mod = importlib.import_module(ep.group)
        cls = getattr(mod, ep.name)
        if isinstance(cls, type):
            assert not issubclass(cls, PluginStub)
        assert cls is ep.load()
