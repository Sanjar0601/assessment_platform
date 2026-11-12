"""
Scoring module — pure functions, no database access.
All formulas from SPEC.md section 5.
"""
from __future__ import annotations


def _band_score(t_minutes: float, time_bands: dict) -> float:
    """
    Compute the time-band score for a given elapsed time.

    time_bands keys: best, average, worst (all in minutes).
    Returns a value in [40, 100].
    """
    best: float = time_bands["best"]
    average: float = time_bands["average"]
    worst: float = time_bands["worst"]

    if t_minutes <= best:
        return 100.0
    if t_minutes <= average:
        # linear 100 -> 80 over (best, average]
        frac = (t_minutes - best) / (average - best)
        return 100.0 - frac * 20.0
    if t_minutes <= worst:
        # linear 80 -> 60 over (average, worst]
        frac = (t_minutes - average) / (worst - average)
        return 80.0 - frac * 20.0
    # T > worst
    return 40.0


def score_limited(attempt_results: list[dict], N: int, task_type: str) -> float:
    """
    Compute score for limited-attempt mode.

    attempt_results: list of {passed: int, total: int, attempt_num: int (1-based)}
    N: max attempts
    task_type: "algorithm" or "theoretical"
    Returns: best score (0-100)
    """
    if not attempt_results:
        return 0.0

    best = 0.0
    for r in attempt_results:
        k: int = r["attempt_num"]
        passed: int = r["passed"]
        total: int = r["total"]

        if task_type == "algorithm":
            if total == 0:
                value = 0.0
            else:
                value = max(0.0, passed / total * 100.0 - (k - 1) * 100.0 / N)
        else:  # theoretical
            if passed > 0:
                value = max(0.0, 100.0 - (k - 1) * 100.0 / N)
            else:
                value = 0.0

        if value > best:
            best = value

    return best


def score_unlimited(attempt_results: list[dict], time_bands: dict, task_type: str) -> float:
    """
    Compute score for unlimited-attempt (time-band) mode.

    attempt_results: list of {passed: int, total: int, t_minutes: float}
    time_bands: {best: float, average: float, worst: float}
    task_type: "algorithm" or "theoretical"
    Returns: best score (0-100)
    """
    if not attempt_results:
        return 0.0

    best = 0.0
    for r in attempt_results:
        passed: int = r["passed"]
        total: int = r["total"]
        t: float = r["t_minutes"]

        band = _band_score(t, time_bands)

        if task_type == "algorithm":
            if total == 0:
                value = 0.0
            else:
                value = band * passed / total
        else:  # theoretical
            if passed > 0:
                value = band
            else:
                value = 0.0

        if value > best:
            best = value

    return best


def compute_assessment_score(task_scores: list[float]) -> float:
    """
    Plain average of task scores.
    Unattempted tasks should already be represented as 0.0 in the list.
    Returns 0.0 for an empty list.
    """
    if not task_scores:
        return 0.0
    return sum(task_scores) / len(task_scores)


def apply_retake_cap(score: float) -> float:
    """Return min(score, 70) — retake sessions are capped at 70."""
    return min(score, 70.0)
