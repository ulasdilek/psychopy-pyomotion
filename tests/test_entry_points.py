"""Every entry point loads once PsychoPy activates plugins (FR-279).

Adapted from the plugin template's tests/test_entry_points.py: this is the path
PsychoPy's Plugin Manager uses, so a failure here means the component wouldn't
appear in Builder.
"""

import importlib
import importlib.metadata

import pytest

pytest.importorskip("psychopy.plugins")

from psychopy.plugins import activatePlugins  # noqa: E402

try:  # PsychoPy 2025.2 and later
    from psychopy.plugins import PluginStub  # noqa: E402
except ImportError:  # older releases (and the plugin template)
    try:
        from psychopy.tools.pkgtools import PluginStub  # noqa: E402
    except ImportError:  # PsychoPy without plugin stubs
        PluginStub = None


def test_entry_points():
    activatePlugins()
    eps = list(importlib.metadata.distribution("psychopy-pyomotion").entry_points)
    assert eps, "no entry points registered (reinstall with pip install -e .)"
    for ep in eps:
        mod = importlib.import_module(ep.group)
        cls = getattr(mod, ep.name)
        if isinstance(cls, type) and PluginStub is not None:
            assert not issubclass(cls, PluginStub)
        assert cls is ep.load()
