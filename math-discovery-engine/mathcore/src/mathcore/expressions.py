"""
Safe Mathematical Expression Engine
===================================
Parses user-supplied formulas without ever calling ``eval``/``exec``.

``sympy.sympify`` and ``sympy.parse_expr`` both evaluate their input with
Python's ``eval`` and are documented as unsafe on untrusted strings. This
module replaces them for every user-facing formula in the engine:

1. The text is parsed with :func:`ast.parse` (which only *parses*).
2. The tree is checked against a strict whitelist: numbers, the caller's
   variables, ``pi``/``e``, ``+ - * / **``, unary minus, and calls to a fixed
   set of elementary functions. Attribute access, subscripts, keywords,
   comprehensions, lambdas, strings and every other construct are rejected.
3. Every variable-free subtree is constant-folded in floating point and must
   stay finite and below ``MAX_CONSTANT_MAGNITUDE``. That is what stops
   ``2**2**2**2**2`` or ``exp(1000)`` from exhausting memory in SymPy's exact
   integer arithmetic.
4. The validated tree is converted *directly* into a SymPy expression or a
   NumPy evaluator by walking the AST, so no string is ever re-parsed.
"""

from __future__ import annotations

import ast
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

import numpy as np
import sympy as sp

# --- Limits -------------------------------------------------------------------

MAX_EXPRESSION_LENGTH = 500
MAX_AST_NODES = 300
MAX_LITERAL_MAGNITUDE = 1e15
MAX_CONSTANT_MAGNITUDE = 1e100

# --- Vocabulary ---------------------------------------------------------------

# name -> (sympy callable, numpy callable)
_FUNCTIONS: dict[str, tuple[Callable, Callable]] = {
    "sin": (sp.sin, np.sin),
    "cos": (sp.cos, np.cos),
    "tan": (sp.tan, np.tan),
    "asin": (sp.asin, np.arcsin),
    "acos": (sp.acos, np.arccos),
    "atan": (sp.atan, np.arctan),
    "arcsin": (sp.asin, np.arcsin),
    "arccos": (sp.acos, np.arccos),
    "arctan": (sp.atan, np.arctan),
    "sinh": (sp.sinh, np.sinh),
    "cosh": (sp.cosh, np.cosh),
    "tanh": (sp.tanh, np.tanh),
    "exp": (sp.exp, np.exp),
    "log": (sp.log, np.log),
    "ln": (sp.log, np.log),
    "sqrt": (sp.sqrt, np.sqrt),
    "abs": (sp.Abs, np.abs),
}

_CONSTANTS: dict[str, tuple[sp.Expr, float]] = {
    "pi": (sp.pi, float(np.pi)),
    "e": (sp.E, float(np.e)),
    "E": (sp.E, float(np.e)),
}

_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)
_UNARYOPS = (ast.UAdd, ast.USub)


class ExpressionError(ValueError):
    """Raised when a user formula is malformed or uses disallowed syntax."""


@dataclass(frozen=True)
class SafeExpression:
    """A formula that has passed validation. Only build these via :func:`parse_expression`."""

    source: str
    tree: ast.expr
    variables: frozenset[str]
    used_variables: frozenset[str]


# --- Parsing & validation -----------------------------------------------------


def _vocabulary_hint(variables: frozenset[str]) -> str:
    return (
        f"Allowed variables: {', '.join(sorted(variables)) or 'none'}; "
        f"constants: pi, e; functions: {', '.join(sorted(_FUNCTIONS))}."
    )


def parse_expression(
    source: str,
    variables: Iterable[str],
    *,
    max_length: int = MAX_EXPRESSION_LENGTH,
) -> SafeExpression:
    """Parse and validate ``source``. Raises :class:`ExpressionError` on any violation."""
    allowed = frozenset(variables)
    if not isinstance(source, str):
        raise ExpressionError("Formula must be a string.")
    text = source.strip()
    if text.endswith("= 0") or text.endswith("=0"):
        text = text.rsplit("=", 1)[0].strip()
    if not text:
        raise ExpressionError("Formula is empty.")
    if len(text) > max_length:
        raise ExpressionError(f"Formula is too long ({len(text)} characters; the limit is {max_length}).")
    # Conventional mathematical notation: x^2 means x**2.
    text = text.replace("^", "**")

    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError as exc:
        raise ExpressionError(f"Could not parse formula: {exc.msg} (column {exc.offset}).") from None
    except (ValueError, RecursionError, MemoryError):
        raise ExpressionError("Could not parse formula: it is malformed or nested too deeply.") from None

    node_count = sum(1 for _ in ast.walk(tree))
    if node_count > MAX_AST_NODES:
        raise ExpressionError(
            f"Formula is too complex ({node_count} syntax nodes; the limit is {MAX_AST_NODES})."
        )

    used: set[str] = set()
    _validate(tree.body, allowed, used)
    return SafeExpression(source=text, tree=tree.body, variables=allowed, used_variables=frozenset(used))


