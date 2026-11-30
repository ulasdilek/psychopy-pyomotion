"""Preview values (V2 SRS AD-15).

Each parameter gets a concrete value for the preview:

1. a literal (``0.25``, ``[1, -1, 1]``) is used as it is;
2. an expression over conditions columns (``$scale_x``,
   ``[scale_x, 0.25, scale_x]``, ``-x_start``) is evaluated with the preview
   row's values by :func:`evaluate`, which accepts only constants, column
   names, lists/tuples and arithmetic;
3. anything else (Code-component variables, ``t``, function calls ...) falls
   back to the parameter's default and is reported in ``defaults_used``.

The experiment's code is never run.
"""

from __future__ import annotations

import ast
import math
import operator
from dataclasses import dataclass

_BINARY = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod, ast.Pow: operator.pow,
}
_UNARY = {ast.USub: operator.neg, ast.UAdd: operator.pos}
_MAX_POWER = 64
_MAX_INT_BITS = 1024      # bounds nested powers such as ((9**64)**64)**64
_MAX_ITEMS = 1000

# Parameters whose values are text (a ``$`` makes them code); all others are
# code already (Builder's num / list / code value types).
TEXT_TYPES = ("str", "file", "color", "multi")


class Unresolved(Exception):
    """The expression can't be evaluated safely for the preview."""


def evaluate(code: str, names: dict | None = None):
    """Evaluate *code* allowing only constants, *names*, lists/tuples and
    arithmetic.  Raises :class:`Unresolved` for anything else."""
    names = names or {}
    try:
        tree = ast.parse(str(code).strip(), mode="eval")
    except SyntaxError as exc:
        raise Unresolved(f"syntax error: {exc.msg}") from None
    except (RecursionError, MemoryError, ValueError):  # absurd nesting, NUL bytes
        raise Unresolved("expression too complex") from None

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            if node.id in names:
                return names[node.id]
            if node.id in ("True", "False", "None"):
                return {"True": True, "False": False, "None": None}[node.id]
            raise Unresolved(f"'{node.id}' is not a conditions column")
        if isinstance(node, (ast.List, ast.Tuple)):
            if len(node.elts) > _MAX_ITEMS:
                raise Unresolved("too many items")
            items = [ev(e) for e in node.elts]
            return items if isinstance(node, ast.List) else tuple(items)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
            return _UNARY[type(node.op)](_number(ev(node.operand)))
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            left, right = _number(ev(node.left)), _number(ev(node.right))
            if isinstance(node.op, ast.Pow):
                if abs(right) > _MAX_POWER:
                    raise Unresolved("exponent too large")
                if isinstance(left, int) and left.bit_length() * abs(right) > _MAX_INT_BITS:
                    raise Unresolved("number too large")
            try:
                result = _BINARY[type(node.op)](left, right)
            except (ZeroDivisionError, OverflowError, ValueError) as exc:
                raise Unresolved(str(exc)) from None
            if isinstance(result, int) and result.bit_length() > _MAX_INT_BITS:
                raise Unresolved("number too large")
            return result
        raise Unresolved(f"{type(node).__name__} is not allowed in the preview")

    try:
        return ev(tree)
    except RecursionError:
        raise Unresolved("expression too complex") from None


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        # conditions files can hold numbers as text
        try:
            value = float(value)
        except (TypeError, ValueError):
            raise Unresolved(f"{value!r} is not a number") from None
    if isinstance(value, float) and not math.isfinite(value):
        raise Unresolved("not a finite number")
    return value


@dataclass
class ParamState:
    """A parameter as it currently is in the dialog."""

    val: object
    updates: str = "constant"
    valType: str = "str"


EMPTY = object()   # the field is empty (the runtime's default / automatic)


def value_of(state: ParamState, row: dict | None = None):
    """Concrete preview value of one parameter, :data:`EMPTY` for an empty
    field, or :class:`Unresolved`."""
    val = state.val
    if isinstance(val, (bool, int, float, list, tuple)):
        return val
    text = str(val).strip()
    is_code = text.startswith("$")
    code = text[1:].strip() if is_code else text
    if state.valType in TEXT_TYPES and not is_code:
        if state.valType == "color":
            try:          # (1, 1, 1) style colours are literals
                return ast.literal_eval(code)
            except (ValueError, SyntaxError, RecursionError, MemoryError):
                return code   # a colour name or hex string
        return text
    if code in ("", "None"):
        return EMPTY
    return evaluate(code, row or {})


def resolve(states: dict[str, ParamState], defaults: dict[str, ParamState],
            row: dict | None = None) -> tuple[dict, list[str]]:
    """Preview values for every parameter in *states*.

    Returns ``(values, defaults_used)``; a parameter that can't be resolved
    gets its default's value and is listed in ``defaults_used``.
    """
    values, defaults_used = {}, []
    for name, state in states.items():
        try:
            values[name] = value_of(state, row)
        except Unresolved:
            defaults_used.append(name)
            default = defaults.get(name)
            try:
                values[name] = value_of(default) if default is not None else EMPTY
            except Unresolved:
                values[name] = EMPTY
    return values, defaults_used
