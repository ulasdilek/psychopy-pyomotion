"""Tests for the pure helpers that trace a per-trial file back to a column."""

from __future__ import annotations

import pytest

from psychopy_pyomotion.conditions import column_values, variable_name


@pytest.mark.parametrize("code,expected", [
    ("$trial_file", "trial_file"),
    ("  $ trial_file ", "trial_file"),
    ("trial_file", None),
    ("$'dir/' + trial_file", None),
    ("", None),
])
def test_variable_name(code, expected):
    assert variable_name(code) == expected


def test_column_values_distinct_in_order():
    rows = [{"f": "b"}, {"f": "a"}, {"f": "b"}, {"f": " c "}]
    assert column_values(rows, "f") == ["b", "a", "c"]


def test_column_values_skips_missing_and_empty():
    rows = [{"f": ""}, {"f": None}, {"f": float("nan")}, {"g": "x"}, {"f": "ok"}]
    assert column_values(rows, "f") == ["ok"]


def test_column_values_no_rows():
    assert column_values([], "f") == []
