"""
Pydantic v2 schemas for staff-facing endpoints.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, field_validator


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------


class StaffLoginRequest(BaseModel):
    email: str
    password: str


class StaffLoginResponse(BaseModel):
    staff_id: str
    role: str
    full_name: str


# ---------------------------------------------------------------------------
# Staff CRUD
# ---------------------------------------------------------------------------


class StaffCreateRequest(BaseModel):
    email: str
    password: str
    full_name: str
    role: str = "teacher"


class StaffUpdateRequest(BaseModel):
    email: str | None = None
    password: str | None = None
    full_name: str | None = None
    role: str | None = None


class StaffOut(BaseModel):
    id: str
    email: str
    full_name: str
    role: str


# ---------------------------------------------------------------------------
# Groups
# ---------------------------------------------------------------------------


class GroupCreateRequest(BaseModel):
    code: str


class GroupUpdateRequest(BaseModel):
    code: str | None = None


class GroupOut(BaseModel):
    id: str
    code: str


class GroupImportResponse(BaseModel):
    groups_created: int
    students_created: int
    students_updated: int


# ---------------------------------------------------------------------------
# Courses
# ---------------------------------------------------------------------------


class CourseCreateRequest(BaseModel):
    name: str


class CourseUpdateRequest(BaseModel):
    name: str | None = None


class CourseOut(BaseModel):
    id: str
    name: str
    owner_id: str


class EnrollGroupRequest(BaseModel):
    group_id: str


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------


class TestCaseIn(BaseModel):
    args: list[Any] | None = None
    expected: Any
    visible: bool = False
    position: int = 0


class TestCaseOut(BaseModel):
    id: str
    args: list[Any] | None
    expected: Any
    visible: bool
    position: int


class TaskCreateRequest(BaseModel):
    type: str
    title: str
    statement: str
    function_name: str | None = None
    function_params: str | None = None
    compare_mode: str | None = None
    checks: dict | None = None
    attempt_mode: str = "limited"
    max_attempts: int | None = None
    time_best: int | None = None
    time_avg: int | None = None
    time_worst: int | None = None
    test_time_limit: float = 2.0
    tests: list[TestCaseIn] = []

    @field_validator("type")
    @classmethod
    def valid_type(cls, v: str) -> str:
        if v not in ("algorithm", "theoretical"):
            raise ValueError("type must be 'algorithm' or 'theoretical'")
        return v


class TaskUpdateRequest(BaseModel):
    title: str | None = None
    statement: str | None = None
    function_name: str | None = None
    function_params: str | None = None
    compare_mode: str | None = None
    checks: dict | None = None
    attempt_mode: str | None = None
    max_attempts: int | None = None
    time_best: int | None = None
    time_avg: int | None = None
    time_worst: int | None = None
    test_time_limit: float | None = None
    tests: list[TestCaseIn] | None = None


class TaskOut(BaseModel):
    id: str
    author_id: str | None
    type: str
    title: str
    statement: str
    function_name: str | None
    function_params: str | None
    compare_mode: str | None
    checks: dict | None
    attempt_mode: str
    max_attempts: int | None
    time_best: int | None
    time_avg: int | None
    time_worst: int | None
    test_time_limit: float
    test_cases: list[TestCaseOut] = []


class TaskImportError(BaseModel):
    index: int
    field: str
    error: str


class TaskImportResponse(BaseModel):
    created: int
    errors: list[TaskImportError]


# ---------------------------------------------------------------------------
# Assessments
# ---------------------------------------------------------------------------


class AssessmentCreateRequest(BaseModel):
    course_id: str
    title: str
    kind: str
    timer_min: int | None = None
    opens_at: datetime | None = None
    closes_at: datetime | None = None
    shuffle: bool = False
    strike_limit: int = 3
    strike_settings: dict | None = None


class AssessmentUpdateRequest(BaseModel):
    title: str | None = None
    kind: str | None = None
    timer_min: int | None = None
    opens_at: datetime | None = None
    closes_at: datetime | None = None
    shuffle: bool | None = None
    strike_limit: int | None = None
    strike_settings: dict | None = None


class AssessmentOut(BaseModel):
    id: str
    course_id: str
    title: str
    kind: str
    timer_min: int | None
    opens_at: datetime | None
    closes_at: datetime | None
    shuffle: bool
    strike_limit: int
    strike_settings: dict | None
    status: str


# ---------------------------------------------------------------------------
# Slots
# ---------------------------------------------------------------------------


class SlotCreateRequest(BaseModel):
    position: int


class SlotOut(BaseModel):
    id: str
    assessment_id: str
    position: int
    variants: list[SlotVariantOut] = []


class SlotVariantOut(BaseModel):
    id: str
    slot_id: str
    snapshot_id: str
    task_title: str | None = None


SlotOut.model_rebuild()


class AddVariantRequest(BaseModel):
    task_id: str


# ---------------------------------------------------------------------------
# Assessment actions
# ---------------------------------------------------------------------------


class ExtendRequest(BaseModel):
    minutes: int


class RetakeRequest(BaseModel):
    student_ids: list[str]


# ---------------------------------------------------------------------------
# Session management
# ---------------------------------------------------------------------------


class RestoreRequest(BaseModel):
    reason: str
    new_timer_min: int | None = None

    @field_validator("reason")
    @classmethod
    def reason_required(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("reason is required")
        return v


class TerminateSessionRequest(BaseModel):
    pass


# ---------------------------------------------------------------------------
# Live board
# ---------------------------------------------------------------------------


class LiveStudentOut(BaseModel):
    student_id: str
    full_name: str
    session_id: str
    status: str
    current_task: str | None
    strikes: int
    last_heartbeat_at: datetime | None
    flags: list[str]
    score: float | None


class LiveBoardOut(BaseModel):
    status: str
    students: list[LiveStudentOut]


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------


class ResultTaskOut(BaseModel):
    task_id: str
    title: str
    score: float | None


class ResultStudentOut(BaseModel):
    student_id: str
    full_name: str
    group: str
    session_id: str
    status: str
    tasks: list[ResultTaskOut]
    final_score: float | None
    is_retake: bool
    is_terminated: bool


class AssessmentResultsOut(BaseModel):
    assessment_id: str
    task_titles: list[str]
    students: list[ResultStudentOut]


# ---------------------------------------------------------------------------
# Session detail
# ---------------------------------------------------------------------------


class SubmissionOut(BaseModel):
    id: str
    kind: str
    code: str
    passed: int | None
    total: int | None
    feedback: dict | None
    status: str
    created_at: datetime


class SessionTaskDetailOut(BaseModel):
    id: str
    title: str
    order_index: int
    score: float | None
    attempts_used: int
    locked: bool
    submissions: list[SubmissionOut]


class EventOut(BaseModel):
    id: str
    type: str
    client_ts: datetime | None
    server_ts: datetime
    incident_no: int | None
    is_strike: bool
    details: dict | None


class SessionDetailOut(BaseModel):
    session_id: str
    student_id: str
    student_name: str
    status: str
    is_retake: bool
    strikes: int
    started_at: datetime
    ends_at: datetime | None
    tasks: list[SessionTaskDetailOut]
    events: list[EventOut]
