"""Tests for the dialog validation rules (FR-16, FR-32). No PsychoPy needed."""

from __future__ import annotations

from pathlib import Path

import pytest

from psychopy_pyomotion.validation import (
    FIELD_RULES,
    RULE_DEPENDENTS,
    auto_scale_on,
    marker_color_errors,
    parse_marker_color_line,
    units_warning,
    validate_frame_start,
    validate_frame_stop,
    validate_marker_colors,
    validate_marker_selection,
    validate_mocap_path,
    validate_number,
    validate_scale,
    validate_scramble_area,
    validate_vector,
)

SAMPLE = Path(__file__).resolve().parent.parent / "sample_data" / "07_11.c3d"


class TestMocapPath:
    def test_empty_is_required(self):
        assert "required" in validate_mocap_path("")
        assert "required" in validate_mocap_path("  ")

    def test_existing_supported_file_ok(self):
        assert validate_mocap_path(str(SAMPLE)) is None

    def test_relative_to_root_dir(self):
        assert validate_mocap_path("sample_data/07_11.c3d", SAMPLE.parent.parent) is None
        assert "No file named" in validate_mocap_path("sample_data/07_11.c3d", "/nonexistent")

    def test_missing_file(self):
        assert "No file named" in validate_mocap_path("/nope/walk.c3d")

    def test_unsupported_extension(self, tmp_path):
        f = tmp_path / "walk.xyz"
        f.write_text("x")
        msg = validate_mocap_path(str(f))
        assert "Unsupported" in msg and ".c3d" in msg

    def test_no_extension(self, tmp_path):
        f = tmp_path / "walk"
        f.write_text("x")
        assert "no extension" in validate_mocap_path(str(f))

    def test_extension_case_insensitive(self, tmp_path):
        f = tmp_path / "WALK.C3D"
        f.write_text("x")
        assert validate_mocap_path(str(f)) is None

    def test_code_is_not_checked(self):
        assert validate_mocap_path("$trial_file") is None


class TestScale:
    # any sign is fine: negative values mirror
    @pytest.mark.parametrize("value", ["0.25", "[1, 2, 3]", "$my_scale", "my_scale",
                                       "-1", "[1, -1, 1]", "0"])
    def test_ok(self, value):
        assert validate_scale(value) is None

    def test_wrong_length(self):
        assert "one value or three" in validate_scale("[1, 2]")

    @pytest.mark.parametrize("value", ["'a'", "True"])
    def test_not_numbers(self, value):
        assert "number" in validate_scale(value)

    def test_required_only_when_auto_scale_is_off(self):
        assert "required" in validate_scale("", auto=False)
        assert validate_scale("", auto=True) is None    # multiplier, empty = 1

    @pytest.mark.parametrize("value,on", [
        ("all files", True), ("per file", True), ("off", False),
        (True, True), (False, False),                   # older checkbox
        (None, True),
    ])
    def test_auto_scale_on(self, value, on):
        assert auto_scale_on(value) is on


class TestNumbers:
    def test_ranges(self):
        assert validate_number("0.5", "X", minimum=0, maximum=1) is None
        assert "between 0 and 1" in validate_number("1.5", "X", minimum=0, maximum=1)
        assert "greater than 0" in validate_number("0", "X", minimum=0, min_exclusive=True)
        assert "at least 0" in validate_number("-1", "X", minimum=0)

    def test_integer_and_type(self):
        assert "whole number" in validate_number("2.5", "X", integer=True)
        assert validate_number("3", "X", integer=True) is None
        assert "must be a number" in validate_number("'a'", "X")

    def test_empty_and_code(self):
        assert validate_number("", "X") is None
        assert "required" in validate_number("", "X", required=True)
        assert validate_number("$speed", "X", minimum=0, min_exclusive=True) is None
        assert validate_number("speed", "X", minimum=0, min_exclusive=True) is None

    def test_vector(self):
        assert validate_vector("(0, 0, 0)", "Pos") is None
        assert "needs 3" in validate_vector("(0, 0)", "Pos")
        assert "must be numbers" in validate_vector("('a', 0, 0)", "Pos")
        assert "required" in validate_vector("", "Pos")
        assert validate_vector("$pos", "Pos") is None

    def test_frame_range(self):
        assert validate_frame_start("0") is None
        assert "at least 0" in validate_frame_start("-1")
        assert validate_frame_stop("", "10") is None                  # to the end
        assert validate_frame_stop("20", "10") is None
        assert "greater than First frame" in validate_frame_stop("10", "10")
        assert validate_frame_stop("10", "$start") is None             # can't tell yet

    def test_marker_selection(self):
        assert validate_marker_selection("liu:RSHO, 3, 7") is None
        assert "stray comma" in validate_marker_selection("A,, B")
        assert "negative" in validate_marker_selection("A, -1")

    def test_scramble_area(self):
        assert validate_scramble_area("") is None
        assert validate_scramble_area("[100, 400]") is None
        assert validate_scramble_area("[100, 400, 50]") is None
        assert "[width, height]" in validate_scramble_area("[100]")
        assert "negative" in validate_scramble_area("[100, -1]")