def _validate(node: ast.AST, allowed: frozenset[str], used: set[str]) -> None:
    if isinstance(node, ast.Constant):
        value = node.value
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ExpressionError("Only numeric constants are allowed in formulas.")
        if not np.isfinite(float(value)) or abs(float(value)) > MAX_LITERAL_MAGNITUDE:
            raise ExpressionError(f"Numeric literal {value!r} is out of range.")
        return

    if isinstance(node, ast.Name):
        if node.id in allowed:
            used.add(node.id)
            return
        if node.id in _CONSTANTS:
            return
        if node.id in _FUNCTIONS:
            raise ExpressionError(f"'{node.id}' is a function and must be called, e.g. {node.id}(x).")
        raise ExpressionError(f"Unknown symbol '{node.id}'. {_vocabulary_hint(allowed)}")

    if isinstance(node, ast.BinOp):
        if not isinstance(node.op, _BINOPS):
            raise ExpressionError(
                f"Operator '{type(node.op).__name__}' is not allowed. Use + - * / and ** (or ^) only."
            )
        _validate(node.left, allowed, used)
        _validate(node.right, allowed, used)
        _check_constant_magnitude(node, allowed)
        return

    if isinstance(node, ast.UnaryOp):
        if not isinstance(node.op, _UNARYOPS):
            raise ExpressionError(f"Unary operator '{type(node.op).__name__}' is not allowed.")
        _validate(node.operand, allowed, used)
        return

    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Attribute):
            raise ExpressionError(f"Attribute access ('.{node.func.attr}') is not allowed.")
        if not isinstance(node.func, ast.Name) or node.func.id not in _FUNCTIONS:
            name = node.func.id if isinstance(node.func, ast.Name) else "this expression"
            raise ExpressionError(f"Calling '{name}' is not allowed. {_vocabulary_hint(allowed)}")
        if node.keywords or len(node.args) != 1 or isinstance(node.args[0], ast.Starred):
            raise ExpressionError(f"'{node.func.id}' takes exactly one positional argument.")
        _validate(node.args[0], allowed, used)
        _check_constant_magnitude(node, allowed)
        return

    if isinstance(node, ast.Attribute):
        raise ExpressionError(f"Attribute access ('.{node.attr}') is not allowed.")
    raise ExpressionError(
        f"Unsupported syntax in formula ({type(node).__name__}). {_vocabulary_hint(allowed)}"
    )


def _is_constant(node: ast.AST, allowed: frozenset[str]) -> bool:
    return not any(isinstance(n, ast.Name) and n.id in allowed for n in ast.walk(node))


def _check_constant_magnitude(node: ast.AST, allowed: frozenset[str]) -> None:
    """Variable-free subtrees must fold to a finite value of bounded size."""
    if not _is_constant(node, allowed):
        return
    with np.errstate(all="ignore"):
        value = _numeric(node, {})
    if np.iscomplexobj(value) or not np.isfinite(value) or abs(float(value)) > MAX_CONSTANT_MAGNITUDE:
        raise ExpressionError(
            "A constant sub-expression is too large or undefined "
            f"(it must evaluate to a finite number below {MAX_CONSTANT_MAGNITUDE:.0e})."
        )


# --- SymPy conversion ---------------------------------------------------------


def to_sympy(expr: SafeExpression) -> sp.Expr:
    """Convert a validated expression into SymPy without re-parsing any text."""
    symbols = {name: sp.Symbol(name) for name in expr.variables}
    return _sympy(expr.tree, symbols)


