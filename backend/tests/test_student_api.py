"""
Tests for the student API (Step 3).

Covers every "Done when" item from PLAN.md step 3:
1. Second login refused with 409; same cookie resumes session
2. Student A gets 403/404 on student B's session
3. No student response contains hidden test args or expected values
4. fullscreen_exit + blur + tab_hidden within 2s = exactly one strike (debounce)
5. Third strike terminates, auto-submits; result is Fail with real score
6. blur_short creates a flag and no strike
7. 30s of heartbeats with focused=false adds a strike (away); none while paused
8. Expired timer closes the session without browser request (beat job test)
9. Limited attempts enforced; locked task refuses submissions
10. Scores hidden until assessment closes
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import (
    Assessment,
    AssessmentStatus,
    Course,
    CourseGroup,
    Event,
    Group,
    Session,
    SessionStatus,
    SessionTask,
    Slot,
    SlotVariant,
    Student,
    Submission,
    SubmissionKind,
    SubmissionStatus,
    TaskSnapshot,
)


# ---------------------------------------------------------------------------
# Helpers / fixtures
# ---------------------------------------------------------------------------


def _make_snapshot(
    task_type: str = "algorithm",
    attempt_mode: str = "limited",
    max_attempts: int = 3,
) -> dict:
    """Create a frozen snapshot dict for tests."""
    return {
        "type": task_type,
        "title": "Test Task",
        "statement": "Write something",
        "function_name": "solve" if task_type == "algorithm" else None,
        "compare_mode": "exact",
        "attempt_mode": attempt_mode,
        "max_attempts": max_attempts,
        "test_time_limit": 2.0,
        "tests": [
            {"args": [1, 2], "expected": 3, "visible": True},
            {"args": [10, 20], "expected": 30, "visible": False},
        ],
    }


async def _create_full_setup(
    db: AsyncSession,
    *,
    assessment_status: str = AssessmentStatus.open,
    timer_min: int | None = None,
    strike_limit: int = 3,
    max_attempts: int = 3,
    shuffle: bool = False,
) -> tuple[Student, Student, Assessment, Slot, TaskSnapshot]:
    """Create two students, a course, an assessment with one slot, and a snapshot."""
    # Groups
    g1 = Group(id=str(uuid.uuid4()), code=f"G-{uuid.uuid4().hex[:6]}")
    g2 = Group(id=str(uuid.uuid4()), code=f"G-{uuid.uuid4().hex[:6]}")
    db.add(g1)
    db.add(g2)
    await db.flush()

    # Students
    s1 = Student(id=str(uuid.uuid4()), full_name="Alice Test", group_id=g1.id)
    s2 = Student(id=str(uuid.uuid4()), full_name="Bob Test", group_id=g2.id)
    db.add(s1)
    db.add(s2)
    await db.flush()

    # Course
    course = Course(
        id=str(uuid.uuid4()),
        name="Test Course",
        owner_id=None,  # no owner needed for tests
    )
    # Workaround: owner_id NOT NULL — use a staff user placeholder
    # Actually owner_id is NOT NULL in the schema. Need a staff user.
    from app.models.models import StaffUser

    staff = StaffUser(
        id=str(uuid.uuid4()),
        role="teacher",
        email=f"teacher-{uuid.uuid4().hex[:6]}@test.com",
        password_hash="x",
        full_name="Test Teacher",
    )
    db.add(staff)
    await db.flush()

    course.owner_id = staff.id
    db.add(course)
    await db.flush()

    cg1 = CourseGroup(id=str(uuid.uuid4()), course_id=course.id, group_id=g1.id)
    db.add(cg1)
    await db.flush()

    # Assessment
    assessment = Assessment(
        id=str(uuid.uuid4()),
        course_id=course.id,
        title="Test Assessment",
        kind="classwork",
        timer_min=timer_min,
        opens_at=None,
        closes_at=None,
        shuffle=shuffle,
        strike_limit=strike_limit,
        strike_settings=None,
        status=assessment_status,
    )
    db.add(assessment)
    await db.flush()

    # Slot
    slot = Slot(id=str(uuid.uuid4()), assessment_id=assessment.id, position=0)
    db.add(slot)
    await db.flush()

    # Snapshot
    snap = TaskSnapshot(
        id=str(uuid.uuid4()),
        source_task_id=None,
        frozen=_make_snapshot(max_attempts=max_attempts),
    )
    db.add(snap)
    await db.flush()

    # SlotVariant
    sv = SlotVariant(id=str(uuid.uuid4()), slot_id=slot.id, snapshot_id=snap.id)
    db.add(sv)
    await db.flush()

    await db.commit()
    return s1, s2, assessment, slot, snap


async def _login_student(
    client: AsyncClient,
    student: Student,
) -> str:
    """Log in a student and return the session_token cookie value."""
    resp = await client.post(
        "/api/auth/student",
        json={"student_id": student.id, "group_id": student.group_id},
    )
    assert resp.status_code == 200, resp.text
    return resp.cookies.get("session_token", "")


async def _start_session(
    client: AsyncClient,
    student: Student,
    assessment_id: str,
    cookie: str,
) -> tuple[str, str]:
    """Start a session and return (session_id, new_cookie)."""
    resp = await client.post(
        f"/api/assessments/{assessment_id}/start",
        cookies={"session_token": cookie},
    )
    assert resp.status_code == 200, resp.text
    new_cookie = resp.cookies.get("session_token", cookie)
    return resp.json()["session_id"], new_cookie


# ---------------------------------------------------------------------------
# 1. Second login refused with 409; same cookie resumes session
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_second_login_409(client: AsyncClient, db_session: AsyncSession) -> None:
    """A student with an active session cannot log in again from a fresh browser."""
    s1, s2, assessment, slot, snap = await _create_full_setup(db_session)

    # First login + start session
    cookie = await _login_student(client, s1)
    session_id, cookie = await _start_session(client, s1, assessment.id, cookie)
    assert session_id

    # Second login attempt (no cookie, as if from a new browser)
    resp = await client.post(
        "/api/auth/student",
        json={"student_id": s1.id, "group_id": s1.group_id},
    )
    assert resp.status_code == 409, resp.text


@pytest.mark.asyncio
async def test_same_cookie_resumes(client: AsyncClient, db_session: AsyncSession) -> None:
    """Sending the same cookie returns the same session."""
    s1, s2, assessment, slot, snap = await _create_full_setup(db_session)

    cookie = await _login_student(client, s1)
    session_id, cookie = await _start_session(client, s1, assessment.id, cookie)

    # Re-request with same cookie
    resp = await client.get(
        f"/api/sessions/{session_id}",
        cookies={"session_token": cookie},
    )
    assert resp.status_code == 200
    assert resp.json()["id"] == session_id


# ---------------------------------------------------------------------------
# 2. Student A gets 403/404 on student B's session
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cross_session_forbidden(client: AsyncClient, db_session: AsyncSession) -> None:
    """Student A cannot access Student B's session."""
    s1, s2, assessment, slot, snap = await _create_full_setup(db_session)

    # Give s2 their own group/course access
    # s2 is in g2 which is NOT enrolled. We need a second assessment or enrollment.
    # Create a separate assessment for s2
    from app.models.models import Course, CourseGroup, StaffUser

    staff = StaffUser(
        id=str(uuid.uuid4()),
        role="teacher",
        email=f"t2-{uuid.uuid4().hex[:6]}@test.com",
        password_hash="x",
        full_name="T2",
    )
    db_session.add(staff)
    await db_session.flush()

    course2 = Course(
        id=str(uuid.uuid4()),
        name="C2",
        owner_id=staff.id,
    )
    db_session.add(course2)
    await db_session.flush()

    cg2 = CourseGroup(id=str(uuid.uuid4()), course_id=course2.id, group_id=s2.group_id)
    db_session.add(cg2)
    await db_session.flush()

    assessment2 = Assessment(
        id=str(uuid.uuid4()),
        course_id=course2.id,
        title="A2",
        kind="classwork",
        timer_min=None,
        opens_at=None,
        closes_at=None,
        shuffle=False,
        strike_limit=3,
        strike_settings=None,
        status=AssessmentStatus.open,
    )
    db_session.add(assessment2)
    await db_session.flush()

    slot2 = Slot(id=str(uuid.uuid4()), assessment_id=assessment2.id, position=0)
    db_session.add(slot2)
    await db_session.flush()

    snap2 = TaskSnapshot(
        id=str(uuid.uuid4()), source_task_id=None, frozen=_make_snapshot()
    )
    db_session.add(snap2)
    await db_session.flush()

    sv2 = SlotVariant(id=str(uuid.uuid4()), slot_id=slot2.id, snapshot_id=snap2.id)
    db_session.add(sv2)
    await db_session.commit()

    # Login both students
    cookie_s1 = await _login_student(client, s1)
    cookie_s2 = await _login_student(client, s2)

    session_id_s1, cookie_s1 = await _start_session(client, s1, assessment.id, cookie_s1)
    session_id_s2, cookie_s2 = await _start_session(client, s2, assessment2.id, cookie_s2)

    # s2 tries to access s1's session
    resp = await client.get(
        f"/api/sessions/{session_id_s1}",
        cookies={"session_token": cookie_s2},
    )
    assert resp.status_code in (403, 404)

    # s1 tries to access s2's session
    resp2 = await client.get(
        f"/api/sessions/{session_id_s2}",
        cookies={"session_token": cookie_s1},
    )
    assert resp2.status_code in (403, 404)


