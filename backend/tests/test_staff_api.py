"""
Tests for the staff API (Step 4).

Covers all "Done when" items from PLAN.md step 4:
1. Teacher cannot see another teacher's course results; admin can
2. Editing a bank task after adding to assessment does not change the snapshot
3. Restore requires reason (422 without), resets strikes to 0, keeps old events, applies new timer
4. Extend adds minutes to every active session
5. Retake result capped at 70
6. Theoretical task with no expected_stdout and no AST rule is rejected
7. Excel file opens with openpyxl and has one row per student
"""
from __future__ import annotations

import io
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import hash_password
from app.api.deps import create_staff_token
from app.models.models import (
    Assessment,
    AssessmentStatus,
    Course,
    CourseGroup,
    Event,
    Group,
    Restore,
    Session,
    SessionStatus,
    SessionTask,
    Slot,
    SlotVariant,
    StaffUser,
    Student,
    Submission,
    SubmissionKind,
    SubmissionStatus,
    Task,
    TaskSnapshot,
    TestCase,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_staff_token(staff: StaffUser) -> str:
    return create_staff_token(staff.id, staff.role)


def _auth_headers(staff: StaffUser) -> dict:
    token = _make_staff_token(staff)
    return {"Authorization": f"Bearer {token}"}


async def _create_staff(
    db: AsyncSession,
    *,
    role: str = "teacher",
    email: str | None = None,
) -> StaffUser:
    email = email or f"staff_{uuid.uuid4().hex[:8]}@test.com"
    staff = StaffUser(
        id=str(uuid.uuid4()),
        role=role,
        email=email,
        password_hash=hash_password("password"),
        full_name=f"Staff {uuid.uuid4().hex[:6]}",
    )
    db.add(staff)
    await db.flush()
    return staff


async def _create_group_and_student(db: AsyncSession) -> tuple[Group, Student]:
    group = Group(id=str(uuid.uuid4()), code=f"GRP-{uuid.uuid4().hex[:6]}")
    db.add(group)
    await db.flush()
    student = Student(
        id=str(uuid.uuid4()),
        full_name=f"Student {uuid.uuid4().hex[:6]}",
        group_id=group.id,
    )
    db.add(student)
    await db.flush()
    return group, student


async def _create_course(db: AsyncSession, owner: StaffUser) -> Course:
    course = Course(
        id=str(uuid.uuid4()),
        name=f"Course {uuid.uuid4().hex[:6]}",
        owner_id=owner.id,
    )
    db.add(course)
    await db.flush()
    return course


async def _create_algorithm_task(db: AsyncSession, author: StaffUser) -> Task:
    task = Task(
        id=str(uuid.uuid4()),
        author_id=author.id,
        type="algorithm",
        title=f"Task {uuid.uuid4().hex[:6]}",
        statement="Write a function",
        function_name="solve",
        compare_mode="exact",
        attempt_mode="limited",
        max_attempts=3,
        test_time_limit=2.0,
    )
    db.add(task)
    await db.flush()
    tc = TestCase(
        id=str(uuid.uuid4()),
        task_id=task.id,
        args=[1, 2],
        expected=3,
        visible=True,
        position=0,
    )
    db.add(tc)
    await db.flush()
    return task


async def _create_assessment_with_slot_and_snapshot(
    db: AsyncSession,
    course: Course,
    task: Task,
) -> tuple[Assessment, Slot, TaskSnapshot, SlotVariant]:
    assessment = Assessment(
        id=str(uuid.uuid4()),
        course_id=course.id,
        title="Test Assessment",
        kind="classwork",
        timer_min=30,
        shuffle=False,
        strike_limit=3,
        status=AssessmentStatus.open,
    )
    db.add(assessment)
    await db.flush()

    slot = Slot(id=str(uuid.uuid4()), assessment_id=assessment.id, position=0)
    db.add(slot)
    await db.flush()

    frozen = {
        "type": task.type,
        "title": task.title,
        "statement": task.statement,
        "function_name": task.function_name,
        "compare_mode": task.compare_mode,
        "attempt_mode": task.attempt_mode,
        "max_attempts": task.max_attempts,
        "test_time_limit": task.test_time_limit,
        "tests": [{"args": [1, 2], "expected": 3, "visible": True, "position": 0}],
    }
    snapshot = TaskSnapshot(
        id=str(uuid.uuid4()),
        source_task_id=task.id,
        frozen=frozen,
    )
    db.add(snapshot)
    await db.flush()

    variant = SlotVariant(
        id=str(uuid.uuid4()),
        slot_id=slot.id,
        snapshot_id=snapshot.id,
    )
    db.add(variant)
    await db.flush()
    return assessment, slot, snapshot, variant


async def _create_active_session(
    db: AsyncSession,
    assessment: Assessment,
    student: Student,
    *,
    snapshot: TaskSnapshot,
    slot: Slot,
    is_retake: bool = False,
    strikes: int = 0,
    timer_min: int | None = 30,
) -> Session:
    now = datetime.now(timezone.utc)
    ends_at = now + timedelta(minutes=timer_min) if timer_min else None

    sess = Session(
        id=str(uuid.uuid4()),
        assessment_id=assessment.id,
        student_id=student.id,
        token_hash=str(uuid.uuid4()),
        status=SessionStatus.active,
        is_retake=is_retake,
        started_at=now,
        ends_at=ends_at,
        strikes=strikes,
        last_heartbeat_at=now,
        last_seq=0,
    )
    db.add(sess)
    await db.flush()

    st = SessionTask(
        id=str(uuid.uuid4()),
        session_id=sess.id,
        slot_id=slot.id,
        snapshot_id=snapshot.id,
        order_index=0,
        draft_code=None,
        first_opened_at=None,
        attempts_used=0,
        locked=False,
        score=None,
    )
    db.add(st)
    await db.flush()
    return sess


# ---------------------------------------------------------------------------
# 1. Teacher cannot see another teacher's course results; admin can
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_teacher_cannot_see_other_teacher_results(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    teacher1 = await _create_staff(db_session, role="teacher")
    teacher2 = await _create_staff(db_session, role="teacher")
    admin = await _create_staff(db_session, role="admin")

    course = await _create_course(db_session, owner=teacher1)
    task = await _create_algorithm_task(db_session, author=teacher1)
    assessment, slot, snapshot, variant = await _create_assessment_with_slot_and_snapshot(
        db_session, course, task
    )
    await db_session.commit()

    # teacher2 cannot see results
    r = await client.get(
        f"/api/assessments/{assessment.id}/results",
        headers=_auth_headers(teacher2),
    )
    assert r.status_code == 403, r.text

    # teacher1 can see results
    r = await client.get(
        f"/api/assessments/{assessment.id}/results",
        headers=_auth_headers(teacher1),
    )
    assert r.status_code == 200, r.text

    # admin can see results
    r = await client.get(
        f"/api/assessments/{assessment.id}/results",
        headers=_auth_headers(admin),
    )
    assert r.status_code == 200, r.text


# ---------------------------------------------------------------------------
# 2. Editing a bank task does not change the snapshot
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_editing_task_does_not_change_snapshot(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    teacher = await _create_staff(db_session, role="teacher")
    course = await _create_course(db_session, owner=teacher)
    task = await _create_algorithm_task(db_session, author=teacher)
    _assessment, _slot, snapshot, _variant = await _create_assessment_with_slot_and_snapshot(
        db_session, course, task
    )
    await db_session.commit()

    original_title = snapshot.frozen["title"]

    # Edit the task via API
    r = await client.put(
        f"/api/tasks/{task.id}",
        json={"title": "CHANGED TITLE"},
        headers=_auth_headers(teacher),
    )
    assert r.status_code == 200, r.text

    # Reload snapshot from DB
    await db_session.refresh(snapshot)
    assert snapshot.frozen["title"] == original_title, (
        "Snapshot title should not change when the task is edited"
    )

    # Verify the task itself changed
    await db_session.refresh(task)
    assert task.title == "CHANGED TITLE"


# ---------------------------------------------------------------------------
# 3. Restore requires reason, resets strikes, keeps events, applies new timer
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_restore_requires_reason(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    teacher = await _create_staff(db_session, role="teacher")
    course = await _create_course(db_session, owner=teacher)
    task = await _create_algorithm_task(db_session, author=teacher)
    assessment, slot, snapshot, _ = await _create_assessment_with_slot_and_snapshot(
        db_session, course, task
    )
    group, student = await _create_group_and_student(db_session)
    cg = CourseGroup(
        id=str(uuid.uuid4()),
        course_id=course.id,
        group_id=group.id,
    )
    db_session.add(cg)
    sess = await _create_active_session(
        db_session, assessment, student, snapshot=snapshot, slot=slot, strikes=3
    )
    sess.status = SessionStatus.terminated
    await db_session.commit()

    # Without reason — should fail
    r = await client.post(
        f"/api/sessions/{sess.id}/restore",
        json={"reason": ""},
        headers=_auth_headers(teacher),
    )
    assert r.status_code == 422, r.text


@pytest.mark.asyncio
async def test_restore_resets_strikes_keeps_events_applies_timer(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    teacher = await _create_staff(db_session, role="teacher")
    course = await _create_course(db_session, owner=teacher)
    task = await _create_algorithm_task(db_session, author=teacher)
    assessment, slot, snapshot, _ = await _create_assessment_with_slot_and_snapshot(
        db_session, course, task
    )
    group, student = await _create_group_and_student(db_session)
    cg = CourseGroup(
        id=str(uuid.uuid4()),
        course_id=course.id,
        group_id=group.id,
    )
    db_session.add(cg)
    sess = await _create_active_session(
        db_session, assessment, student, snapshot=snapshot, slot=slot, strikes=3
    )
    sess.status = SessionStatus.terminated

    # Add some events
    ev1 = Event(
        id=str(uuid.uuid4()),
        session_id=sess.id,
        type="fullscreen_exit",
        client_ts=None,
        server_ts=datetime.now(timezone.utc),
        incident_no=1,
        is_strike=True,
        details=None,
    )
    ev2 = Event(
        id=str(uuid.uuid4()),
        session_id=sess.id,
        type="blur",
        client_ts=None,
        server_ts=datetime.now(timezone.utc),
        incident_no=2,
        is_strike=True,
        details=None,
    )
    db_session.add(ev1)
    db_session.add(ev2)
    await db_session.commit()

    r = await client.post(
        f"/api/sessions/{sess.id}/restore",
        json={"reason": "Student had technical issues", "new_timer_min": 20},
        headers=_auth_headers(teacher),
    )
    assert r.status_code == 200, r.text

    await db_session.refresh(sess)
    assert sess.strikes == 0, "Strikes should be reset to 0"
    assert sess.status == SessionStatus.active, "Session should be active after restore"
    assert sess.ends_at is not None

    # Events should still be there
    from sqlalchemy import select
    events_result = await db_session.execute(
        select(Event).where(Event.session_id == sess.id)
    )
    events = events_result.scalars().all()
    event_types = {e.type for e in events}
    assert "fullscreen_exit" in event_types, "Old events should be preserved"
    assert "blur" in event_types, "Old events should be preserved"

    # Restore record should exist
    restore_result = await db_session.execute(
        select(Restore).where(Restore.session_id == sess.id)
    )
    restore = restore_result.scalar_one_or_none()
    assert restore is not None
    assert restore.reason == "Student had technical issues"
    assert restore.new_timer_min == 20


# ---------------------------------------------------------------------------
# 4. Extend adds minutes to every active session
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_extend_adds_minutes_to_active_sessions(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    teacher = await _create_staff(db_session, role="teacher")
    course = await _create_course(db_session, owner=teacher)
    task = await _create_algorithm_task(db_session, author=teacher)
    assessment, slot, snapshot, _ = await _create_assessment_with_slot_and_snapshot(
        db_session, course, task
    )

    group, student1 = await _create_group_and_student(db_session)
    group2, student2 = await _create_group_and_student(db_session)

    cg = CourseGroup(id=str(uuid.uuid4()), course_id=course.id, group_id=group.id)
    db_session.add(cg)
    cg2 = CourseGroup(id=str(uuid.uuid4()), course_id=course.id, group_id=group2.id)
    db_session.add(cg2)

    sess1 = await _create_active_session(
        db_session, assessment, student1, snapshot=snapshot, slot=slot, timer_min=30
    )
    sess2 = await _create_active_session(
        db_session, assessment, student2, snapshot=snapshot, slot=slot, timer_min=30
    )
    await db_session.commit()

    ends_at_1_before = sess1.ends_at
    ends_at_2_before = sess2.ends_at

    r = await client.post(
        f"/api/assessments/{assessment.id}/extend",
        json={"minutes": 10},
        headers=_auth_headers(teacher),
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["extended_sessions"] == 2

    await db_session.refresh(sess1)
    await db_session.refresh(sess2)

    assert sess1.ends_at is not None
    assert sess2.ends_at is not None
    # Both ends_at should be extended by ~10 minutes
    diff1 = (sess1.ends_at - ends_at_1_before).total_seconds()
    diff2 = (sess2.ends_at - ends_at_2_before).total_seconds()
    assert abs(diff1 - 600) < 2, f"Expected ~600s extension, got {diff1}"
    assert abs(diff2 - 600) < 2, f"Expected ~600s extension, got {diff2}"


# ---------------------------------------------------------------------------
# 5. Retake result capped at 70
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_retake_score_capped_at_70(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    from sqlalchemy.orm import selectinload

    teacher = await _create_staff(db_session, role="teacher")
    course = await _create_course(db_session, owner=teacher)
    task = await _create_algorithm_task(db_session, author=teacher)
    assessment, slot, snapshot, _ = await _create_assessment_with_slot_and_snapshot(
        db_session, course, task
    )
    group, student = await _create_group_and_student(db_session)
    cg = CourseGroup(id=str(uuid.uuid4()), course_id=course.id, group_id=group.id)
    db_session.add(cg)

    sess = await _create_active_session(
        db_session, assessment, student, snapshot=snapshot, slot=slot, is_retake=True
    )
    sess.status = SessionStatus.finished
    await db_session.commit()

    # Reload session tasks
    from sqlalchemy import select as sa_select
    st_result = await db_session.execute(
        sa_select(SessionTask).where(SessionTask.session_id == sess.id)
    )
    session_tasks = st_result.scalars().all()
    for st in session_tasks:
        st.score = 100.0
    await db_session.commit()

    r = await client.get(
        f"/api/assessments/{assessment.id}/results",
        headers=_auth_headers(teacher),
    )
    assert r.status_code == 200, r.text
    data = r.json()
    student_results = data["students"]
    assert len(student_results) == 1
    s = student_results[0]
    assert s["is_retake"] is True
    assert s["final_score"] is not None
    assert s["final_score"] <= 70.0, f"Expected retake score <= 70, got {s['final_score']}"


# ---------------------------------------------------------------------------
# 6. Theoretical task with no expected_stdout and no AST rule is rejected
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_theoretical_task_without_checks_rejected(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    teacher = await _create_staff(db_session, role="teacher")
    await db_session.commit()

    # Via POST /tasks
    r = await client.post(
        "/api/tasks",
        json={
            "type": "theoretical",
            "title": "Bad Theoretical",
            "statement": "Some statement",
            "attempt_mode": "limited",
            "max_attempts": 3,
            "checks": {},  # No expected_stdout and no AST rules
        },
        headers=_auth_headers(teacher),
    )
    assert r.status_code == 422, r.text

    # Via POST /tasks/import
    r = await client.post(
        "/api/tasks/import",
        json={
            "type": "theoretical",
            "title": "Bad Theoretical 2",
            "statement": "Some statement",
            "attempts": {"mode": "limited", "max": 3},
            "checks": {},
        },
        headers=_auth_headers(teacher),
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["created"] == 0
    assert len(data["errors"]) == 1
    assert "checks" in data["errors"][0]["field"]


@pytest.mark.asyncio
async def test_theoretical_task_with_expected_stdout_accepted(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    teacher = await _create_staff(db_session, role="teacher")
    await db_session.commit()

    r = await client.post(
        "/api/tasks",
        json={
            "type": "theoretical",
            "title": "Good Theoretical",
            "statement": "Print hello",
            "attempt_mode": "limited",
            "max_attempts": 3,
            "checks": {"expected_stdout": "hello"},
        },
        headers=_auth_headers(teacher),
    )
    assert r.status_code == 201, r.text


@pytest.mark.asyncio
async def test_theoretical_task_with_ast_rule_accepted(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    teacher = await _create_staff(db_session, role="teacher")
    await db_session.commit()

    r = await client.post(
        "/api/tasks",
        json={
            "type": "theoretical",
            "title": "AST Theoretical",
            "statement": "Define a class",
            "attempt_mode": "limited",
            "max_attempts": 3,
            "checks": {"ast": [{"rule": "defines_class", "name": "MyClass"}]},
        },
        headers=_auth_headers(teacher),
    )
    assert r.status_code == 201, r.text


# ---------------------------------------------------------------------------
# 7. Excel file opens with openpyxl and has one row per student
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_excel_export_opens_and_has_correct_rows(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    import openpyxl

    teacher = await _create_staff(db_session, role="teacher")
    course = await _create_course(db_session, owner=teacher)
    task = await _create_algorithm_task(db_session, author=teacher)
    assessment, slot, snapshot, _ = await _create_assessment_with_slot_and_snapshot(
        db_session, course, task
    )

    group, student1 = await _create_group_and_student(db_session)
    group2, student2 = await _create_group_and_student(db_session)
    cg = CourseGroup(id=str(uuid.uuid4()), course_id=course.id, group_id=group.id)
    db_session.add(cg)
    cg2 = CourseGroup(id=str(uuid.uuid4()), course_id=course.id, group_id=group2.id)
    db_session.add(cg2)

    sess1 = await _create_active_session(
        db_session, assessment, student1, snapshot=snapshot, slot=slot
    )
    sess1.status = SessionStatus.finished
    sess2 = await _create_active_session(
        db_session, assessment, student2, snapshot=snapshot, slot=slot
    )
    sess2.status = SessionStatus.finished
    await db_session.commit()

    r = await client.get(
        f"/api/assessments/{assessment.id}/results.xlsx",
        headers=_auth_headers(teacher),
    )
    assert r.status_code == 200, r.text
    assert "spreadsheetml" in r.headers.get("content-type", "")

    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))

    # Header row + 2 student rows
    assert len(rows) >= 3, f"Expected at least 3 rows (header + 2 students), got {len(rows)}"

    # First row is header
    header = rows[0]
    assert header[0] == "Student Name"
    assert header[1] == "Group"

    # Data rows
    data_rows = rows[1:]
    assert len(data_rows) == 2, f"Expected 2 student rows, got {len(data_rows)}"


# ---------------------------------------------------------------------------
# Additional tests: Staff auth
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_staff_login_success(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    staff = StaffUser(
        id=str(uuid.uuid4()),
        role="teacher",
        email=f"login_test_{uuid.uuid4().hex[:8]}@test.com",
        password_hash=hash_password("secret123"),
        full_name="Login Test Teacher",
    )
    db_session.add(staff)
    await db_session.commit()

    r = await client.post(
        "/api/auth/staff",
        json={"email": staff.email, "password": "secret123"},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["staff_id"] == staff.id
    assert data["role"] == "teacher"


@pytest.mark.asyncio
async def test_staff_login_wrong_password(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    staff = StaffUser(
        id=str(uuid.uuid4()),
        role="teacher",
        email=f"wrong_pass_{uuid.uuid4().hex[:8]}@test.com",
        password_hash=hash_password("correct"),
        full_name="Wrong Pass Teacher",
    )
    db_session.add(staff)
    await db_session.commit()

    r = await client.post(
        "/api/auth/staff",
        json={"email": staff.email, "password": "wrong"},
    )
    assert r.status_code == 401, r.text


# ---------------------------------------------------------------------------
# Additional: task bank CRUD
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_create_and_list_tasks(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    teacher = await _create_staff(db_session, role="teacher")
    await db_session.commit()

    r = await client.post(
        "/api/tasks",
        json={
            "type": "algorithm",
            "title": "Two Sum",
            "statement": "Return indices",
            "function_name": "two_sum",
            "compare_mode": "unordered",
            "attempt_mode": "limited",
            "max_attempts": 5,
            "tests": [
                {"args": [[2, 7, 11], 9], "expected": [0, 1], "visible": True},
                {"args": [[3, 3], 6], "expected": [0, 1], "visible": False},
            ],
        },
        headers=_auth_headers(teacher),
    )
    assert r.status_code == 201, r.text
    task_data = r.json()
    task_id = task_data["id"]
    assert len(task_data["test_cases"]) == 2

    # List
    r = await client.get("/api/tasks", headers=_auth_headers(teacher))
    assert r.status_code == 200
    tasks = r.json()
    assert any(t["id"] == task_id for t in tasks)


@pytest.mark.asyncio
async def test_delete_task_non_author_forbidden(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    author = await _create_staff(db_session, role="teacher")
    other = await _create_staff(db_session, role="teacher")
    task = await _create_algorithm_task(db_session, author=author)
    await db_session.commit()

    r = await client.delete(
        f"/api/tasks/{task.id}",
        headers=_auth_headers(other),
    )
    assert r.status_code == 403, r.text


@pytest.mark.asyncio
async def test_admin_can_delete_any_task(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    author = await _create_staff(db_session, role="teacher")
    admin = await _create_staff(db_session, role="admin")
    task = await _create_algorithm_task(db_session, author=author)
    await db_session.commit()

    r = await client.delete(
        f"/api/tasks/{task.id}",
        headers=_auth_headers(admin),
    )
    assert r.status_code == 204, r.text


# ---------------------------------------------------------------------------
# Additional: assessment lifecycle
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_open_assessment_without_slots_fails(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    teacher = await _create_staff(db_session, role="teacher")
    course = await _create_course(db_session, owner=teacher)
    assessment = Assessment(
        id=str(uuid.uuid4()),
        course_id=course.id,
        title="Empty Assessment",
        kind="classwork",
        shuffle=False,
        strike_limit=3,
        status=AssessmentStatus.draft,
    )
    db_session.add(assessment)
    await db_session.commit()

    r = await client.post(
        f"/api/assessments/{assessment.id}/open",
        headers=_auth_headers(teacher),
    )
    assert r.status_code == 400, r.text


@pytest.mark.asyncio
async def test_add_variant_creates_snapshot(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    teacher = await _create_staff(db_session, role="teacher")
    course = await _create_course(db_session, owner=teacher)
    task = await _create_algorithm_task(db_session, author=teacher)
    assessment = Assessment(
        id=str(uuid.uuid4()),
        course_id=course.id,
        title="Build Test",
        kind="classwork",
        shuffle=False,
        strike_limit=3,
        status=AssessmentStatus.draft,
    )
    db_session.add(assessment)
    slot = Slot(id=str(uuid.uuid4()), assessment_id=assessment.id, position=0)
    db_session.add(slot)
    await db_session.commit()

    r = await client.post(
        f"/api/assessments/{assessment.id}/slots/{slot.id}/variants",
        json={"task_id": task.id},
        headers=_auth_headers(teacher),
    )
    assert r.status_code == 201, r.text
    variant_data = r.json()
    assert variant_data["snapshot_id"] is not None
    assert variant_data["task_title"] == task.title


# ---------------------------------------------------------------------------
# Additional: CSV import
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_csv_import_idempotent(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    admin = await _create_staff(db_session, role="admin")
    await db_session.commit()

    csv_data = "full_name,group\nAlice Smith,DT-25-01\nBob Jones,DT-25-01\n"

    r = await client.post(
        "/api/admin/groups/import",
        content=csv_data.encode(),
        headers={
            **_auth_headers(admin),
            "content-type": "text/plain",
        },
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["groups_created"] == 1
    assert data["students_created"] == 2

    # Second import — idempotent
    r2 = await client.post(
        "/api/admin/groups/import",
        content=csv_data.encode(),
        headers={
            **_auth_headers(admin),
            "content-type": "text/plain",
        },
    )
    assert r2.status_code == 200, r2.text
    data2 = r2.json()
    assert data2["groups_created"] == 0
    assert data2["students_created"] == 0
    assert data2["students_updated"] == 2


# ---------------------------------------------------------------------------
# Additional: live board
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_live_board_returns_students(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    teacher = await _create_staff(db_session, role="teacher")
    course = await _create_course(db_session, owner=teacher)
    task = await _create_algorithm_task(db_session, author=teacher)
    assessment, slot, snapshot, _ = await _create_assessment_with_slot_and_snapshot(
        db_session, course, task
    )
    group, student = await _create_group_and_student(db_session)
    cg = CourseGroup(id=str(uuid.uuid4()), course_id=course.id, group_id=group.id)
    db_session.add(cg)

    sess = await _create_active_session(
        db_session, assessment, student, snapshot=snapshot, slot=slot
    )
    await db_session.commit()

    r = await client.get(
        f"/api/assessments/{assessment.id}/live",
        headers=_auth_headers(teacher),
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["status"] in ("open", "paused", "draft", "closed")
    assert len(data["students"]) == 1
    assert data["students"][0]["student_id"] == student.id
