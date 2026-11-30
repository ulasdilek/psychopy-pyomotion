"""Validation rules for the component's dialog fields (FR-16, FR-32).

Pure Python (no wx, no PsychoPy) so the rules can be unit-tested and shared
between the Builder dialog controls and the runtime.  Each ``validate_*``
function returns an error message, or ``None`` when the value is fine or
cannot be checked statically (e.g. it is code, such as ``$trial_file``).
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from psychopy_pyomotion.parsers import REMOVED_FORMATS, supported_extensions

COLOR_RANGE = (-1.0, 1.0)


def _is_code(value: str) -> bool:
    return value.strip().startswith("$")


# ── MoCap file ────────────────────────────────────────────────────────────────

def validate_mocap_path(value, root_dir: str | Path | None = None) -> str | None:
    """Check the MoCap file field: required, supported extension, exists.

    Relative paths are resolved against *root_dir* (the experiment folder).
    """
    value = str(value).strip()
    if value in ("", "None"):
        return "A MoCap data file is required."
    if _is_code(value):
        return None  # evaluated at run time
    path = Path(value)
    exts = supported_extensions()
    ext = path.suffix.lower().lstrip(".")
    if ext not in exts:
        if ext in REMOVED_FORMATS:
            return (f".{ext} files aren't supported (too many layouts); export the "
                    "marker positions as TRC (.trc) or C3D.")
        shown = f".{ext}" if ext else "no extension"
        return (
            f"Unsupported MoCap format ({shown}). Supported: "
            + ", ".join(f".{e}" for e in exts)
        )
    if not path.is_absolute() and root_dir is not None:
        path = Path(root_dir) / path
    if not path.is_file():
        return f"No file named {value}"
    return None


# ── Literal helpers ───────────────────────────────────────────────────────────

def _literal(value):
    """Parse a dialog value as a Python literal.

    Returns ``(True, parsed)``, or ``(False, None)`` when it is empty, code
    (``$...``) or a variable/expression, i.e. cannot be checked until run time.
    """
    text = str(value).strip()
    if text in ("", "None") or _is_code(text):
        return False, None
    try:
        return True, ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return False, None


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def validate_number(
    value,
    label: str,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
    min_exclusive: bool = False,
    integer: bool = False,
    required: bool = False,
) -> str | None:
    """Check a single numeric field.  Variables and code pass (run-time check)."""
    text = str(value).strip()
    if text in ("", "None"):
        return f"{label} is required." if required else None
    ok, parsed = _literal(value)
    if not ok:
        return None
    if not _is_number(parsed):
        return f"{label} must be a number."
    if integer and (isinstance(parsed, float) and not parsed.is_integer()):
        return f"{label} must be a whole number."
    if minimum is not None:
        too_low = parsed <= minimum if min_exclusive else parsed < minimum
        if too_low:
            if maximum is not None:
                return f"{label} must be between {minimum:g} and {maximum:g}."
            return f"{label} must be {'greater than' if min_exclusive else 'at least'} {minimum:g}."
    if maximum is not None and parsed > maximum:
        if minimum is not None:
            return f"{label} must be between {minimum:g} and {maximum:g}."
        return f"{label} must be at most {maximum:g}."
    return None


def validate_vector(value, label: str, lengths=(3,)) -> str | None:
    """Check a list/tuple field such as ``(0, 0, 0)``."""
    ok, parsed = _literal(value)
    if not ok:
        if str(value).strip() in ("", "None"):
            return f"{label} is required."
        return None
    if _is_number(parsed):
        parsed = [parsed]
    if not isinstance(parsed, (list, tuple)) or not all(_is_number(v) for v in parsed):
        return f"{label} must be numbers, e.g. (0, 0, 0)."
    if len(parsed) not in lengths:
        want = " or ".join(str(n) for n in lengths)
        return f"{label} needs {want} value(s), e.g. (0, 0, 0); got {len(parsed)}."
    return None


# ── Scale ─────────────────────────────────────────────────────────────────────

def validate_scale(value, auto: bool = False) -> str | None:
    """Scale: one number or three numbers (any sign: negative values mirror).

    Required when Auto scale is off; when it is on the field is a multiplier
    and may be empty (= 1).
    """
    if str(value).strip() in ("", "None"):
        return None if auto else "Scale is required when Auto scale is off."
    ok, parsed = _literal(value)
    if not ok:
        return None  # a variable or expression: can only be checked at run time
    if _is_number(parsed):
        parsed = [parsed]
    if not isinstance(parsed, (list, tuple)) or not all(_is_number(v) for v in parsed):
        return "Scale must be a number or [x, y, z]."
    if len(parsed) not in (1, 3):
        return "Scale needs one value or three values [x, y, z]."
    return None


# ── Frame range, anchor, marker selection ─────────────────────────────────────

def validate_frame_start(value) -> str | None:
    return validate_number(value, "First frame", minimum=0, integer=True)


def validate_frame_stop(value, start=None) -> str | None:
    """Stop frame: empty (= to the end) or a whole number above the first frame."""
    error = validate_number(value, "Stop frame", minimum=1, integer=True)
    if error or str(value).strip() in ("", "None"):
        return error
    ok_stop, stop = _literal(value)
    ok_start, first = _literal(start if start is not None else "0")
    if ok_stop and ok_start and _is_number(stop) and _is_number(first) and stop <= first:
        return "Stop frame must be greater than First frame."
    return None


def validate_marker_selection(value) -> str | None:
    """Marker selection: comma-separated names and/or 0-based indices.

    Whether a name or index exists in the file is checked at Begin Experiment;
    here only typos that can never be valid are caught.
    """
    text = str(value).strip()
    if not text or _is_code(text):
        return None
    items = [part.strip() for part in text.split(",")]
    if any(not item for item in items):
        return "Marker selection has an empty entry (check for a stray comma)."
    negative = [i for i in items if re.fullmatch(r"-\d+", i)]
    if negative:
        return (
            f"Marker index {negative[0]} is negative; indices start at 0 "
            "(or use the marker's name)."
        )
    return None


def validate_scramble_area(value) -> str | None:
    """Scramble area: empty, or [width, height] / [width, height, depth] >= 0."""
    ok, parsed = _literal(value)
    if not ok:
        return None
    if _is_number(parsed):
        parsed = [parsed]
    if not isinstance(parsed, (list, tuple)) or not all(_is_number(v) for v in parsed):
        return "Scramble area must be numbers: [width, height] or [width, height, depth]."
    if len(parsed) not in (2, 3):
        return "Scramble area needs [width, height] or [width, height, depth]."
    if any(v < 0 for v in parsed):
        return "Scramble area sizes can't be negative."
    return None


# Rules for the single-line numeric fields, keyed by parameter name.  Each is
# ``rule(value, get)``; ``get(name)`` returns another field's current value.
# Colour of notes that still allow OK, in the dialog and the preview panel
WARNING_RGB = (200, 120, 0)


def is_true(value) -> bool:
    """A True / False setting that is literally True."""
    return str(value).strip().lstrip("$").lower() in ("true", "1", "1.0")


def is_off(value) -> bool:
    """A True / False setting that is literally False (not a variable)."""
    return str(value).strip().lstrip("$").lower() in ("false", "0", "0.0", "", "none")


def no_dollar(value, label: str) -> str | None:
    """Number fields are code already (Builder shows a $ next to them) and
    PsychoPy writes their value into the script as it is, so a leading ``$``
    would be a syntax error in the generated experiment."""
    text = str(value).strip()
    if text.startswith("$"):
        return (f"{label} is code already (see the $ next to it): type "
                f"{text[1:].strip() or 'the value'} without the $.")
    return None


def _number_field(label: str, **kwargs):
    """Rule for a Builder 'num' field: no leading $, then the number checks."""
    return lambda v, get: no_dollar(v, label) or validate_number(v, label, **kwargs)


FIELD_RULES = {
    "frameStart": lambda v, get: validate_frame_start(v),
    "frameStop": lambda v, get: validate_frame_stop(v, get("frameStart")),
    "scale": lambda v, get: validate_scale(v, auto=auto_scale_on(get("autoScale"))),
    "autoScaleFraction": _number_field("Fit height", minimum=0, min_exclusive=True),
    "startingCoord": lambda v, get: validate_vector(v, "Starting coord"),
    "rotationPRY": lambda v, get: validate_vector(v, "Rotation"),
    "markerSelection": lambda v, get: validate_marker_selection(v),
    "opacity": _number_field("Opacity", minimum=0, maximum=1, required=True),
    "markerSize": lambda v, get: validate_number(v, "Marker size", minimum=0, min_exclusive=True),
    "speed": _number_field("Speed", minimum=0, min_exclusive=True, required=True),
    "spatialScramble": _number_field("Spatial scramble", minimum=0, maximum=1, required=True),
    "scrambleArea": lambda v, get: validate_scramble_area(v),
    # not checked while Temporal scramble is False (the field is greyed out then)
    "temporalSegments": lambda v, get: (
        no_dollar(v, "Time segments")
        or validate_number(v, "Time segments", minimum=2, integer=True, required=True)
    ) if not is_off(get("temporalScramble")) else None,
    "frameRate": lambda v, get: validate_number(v, "Frame rate", minimum=0, min_exclusive=True),
    "missingPosition": lambda v, get: validate_vector(v, "Missing position", lengths=(2,)),
    "noiseMarkerCount": _number_field("Noise marker count", minimum=0, integer=True, required=True),
}

# When a field changes, these other fields must be re-checked.
RULE_DEPENDENTS = {
    "frameStart": ["frameStop"],
    "temporalScramble": ["temporalSegments"],
    "perConditionSelection": ["markerSelection"],
    "autoScale": ["scale"],
}


# ── Units (a warning, not an error) ───────────────────────────────────────────

DEGREE_UNITS = ("deg", "degFlat", "degFlatPos")


def units_warning(units, exp_units=None) -> str | None:
    """Warn when the spatial units are (or resolve to) visual degrees.

    *units* is the component's choice; with ``from exp settings`` the
    experiment's units (*exp_units*) are used.  Degrees are allowed but depend
    on the monitor calibration, which the plugin cannot check.
    """
    text = str(units).strip()
    inherited = text in ("", "None", "from exp settings")
    resolved = str(exp_units).strip() if inherited else text
    if resolved not in DEGREE_UNITS:
        return None
    where = f"the experiment settings use {resolved}" if inherited else f"{resolved} is selected"
    return (
        f"Visual degrees ({where}): the figure's size then depends on the "
        "monitor's width and viewing distance in Monitor Center. Check those, "
        "or use cm, pix or height."
    )


def auto_scale_on(value) -> bool:
    """Is Auto scale active?  The field is a choice: ``off`` / ``per file`` /
    ``all files``.  Older experiments stored a checkbox (``True`` / ``False``);
    those map to ``per file`` / ``off``.  Unknown (None) counts as on."""
    if value is None:
        return True
    return str(value).strip().lower() not in ("off", "false", "0", "")


# ── Specific marker colours ───────────────────────────────────────────────────

def parse_marker_color_line(line: str) -> tuple[str, tuple[float, float, float]]:
    """Parse ``MarkerName = R, G, B``; raise ``ValueError`` with a reason."""
    if "=" not in line:
        raise ValueError("expected 'MarkerName = R, G, B'")
    name_part, color_part = line.split("=", 1)
    name = name_part.strip()
    if not name:
        raise ValueError("marker name is missing before '='")
    try:
        rgb = tuple(float(v.strip()) for v in color_part.split(","))
    except ValueError:
        raise ValueError("R, G, B must be numbers") from None
    if len(rgb) != 3:
        raise ValueError(f"expected 3 values (R, G, B), got {len(rgb)}")
    lo, hi = COLOR_RANGE
    if any(not lo <= v <= hi for v in rgb):
        raise ValueError(f"R, G, B must be between {lo:g} and {hi:g}")
    return name, rgb  # type: ignore[return-value]


def marker_color_errors(text) -> list[tuple[int, str]]:
    """Line-level problems in the specific-marker-colour field.

    Returns ``(line_number, message)`` pairs, 1-based; blank lines are fine.
    """
    problems = []
    for number, line in enumerate(str(text).splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            parse_marker_color_line(line)
        except ValueError as exc:
            problems.append((number, str(exc)))
    return problems


def validate_marker_colors(value) -> str | None:
    """Specific marker colour field: every non-blank line must be valid."""
    text = str(value)
    if _is_code(text):
        return None
    problems = marker_color_errors(text)
    if not problems:
        return None
    return "\n".join(f"Specific marker color, line {n}: {msg}" for n, msg in problems)
