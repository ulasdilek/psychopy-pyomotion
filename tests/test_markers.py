"""Tests for marker selection by name and/or 0-based index."""

from __future__ import annotations

import pytest

from psychopy_pyomotion.utils.markers import resolve_selection

NAMES = ["Head", "LHand", "RHand", "3"]


@pytest.mark.parametrize("text,expected", [
    ("Head, RHand", [0, 2]),          # names, in the order given
    ("2, 0", [2, 0]),                 # indices, from 0
    ("LHand, 0", [1, 0]),             # mixed
    ("Head, 0, Head", [0]),           # repeats dropped
    ("3", [3]),                       # a name wins over the index 3
    (" Head ,, RHand ", [0, 2]),      # spaces and empty items ignored
])
def test_resolve(text, expected):
    assert resolve_selection(text, NAMES) == expected


@pytest.mark.parametrize("text", ["Tail", "4", "-1"])
def test_unknown_items_raise_with_index_list(text):
    with pytest.raises(ValueError) as exc:
        resolve_selection(text, NAMES)
    message = str(exc.value)
    assert f"['{text}']" in message
    assert "0: Head, 1: LHand, 2: RHand, 3: 3" in message
