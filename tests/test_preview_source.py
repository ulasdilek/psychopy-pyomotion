"""Which MoCap data the preview shows (V2 SRS AD-13, TR-100)."""

from __future__ import annotations

from pathlib import Path

from psychopy_pyomotion.parsers import parse_file
from psychopy_pyomotion.preview.source import (
    FILE, NONE, PLACEHOLDER, PLACEHOLDER_PATH, choose_source, condition_loop,
    condition_values, nearest_allowed, row_files, row_for_file,
)

ROOT = Path("/exp")
ROWS = [{"f": "a.c3d"}, {"f": "b.c3d"}, {"f": "a.c3d"}]


def test_constant_file_resolved_against_experiment_folder():
    src = choose_source("stim/walk.c3d", "constant", None, ROOT)
    assert (src.kind, src.path) == (FILE, str(ROOT / "stim/walk.c3d"))
    assert src.files == [src.path]


def test_constant_code_literal():
    assert choose_source("$'walk.c3d'", "constant", None, ROOT).path == str(ROOT / "walk.c3d")
    assert choose_source("$name", "constant", None, ROOT).kind == PLACEHOLDER


def test_column_with_one_distinct_file():
    src = choose_source("$f", "set every repeat", [{"f": "a.c3d"}, {"f": "a.c3d"}], ROOT)
    assert (src.kind, src.path, src.column) == (FILE, str(ROOT / "a.c3d"), "f")


def test_column_with_several_files():
    a, b = str(ROOT / "a.c3d"), str(ROOT / "b.c3d")
    src = choose_source("$f", "set every repeat", ROWS, ROOT)
    assert (src.kind, src.path, src.files) == (FILE, a, [a, b])
    assert choose_source("$f", "set every repeat", ROWS, ROOT, selected=b).path == b
    assert choose_source("$f", "set every repeat", ROWS, ROOT, selected="gone").path == a


def test_first_existing_file_is_shown_by_default(tmp_path):
    (tmp_path / "b.c3d").write_bytes(b"")
    src = choose_source("$f", "set every repeat", ROWS, tmp_path)
    assert src.path == str(tmp_path / "b.c3d")


def test_condition_rows_and_values():
    outer = [{"gain": 1}, {"gain": 2}]
    inner = [{"f": "a.c3d", "v": 1}, {"f": "b.c3d", "v": 2}, {"f": "b.c3d", "v": 3}]
    assert condition_loop([outer, inner], "f") == 1
    assert condition_loop([inner, outer], "f") == 0      # the Loop naming the files
    assert condition_loop([inner, outer]) == 1           # else the innermost
    assert condition_loop([[], []], "f") is None
    assert condition_values([outer, inner], 1, 2) == {"gain": 1, "f": "b.c3d", "v": 3}
    assert condition_values([], None, 0) == {}
    assert row_files(inner + [{}], "f", ROOT)[2:] == [str(ROOT / "b.c3d"), None]


def test_row_follows_the_file():
    files = ["a", "b", "a", "b", "c"]
    assert row_for_file(files, 3, "b") == 3              # already uses it: stays
    assert row_for_file(files, 3, "a") == 0              # else the first that does
    assert row_for_file(files, 3, "missing") == 3


def test_selector_steps_through_allowed_rows():
    allowed = [1, 4, 7]
    assert nearest_allowed(allowed, 2, 1) == 4           # up arrow
    assert nearest_allowed(allowed, 3, 4) == 1           # down arrow
    assert nearest_allowed(allowed, 8, 7) == 7           # at the end
    assert nearest_allowed(allowed, 0, 1) == 1
    assert nearest_allowed(allowed, 7, 1) == 7           # typed
    assert nearest_allowed([], 3, 2) == 2


def test_expression_missing_column_and_no_loop():
    assert choose_source("$'dir/' + f", "set every repeat", ROWS, ROOT).kind == PLACEHOLDER
    missing = choose_source("$g", "set every repeat", ROWS, ROOT)
    assert missing.kind == PLACEHOLDER and "'g'" in missing.note
    assert "no Loop" in choose_source("$f", "set every repeat", None, ROOT).note


def test_empty():
    assert choose_source("", "constant", None, ROOT).kind == NONE


def test_placeholder_asset():
    data = parse_file(PLACEHOLDER_PATH)
    assert data.n_markers == 14 and data.frame_rate == 120.0
    assert 100 < data.n_frames < 150                  # one gait cycle
    assert "liu:RSHO" in data.marker_names
    height = data.frames[0, :, 1].max() - data.frames[0, :, 1].min()
    assert 1.2 < height < 2.0                         # metres, Y-up
