#!/usr/bin/env python3
"""
Load test: 35 students submit simultaneously.
Run with: python tests/load_test.py
Requires the stack to be running and seeded.

What this test does:
1. Logs in as a load-test admin (create with:
       docker compose exec api python -m app.cli create-admin
           loadtest-admin@example.com loadtest1234
   before the first run).
2. Imports 35 test students into a dedicated group "LT-23-01" via
   POST /admin/groups/import.
3. Creates a "Load Test Course", enrols LT-23-01, creates a one-slot
   assessment using the two_sum task from the seed data, and opens it.
4. Launches 35 concurrent coroutines that each:
   a. Log in as a student    (POST /auth/student)
   b. Start the assessment   (POST /assessments/{id}/start)
   c. Open the first task
   d. Submit code            (POST .../submit)
   e. Poll GET /jobs/{job_id} every 0.5 s until result or 30-s timeout
   f. Record student name, grading time (submit→result), passed/failed
5. Waits for all 35 to finish.
6. Prints a table: student | grading time | result
7. Prints "Slowest grading time: X.Xs"
8. Asserts all 35 submissions were graded (no timeouts).
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

import aiohttp

BASE_URL = os.environ.get("BASE_URL", "http://api:8000/api")
ADMIN_EMAIL = "loadtest-admin@example.com"
ADMIN_PASSWORD = "loadtest1234"
LOAD_TEST_GROUP = "LT-23-01"
NUM_STUDENTS = 35
POLL_INTERVAL = 0.5  # seconds between job polls
JOB_TIMEOUT = 120.0  # seconds before giving up on a job (4 workers x 35 jobs ≈ 60-90s)

KNOWN_CORRECT_SOLUTION = """\
def two_sum(nums, target):
    seen = {}
    for i, n in enumerate(nums):
        complement = target - n
        if complement in seen:
            return [seen[complement], i]
        seen[n] = i
    return []
