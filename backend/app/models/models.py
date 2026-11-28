"""
SQLAlchemy models for the Code Checker assessment platform.
All primary keys are UUIDs. All timestamps store timezone-aware datetimes.
"""
from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class StaffRole(str, enum.Enum):
    admin = "admin"
    teacher = "teacher"


class TaskType(str, enum.Enum):
    algorithm = "algorithm"
    theoretical = "theoretical"


class CompareMode(str, enum.Enum):
    exact = "exact"
    unordered = "unordered"
    float_ = "float"


class AttemptMode(str, enum.Enum):
    limited = "limited"
    unlimited = "unlimited"


class AssessmentKind(str, enum.Enum):
    classwork = "classwork"
    quiz = "quiz"
    midterm = "midterm"


class AssessmentStatus(str, enum.Enum):
    draft = "draft"
    open = "open"
    paused = "paused"
    closed = "closed"


class SessionStatus(str, enum.Enum):
    active = "active"
    finished = "finished"
    terminated = "terminated"
    expired = "expired"


class SubmissionKind(str, enum.Enum):
    run = "run"
    submit = "submit"
    auto = "auto"


class SubmissionStatus(str, enum.Enum):
    pending = "pending"
    running = "running"
    done = "done"
    error = "error"


class LoginResult(str, enum.Enum):
    ok = "ok"
    blocked = "blocked"
    not_found = "not_found"


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


def _uuid() -> str:
    return str(uuid.uuid4())


class StaffUser(Base):
    __tablename__ = "staff_user"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=_uuid,
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)

    # relationships
    courses: Mapped[list[Course]] = relationship("Course", back_populates="owner")
    tasks: Mapped[list[Task]] = relationship("Task", back_populates="author")
    restores: Mapped[list[Restore]] = relationship("Restore", back_populates="teacher")


class Group(Base):
    __tablename__ = "group"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=_uuid,
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)

    # relationships
    students: Mapped[list[Student]] = relationship("Student", back_populates="group")
    course_groups: Mapped[list[CourseGroup]] = relationship(
        "CourseGroup", back_populates="group"
    )


class Student(Base):
    __tablename__ = "student"
    __table_args__ = (UniqueConstraint("full_name", "group_id", name="uq_student_name_group"),)

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=_uuid,
    )
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    group_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("group.id", ondelete="RESTRICT"), nullable=False
    )

    # relationships
    group: Mapped[Group] = relationship("Group", back_populates="students")
    sessions: Mapped[list[Session]] = relationship("Session", back_populates="student")
    login_logs: Mapped[list[LoginLog]] = relationship(
        "LoginLog", back_populates="student"
    )


class Course(Base):
    __tablename__ = "course"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=_uuid,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    owner_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("staff_user.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # relationships
    owner: Mapped[StaffUser] = relationship("StaffUser", back_populates="courses")
    course_groups: Mapped[list[CourseGroup]] = relationship(
        "CourseGroup", back_populates="course"
    )
    assessments: Mapped[list[Assessment]] = relationship(
        "Assessment", back_populates="course"
    )


class CourseGroup(Base):
    __tablename__ = "course_group"
    __table_args__ = (
        UniqueConstraint("course_id", "group_id", name="uq_course_group"),
    )

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=_uuid,
    )
    course_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("course.id", ondelete="CASCADE"),
        nullable=False,
    )
    group_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("group.id", ondelete="CASCADE"),
        nullable=False,
    )

    # relationships
    course: Mapped[Course] = relationship("Course", back_populates="course_groups")
    group: Mapped[Group] = relationship("Group", back_populates="course_groups")


class Task(Base):
    __tablename__ = "task"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=_uuid,
    )
    author_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("staff_user.id", ondelete="SET NULL"),
        nullable=True,
    )
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    function_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    function_params: Mapped[str | None] = mapped_column(String(512), nullable=True)
    compare_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    checks: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    attempt_mode: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default="limited"
    )
    max_attempts: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # time-band fields (minutes, for unlimited attempt mode)
    time_best: Mapped[int | None] = mapped_column(Integer, nullable=True)
    time_avg: Mapped[int | None] = mapped_column(Integer, nullable=True)
    time_worst: Mapped[int | None] = mapped_column(Integer, nullable=True)
    test_time_limit: Mapped[float] = mapped_column(
        Float, nullable=False, server_default="2.0"
    )

    # relationships
    author: Mapped[StaffUser | None] = relationship("StaffUser", back_populates="tasks")
    test_cases: Mapped[list[TestCase]] = relationship(
        "TestCase", back_populates="task", cascade="all, delete-orphan"
    )
    snapshots: Mapped[list[TaskSnapshot]] = relationship(
        "TaskSnapshot", back_populates="source_task"
    )


class TestCase(Base):
    __tablename__ = "test_case"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=_uuid,
    )
    task_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("task.id", ondelete="CASCADE"),
        nullable=False,
    )
    args: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    expected: Mapped[object] = mapped_column(JSONB, nullable=False)
    visible: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    position: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")

    # relationships
    task: Mapped[Task] = relationship("Task", back_populates="test_cases")