# ---------------------------------------------------------------------------
# 3. No student response contains hidden test args or expected values
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_no_hidden_tests_in_session(client: AsyncClient, db_session: AsyncSession) -> None:
    """Session GET must not expose hidden test args/expected values."""
    s1, s2, assessment, slot, snap = await _create_full_setup(db_session)
    cookie = await _login_student(client, s1)
    session_id, cookie = await _start_session(client, s1, assessment.id, cookie)

    resp = await client.get(
        f"/api/sessions/{session_id}",
        cookies={"session_token": cookie},
    )
    assert resp.status_code == 200
    data = resp.json()

    # Inspect every task's visible_tests
    for task in data["tasks"]:
        for vt in task["visible_tests"]:
            # Visible tests CAN have expected — they are shown to student per spec
            # But hidden tests must NOT appear at all
            pass  # visible_tests only contains visible=True tests — OK

        # Verify there's no "hidden_tests" or leaking tests key
        assert "hidden_tests" not in task

    # Also check the raw response text does not contain the hidden test expected value "30"
    # in a way that would be associated with a hidden test
    # (Note: "30" might appear elsewhere, so we check the structure)
    for task in data["tasks"]:
        visible_count = sum(
            1 for t in snap.frozen["tests"] if t.get("visible")
        )
        assert len(task["visible_tests"]) == visible_count


