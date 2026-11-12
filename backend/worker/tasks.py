"""
Celery grading tasks.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from worker.celery_app import celery_app
from worker.sandbox import run_in_sandbox
from app.core.database import get_sync_db
from app.models.models import SessionTask, Submission, SubmissionKind, SubmissionStatus
from app.services.ast_checker import check_ast
from app.services.comparison import compare_result
from app.services.scoring import score_limited, score_unlimited


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _build_algorithm_payload(snapshot: dict, code: str, visible_only: bool) -> tuple[dict, list]:
    """
    Build the sandbox payload for an algorithm task.
    Returns (payload, test_cases_used).
    test_cases_used is the list of test case dicts with their expected values
    (expected values are NOT sent to the sandbox).
    """
    frozen = snapshot  # snapshot["frozen"] is the task + tests dict
    function_name = frozen.get("function_name", "")
    time_limit = float(frozen.get("test_time_limit", 2.0))
    tests = frozen.get("tests", [])

    if visible_only:
        tests = [t for t in tests if t.get("visible", False)]

    sandbox_tests = [
        {"args": t.get("args", []), "time_limit": time_limit}
        for t in tests
    ]

    payload = {
        "type": "algorithm",
        "function_name": function_name,
        "code": code,
        "tests": sandbox_tests,
    }
    return payload, tests


def _build_theoretical_payload(snapshot: dict, code: str) -> dict:
    frozen = snapshot
    checks = frozen.get("checks", {}) or {}
    stdin_data = checks.get("stdin", "")
    time_limit = float(frozen.get("test_time_limit", 2.0))

    return {
        "type": "theoretical",
        "code": code,
        "stdin": stdin_data,
        "time_limit": time_limit,
    }


def _grade_algorithm(sandbox_results: list[dict], test_cases: list[dict], compare_mode: str) -> tuple[int, int, list[dict]]:
    """
    Compare sandbox results against expected values.
    Returns (passed_count, total_count, per_test_feedback).
    """
    passed = 0
    total = len(test_cases)
    feedback_tests = []

    for i, (sr, tc) in enumerate(zip(sandbox_results, test_cases)):
        expected = tc.get("expected")
        visible = tc.get("visible", False)
        status = sr.get("status")
        result = sr.get("result")

        if status == "ok":
            try:
                ok = compare_result(result, expected, compare_mode)
            except Exception:
                ok = False
            if ok:
                passed += 1
            test_feedback = {
                "index": i,
                "status": "pass" if ok else "fail",
                "visible": visible,
            }
        elif status == "timeout":
            test_feedback = {
                "index": i,
                "status": "timeout",
                "visible": visible,
            }
        else:
            test_feedback = {
                "index": i,
                "status": "error",
                "visible": visible,
            }

        # Only include detailed output for visible tests
        if visible:
            test_feedback["stdout"] = sr.get("stdout", "")
            test_feedback["stderr"] = sr.get("stderr", "")
            if status == "ok":
                test_feedback["result"] = result

        feedback_tests.append(test_feedback)

    return passed, total, feedback_tests


def _grade_theoretical(
    sandbox_result: dict, snapshot: dict, code: str
) -> tuple[int, int, dict]:
    """
    Grade a theoretical submission.
    Returns (passed, total, feedback).
    total is 1 (pass/fail); passed is 0 or 1.
    """
    frozen = snapshot
    checks = frozen.get("checks", {}) or {}
    expected_stdout: str | None = checks.get("expected_stdout")
    ast_rules: list[dict] = checks.get("ast", []) or []

    status = sandbox_result.get("status")
    actual_stdout: str = sandbox_result.get("stdout", "")
    stderr: str = sandbox_result.get("stderr", "")
    feedback: dict = {}

    # Check execution status first
    if status == "timeout":
        return 0, 1, {"status": "timeout", "error": "Time limit exceeded"}
    if status == "error":
        return 0, 1, {"status": "error", "error": stderr[:2000]}

    # Check expected stdout if provided
    stdout_ok = True
    if expected_stdout is not None:
        # Strip trailing whitespace on each line and at the end
        def _normalise_stdout(s: str) -> str:
            return "\n".join(line.rstrip() for line in s.splitlines()).rstrip()

        if _normalise_stdout(actual_stdout) != _normalise_stdout(expected_stdout):
            stdout_ok = False
            feedback["stdout_match"] = False
            feedback["error"] = "output does not match"
        else:
            feedback["stdout_match"] = True

    # Run AST checks
    ast_results = []
    ast_ok = True
    if ast_rules:
        ast_results = check_ast(code, ast_rules)
        for r in ast_results:
            if not r["passed"]:
                ast_ok = False
        feedback["ast_checks"] = ast_results

    passed = 1 if (stdout_ok and ast_ok) else 0
    if passed == 0 and "error" not in feedback:
        # Find first failed AST rule
        for r in ast_results:
            if not r["passed"]:
                feedback["error"] = f"AST rule failed: {r['rule']}"
                break

    feedback["status"] = "pass" if passed else "fail"
    return passed, 1, feedback


def _recalculate_score(session_task: SessionTask, db) -> float:
    """
    Recalculate and return the best score for a session_task
    based on all its submit submissions.
    """
    snapshot = session_task.snapshot.frozen
    task_type = snapshot.get("type", "algorithm")
    attempt_mode = snapshot.get("attempt_mode", "limited")
    max_attempts = snapshot.get("max_attempts")

    # Collect all submit submissions
    submissions = [
        s for s in session_task.submissions
        if s.kind == SubmissionKind.submit and s.status == SubmissionStatus.done
    ]

    if not submissions:
        return 0.0

    if attempt_mode == "limited":
        attempt_results = [
            {
                "passed": s.passed or 0,
                "total": s.total or 0,
                "attempt_num": i + 1,
            }
            for i, s in enumerate(sorted(submissions, key=lambda x: x.created_at))
        ]
        return score_limited(attempt_results, N=max_attempts or 1, task_type=task_type)
    else:
        # unlimited — need first_opened_at
        first_opened = session_task.first_opened_at
        if first_opened is None:
            first_opened = submissions[0].created_at

        time_bands = {
            "best": float(snapshot.get("time_best", 5)),
            "average": float(snapshot.get("time_avg", 10)),
            "worst": float(snapshot.get("time_worst", 20)),
        }
        attempt_results = []
        for s in sorted(submissions, key=lambda x: x.created_at):
            elapsed = (s.created_at - first_opened).total_seconds() / 60.0
            attempt_results.append({
                "passed": s.passed or 0,
                "total": s.total or 0,
                "t_minutes": elapsed,
            })
        return score_unlimited(attempt_results, time_bands, task_type=task_type)


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------


@celery_app.task(name="worker.tasks.grade_run")
def grade_run(session_task_id: str, code: str, snapshot: dict) -> dict:
    """
    Grade a Run (visible algorithm tests only).
    Stores a Submission row, returns feedback dict.
    """
    db = get_sync_db()
    try:
        frozen = snapshot
        task_type = frozen.get("type", "algorithm")
        compare_mode = frozen.get("compare_mode") or "exact"

        if task_type != "algorithm":
            return {"error": "Run is only available for algorithm tasks."}

        payload, test_cases = _build_algorithm_payload(snapshot, code, visible_only=True)

        try:
            sandbox_output = run_in_sandbox(payload)
        except Exception as exc:
            return {"error": f"Sandbox error: {exc}"}

        sandbox_results = sandbox_output.get("results", [])
        passed, total, feedback_tests = _grade_algorithm(sandbox_results, test_cases, compare_mode)

        # Store submission
        sub = Submission(
            id=str(uuid.uuid4()),
            session_task_id=session_task_id,
            kind=SubmissionKind.run,
            code=code,
            passed=passed,
            total=total,
            feedback={"tests": feedback_tests},
            status=SubmissionStatus.done,
            created_at=datetime.now(timezone.utc),
        )
        db.add(sub)
        db.commit()

        return {
            "submission_id": sub.id,
            "passed": passed,
            "total": total,
            "tests": feedback_tests,
        }
    finally:
        db.close()


@celery_app.task(name="worker.tasks.grade_submit")
def grade_submit(
    session_task_id: str,
    code: str,
    snapshot: dict,
    attempt_num: int,
) -> dict:
    """
    Grade a Submit (all tests).
    Updates attempts_used, locked, score. Returns feedback dict.
    """
    db = get_sync_db()
    try:
        frozen = snapshot
        task_type = frozen.get("type", "algorithm")
        compare_mode = frozen.get("compare_mode") or "exact"

        if task_type == "algorithm":
            payload, test_cases = _build_algorithm_payload(snapshot, code, visible_only=False)

            try:
                sandbox_output = run_in_sandbox(payload)
            except Exception as exc:
                return {"error": f"Sandbox error: {exc}"}

            sandbox_results = sandbox_output.get("results", [])
            passed, total, feedback_tests = _grade_algorithm(
                sandbox_results, test_cases, compare_mode
            )

            # Feedback shown to student: "X of Y tests passed"; no hidden details
            student_feedback: dict = {
                "passed": passed,
                "total": total,
                "tests": [t for t in feedback_tests if t.get("visible")],
            }
            full_feedback = {"tests": feedback_tests}
            all_passed = (passed == total)

        else:  # theoretical
            payload = _build_theoretical_payload(snapshot, code)

            try:
                sandbox_output = run_in_sandbox(payload)
            except Exception as exc:
                return {"error": f"Sandbox error: {exc}"}

            sandbox_results = sandbox_output.get("results", [])
            sr = sandbox_results[0] if sandbox_results else {"status": "error", "stdout": "", "stderr": "no output"}
            passed, total, feedback_detail = _grade_theoretical(sr, snapshot, code)

            student_feedback = feedback_detail
            full_feedback = feedback_detail
            all_passed = (passed == total)

        # Store submission
        sub = Submission(
            id=str(uuid.uuid4()),
            session_task_id=session_task_id,
            kind=SubmissionKind.submit,
            code=code,
            passed=passed,
            total=total,
            feedback=full_feedback,
            status=SubmissionStatus.done,
            created_at=datetime.now(timezone.utc),
        )
        db.add(sub)
        db.flush()  # so the submission is visible for score calculation

        # Update SessionTask
        session_task = db.get(SessionTask, session_task_id)
        if session_task is not None:
            session_task.attempts_used = attempt_num
            if all_passed:
                session_task.locked = True

            # Recalculate score (uses all submit submissions including the new one)
            new_score = _recalculate_score(session_task, db)
            session_task.score = new_score

        db.commit()

        return {
            "submission_id": sub.id,
            "passed": passed,
            "total": total,
            "feedback": student_feedback,
        }
    finally:
        db.close()