class TaskSnapshot(Base):
    __tablename__ = "task_snapshot"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=_uuid,
    )
    source_task_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("task.id", ondelete="SET NULL"),
        nullable=True,
    )
    frozen: Mapped[dict] = mapped_column(JSONB, nullable=False)

    # relationships
    source_task: Mapped[Task | None] = relationship(
        "Task", back_populates="snapshots"
    )
    slot_variants: Mapped[list[SlotVariant]] = relationship(
        "SlotVariant", back_populates="snapshot"
    )
    session_tasks: Mapped[list[SessionTask]] = relationship(
        "SessionTask", back_populates="snapshot"
    )


class Assessment(Base):
    __tablename__ = "assessment"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=_uuid,
    )
    course_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("course.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    timer_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    opens_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    closes_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    shuffle: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    strike_limit: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="3"
    )
    strike_settings: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default="draft"
    )

    # relationships
    course: Mapped[Course] = relationship("Course", back_populates="assessments")
    slots: Mapped[list[Slot]] = relationship(
        "Slot", back_populates="assessment", cascade="all, delete-orphan"
    )
    sessions: Mapped[list[Session]] = relationship(
        "Session", back_populates="assessment"
    )


class Slot(Base):
    __tablename__ = "slot"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=_uuid,
    )
    assessment_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("assessment.id", ondelete="CASCADE"),
        nullable=False,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    # relationships
    assessment: Mapped[Assessment] = relationship("Assessment", back_populates="slots")
    variants: Mapped[list[SlotVariant]] = relationship(
        "SlotVariant", back_populates="slot", cascade="all, delete-orphan"
    )
    session_tasks: Mapped[list[SessionTask]] = relationship(
        "SessionTask", back_populates="slot"
    )


class SlotVariant(Base):
    __tablename__ = "slot_variant"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=_uuid,
    )
    slot_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("slot.id", ondelete="CASCADE"),
        nullable=False,
    )
    snapshot_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("task_snapshot.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # relationships
    slot: Mapped[Slot] = relationship("Slot", back_populates="variants")
    snapshot: Mapped[TaskSnapshot] = relationship(
        "TaskSnapshot", back_populates="slot_variants"
    )


class Session(Base):
    __tablename__ = "session"
    __table_args__ = (
        UniqueConstraint(
            "assessment_id", "student_id", "is_retake", name="uq_session_assessment_student_retake"
        ),
    )

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=_uuid,
    )
    assessment_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("assessment.id", ondelete="RESTRICT"),
        nullable=False,
    )
    student_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("student.id", ondelete="RESTRICT"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default="active"
    )
    is_retake: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    ends_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    strikes: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_seq: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")

    # relationships
    assessment: Mapped[Assessment] = relationship(
        "Assessment", back_populates="sessions"
    )
    student: Mapped[Student] = relationship("Student", back_populates="sessions")
    session_tasks: Mapped[list[SessionTask]] = relationship(
        "SessionTask", back_populates="session", cascade="all, delete-orphan"
    )
    events: Mapped[list[Event]] = relationship(
        "Event", back_populates="session", cascade="all, delete-orphan"
    )
    restores: Mapped[list[Restore]] = relationship(
        "Restore", back_populates="session", cascade="all, delete-orphan"
    )


class SessionTask(Base):
    __tablename__ = "session_task"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=_uuid,
    )
    session_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("session.id", ondelete="CASCADE"),
        nullable=False,
    )
    slot_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("slot.id", ondelete="RESTRICT"),
        nullable=False,
    )
    snapshot_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("task_snapshot.id", ondelete="RESTRICT"),
        nullable=False,
    )
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)
    draft_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    first_opened_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    attempts_used: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0"
    )
    locked: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    score: Mapped[float | None] = mapped_column(Float, nullable=True)

    # relationships
    session: Mapped[Session] = relationship("Session", back_populates="session_tasks")
    slot: Mapped[Slot] = relationship("Slot", back_populates="session_tasks")
    snapshot: Mapped[TaskSnapshot] = relationship(
        "TaskSnapshot", back_populates="session_tasks"
    )
    submissions: Mapped[list[Submission]] = relationship(
        "Submission", back_populates="session_task", cascade="all, delete-orphan"
    )


class Submission(Base):
    __tablename__ = "submission"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=_uuid,
    )
    session_task_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("session_task.id", ondelete="CASCADE"),
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    code: Mapped[str] = mapped_column(Text, nullable=False)
    passed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    feedback: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default="pending"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    # relationships
    session_task: Mapped[SessionTask] = relationship(
        "SessionTask", back_populates="submissions"
    )


class Event(Base):
    __tablename__ = "event"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=_uuid,
    )
    session_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("session.id", ondelete="CASCADE"),
        nullable=False,
    )
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    client_ts: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    server_ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    incident_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_strike: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    details: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # relationships
    session: Mapped[Session] = relationship("Session", back_populates="events")


class Restore(Base):
    __tablename__ = "restore"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=_uuid,
    )
    session_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("session.id", ondelete="CASCADE"),
        nullable=False,
    )
    teacher_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("staff_user.id", ondelete="SET NULL"),
        nullable=True,
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    new_timer_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    # relationships
    session: Mapped[Session] = relationship("Session", back_populates="restores")
    teacher: Mapped[StaffUser | None] = relationship(
        "StaffUser", back_populates="restores"
    )


class LoginLog(Base):
    __tablename__ = "login_log"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=_uuid,
    )
    student_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("student.id", ondelete="SET NULL"),
        nullable=True,
    )
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    # relationships
    student: Mapped[Student | None] = relationship(
        "Student", back_populates="login_logs"
    )
