"""
Model tests: create one of each model type, assert persistence, and
verify that unique constraints reject duplicates.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import (
    Assessment,
    Course,
    CourseGroup,
    Event,
    Group,
    LoginLog,
    Restore,
    Session,
    SessionTask,
    Slot,
    SlotVariant,
    StaffUser,
    Student,
    Submission,
    Task,
    TaskSnapshot,
    TestCase,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


async def _make_staff(session: AsyncSession, email: str = "teacher@test.com") -> StaffUser:
    u = StaffUser(
        role="teacher",
        email=email,
        password_hash="hashed",
        full_name="Test Teacher",
    )
    session.add(u)
    await session.flush()
    return u


async def _make_group(session: AsyncSession, code: str = "GRP-01") -> Group:
    g = Group(code=code)
    session.add(g)
    await session.flush()
    return g


async def _make_student(
    session: AsyncSession, group_id: str, full_name: str = "Ali Karimov"
) -> Student:
    s = Student(full_name=full_name, group_id=group_id)
    session.add(s)
    await session.flush()
    return s


async def _make_course(session: AsyncSession, owner_id: str) -> Course:
    c = Course(name="Test Course", owner_id=owner_id)
    session.add(c)
    await session.flush()
    return c


async def _make_task(session: AsyncSession, author_id: str) -> Task:
    t = Task(
        author_id=author_id,
        type="algorithm",
        title="Test Task",
        statement="Return x+1.",
        function_name="solve",
        compare_mode="exact",
        attempt_mode="limited",
        max_attempts=5,
        test_time_limit=2.0,
    )
    session.add(t)
    await session.flush()
    return t


async def _make_snapshot(session: AsyncSession, task_id: str) -> TaskSnapshot:
    snap = TaskSnapshot(source_task_id=task_id, frozen={"title": "snap"})
    session.add(snap)
    await session.flush()
    return snap


async def _make_assessment(session: AsyncSession, course_id: str) -> Assessment:
    a = Assessment(
        course_id=course_id,
        title="Test Assessment",
        kind="classwork",
        shuffle=False,
        strike_limit=3,
        status="draft",
    )
    session.add(a)
    await session.flush()
    return a


async def _make_slot(session: AsyncSession, assessment_id: str, position: int = 1) -> Slot:
    s = Slot(assessment_id=assessment_id, position=position)
    session.add(s)
    await session.flush()
    return s


async def _make_session(
    session: AsyncSession,
    assessment_id: str,
    student_id: str,
    is_retake: bool = False,
    token: str = "tok1",
) -> Session:
    sess = Session(
        assessment_id=assessment_id,
        student_id=student_id,
        token_hash=token,
        status="active",
        is_retake=is_retake,
        started_at=_now(),
        strikes=0,
        last_seq=0,
    )
    session.add(sess)
    await session.flush()
    return sess


# ---------------------------------------------------------------------------
# Tests: basic persistence
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_staff_user_persisted(db_session: AsyncSession) -> None:
    u = await _make_staff(db_session, email="staff_persist@test.com")
    await db_session.commit()

    result = await db_session.execute(
        select(StaffUser).where(StaffUser.email == "staff_persist@test.com")
    )
    fetched = result.scalar_one()
    assert fetched.role == "teacher"
    assert fetched.id == u.id


@pytest.mark.asyncio
async def test_group_persisted(db_session: AsyncSession) -> None:
    g = await _make_group(db_session, code="GRP-PERSIST")
    await db_session.commit()

    result = await db_session.execute(select(Group).where(Group.code == "GRP-PERSIST"))
    fetched = result.scalar_one()
    assert fetched.id == g.id


@pytest.mark.asyncio
async def test_student_persisted(db_session: AsyncSession) -> None:
    g = await _make_group(db_session, code="GRP-STU1")
    s = await _make_student(db_session, group_id=g.id, full_name="Persist Student")
    await db_session.commit()

    result = await db_session.execute(select(Student).where(Student.id == s.id))
    fetched = result.scalar_one()
    assert fetched.full_name == "Persist Student"
    assert fetched.group_id == g.id


@pytest.mark.asyncio
async def test_course_and_course_group_persisted(db_session: AsyncSession) -> None:
    teacher = await _make_staff(db_session, email="course_persist@test.com")
    g = await _make_group(db_session, code="GRP-CRS1")
    course = await _make_course(db_session, owner_id=teacher.id)

    cg = CourseGroup(course_id=course.id, group_id=g.id)
    db_session.add(cg)
    await db_session.flush()
    await db_session.commit()

    result = await db_session.execute(
        select(CourseGroup).where(CourseGroup.course_id == course.id)
    )
    fetched = result.scalar_one()
    assert fetched.group_id == g.id


@pytest.mark.asyncio
async def test_task_persisted(db_session: AsyncSession) -> None:
    teacher = await _make_staff(db_session, email="task_persist@test.com")
    task = await _make_task(db_session, author_id=teacher.id)
    await db_session.commit()

    result = await db_session.execute(select(Task).where(Task.id == task.id))
    fetched = result.scalar_one()
    assert fetched.title == "Test Task"
    assert fetched.type == "algorithm"


@pytest.mark.asyncio
async def test_test_case_persisted(db_session: AsyncSession) -> None:
    teacher = await _make_staff(db_session, email="tc_persist@test.com")
    task = await _make_task(db_session, author_id=teacher.id)

    tc = TestCase(
        task_id=task.id,
        args=[1, 2],
        expected=3,
        visible=True,
        position=0,
    )
    db_session.add(tc)
    await db_session.flush()
    await db_session.commit()

    result = await db_session.execute(select(TestCase).where(TestCase.task_id == task.id))
    fetched = result.scalar_one()
    assert fetched.args == [1, 2]
    assert fetched.expected == 3
    assert fetched.visible is True


@pytest.mark.asyncio
async def test_task_snapshot_persisted(db_session: AsyncSession) -> None:
    teacher = await _make_staff(db_session, email="snap_persist@test.com")
    task = await _make_task(db_session, author_id=teacher.id)
    snap = await _make_snapshot(db_session, task_id=task.id)
    await db_session.commit()

    result = await db_session.execute(
        select(TaskSnapshot).where(TaskSnapshot.id == snap.id)
    )
    fetched = result.scalar_one()
    assert fetched.source_task_id == task.id
    assert fetched.frozen == {"title": "snap"}


@pytest.mark.asyncio
async def test_assessment_persisted(db_session: AsyncSession) -> None:
    teacher = await _make_staff(db_session, email="asmt_persist@test.com")
    course = await _make_course(db_session, owner_id=teacher.id)
    a = await _make_assessment(db_session, course_id=course.id)
    await db_session.commit()

    result = await db_session.execute(select(Assessment).where(Assessment.id == a.id))
    fetched = result.scalar_one()
    assert fetched.title == "Test Assessment"
    assert fetched.status == "draft"


@pytest.mark.asyncio
async def test_slot_and_slot_variant_persisted(db_session: AsyncSession) -> None:
    teacher = await _make_staff(db_session, email="slot_persist@test.com")
    course = await _make_course(db_session, owner_id=teacher.id)
    a = await _make_assessment(db_session, course_id=course.id)
    task = await _make_task(db_session, author_id=teacher.id)
    snap = await _make_snapshot(db_session, task_id=task.id)
    slot = await _make_slot(db_session, assessment_id=a.id)

    sv = SlotVariant(slot_id=slot.id, snapshot_id=snap.id)
    db_session.add(sv)
    await db_session.flush()
    await db_session.commit()

    result = await db_session.execute(
        select(SlotVariant).where(SlotVariant.slot_id == slot.id)
    )
    fetched = result.scalar_one()
    assert fetched.snapshot_id == snap.id


@pytest.mark.asyncio
async def test_session_persisted(db_session: AsyncSession) -> None:
    teacher = await _make_staff(db_session, email="sess_persist@test.com")
    g = await _make_group(db_session, code="GRP-SESS1")
    student = await _make_student(db_session, group_id=g.id, full_name="Sess Student")
    course = await _make_course(db_session, owner_id=teacher.id)
    a = await _make_assessment(db_session, course_id=course.id)

    sess = await _make_session(
        db_session,
        assessment_id=a.id,
        student_id=student.id,
        token="unique-tok-persist",
    )
    await db_session.commit()

    result = await db_session.execute(select(Session).where(Session.id == sess.id))
    fetched = result.scalar_one()
    assert fetched.status == "active"
    assert fetched.strikes == 0


@pytest.mark.asyncio
async def test_session_task_persisted(db_session: AsyncSession) -> None:
    teacher = await _make_staff(db_session, email="sesstask_persist@test.com")
    g = await _make_group(db_session, code="GRP-ST1")
    student = await _make_student(db_session, group_id=g.id, full_name="ST Student")
    course = await _make_course(db_session, owner_id=teacher.id)
    a = await _make_assessment(db_session, course_id=course.id)
    task = await _make_task(db_session, author_id=teacher.id)
    snap = await _make_snapshot(db_session, task_id=task.id)
    slot = await _make_slot(db_session, assessment_id=a.id)
    sess = await _make_session(
        db_session,
        assessment_id=a.id,
        student_id=student.id,
        token="sesstask-tok",
    )

    st = SessionTask(
        session_id=sess.id,
        slot_id=slot.id,
        snapshot_id=snap.id,
        order_index=0,
        attempts_used=0,
        locked=False,
    )
    db_session.add(st)
    await db_session.flush()
    await db_session.commit()

    result = await db_session.execute(
        select(SessionTask).where(SessionTask.session_id == sess.id)
    )
    fetched = result.scalar_one()
    assert fetched.order_index == 0
    assert fetched.locked is False


@pytest.mark.asyncio
async def test_submission_persisted(db_session: AsyncSession) -> None:
    teacher = await _make_staff(db_session, email="sub_persist@test.com")
    g = await _make_group(db_session, code="GRP-SUB1")
    student = await _make_student(db_session, group_id=g.id, full_name="Sub Student")
    course = await _make_course(db_session, owner_id=teacher.id)
    a = await _make_assessment(db_session, course_id=course.id)
    task = await _make_task(db_session, author_id=teacher.id)
    snap = await _make_snapshot(db_session, task_id=task.id)
    slot = await _make_slot(db_session, assessment_id=a.id)
    sess = await _make_session(
        db_session,
        assessment_id=a.id,
        student_id=student.id,
        token="sub-tok",
    )

    st = SessionTask(
        session_id=sess.id,
        slot_id=slot.id,
        snapshot_id=snap.id,
        order_index=0,
        attempts_used=0,
        locked=False,
    )
    db_session.add(st)
    await db_session.flush()

    sub = Submission(
        session_task_id=st.id,
        kind="submit",
        code="def solve(x): return x+1",
        passed=1,
        total=1,
        status="done",
        created_at=_now(),
    )
    db_session.add(sub)
    await db_session.flush()
    await db_session.commit()

    result = await db_session.execute(
        select(Submission).where(Submission.session_task_id == st.id)
    )
    fetched = result.scalar_one()
    assert fetched.kind == "submit"
    assert fetched.passed == 1


@pytest.mark.asyncio
async def test_event_persisted(db_session: AsyncSession) -> None:
    teacher = await _make_staff(db_session, email="event_persist@test.com")
    g = await _make_group(db_session, code="GRP-EVT1")
    student = await _make_student(db_session, group_id=g.id, full_name="Evt Student")
    course = await _make_course(db_session, owner_id=teacher.id)
    a = await _make_assessment(db_session, course_id=course.id)
    sess = await _make_session(
        db_session,
        assessment_id=a.id,
        student_id=student.id,
        token="evt-tok",
    )

    ev = Event(
        session_id=sess.id,
        type="fullscreen_exit",
        server_ts=_now(),
        is_strike=True,
    )
    db_session.add(ev)
    await db_session.flush()
    await db_session.commit()

    result = await db_session.execute(
        select(Event).where(Event.session_id == sess.id)
    )
    fetched = result.scalar_one()
    assert fetched.type == "fullscreen_exit"
    assert fetched.is_strike is True


@pytest.mark.asyncio
async def test_restore_persisted(db_session: AsyncSession) -> None:
    teacher = await _make_staff(db_session, email="restore_persist@test.com")
    g = await _make_group(db_session, code="GRP-RST1")
    student = await _make_student(db_session, group_id=g.id, full_name="Rst Student")
    course = await _make_course(db_session, owner_id=teacher.id)
    a = await _make_assessment(db_session, course_id=course.id)
    sess = await _make_session(
        db_session,
        assessment_id=a.id,
        student_id=student.id,
        token="rst-tok",
    )

    r = Restore(
        session_id=sess.id,
        teacher_id=teacher.id,
        reason="Student had technical issues",
        new_timer_min=10,
        created_at=_now(),
    )
    db_session.add(r)
    await db_session.flush()
    await db_session.commit()

    result = await db_session.execute(
        select(Restore).where(Restore.session_id == sess.id)
    )
    fetched = result.scalar_one()
    assert fetched.reason == "Student had technical issues"
    assert fetched.new_timer_min == 10


@pytest.mark.asyncio
async def test_login_log_persisted(db_session: AsyncSession) -> None:
    g = await _make_group(db_session, code="GRP-LOG1")
    student = await _make_student(db_session, group_id=g.id, full_name="Log Student")

    ll = LoginLog(
        student_id=student.id,
        ip="192.168.1.1",
        user_agent="Mozilla/5.0",
        result="ok",
        created_at=_now(),
    )
    db_session.add(ll)
    await db_session.flush()
    await db_session.commit()

    result = await db_session.execute(
        select(LoginLog).where(LoginLog.student_id == student.id)
    )
    fetched = result.scalar_one()
    assert fetched.result == "ok"
    assert fetched.ip == "192.168.1.1"


# ---------------------------------------------------------------------------
# Tests: unique constraints
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_staff_user_email_unique(db_session: AsyncSession) -> None:
    """Duplicate email on staff_user must raise IntegrityError."""
    email = "dup_staff@test.com"
    u1 = StaffUser(
        role="teacher", email=email, password_hash="h1", full_name="A"
    )
    db_session.add(u1)
    await db_session.flush()

    u2 = StaffUser(
        role="admin", email=email, password_hash="h2", full_name="B"
    )
    db_session.add(u2)
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_group_code_unique(db_session: AsyncSession) -> None:
    """Duplicate group code must raise IntegrityError."""
    g1 = Group(code="DUP-GRP")
    db_session.add(g1)
    await db_session.flush()

    g2 = Group(code="DUP-GRP")
    db_session.add(g2)
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_student_fullname_group_unique(db_session: AsyncSession) -> None:
    """Same (full_name, group_id) must raise IntegrityError."""
    g = await _make_group(db_session, code="GRP-DUP-STU")
    s1 = Student(full_name="Dup Student", group_id=g.id)
    db_session.add(s1)
    await db_session.flush()

    s2 = Student(full_name="Dup Student", group_id=g.id)
    db_session.add(s2)
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_course_group_unique(db_session: AsyncSession) -> None:
    """Duplicate (course_id, group_id) in course_group must raise IntegrityError."""
    teacher = await _make_staff(db_session, email="cg_dup@test.com")
    g = await _make_group(db_session, code="GRP-CG-DUP")
    course = await _make_course(db_session, owner_id=teacher.id)

    cg1 = CourseGroup(course_id=course.id, group_id=g.id)
    db_session.add(cg1)
    await db_session.flush()

    cg2 = CourseGroup(course_id=course.id, group_id=g.id)
    db_session.add(cg2)
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_session_token_hash_unique(db_session: AsyncSession) -> None:
    """Duplicate token_hash on session must raise IntegrityError."""
    teacher = await _make_staff(db_session, email="sess_dup@test.com")
    g = await _make_group(db_session, code="GRP-SESS-DUP")
    student1 = await _make_student(db_session, group_id=g.id, full_name="Sess DupA")
    student2 = await _make_student(db_session, group_id=g.id, full_name="Sess DupB")
    course = await _make_course(db_session, owner_id=teacher.id)
    a = await _make_assessment(db_session, course_id=course.id)

    sess1 = Session(
        assessment_id=a.id,
        student_id=student1.id,
        token_hash="SAME-TOKEN",
        status="active",
        is_retake=False,
        started_at=_now(),
        strikes=0,
        last_seq=0,
    )
    db_session.add(sess1)
    await db_session.flush()

    sess2 = Session(
        assessment_id=a.id,
        student_id=student2.id,
        token_hash="SAME-TOKEN",
        status="active",
        is_retake=False,
        started_at=_now(),
        strikes=0,
        last_seq=0,
    )
    db_session.add(sess2)
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_session_assessment_student_retake_unique(db_session: AsyncSession) -> None:
    """
    One non-retake session per (assessment, student). A second non-retake
    session for the same (assessment, student) must raise IntegrityError.
    """
    teacher = await _make_staff(db_session, email="sess_retake@test.com")
    g = await _make_group(db_session, code="GRP-RETAKE")
    student = await _make_student(db_session, group_id=g.id, full_name="Retake Student")
    course = await _make_course(db_session, owner_id=teacher.id)
    a = await _make_assessment(db_session, course_id=course.id)

    sess1 = Session(
        assessment_id=a.id,
        student_id=student.id,
        token_hash="retake-tok-1",
        status="active",
        is_retake=False,
        started_at=_now(),
        strikes=0,
        last_seq=0,
    )
    db_session.add(sess1)
    await db_session.flush()

    # Same (assessment_id, student_id, is_retake=False) → should fail
    sess2 = Session(
        assessment_id=a.id,
        student_id=student.id,
        token_hash="retake-tok-2",
        status="active",
        is_retake=False,
        started_at=_now(),
        strikes=0,
        last_seq=0,
    )
    db_session.add(sess2)
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()
