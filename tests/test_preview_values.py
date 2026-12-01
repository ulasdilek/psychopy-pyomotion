"""Preview values and the restricted evaluator (V2 SRS AD-15, TR-101)."""

from __future__ import annotations

import pytest

from psychopy_pyomotion.preview.values import (
    EMPTY, ParamState, Unresolved, evaluate, resolve, value_of,
)

ROW = {"scale_x": -0.25, "x_start": -24.7, "mirror": -1, "n": "3"}


@pytest.mark.parametrize("code,expected", [
    ("0.25", 0.25),
    ("[1, -1, 1]", [1, -1, 1]),
    ("scale_x", -0.25),
    ("[scale_x, 0.25, scale_x]", [-0.25, 0.25, -0.25]),
    ("-x_start", 24.7),
    ("(mirror * 2, 1)", (-2, 1)),
    ("n * 2", 6.0),              # numbers stored as text in a conditions file
    ("2 ** 3", 8),
])
def test_allowed(code, expected):
    assert evaluate(code, ROW) == pytest.approx(expected)


@pytest.mark.parametrize("code", [
    "walk_speed",                # not a conditions column (set in code)
    "__import__('os')",
    "np.pi",
    "abs(-1)",
    "[i for i in range(3)]",
    "'a' + 'b'",
    "2 ** 1000",
    "1 / 0",
    "x if True else 1",
    "(",
])
def test_rejected(code):
    with pytest.raises(Unresolved):
        evaluate(code, ROW)


class TestValueOf:
    def test_code_types_are_code_without_dollar(self):
        assert value_of(ParamState("scale_x", valType="num"), ROW) == -0.25
        assert value_of(ParamState("$scale_x", valType="list"), ROW) == -0.25

    def test_text_types_need_a_dollar(self):
        assert value_of(ParamState("center", valType="str")) == "center"
        assert value_of(ParamState("$x_start", valType="str"), ROW) == -24.7

    def test_colours(self):
        assert value_of(ParamState("white", valType="color")) == "white"
        assert value_of(ParamState("(1, 0, 0)", valType="color")) == (1, 0, 0)

    def test_empty_and_plain_values(self):
        assert value_of(ParamState("", valType="list")) is EMPTY
        assert value_of(ParamState(True, valType="bool")) is True


def test_resolve_reports_defaults_used():
    states = {
        "scale": ParamState("[scale_x, 0.25, scale_x]", "set every repeat", "list"),
        "speed": ParamState("walk_speed", "set every repeat", "num"),
        "opacity": ParamState("t / 2", "set every frame", "num"),
    }
    defaults = {"speed": ParamState("1.0", valType="num"),
                "opacity": ParamState("1", valType="num")}
    values, used = resolve(states, defaults, ROW)
    assert values["scale"] == [-0.25, 0.25, -0.25]
    assert values["speed"] == 1.0 and values["opacity"] == 1
    assert used == ["speed", "opacity"]


@pytest.mark.parametrize("code", [
    "((((9**64)**64)**64)**64)**64",   # every exponent within the limit
    "(2**64)**64 * (2**64)**64",
    "-" * 200_000 + "1",                # nesting deeper than the parser allows
    "(" * 300 + "1" + ")" * 300,
], ids=["nested-powers", "product-of-powers", "deep-unary", "deep-parentheses"])
def test_hostile_values_are_refused_quickly(code):
    """A .psyexp or conditions file can't hang Builder through the preview."""
    import time
    start = time.perf_counter()
    with pytest.raises(Unresolved):
        evaluate(code)
    assert time.perf_counter() - start < 1.0


def test_large_but_reasonable_numbers_still_work():
    assert evaluate("2**64") == 2**64
    assert evaluate("10**6 * 3") == 3_000_000