def _sympy(node: ast.AST, symbols: Mapping[str, sp.Symbol]) -> sp.Expr:
    if isinstance(node, ast.Constant):
        if isinstance(node.value, int):
            return sp.Integer(node.value)
        # Decimal literals become exact rationals (0.1 -> 1/10) so Gröbner bases stay exact.
        return sp.Rational(repr(node.value))
    if isinstance(node, ast.Name):
        if node.id in symbols:
            return symbols[node.id]
        return _CONSTANTS[node.id][0]
    if isinstance(node, ast.UnaryOp):
        operand = _sympy(node.operand, symbols)
        return -operand if isinstance(node.op, ast.USub) else operand
    if isinstance(node, ast.BinOp):
        left, right = _sympy(node.left, symbols), _sympy(node.right, symbols)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        return left**right
    if isinstance(node, ast.Call):
        return _FUNCTIONS[_function_name(node)][0](_sympy(node.args[0], symbols))
    raise ExpressionError(f"Unsupported syntax ({type(node).__name__}).")  # unreachable after validation


# --- Numeric evaluation -------------------------------------------------------

ArrayLike = np.ndarray | float


def evaluate(expr: SafeExpression, env: Mapping[str, ArrayLike]) -> np.ndarray:
    """
    Evaluate a validated expression with NumPy. Every used variable must be in ``env``.
    Division by zero and domain errors produce inf/nan rather than raising.
    """
    missing = expr.used_variables - set(env)
    if missing:
        raise ExpressionError(f"No value supplied for variable(s): {', '.join(sorted(missing))}.")
    with np.errstate(all="ignore"):
        return np.asarray(_numeric(expr.tree, env), dtype=float)


def _function_name(node: ast.Call) -> str:
    if not isinstance(node.func, ast.Name):  # rejected by validation; kept for type narrowing
        raise ExpressionError("Only whitelisted functions can be called.")
    return node.func.id


def _numeric(node: ast.AST, env: Mapping[str, ArrayLike]) -> ArrayLike:
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ExpressionError("Only numeric literals are allowed.")  # rejected by validation
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id in env:
            return env[node.id]
        return _CONSTANTS[node.id][1]
    if isinstance(node, ast.UnaryOp):
        operand = _numeric(node.operand, env)
        return -operand if isinstance(node.op, ast.USub) else operand
    if isinstance(node, ast.BinOp):
        left, right = _numeric(node.left, env), _numeric(node.right, env)
        if isinstance(node.op, ast.Add):
            return np.add(left, right)
        if isinstance(node.op, ast.Sub):
            return np.subtract(left, right)
        if isinstance(node.op, ast.Mult):
            return np.multiply(left, right)
        if isinstance(node.op, ast.Div):
            return np.divide(left, right)
        return np.power(np.asarray(left, dtype=float), right)
    if isinstance(node, ast.Call):
        return _FUNCTIONS[_function_name(node)][1](_numeric(node.args[0], env))
    raise ExpressionError(f"Unsupported syntax ({type(node).__name__}).")  # unreachable after validation


# --- Static analysis ----------------------------------------------------------


def polynomial_degree(expr: SafeExpression) -> int | None:
    """
    Upper bound on the total degree if the expression is a polynomial in its
    variables, computed from the syntax tree *without expanding it*.
    Returns ``None`` when the expression is not polynomial (division by a
    variable, transcendental functions, fractional or symbolic exponents).
    """
    return _degree(expr.tree, expr.variables)


def _degree(node: ast.AST, variables: frozenset[str]) -> int | None:
    if _is_constant(node, variables):
        return 0
    if isinstance(node, ast.Name):
        return 1
    if isinstance(node, ast.UnaryOp):
        return _degree(node.operand, variables)
    if isinstance(node, ast.BinOp):
        left = _degree(node.left, variables)
        if isinstance(node.op, (ast.Add, ast.Sub)):
            right = _degree(node.right, variables)
            return None if left is None or right is None else max(left, right)
        if isinstance(node.op, ast.Mult):
            right = _degree(node.right, variables)
            return None if left is None or right is None else left + right
        if isinstance(node.op, ast.Div):
            return left if _is_constant(node.right, variables) else None
        if isinstance(node.op, ast.Pow):
            if left is None or not _is_constant(node.right, variables):
                return None
            with np.errstate(all="ignore"):
                exponent = float(_numeric(node.right, {}))
            if exponent < 0 or exponent != int(exponent):
                return None
            return left * int(exponent)
    return None