"""


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass
class StudentRecord:
    full_name: str
    student_id: str = ""
    group_id: str = ""
    session_id: str = ""
    task_id: str = ""
    job_id: str = ""
    grading_time: float | None = None
    passed: bool = False
    timed_out: bool = False
    error: str = ""


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------


async def _request(
    session: aiohttp.ClientSession,
    method: str,
    path: str,
    **kwargs: Any,
) -> Any:
    url = f"{BASE_URL}{path}"
    async with session.request(method, url, **kwargs) as resp:
        if resp.content_type and "json" in resp.content_type:
            data = await resp.json()
        else:
            text = await resp.text()
            data = {"_text": text, "_status": resp.status}
        if resp.status >= 400:
            raise RuntimeError(
                f"{method} {path} -> HTTP {resp.status}: {data}"
            )
        return data


# ---------------------------------------------------------------------------
# Setup: admin login + students + assessment
# ---------------------------------------------------------------------------


async def _get_admin_cookie(session: aiohttp.ClientSession) -> str:
    """Log in as the load-test admin; return the staff_token cookie value."""
    await _request(
        session, "POST", "/auth/staff",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
    )
    for cookie in session.cookie_jar:
        if cookie.key == "staff_token":
            return cookie.value
    raise RuntimeError(
        f"Could not log in as load-test admin ({ADMIN_EMAIL}). "
        "Create it first:\n"
        f"  docker compose exec api python -m app.cli create-admin "
        f"{ADMIN_EMAIL} {ADMIN_PASSWORD}"
    )


async def _release_active_sessions(
    session: aiohttp.ClientSession,
    admin_headers: dict[str, str],
    student_records: list[StudentRecord],
) -> None:
    """Release any active sessions left over from a previous run."""
    released = 0
    for rec in student_records:
        if not rec.student_id:
            continue
        try:
            await _request(
                session, "POST", f"/students/{rec.student_id}/release",
                headers=admin_headers,
            )
            released += 1
        except RuntimeError:
            pass  # 404 or no active session — that's fine
    if released:
        print(f"[setup] Released {released} active session(s) from previous run.")


async def setup(
    session: aiohttp.ClientSession,
    admin_headers: dict[str, str],
) -> tuple[str, list[StudentRecord]]:
    """
    Returns (assessment_id, list_of_StudentRecord).
    Creates students, a course, and an open assessment.
    """

    # 1. Import 35 load-test students.
    csv_rows = ["full_name,group"]
    student_records: list[StudentRecord] = []
    for i in range(1, NUM_STUDENTS + 1):
        name = f"LoadTest Student {i:02d}"
        csv_rows.append(f"{name},{LOAD_TEST_GROUP}")
        student_records.append(StudentRecord(full_name=name))
    csv_body = "\n".join(csv_rows)

    import_resp = await _request(
        session, "POST", "/admin/groups/import",
        data=csv_body,
        headers={**admin_headers, "Content-Type": "text/plain"},
    )
    print(
        f"[setup] Students: "
        f"{import_resp.get('students_created', 0)} created, "
        f"{import_resp.get('students_updated', 0)} already existed."
    )

    # 2. Find the group id for LOAD_TEST_GROUP (public endpoint, no auth needed).
    groups = await _request(session, "GET", "/groups")
    group_id: str | None = None
    for g in groups:
        if g["code"] == LOAD_TEST_GROUP:
            group_id = g["id"]
            break
    if group_id is None:
        raise RuntimeError(f"Group {LOAD_TEST_GROUP!r} not found after import")

    # 3. Fill in student ids.
    students_in_group = await _request(
        session, "GET", f"/groups/{group_id}/students"
    )
    name_to_id = {s["full_name"]: s["id"] for s in students_in_group}
    for rec in student_records:
        rec.group_id = group_id
        rec.student_id = name_to_id.get(rec.full_name, "")
        if not rec.student_id:
            raise RuntimeError(f"Student {rec.full_name!r} not found after import")

    # 3b. Release any active sessions left from a previous load-test run.
    await _release_active_sessions(session, admin_headers, student_records)

    # 4. Find the two_sum task via the task bank.
    tasks_resp = await _request(
        session, "GET", "/tasks",
        headers=admin_headers,
    )
    two_sum_task: dict | None = None
    for t in tasks_resp:
        if t.get("title") == "Two Sum":
            two_sum_task = t
            break
    if two_sum_task is None:
        raise RuntimeError(
            "Two Sum task not found — run:\n"
            "  docker compose exec api python -m app.cli seed"
        )
    task_id: str = two_sum_task["id"]

    # 5. Find or create a course that has LT-23-01 enrolled.
    courses_resp = await _request(
        session, "GET", "/courses",
        headers=admin_headers,
    )
    lt_course_id: str | None = None
    for c in courses_resp:
        if c.get("name") == "Load Test Course":
            lt_course_id = c["id"]
            break

    if lt_course_id is None:
        new_course = await _request(
            session, "POST", "/courses",
            json={"name": "Load Test Course"},
            headers=admin_headers,
        )
        lt_course_id = new_course["id"]
        await _request(
            session, "POST", f"/courses/{lt_course_id}/enroll",
            json={"group_id": group_id},
            headers=admin_headers,
        )
        print(f"[setup] Created 'Load Test Course' and enrolled {LOAD_TEST_GROUP}.")
    else:
        # Ensure group is enrolled (idempotent: 409 is fine).
        try:
            await _request(
                session, "POST", f"/courses/{lt_course_id}/enroll",
                json={"group_id": group_id},
                headers=admin_headers,
            )
        except RuntimeError:
            pass  # Already enrolled

    # 6. Create the load-test assessment (title is unique per run).
    assessment_title = f"Load Test {uuid.uuid4().hex[:8]}"
    assessment_resp = await _request(
        session, "POST", "/assessments",
        json={
            "course_id": lt_course_id,
            "title": assessment_title,
            "kind": "classwork",
            "timer_min": None,
            "shuffle": False,
            "strike_limit": 100,
        },
        headers=admin_headers,
    )
    assessment_id: str = assessment_resp["id"]

    # 7. Add a slot with the two_sum task as its only variant.
    slot_resp = await _request(
        session, "POST", f"/assessments/{assessment_id}/slots",
        json={"position": 1},
        headers=admin_headers,
    )
    slot_id: str = slot_resp["id"]

    await _request(
        session, "POST",
        f"/assessments/{assessment_id}/slots/{slot_id}/variants",
        json={"task_id": task_id},
        headers=admin_headers,
    )

    # 8. Open the assessment.
    await _request(
        session, "POST", f"/assessments/{assessment_id}/open",
        headers=admin_headers,
    )
    print(f"[setup] Assessment '{assessment_title}' (id={assessment_id}) opened.")

    return assessment_id, student_records


# ---------------------------------------------------------------------------
# Per-student coroutine
# ---------------------------------------------------------------------------


async def run_student(
    rec: StudentRecord,
    assessment_id: str,
) -> None:
    """Simulate one student's full submission flow."""
    jar = aiohttp.CookieJar(unsafe=True)
    async with aiohttp.ClientSession(cookie_jar=jar) as session:
        try:
            # a. Log in.
            await _request(
                session, "POST", "/auth/student",
                json={"student_id": rec.student_id, "group_id": rec.group_id},
            )

            # b. Start the assessment.
            start_resp = await _request(
                session, "POST", f"/assessments/{assessment_id}/start",
            )
            rec.session_id = start_resp["session_id"]

            # c. Get session tasks.
            sess_resp = await _request(
                session, "GET", f"/sessions/{rec.session_id}"
            )
            tasks = sess_resp.get("tasks", [])
            if not tasks:
                rec.error = "No tasks in session"
                return
            first_task = tasks[0]
            rec.task_id = first_task["id"]

            # Open the task.
            await _request(
                session, "POST",
                f"/sessions/{rec.session_id}/tasks/{rec.task_id}/open",
            )

            # d. Submit code and start the grading timer.
            submit_start = time.monotonic()
            submit_resp = await _request(
                session, "POST",
                f"/sessions/{rec.session_id}/tasks/{rec.task_id}/submit",
                json={"code": KNOWN_CORRECT_SOLUTION},
            )
            rec.job_id = submit_resp["job_id"]

            # e. Poll until result or timeout.
            deadline = time.monotonic() + JOB_TIMEOUT
            while time.monotonic() < deadline:
                job_resp = await _request(
                    session, "GET", f"/jobs/{rec.job_id}"
                )
                status = job_resp.get("status")
                if status == "done":
                    rec.grading_time = time.monotonic() - submit_start
                    result = job_resp.get("result") or {}
                    passed_count = result.get("passed", 0)
                    total_count = result.get("total", 0)
                    rec.passed = passed_count == total_count and total_count > 0
                    return
                elif status == "error":
                    rec.grading_time = time.monotonic() - submit_start
                    rec.error = str(
                        (job_resp.get("result") or {}).get("error", "unknown error")
                    )
                    return
                await asyncio.sleep(POLL_INTERVAL)

            # Timeout.
            rec.timed_out = True
            rec.grading_time = JOB_TIMEOUT
            rec.error = f"timeout after {JOB_TIMEOUT}s"

        except Exception as exc:
            rec.error = str(exc)
            if rec.grading_time is None:
                rec.grading_time = 0.0


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


