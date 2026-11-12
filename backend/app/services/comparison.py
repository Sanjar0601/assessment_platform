"""
Result comparison modes for grading.
Tuples compare equal to lists (JSON round-trip normalises both to lists).
"""
from __future__ import annotations

import math


def _normalise(value: object) -> object:
    """Recursively convert tuples to lists so JSON-serialised values compare correctly."""
    if isinstance(value, tuple):
        return [_normalise(v) for v in value]
    if isinstance(value, list):
        return [_normalise(v) for v in value]
    if isinstance(value, dict):
        return {k: _normalise(v) for k, v in value.items()}
    return value


def _sort_recursive(value: object) -> object:
    """Recursively sort lists/tuples for unordered comparison."""
    value = _normalise(value)
    if isinstance(value, list):
        sorted_items = [_sort_recursive(v) for v in value]
        try:
            return sorted(sorted_items, key=lambda x: str(x))
        except TypeError:
            return sorted_items
    return value


def _float_equal(a: object, b: object, tol: float = 1e-9) -> bool:
    """Deep equality with floating-point tolerance."""
    a = _normalise(a)
    b = _normalise(b)
    if isinstance(a, float) and isinstance(b, (float, int)):
        return math.isclose(float(a), float(b), abs_tol=tol, rel_tol=tol)
    if isinstance(a, int) and isinstance(b, float):
        return math.isclose(float(a), float(b), abs_tol=tol, rel_tol=tol)
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return False
        return all(_float_equal(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a.keys()) != set(b.keys()):
            return False
        return all(_float_equal(a[k], b[k], tol) for k in a)
    return a == b


def compare_result(actual: object, expected: object, mode: str) -> bool:
    """
    Compare actual result with expected value.

    mode:
      "exact"     — deep equality; tuples == lists
      "unordered" — sort both recursively, then compare
      "float"     — deep comparison with tolerance 1e-9 for floats
    """
    if mode == "exact":
        return _normalise(actual) == _normalise(expected)
    if mode == "unordered":
        return _sort_recursive(actual) == _sort_recursive(expected)
    if mode == "float":
        return _float_equal(actual, expected)
    raise ValueError(f"Unknown comparison mode: {mode!r}")