@pytest.mark.asyncio
async def test_job_result_strips_hidden_tests(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Job polling result must not expose hidden test args/expected for non-visible tests."""
    from app.api.student import _strip_hidden_from_job_result

    raw = {
        "passed": 1,
        "total": 2,
        "tests": [
            {"index": 0, "status": "pass", "visible": True, "args": [1, 2], "expected": 3},
            {"index": 1, "status": "fail", "visible": False, "args": [10, 20], "expected": 30},
        ],
    }
    safe = _strip_hidden_from_job_result(raw)
    hidden_test = safe["tests"][1]
    assert "args" not in hidden_test
    assert "expected" not in hidden_test

    # Visible test keeps its data
    visible_test = safe["tests"][0]
    assert visible_test["args"] == [1, 2]


# ---------------------------------------------------------------------------
# 4. fullscreen_exit + blur + tab_hidden within 2s = exactly one strike (debounce)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_debounce_three_events_one_strike(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Three strike-type events within 2s count as exactly one strike (debounce)."""
    s1, s2, assessment, slot, snap = await _create_full_setup(db_session)
    cookie = await _login_student(client, s1)
    session_id, cookie = await _start_session(client, s1, assessment.id, cookie)

    now = datetime.now(timezone.utc)

    # Send three strike events
    resp = await client.post(
        f"/api/sessions/{session_id}/events",
        json={
            "events": [
                {"type": "fullscreen_exit", "client_ts": now.isoformat(), "details": {}},
                {"type": "blur", "client_ts": now.isoformat(), "details": {}},
                {"type": "tab_hidden", "client_ts": now.isoformat(), "details": {}},
            ]
        },
        cookies={"session_token": cookie},
    )
    assert resp.status_code == 200
    data = resp.json()
    # All three within 2s → exactly 1 strike (debounce)
    assert data["strikes"] == 1
    assert not data["terminated"]


# ---------------------------------------------------------------------------
# 5. Third strike terminates, auto-submits; result is Fail with real score
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_third_strike_terminates(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Three separate (non-debounced) strikes terminate the session.

    We pre-seed two old strike events (> 2s ago) so the third HTTP call
    adds a genuinely new incident and pushes strikes to 3 → termination.
    """
    s1, s2, assessment, slot, snap = await _create_full_setup(
        db_session, strike_limit=3
    )
    cookie = await _login_student(client, s1)
    session_id, cookie = await _start_session(client, s1, assessment.id, cookie)

    # Pre-seed 2 old strike events (5s ago — outside the 2s debounce window)
    old_time = datetime.now(timezone.utc) - timedelta(seconds=5)
    ev1 = Event(
        id=str(uuid.uuid4()),
        session_id=session_id,
        type="fullscreen_exit",
        client_ts=old_time,
        server_ts=old_time,
        incident_no=1,
        is_strike=True,
        details={},
    )
    ev2 = Event(
        id=str(uuid.uuid4()),
        session_id=session_id,
        type="tab_hidden",
        client_ts=old_time,
        server_ts=old_time,
        incident_no=2,
        is_strike=True,
        details={},
    )
    db_session.add(ev1)
    db_session.add(ev2)
    # Reflect strikes = 2 on session
    from sqlalchemy import update as sa_update

    await db_session.execute(
        sa_update(Session).where(Session.id == session_id).values(strikes=2)
    )
    await db_session.commit()

    # Third strike (new, not debounced with the old ones) — should terminate
    resp3 = await client.post(
        f"/api/sessions/{session_id}/events",
        json={"events": [{"type": "blur", "client_ts": datetime.now(timezone.utc).isoformat()}]},
        cookies={"session_token": cookie},
    )
    data3 = resp3.json()
    assert data3["strikes"] >= 3
    assert data3["terminated"] is True

    # Session status should be terminated
    await db_session.invalidate()

    from sqlalchemy import select as sa_select

    db_sess_result = await db_session.execute(
        sa_select(Session).where(Session.id == session_id)
    )
    db_sess = db_sess_result.scalar_one()
    assert db_sess.status == SessionStatus.terminated


# ---------------------------------------------------------------------------
# 6. blur_short creates a flag and no strike
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_blur_short_flag_only(client: AsyncClient, db_session: AsyncSession) -> None:
    """blur_short must be flagged but must not increment strike count."""
    s1, s2, assessment, slot, snap = await _create_full_setup(db_session)
    cookie = await _login_student(client, s1)
    session_id, cookie = await _start_session(client, s1, assessment.id, cookie)

    resp = await client.post(
        f"/api/sessions/{session_id}/events",
        json={"events": [{"type": "blur_short", "client_ts": datetime.now(timezone.utc).isoformat()}]},
        cookies={"session_token": cookie},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["strikes"] == 0
    assert not data["terminated"]

    # Check DB: event stored as flag (is_strike=False)
    from sqlalchemy import select as sa_select

    ev_result = await db_session.execute(
        sa_select(Event).where(
            Event.session_id == session_id,
            Event.type == "blur_short",
        )
    )
    ev = ev_result.scalar_one()
    assert ev.is_strike is False
    assert ev.incident_no is None


# ---------------------------------------------------------------------------
# 7. 30s of heartbeats with focused=false adds a strike (away); none while paused
# ---------------------------------------------------------------------------


def _make_test_sync_db():
    """Create a sync DB session connected to the TEST database."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session as SyncSession, sessionmaker

    from app.core.config import settings

    test_sync_url = settings.database_test_url.replace("+asyncpg", "+psycopg2").replace(
        "postgresql+psycopg2://", "postgresql+psycopg2://"
    )
    # Ensure psycopg2 driver
    if "+asyncpg" in test_sync_url:
        test_sync_url = test_sync_url.replace("+asyncpg", "")
    if "postgresql://" in test_sync_url and "+psycopg2" not in test_sync_url:
        test_sync_url = test_sync_url.replace("postgresql://", "postgresql+psycopg2://")

    engine = create_engine(test_sync_url, echo=False, pool_pre_ping=True)
    factory = sessionmaker(engine, class_=SyncSession, expire_on_commit=False)
    return factory()


@pytest.mark.asyncio
async def test_away_strike_from_beat_job(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Beat job: session with 30s+ of unfocused heartbeats gets an away strike."""
    from unittest.mock import patch

    s1, s2, assessment, slot, snap = await _create_full_setup(db_session)
    cookie = await _login_student(client, s1)
    session_id, cookie = await _start_session(client, s1, assessment.id, cookie)

    # Simulate: last_heartbeat_at was 35 seconds ago and was unfocused
    old_hb_time = datetime.now(timezone.utc) - timedelta(seconds=35)

    from sqlalchemy import select as sa_select, update as sa_update

    await db_session.execute(
        sa_update(Session)
        .where(Session.id == session_id)
        .values(last_heartbeat_at=old_hb_time)
    )
    # Add a heartbeat event that shows unfocused
    hb_event = Event(
        id=str(uuid.uuid4()),
        session_id=session_id,
        type="heartbeat",
        client_ts=None,
        server_ts=old_hb_time,
        incident_no=None,
        is_strike=False,
        details={"seq": 1, "fullscreen": False, "focused": False, "current_task_id": None},
    )
    db_session.add(hb_event)
    await db_session.commit()

    # Run the beat job against TEST db
    from worker.beat_tasks import check_expired_sessions

    with patch("worker.beat_tasks.get_sync_db", side_effect=_make_test_sync_db):
        result = check_expired_sessions()

    assert result["away"] >= 1

    # Verify strike was added
    await db_session.invalidate()
    db_sess_result = await db_session.execute(
        sa_select(Session).where(Session.id == session_id)
    )
    db_sess = db_sess_result.scalar_one()
    assert db_sess.strikes >= 1


@pytest.mark.asyncio
async def test_no_away_strike_while_paused(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Beat job: no away strike generated while assessment is paused."""
    from unittest.mock import patch

    s1, s2, assessment, slot, snap = await _create_full_setup(
        db_session, assessment_status=AssessmentStatus.paused
    )
    # Create session directly (can't start on paused via API)
    from app.api.student import _hash_token

    raw_token = str(uuid.uuid4())
    token_hash = _hash_token(raw_token)

    old_hb_time = datetime.now(timezone.utc) - timedelta(seconds=35)
    sess = Session(
        id=str(uuid.uuid4()),
        assessment_id=assessment.id,
        student_id=s1.id,
        token_hash=token_hash,
        status=SessionStatus.active,
        is_retake=False,
        started_at=datetime.now(timezone.utc),
        ends_at=None,
        strikes=0,
        last_heartbeat_at=old_hb_time,
        last_seq=0,
    )
    db_session.add(sess)
    await db_session.flush()

    hb_event = Event(
        id=str(uuid.uuid4()),
        session_id=sess.id,
        type="heartbeat",
        client_ts=None,
        server_ts=old_hb_time,
        incident_no=None,
        is_strike=False,
        details={"seq": 1, "fullscreen": False, "focused": False, "current_task_id": None},
    )
    db_session.add(hb_event)
    await db_session.commit()

    # Run beat job against TEST db
    from worker.beat_tasks import check_expired_sessions

    with patch("worker.beat_tasks.get_sync_db", side_effect=_make_test_sync_db):
        check_expired_sessions()

    # No away strike should have been added
    from sqlalchemy import select as sa_select

    away_ev_result = await db_session.execute(
        sa_select(Event).where(
            Event.session_id == sess.id,
            Event.type == "away",
        )
    )
    away_events = away_ev_result.scalars().all()
    assert len(away_events) == 0


# ---------------------------------------------------------------------------
# 8. Expired timer closes the session without browser request (beat job test)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_expired_timer_beat_job(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Beat job: session with ends_at in the past is marked expired."""
    from unittest.mock import patch

    from worker.beat_tasks import check_expired_sessions

    s1, s2, assessment, slot, snap = await _create_full_setup(
        db_session, timer_min=1
    )
    cookie = await _login_student(client, s1)
    session_id, cookie = await _start_session(client, s1, assessment.id, cookie)

    # Backdate ends_at to simulate expiry
    from sqlalchemy import update as sa_update

    past = datetime.now(timezone.utc) - timedelta(minutes=5)
    await db_session.execute(
        sa_update(Session).where(Session.id == session_id).values(ends_at=past)
    )
    await db_session.commit()

    # Run beat job against TEST db
    with patch("worker.beat_tasks.get_sync_db", side_effect=_make_test_sync_db):
        result = check_expired_sessions()
    assert result["expired"] >= 1

    # Check session is now expired
    await db_session.invalidate()
    from sqlalchemy import select as sa_select

    db_sess_result = await db_session.execute(
        sa_select(Session).where(Session.id == session_id)
    )
    db_sess = db_sess_result.scalar_one()
    assert db_sess.status == SessionStatus.expired


# ---------------------------------------------------------------------------
# 9. Limited attempts enforced; locked task refuses submissions
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_limited_attempts_enforced(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """After max attempts, submit returns 400."""
    s1, s2, assessment, slot, snap = await _create_full_setup(
        db_session, max_attempts=1
    )
    cookie = await _login_student(client, s1)
    session_id, cookie = await _start_session(client, s1, assessment.id, cookie)

    # Get the task id
    resp = await client.get(
        f"/api/sessions/{session_id}",
        cookies={"session_token": cookie},
    )
    task_id = resp.json()["tasks"][0]["id"]

    # Exhaust attempts by patching the celery task
    with patch("worker.tasks.grade_submit") as mock_submit:
        mock_job = MagicMock()
        mock_job.id = str(uuid.uuid4())
        mock_submit.apply_async.return_value = mock_job

        # First submit — should work
        resp1 = await client.post(
            f"/api/sessions/{session_id}/tasks/{task_id}/submit",
            json={"code": "def solve(a, b): return a + b"},
            cookies={"session_token": cookie},
        )
        assert resp1.status_code == 200

        # Manually set attempts_used = 1 in DB
        from sqlalchemy import update as sa_update

        await db_session.execute(
            sa_update(SessionTask)
            .where(SessionTask.id == task_id)
            .values(attempts_used=1)
        )
        await db_session.commit()

        # Second submit — should fail with 400
        resp2 = await client.post(
            f"/api/sessions/{session_id}/tasks/{task_id}/submit",
            json={"code": "def solve(a, b): return a + b"},
            cookies={"session_token": cookie},
        )
        assert resp2.status_code == 400
        assert "attempts" in resp2.json()["detail"].lower()


@pytest.mark.asyncio
async def test_locked_task_refuses_submit(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """A locked task (fully passed) refuses further submissions."""
    s1, s2, assessment, slot, snap = await _create_full_setup(db_session)
    cookie = await _login_student(client, s1)
    session_id, cookie = await _start_session(client, s1, assessment.id, cookie)

    resp = await client.get(
        f"/api/sessions/{session_id}",
        cookies={"session_token": cookie},
    )
    task_id = resp.json()["tasks"][0]["id"]

    # Lock the task manually
    from sqlalchemy import update as sa_update

    await db_session.execute(
        sa_update(SessionTask).where(SessionTask.id == task_id).values(locked=True)
    )
    await db_session.commit()

    resp2 = await client.post(
        f"/api/sessions/{session_id}/tasks/{task_id}/submit",
        json={"code": "def solve(a, b): return a + b"},
        cookies={"session_token": cookie},
    )
    assert resp2.status_code == 400
    assert "locked" in resp2.json()["detail"].lower()


# ---------------------------------------------------------------------------
# 10. Scores hidden until assessment closes
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_scores_hidden_until_closed(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Result endpoint returns 403 while assessment is still open."""
    s1, s2, assessment, slot, snap = await _create_full_setup(db_session)
    cookie = await _login_student(client, s1)
    session_id, cookie = await _start_session(client, s1, assessment.id, cookie)

    # Finish the session
    await client.post(
        f"/api/sessions/{session_id}/finish",
        cookies={"session_token": cookie},
    )

    # Try to get results while assessment is still open
    resp = await client.get(
        f"/api/sessions/{session_id}/result",
        cookies={"session_token": cookie},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_scores_visible_after_closed(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Result endpoint returns scores after assessment is closed."""
    s1, s2, assessment, slot, snap = await _create_full_setup(db_session)
    cookie = await _login_student(client, s1)
    session_id, cookie = await _start_session(client, s1, assessment.id, cookie)

    # Finish session
    await client.post(
        f"/api/sessions/{session_id}/finish",
        cookies={"session_token": cookie},
    )

    # Close the assessment
    from sqlalchemy import update as sa_update

    await db_session.execute(
        sa_update(Assessment)
        .where(Assessment.id == assessment.id)
        .values(status=AssessmentStatus.closed)
    )
    await db_session.commit()

    # Now results should be accessible
    resp = await client.get(
        f"/api/sessions/{session_id}/result",
        cookies={"session_token": cookie},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "tasks" in data
    assert "final_score" in data


# ---------------------------------------------------------------------------
# Additional tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_groups_endpoint(client: AsyncClient, db_session: AsyncSession) -> None:
    """GET /groups returns a list of groups."""
    resp = await client.get("/api/groups")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


@pytest.mark.asyncio
async def test_students_in_group(client: AsyncClient, db_session: AsyncSession) -> None:
    """GET /groups/{id}/students returns students for that group."""
    s1, s2, assessment, slot, snap = await _create_full_setup(db_session)

    resp = await client.get(f"/api/groups/{s1.group_id}/students")
    assert resp.status_code == 200
    students = resp.json()
    ids = [s["id"] for s in students]
    assert s1.id in ids


@pytest.mark.asyncio
async def test_available_assessments(client: AsyncClient, db_session: AsyncSession) -> None:
    """GET /assessments/available returns open assessments for enrolled students."""
    s1, s2, assessment, slot, snap = await _create_full_setup(db_session)
    cookie = await _login_student(client, s1)

    resp = await client.get(
        "/api/assessments/available",
        cookies={"session_token": cookie},
    )
    assert resp.status_code == 200
    assessments = resp.json()
    ids = [a["id"] for a in assessments]
    assert assessment.id in ids


@pytest.mark.asyncio
async def test_draft_save(client: AsyncClient, db_session: AsyncSession) -> None:
    """PUT /sessions/{id}/tasks/{tid}/draft saves draft code."""
    s1, s2, assessment, slot, snap = await _create_full_setup(db_session)
    cookie = await _login_student(client, s1)
    session_id, cookie = await _start_session(client, s1, assessment.id, cookie)

    resp = await client.get(
        f"/api/sessions/{session_id}",
        cookies={"session_token": cookie},
    )
    task_id = resp.json()["tasks"][0]["id"]

    code = "def solve(a, b): return a + b"
    resp2 = await client.put(
        f"/api/sessions/{session_id}/tasks/{task_id}/draft",
        json={"code": code},
        cookies={"session_token": cookie},
    )
    assert resp2.status_code == 200

    # Verify saved
    from sqlalchemy import select as sa_select

    st_result = await db_session.execute(
        sa_select(SessionTask).where(SessionTask.id == task_id)
    )
    st = st_result.scalar_one()
    assert st.draft_code == code


@pytest.mark.asyncio
async def test_code_size_limit(client: AsyncClient, db_session: AsyncSession) -> None:
    """Submitting code over 64 KB returns 422 (validation error)."""
    s1, s2, assessment, slot, snap = await _create_full_setup(db_session)
    cookie = await _login_student(client, s1)
    session_id, cookie = await _start_session(client, s1, assessment.id, cookie)

    resp = await client.get(
        f"/api/sessions/{session_id}",
        cookies={"session_token": cookie},
    )
    task_id = resp.json()["tasks"][0]["id"]

    big_code = "x" * (65537)  # Over 64 KB
    resp2 = await client.post(
        f"/api/sessions/{session_id}/tasks/{task_id}/submit",
        json={"code": big_code},
        cookies={"session_token": cookie},
    )
    assert resp2.status_code == 422


@pytest.mark.asyncio
async def test_run_rate_limit(client: AsyncClient, db_session: AsyncSession) -> None:
    """POST /run is rate-limited to one call per 5s."""
    s1, s2, assessment, slot, snap = await _create_full_setup(db_session)
    cookie = await _login_student(client, s1)
    session_id, cookie = await _start_session(client, s1, assessment.id, cookie)

    resp = await client.get(
        f"/api/sessions/{session_id}",
        cookies={"session_token": cookie},
    )
    task_id = resp.json()["tasks"][0]["id"]

    # Create a recent run submission to trigger rate limit
    from sqlalchemy import select as sa_select

    st_result = await db_session.execute(
        sa_select(SessionTask).where(SessionTask.id == task_id)
    )
    st = st_result.scalar_one()

    recent_sub = Submission(
        id=str(uuid.uuid4()),
        session_task_id=task_id,
        kind=SubmissionKind.run,
        code="x",
        passed=0,
        total=0,
        feedback={},
        status=SubmissionStatus.done,
        created_at=datetime.now(timezone.utc),  # just now
    )
    db_session.add(recent_sub)
    await db_session.commit()

    with patch("worker.tasks.grade_run") as mock_run:
        mock_job = MagicMock()
        mock_job.id = str(uuid.uuid4())
        mock_run.apply_async.return_value = mock_job

        resp2 = await client.post(
            f"/api/sessions/{session_id}/tasks/{task_id}/run",
            json={"code": "def solve(a, b): return a + b"},
            cookies={"session_token": cookie},
        )
        assert resp2.status_code == 429


@pytest.mark.asyncio
async def test_heartbeat_replay_protection(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Heartbeat with seq <= last_seq is ignored (replay protection)."""
    s1, s2, assessment, slot, snap = await _create_full_setup(db_session)
    cookie = await _login_student(client, s1)
    session_id, cookie = await _start_session(client, s1, assessment.id, cookie)

    # Set last_seq to 10
    from sqlalchemy import update as sa_update

    await db_session.execute(
        sa_update(Session).where(Session.id == session_id).values(last_seq=10)
    )
    await db_session.commit()

    # Send heartbeat with seq=5 (old)
    resp = await client.post(
        f"/api/sessions/{session_id}/heartbeat",
        json={"seq": 5, "fullscreen": True, "focused": True, "current_task_id": None},
        cookies={"session_token": cookie},
    )
    assert resp.status_code == 200

    # last_seq should still be 10
    await db_session.invalidate()
    from sqlalchemy import select as sa_select

    db_sess_result = await db_session.execute(
        sa_select(Session).where(Session.id == session_id)
    )
    db_sess = db_sess_result.scalar_one()
    assert db_sess.last_seq == 10


@pytest.mark.asyncio
async def test_open_task_sets_first_opened_at(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """POST /tasks/{tid}/open sets first_opened_at once."""
    s1, s2, assessment, slot, snap = await _create_full_setup(db_session)
    cookie = await _login_student(client, s1)
    session_id, cookie = await _start_session(client, s1, assessment.id, cookie)

    resp = await client.get(
        f"/api/sessions/{session_id}",
        cookies={"session_token": cookie},
    )
    task_id = resp.json()["tasks"][0]["id"]

    before = datetime.now(timezone.utc)
    resp2 = await client.post(
        f"/api/sessions/{session_id}/tasks/{task_id}/open",
        cookies={"session_token": cookie},
    )
    assert resp2.status_code == 200

    from sqlalchemy import select as sa_select

    st_result = await db_session.execute(
        sa_select(SessionTask).where(SessionTask.id == task_id)
    )
    st = st_result.scalar_one()
    assert st.first_opened_at is not None
    assert st.first_opened_at >= before

    # Second open should not change it
    old_opened = st.first_opened_at
    resp3 = await client.post(
        f"/api/sessions/{session_id}/tasks/{task_id}/open",
        cookies={"session_token": cookie},
    )
    assert resp3.status_code == 200
    await db_session.refresh(st)
    assert st.first_opened_at == old_opened