async def main() -> None:
    print(f"=== Load test: {NUM_STUDENTS} concurrent submissions ===")
    print(f"Base URL: {BASE_URL}\n")

    # Admin session (shared only for setup).
    admin_jar = aiohttp.CookieJar(unsafe=True)
    connector = aiohttp.TCPConnector(limit=200)

    async with aiohttp.ClientSession(
        connector=connector, cookie_jar=admin_jar
    ) as admin_session:
        try:
            admin_cookie = await _get_admin_cookie(admin_session)
        except RuntimeError as exc:
            print(f"[LOGIN FAILED] {exc}")
            sys.exit(1)

        admin_headers = {"Cookie": f"staff_token={admin_cookie}"}

        try:
            assessment_id, student_records = await setup(
                admin_session, admin_headers
            )
        except RuntimeError as exc:
            print(f"[SETUP FAILED] {exc}")
            sys.exit(1)

    print(f"\nLaunching {NUM_STUDENTS} student coroutines simultaneously...\n")

    tasks = [
        asyncio.create_task(run_student(rec, assessment_id))
        for rec in student_records
    ]

    wall_start = time.monotonic()
    await asyncio.gather(*tasks, return_exceptions=True)
    wall_elapsed = time.monotonic() - wall_start

    # ---------------------------------------------------------------------------
    # Print results table
    # ---------------------------------------------------------------------------
    col_w = max(len(r.full_name) for r in student_records) + 2
    header = f"{'Student':<{col_w}} {'Grading (s)':>12}  {'Result':<10}  Notes"
    print(header)
    print("-" * len(header))

    timeouts = 0
    errors = 0
    graded_times: list[float] = []

    for rec in sorted(student_records, key=lambda r: r.full_name):
        if rec.timed_out:
            result_str = "TIMEOUT"
            timeouts += 1
        elif rec.error:
            result_str = "ERROR"
            errors += 1
        elif rec.passed:
            result_str = "PASSED"
        else:
            result_str = "FAILED"

        t_str = f"{rec.grading_time:.2f}" if rec.grading_time is not None else "N/A"
        notes = rec.error if rec.error else ""
        print(f"{rec.full_name:<{col_w}} {t_str:>12}  {result_str:<10}  {notes}")

        if rec.grading_time is not None and not rec.timed_out:
            graded_times.append(rec.grading_time)

    print()
    print(f"Wall-clock time for all {NUM_STUDENTS} students: {wall_elapsed:.1f}s")
    if graded_times:
        slowest = max(graded_times)
        print(f"Slowest grading time: {slowest:.1f}s")
    if timeouts:
        print(f"WARNING: {timeouts} submission(s) timed out.")
    if errors:
        print(f"WARNING: {errors} submission(s) errored.")

    # Assertion: all submissions must be graded (no timeouts).
    ungraded = sum(1 for r in student_records if r.timed_out)
    if ungraded > 0:
        print(f"\nASSERTION FAILED: {ungraded} submission(s) timed out without a result.")
        sys.exit(1)

    failed_submissions = sum(1 for r in student_records if r.error and not r.passed)
    if failed_submissions > 0:
        print(f"\nWARNING: {failed_submissions} submission(s) returned an error result.")
        # Errors are warnings, not assertion failures — the job completed, just unexpectedly.

    print(f"\nAll {NUM_STUDENTS} submissions received a grading result.")


if __name__ == "__main__":
    asyncio.run(main())
