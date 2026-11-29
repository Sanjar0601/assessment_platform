"""
Pydantic v2 schemas for student-facing endpoints.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, field_validator


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------


class StudentLoginRequest(BaseModel):
    student_id: str
    group_id: str


class StudentLoginResponse(BaseModel):
    student_id: str
    session_id: str


# ---------------------------------------------------------------------------
# Groups
# ---------------------------------------------------------------------------


class GroupOut(BaseModel):
    id: str
    code: str


class StudentOut(BaseModel):
    id: str
    full_name: str


# ---------------------------------------------------------------------------
# Assessments
# ---------------------------------------------------------------------------


class AssessmentAvailableOut(BaseModel):
    id: str
    title: str
    kind: str
    timer_min: int | None
    opens_at: datetime | None
    closes_at: datetime | None


class StartSessionResponse(BaseModel):
    session_id: str


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------


class VisibleTestOut(BaseModel):
    args: list[Any] | None
    expected: Any


class SessionTaskOut(BaseModel):
    id: str
    order_index: int
    type: str
    title: str
    statement: str
    function_name: str | None
    function_params: str | None
    attempts_left: int | None  # None = unlimited
    locked: bool
    draft_code: str
    visible_tests: list[VisibleTestOut]
    attempt_mode: str


class SessionOut(BaseModel):
    id: str
    status: str
    ends_at: datetime | None
    paused: bool
    tasks: list[SessionTaskOut]


# ---------------------------------------------------------------------------
# Task actions
# ---------------------------------------------------------------------------


class DraftSaveRequest(BaseModel):
    code: str

    @field_validator("code")
    @classmethod
    def code_size(cls, v: str) -> str:
        if len(v.encode()) > 65536:
            raise ValueError("Code exceeds 64 KB limit")
        return v


class RunRequest(BaseModel):
    code: str

    @field_validator("code")
    @classmethod
    def code_size(cls, v: str) -> str:
        if len(v.encode()) > 65536:
            raise ValueError("Code exceeds 64 KB limit")
        return v


class SubmitRequest(BaseModel):
    code: str

    @field_validator("code")
    @classmethod
    def code_size(cls, v: str) -> str:
        if len(v.encode()) > 65536:
            raise ValueError("Code exceeds 64 KB limit")
        return v


class JobQueuedResponse(BaseModel):
    job_id: str


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------


class EventIn(BaseModel):
    type: str
    client_ts: datetime | None = None
    details: dict[str, Any] | None = None


class EventsBatchRequest(BaseModel):
    events: list[EventIn]


class EventsResponse(BaseModel):
    recorded: int
    strikes: int
    terminated: bool


# ---------------------------------------------------------------------------
# Heartbeat
# ---------------------------------------------------------------------------


class HeartbeatRequest(BaseModel):
    seq: int
    fullscreen: bool
    focused: bool
    current_task_id: str | None = None


class HeartbeatResponse(BaseModel):
    paused: bool
    terminated: bool


# ---------------------------------------------------------------------------
# Result
# ---------------------------------------------------------------------------


class TaskResultOut(BaseModel):
    task_id: str
    title: str
    score: float | None
    attempts_used: int


class IncidentOut(BaseModel):
    incident_no: int
    type: str
    server_ts: datetime
    details: dict[str, Any] | None


class SessionResultOut(BaseModel):
    session_id: str
    status: str
    tasks: list[TaskResultOut]
    final_score: float | None
    is_retake: bool
    incidents: list[IncidentOut] | None  # filled for terminated sessions


# ---------------------------------------------------------------------------
# Job polling
# ---------------------------------------------------------------------------


class JobResultOut(BaseModel):
    status: str  # pending | done | error
    result: dict[str, Any] | None = None


# ---------------------------------------------------------------------------
# Session summary (lightweight read for progress tracking)
# ---------------------------------------------------------------------------


class SessionSummaryTaskOut(BaseModel):
    title: str
    score: float | None
    attempts_used: int


class SessionSummaryOut(BaseModel):
    session_id: str
    student_name: str
    assessment_title: str
    status: str
    strikes: int
    started_at: datetime
    final_score: float | None
    tasks: list[SessionSummaryTaskOut]