class TestFieldRules:
    def test_rules_cover_the_checked_fields(self):
        assert set(FIELD_RULES) == {
            "frameStart", "frameStop", "scale", "autoScaleFraction", "startingCoord",
            "rotationPRY", "markerSelection", "opacity", "markerSize", "speed",
            "spatialScramble", "scrambleArea", "temporalSegments", "noiseMarkerCount",
            "frameRate", "missingPosition",
        }
        # a dependent field is re-checked when the field it depends on changes
        for source, targets in RULE_DEPENDENTS.items():
            assert all(t in FIELD_RULES for t in targets), source

    def test_rules_read_sibling_fields(self):
        values = {"frameStart": "10", "autoScale": "off"}
        assert FIELD_RULES["frameStop"]("5", values.get) is not None
        assert "required" in FIELD_RULES["scale"]("", values.get)
        values["autoScale"] = "all files"
        assert FIELD_RULES["scale"]("", values.get) is None

    def test_time_segments_only_checked_when_scrambling(self):
        rule = FIELD_RULES["temporalSegments"]
        off, on = {"temporalScramble": "False"}.get, {"temporalScramble": "True"}.get
        assert rule("1", {"temporalScramble": "shuffle_on"}.get)   # may be on
        assert rule("1", off) is None and rule("", off) is None
        assert rule("10", on) is None
        for bad in ("1", "2.5", ""):
            assert "Time segments" in rule(bad, on)

    @pytest.mark.parametrize("field,bad", [
        ("speed", "0"), ("opacity", "2"), ("spatialScramble", "-0.1"),
        ("noiseMarkerCount", "1.5"), ("autoScaleFraction", "0"), ("markerSize", "0"),
    ])
    def test_out_of_range(self, field, bad):
        assert FIELD_RULES[field](bad, lambda name: None) is not None


class TestUnitsWarning:
    @pytest.mark.parametrize("units,exp_units", [
        ("from exp settings", "deg"), ("from exp settings", "degFlatPos"),
    ])
    def test_degrees_from_experiment_warn(self, units, exp_units):
        assert "Monitor Center" in units_warning(units, exp_units)

    @pytest.mark.parametrize("units,exp_units", [
        ("from exp settings", "pix"), ("from exp settings", "height"),
        ("pix", "deg"),                  # the component's own units win
        ("from exp settings", None),
    ])
    def test_other_units_dont(self, units, exp_units):
        assert units_warning(units, exp_units) is None


class TestMarkerColors:
    def test_empty_ok(self):
        assert validate_marker_colors("") is None
        assert validate_marker_colors("\n  \n") is None

    def test_valid_lines(self):
        text = "LKNE = 1, 0, 0\n\nRKNE=-1,0.5,0"
        assert validate_marker_colors(text) is None
        assert parse_marker_color_line("RKNE=-1,0.5,0") == ("RKNE", (-1.0, 0.5, 0.0))

    def test_line_numbers_reported(self):
        text = "LKNE = 1, 0, 0\nbroken line\nRKNE = 1, 2"
        problems = marker_color_errors(text)
        assert [n for n, _ in problems] == [2, 3]
        msg = validate_marker_colors(text)
        assert "line 2" in msg and "line 3" in msg

    @pytest.mark.parametrize("line,reason", [
        ("LKNE 1,0,0", "expected 'MarkerName"),
        (" = 1,0,0", "marker name is missing"),
        ("LKNE = a,b,c", "must be numbers"),
        ("LKNE = 1,0", "expected 3 values"),
        ("LKNE = 2,0,0", "between"),
    ])
    def test_bad_lines(self, line, reason):
        with pytest.raises(ValueError, match=reason):
            parse_marker_color_line(line)

    def test_code_not_checked(self):
        assert validate_marker_colors("$colors") is None


@pytest.mark.parametrize("name", ["walk.csv", "walk.TSV"])
def test_removed_formats_get_a_suggestion(name):
    from psychopy_pyomotion.validation import validate_mocap_path
    assert "TRC" in validate_mocap_path(name)


NUM_FIELDS = ("autoScaleFraction", "opacity", "speed", "spatialScramble",
              "temporalSegments", "noiseMarkerCount")


@pytest.mark.parametrize("field", NUM_FIELDS)
def test_number_fields_refuse_a_dollar(field):
    """Builder's 'num' fields are code already and PsychoPy writes them into
    the script unchanged: '$x' would be a syntax error."""
    from psychopy_pyomotion.validation import FIELD_RULES

    get = {"temporalScramble": "True", "autoScale": "all files"}.get
    message = FIELD_RULES[field]("$scramble", get)
    assert message and "without the $" in message and "scramble" in message
    assert FIELD_RULES[field]("scramble", get) is None      # a variable is fine


def test_number_field_types_match_the_component():
    """The fields refusing '$' are exactly the component's 'num' parameters."""
    experiment = pytest.importorskip("psychopy.experiment")
    from psychopy_pyomotion.components.PyoMotion import BiologicalMotionComponent

    exp = experiment.Experiment()
    exp.addRoutine("trial", experiment.routines.Routine("trial", exp))
    params = BiologicalMotionComponent(exp, "trial").params
    nums = {k for k, p in params.items() if p.valType == "num"}
    assert nums == set(NUM_FIELDS)
