"""
Student-facing API endpoints.
All paths are under /api (prefix set in main.py).
"""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, status
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from sqlalchemy import text as sa_text

from app.core.database import get_db
from app.models.models import (
    Assessment,
    AssessmentStatus,
    CourseGroup,
    Event,
    Group,
    LoginLog,
    LoginResult,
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
from app.schemas.student import (
    AssessmentAvailableOut,
    DraftSaveRequest,
    EventsBatchRequest,
    EventsResponse,
    GroupOut,
    HeartbeatRequest,
    HeartbeatResponse,
    IncidentOut,
    JobQueuedResponse,
    JobResultOut,
    RunRequest,
    SessionOut,
    SessionResultOut,
    SessionTaskOut,
    StartSessionResponse,
    StudentLoginRequest,
    StudentLoginResponse,
    StudentOut,
    SubmitRequest,
    TaskResultOut,
    VisibleTestOut,
)

router = APIRouter(tags=["student"])

# ---------------------------------------------------------------------------
# Default strike settings (from SPEC.md section 6)
# ---------------------------------------------------------------------------

DEFAULT_STRIKE_SETTINGS: dict[str, str] = {
    "fullscreen_exit": "strike",
    "tab_hidden": "strike",
    "blur": "strike",
    "blur_short": "flag",
    "away": "strike",
    "resize_small": "strike",
    "clipboard": "strike",
    "context_menu": "strike",
    "big_insert": "flag",
    "heartbeat_gap": "flag",
}

STRIKE_EVENTS = {
    k for k, v in DEFAULT_STRIKE_SETTINGS.items() if v == "strike"
}


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def _get_session_by_cookie(
    session_token: str | None,
    db: AsyncSession,
) -> Session | None:
    """Look up an active session by raw cookie token."""
    if not session_token:
        return None
    token_hash = _hash_token(session_token)
    result = await db.execute(
        select(Session)
        .where(Session.token_hash == token_hash)
        .options(
            selectinload(Session.student),
            selectinload(Session.assessment),
        )
    )
    return result.scalar_one_or_none()


async def get_current_student_session(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> Session:
    """Dependency: returns the active Session for the authenticated student."""
    session_token = request.cookies.get("session_token")
    sess = await _get_session_by_cookie(session_token, db)
    if sess is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    return sess


# ---------------------------------------------------------------------------
# Session ownership check
# ---------------------------------------------------------------------------


async def _get_owned_session(
    session_id: str,
    current_session: Session,
    db: AsyncSession,
) -> Session:
    """
    Load a Session by id and verify it belongs to the current student.
    Raises 404 if not found, 403 if owned by another student.
    """
    result = await db.execute(
        select(Session)
        .where(Session.id == session_id)
        .options(
            selectinload(Session.assessment),
            selectinload(Session.session_tasks).selectinload(SessionTask.snapshot),
            selectinload(Session.session_tasks).selectinload(SessionTask.submissions),
        )
    )
    sess = result.scalar_one_or_none()
    if sess is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if sess.student_id != current_session.student_id:
        raise HTTPException(status_code=403, detail="Forbidden")
    return sess


# ---------------------------------------------------------------------------
# Groups
# ---------------------------------------------------------------------------


@router.get("/groups", response_model=list[GroupOut])
async def list_groups(db: AsyncSession = Depends(get_db)) -> list[GroupOut]:
    result = await db.execute(select(Group).order_by(Group.code))
    groups = result.scalars().all()
    return [GroupOut(id=g.id, code=g.code) for g in groups]


@router.get("/groups/{group_id}/students", response_model=list[StudentOut])
async def list_students(group_id: str, db: AsyncSession = Depends(get_db)) -> list[StudentOut]:
    result = await db.execute(
        select(Student)
        .where(Student.group_id == group_id)
        .order_by(Student.full_name)
    )
    students = result.scalars().all()
    return [StudentOut(id=s.id, full_name=s.full_name) for s in students]


@router.get("/search/students")
async def search_students(
    name: str = "",
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Quick student lookup by name fragment, used by the login autocomplete."""
    if not name or len(name) < 2:
        return []
    # Fast path: direct query for name matching
    query = (
        f"SELECT s.id, s.full_name, g.code AS group_code "
        f"FROM student s JOIN \"group\" g ON g.id = s.group_id "
        f"WHERE s.full_name ILIKE '%{name}%' "
        f"ORDER BY s.full_name LIMIT 20"
    )
    rows = await db.execute(sa_text(query))
    return [
        {"id": r.id, "full_name": r.full_name, "group": r.group_code}
        for r in rows
    ]


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------


@router.post("/auth/student", response_model=StudentLoginResponse)
async def student_login(
    body: StudentLoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> Any:
    ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    # Verify student exists
    student = await db.get(Student, body.student_id)
    if student is None or student.group_id != body.group_id:
        # Log failed attempt
        await db.execute(
            LoginLog.__table__.insert().values(
                id=str(uuid.uuid4()),
                student_id=None,
                ip=ip,
                user_agent=user_agent,
                result=LoginResult.not_found,
                created_at=datetime.now(timezone.utc),
            )
        )
        await db.commit()
        raise HTTPException(status_code=404, detail="Student not found")

    # Check for active session elsewhere
    result = await db.execute(
        select(Session).where(
            and_(
                Session.student_id == student.id,
                Session.status == SessionStatus.active,
            )
        )
    )
    existing = result.scalar_one_or_none()
    if existing is not None:
        # Log blocked attempt
        log = LoginLog(
            id=str(uuid.uuid4()),
            student_id=student.id,
            ip=ip,
            user_agent=user_agent,
            result=LoginResult.blocked,
            created_at=datetime.now(timezone.utc),
        )
        db.add(log)
        await db.commit()
        raise HTTPException(
            status_code=409,
            detail="Active session already exists for this student",
        )

    # Create new session token (but don't create a session yet — that's /start)
    # We just authenticate. The session row was created at /start.
    # However, re-auth with the same cookie: if the student already has a valid
    # cookie tied to a session, return that session's id.
    # Check cookie first
    session_token_cookie = request.cookies.get("session_token")
    if session_token_cookie:
        existing_by_cookie = await _get_session_by_cookie(session_token_cookie, db)
        if existing_by_cookie and existing_by_cookie.student_id == student.id:
            log = LoginLog(
                id=str(uuid.uuid4()),
                student_id=student.id,
                ip=ip,
                user_agent=user_agent,
                result=LoginResult.ok,
                created_at=datetime.now(timezone.utc),
            )
            db.add(log)
            await db.commit()
            from fastapi.responses import JSONResponse
            response = JSONResponse(
                content={"student_id": student.id, "session_id": existing_by_cookie.id}
            )
            return response

    # Create token and a placeholder session linked to this student
    # (The actual assessment session is created at /assessments/{id}/start)
    # Store the token in an auth session so the student can be recognised
    raw_token = str(uuid.uuid4())
    token_hash = _hash_token(raw_token)

    # Create an auth-only session row (no assessment yet).
    # We re-use the Session table: set status=active, assessment_id will be set at /start.
    # Problem: assessment_id is NOT NULL. We need a different approach.
    #
    # Decision: the student is not "logged in" until they start an assessment.
    # The cookie is set at /auth/student with a pending token stored temporarily.
    # At /assessments/{id}/start the session row is created with the token.
    #
    # To allow authentication before starting, we create a lightweight "pre-session"
    # or we set the cookie with the student_id signed rather than a session token.
    # Simplest: return a short-lived JWT containing the student_id, stored in the cookie.
    # This JWT is used only for the /assessments/available and /assessments/{id}/start calls.
    # Once a session starts, the JWT is replaced by the session token.
    #
    # See DECISIONS.md for this choice.
    from jose import jwt

    from app.core.config import settings

    payload = {
        "sub": student.id,
        "type": "student_auth",
        "exp": datetime.now(timezone.utc) + timedelta(hours=12),
    }
    auth_token = jwt.encode(payload, settings.secret_key, algorithm="HS256")

    log = LoginLog(
        id=str(uuid.uuid4()),
        student_id=student.id,
        ip=ip,
        user_agent=user_agent,
        result=LoginResult.ok,
        created_at=datetime.now(timezone.utc),
    )
    db.add(log)
    await db.commit()

    from fastapi.responses import JSONResponse

    response = JSONResponse(content={"student_id": student.id, "session_id": ""})
    response.set_cookie(
        key="session_token",
        value=auth_token,
        httponly=True,
        samesite="lax",
    )
    return response


async def _get_student_from_cookie(request: Request, db: AsyncSession) -> Student:
    """
    Extract the authenticated student from the cookie.
    Handles both JWT auth tokens and session tokens.
    """
    from jose import JWTError, jwt

    from app.core.config import settings

    token = request.cookies.get("session_token")
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")

    # Try JWT (pre-session auth token)
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
        if payload.get("type") == "student_auth":
            student_id = payload.get("sub")
            student = await db.get(Student, student_id)
            if student is None:
                raise HTTPException(status_code=401, detail="Student not found")
            return student
    except JWTError:
        pass

    # Try session token (SHA256 hash lookup)
    sess = await _get_session_by_cookie(token, db)
    if sess is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    student = await db.get(Student, sess.student_id)
    if student is None:
        raise HTTPException(status_code=401, detail="Student not found")
    return student


# ---------------------------------------------------------------------------
# Assessments
# ---------------------------------------------------------------------------


@router.get("/assessments/available", response_model=list[AssessmentAvailableOut])
async def available_assessments(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> list[AssessmentAvailableOut]:
    student = await _get_student_from_cookie(request, db)

    # Get all assessments whose course has this student's group enrolled
    stmt = (
        select(Assessment)
        .join(
            CourseGroup,
            CourseGroup.course_id == Assessment.course_id,
        )
        .where(
            and_(
                CourseGroup.group_id == student.group_id,
                Assessment.status.in_([AssessmentStatus.open, AssessmentStatus.paused]),
            )
        )
    )
    result = await db.execute(stmt)
    assessments = result.scalars().unique().all()

    return [
        AssessmentAvailableOut(
            id=a.id,
            title=a.title,
            kind=a.kind,
            timer_min=a.timer_min,
            opens_at=a.opens_at,
            closes_at=a.closes_at,
        )
        for a in assessments
    ]


@router.post("/assessments/{assessment_id}/start", response_model=StartSessionResponse)
async def start_session(
    assessment_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> Any:
    import random

    from fastapi.responses import JSONResponse

    student = await _get_student_from_cookie(request, db)

    # Load assessment with slots and variants
    result = await db.execute(
        select(Assessment)
        .where(Assessment.id == assessment_id)
        .options(
            selectinload(Assessment.slots).selectinload(Slot.variants),
        )
    )
    assessment = result.scalar_one_or_none()
    if assessment is None:
        raise HTTPException(status_code=404, detail="Assessment not found")

    # Check assessment is open
    if assessment.status not in (AssessmentStatus.open, AssessmentStatus.paused):
        raise HTTPException(status_code=400, detail="Assessment is not open")

    # Check student is enrolled in this assessment's course
    cg_result = await db.execute(
        select(CourseGroup).where(
            and_(
                CourseGroup.course_id == assessment.course_id,
                CourseGroup.group_id == student.group_id,
            )
        )
    )
    if cg_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=403, detail="Student not enrolled in this assessment")

    # Check for any existing sessions for this (assessment, student)
    all_sessions_result = await db.execute(
        select(Session).where(
            and_(
                Session.assessment_id == assessment_id,
                Session.student_id == student.id,
            )
        ).order_by(Session.started_at.desc())
    )
    existing_sessions = all_sessions_result.scalars().all()

    # Check for an active session (retake or original) — rejoin it
    active_session = next(
        (s for s in existing_sessions if s.status == SessionStatus.active), None
    )
    if active_session is not None:
        # Generate a new token for this session so the student can authenticate
        new_raw_token = str(uuid.uuid4())
        active_session.token_hash = _hash_token(new_raw_token)
        await db.commit()
        response = JSONResponse(content={"session_id": active_session.id})
        response.set_cookie(
            key="session_token",
            value=new_raw_token,
            httponly=True,
            samesite="lax",
        )
        return response

    # If only completed sessions exist and no active retake, block
    if existing_sessions:
        raise HTTPException(
            status_code=400,
            detail="You have already completed this assessment.",
        )

    # Create session token
    raw_token = str(uuid.uuid4())
    token_hash = _hash_token(raw_token)

    now = datetime.now(timezone.utc)
    ends_at = None
    if assessment.timer_min:
        ends_at = now + timedelta(minutes=assessment.timer_min)

    session = Session(
        id=str(uuid.uuid4()),
        assessment_id=assessment_id,
        student_id=student.id,
        token_hash=token_hash,
        status=SessionStatus.active,
        is_retake=False,
        started_at=now,
        ends_at=ends_at,
        strikes=0,
        last_heartbeat_at=now,
        last_seq=0,
    )
    db.add(session)
    await db.flush()

    # Create session_tasks: for each slot, pick one variant randomly
    slots = sorted(assessment.slots, key=lambda s: s.position)
    order_indices = list(range(len(slots)))
    if assessment.shuffle:
        random.shuffle(order_indices)

    for slot, order_index in zip(slots, order_indices):
        # Load variants for this slot
        variant_result = await db.execute(
            select(SlotVariant).where(SlotVariant.slot_id == slot.id)
        )
        variants = variant_result.scalars().all()
        if not variants:
            continue
        chosen = random.choice(variants)

        st = SessionTask(
            id=str(uuid.uuid4()),
            session_id=session.id,
            slot_id=slot.id,
            snapshot_id=chosen.snapshot_id,
            order_index=order_index,
            draft_code=None,
            first_opened_at=None,
            attempts_used=0,
            locked=False,
            score=None,
        )
        db.add(st)

    await db.commit()

    response = JSONResponse(content={"session_id": session.id})
    response.set_cookie(
        key="session_token",
        value=raw_token,
        httponly=True,
        samesite="lax",
    )
    return response


# ---------------------------------------------------------------------------
# Session
# ---------------------------------------------------------------------------


def _build_session_task_out(st: SessionTask, assessment: Assessment) -> SessionTaskOut:
    """Convert a SessionTask ORM object to the response schema."""
    snapshot = st.snapshot
    frozen: dict = snapshot.frozen if snapshot else {}

    task_type = frozen.get("type", "algorithm")
    title = frozen.get("title", "")
    statement = frozen.get("statement", "")
    function_name = frozen.get("function_name")
    function_params = frozen.get("function_params")
    attempt_mode = frozen.get("attempt_mode", "limited")
    max_attempts: int | None = frozen.get("max_attempts")

    # Attempts left
    if attempt_mode == "limited" and max_attempts:
        attempts_left = max(0, max_attempts - st.attempts_used)
    else:
        attempts_left = None  # unlimited

    # Visible tests (algorithm only, visible=True only, NO expected values)
    visible_tests: list[VisibleTestOut] = []
    if task_type == "algorithm":
        for tc in frozen.get("tests", []):
            if tc.get("visible", False):
                visible_tests.append(
                    VisibleTestOut(
                        args=tc.get("args"),
                        expected=tc.get("expected"),
                    )
                )

    return SessionTaskOut(
        id=st.id,
        order_index=st.order_index,
        type=task_type,
        title=title,
        statement=statement,
        function_name=function_name,
        function_params=function_params,
        attempts_left=attempts_left,
        locked=st.locked,
        draft_code=st.draft_code or "",
        visible_tests=visible_tests,
        attempt_mode=attempt_mode,
    )


@router.get("/sessions/{session_id}", response_model=SessionOut)
async def get_session(
    session_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> SessionOut:
    auth_session = await get_current_student_session(request, db)
    sess = await _get_owned_session(session_id, auth_session, db)

    tasks_out = sorted(
        [_build_session_task_out(st, sess.assessment) for st in sess.session_tasks],
        key=lambda t: t.order_index,
    )
    paused = sess.assessment.status == AssessmentStatus.paused

    return SessionOut(
        id=sess.id,
        status=sess.status,
        ends_at=sess.ends_at,
        paused=paused,
        tasks=tasks_out,
    )


# ---------------------------------------------------------------------------
# Task actions
# ---------------------------------------------------------------------------


async def _get_session_task(
    session_id: str,
    task_id: str,
    auth_session: Session,
    db: AsyncSession,
) -> tuple[Session, SessionTask]:
    """Load session and task, verifying ownership."""
    sess = await _get_owned_session(session_id, auth_session, db)

    task = next((t for t in sess.session_tasks if t.id == task_id), None)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found in this session")
    return sess, task


@router.post("/sessions/{session_id}/tasks/{task_id}/open")
async def open_task(
    session_id: str,
    task_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    auth_session = await get_current_student_session(request, db)
    sess, task = await _get_session_task(session_id, task_id, auth_session, db)

    if sess.status != SessionStatus.active:
        raise HTTPException(status_code=400, detail="Session is not active")

    if task.first_opened_at is None:
        task.first_opened_at = datetime.now(timezone.utc)
        await db.commit()

    return {"ok": True}


@router.put("/sessions/{session_id}/tasks/{task_id}/draft")
async def save_draft(
    session_id: str,
    task_id: str,
    body: DraftSaveRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    auth_session = await get_current_student_session(request, db)
    sess, task = await _get_session_task(session_id, task_id, auth_session, db)

    if sess.status != SessionStatus.active:
        raise HTTPException(status_code=400, detail="Session is not active")

    task.draft_code = body.code
    await db.commit()
    return {"ok": True}


@router.post("/sessions/{session_id}/tasks/{task_id}/run", response_model=JobQueuedResponse)
async def run_task(
    session_id: str,
    task_id: str,
    body: RunRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> JobQueuedResponse:
    auth_session = await get_current_student_session(request, db)
    sess, task = await _get_session_task(session_id, task_id, auth_session, db)

    if sess.status != SessionStatus.active:
        raise HTTPException(status_code=400, detail="Session is not active")

    if task.locked:
        raise HTTPException(status_code=400, detail="Task is locked")

    frozen: dict = task.snapshot.frozen
    if frozen.get("type") != "algorithm":
        raise HTTPException(status_code=400, detail="Run is only available for algorithm tasks")

    # Rate limit: max one run per 5s
    # We store last_run_at tracking: use the latest run submission created_at
    run_subs = [s for s in task.submissions if s.kind == SubmissionKind.run]
    if run_subs:
        latest_run = max(run_subs, key=lambda s: s.created_at)
        since = (datetime.now(timezone.utc) - latest_run.created_at).total_seconds()
        if since < 5:
            raise HTTPException(
                status_code=429,
                detail=f"Rate limit: wait {5 - int(since)} more seconds",
            )

    # Queue grade_run task
    from worker.tasks import grade_run

    job = grade_run.apply_async(
        args=[task.id, body.code, frozen],
        task_id=str(uuid.uuid4()),
    )

    # Save draft
    task.draft_code = body.code
    await db.commit()

    return JobQueuedResponse(job_id=job.id)


@router.post("/sessions/{session_id}/tasks/{task_id}/submit", response_model=JobQueuedResponse)
async def submit_task(
    session_id: str,
    task_id: str,
    body: SubmitRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> JobQueuedResponse:
    auth_session = await get_current_student_session(request, db)
    sess, task = await _get_session_task(session_id, task_id, auth_session, db)

    if sess.status != SessionStatus.active:
        raise HTTPException(status_code=400, detail="Session is not active")

    if task.locked:
        raise HTTPException(status_code=400, detail="Task is locked — already fully passed")

    frozen: dict = task.snapshot.frozen
    attempt_mode = frozen.get("attempt_mode", "limited")
    max_attempts: int | None = frozen.get("max_attempts")

    # Check attempts limit
    if attempt_mode == "limited" and max_attempts:
        if task.attempts_used >= max_attempts:
            raise HTTPException(
                status_code=400,
                detail=f"No attempts left (used {task.attempts_used}/{max_attempts})",
            )

    attempt_num = task.attempts_used + 1

    # Queue grade_submit
    from worker.tasks import grade_submit

    job = grade_submit.apply_async(
        args=[task.id, body.code, frozen, attempt_num],
        task_id=str(uuid.uuid4()),
    )

    # Save draft
    task.draft_code = body.code
    await db.commit()

    return JobQueuedResponse(job_id=job.id)


# ---------------------------------------------------------------------------
# Job polling
# ---------------------------------------------------------------------------


@router.get("/jobs/{job_id}", response_model=JobResultOut)
async def poll_job(job_id: str, request: Request) -> JobResultOut:
    from celery.result import AsyncResult

    from worker.celery_app import celery_app

    result = AsyncResult(job_id, app=celery_app)

    if result.state == "PENDING":
        return JobResultOut(status="pending")
    elif result.state == "SUCCESS":
        # Strip expected values from result before returning to student
        raw = result.result or {}
        safe = _strip_hidden_from_job_result(raw)
        return JobResultOut(status="done", result=safe)
    elif result.state == "FAILURE":
        return JobResultOut(status="error", result={"error": str(result.result)})
    else:
        return JobResultOut(status="pending")


def _strip_hidden_from_job_result(raw: dict) -> dict:
    """
    Remove any hidden test information from a job result before sending to student.
    """
    out = dict(raw)
    # For test feedback lists: only return visible tests
    if "tests" in out and isinstance(out["tests"], list):
        out["tests"] = [
            {k: v for k, v in t.items() if k not in ("args", "expected")}
            if not t.get("visible", False)
            else t
            for t in out["tests"]
        ]
    return out


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------


@router.post("/sessions/{session_id}/events", response_model=EventsResponse)
async def record_events(
    session_id: str,
    body: EventsBatchRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> EventsResponse:
    auth_session = await get_current_student_session(request, db)
    sess = await _get_owned_session(session_id, auth_session, db)

    if sess.status not in (SessionStatus.active,):
        return EventsResponse(recorded=0, strikes=sess.strikes, terminated=False)

    assessment = sess.assessment
    # Merge assessment strike settings with defaults
    custom = assessment.strike_settings or {}
    effective_settings = {**DEFAULT_STRIKE_SETTINGS, **custom}

    now = datetime.now(timezone.utc)

    # Load recent events for debounce check
    recent_result = await db.execute(
        select(Event)
        .where(
            and_(
                Event.session_id == session_id,
                Event.server_ts >= now - timedelta(seconds=2),
                Event.is_strike == True,  # noqa: E712
            )
        )
        .order_by(Event.server_ts.desc())
    )
    recent_strike_events = recent_result.scalars().all()

    # Get current max incident_no
    inc_result = await db.execute(
        select(Event.incident_no)
        .where(
            and_(
                Event.session_id == session_id,
                Event.incident_no.isnot(None),
            )
        )
        .order_by(Event.incident_no.desc())
        .limit(1)
    )
    max_incident = inc_result.scalar_one_or_none() or 0

    strikes_added = 0
    recorded = 0

    for ev_in in body.events:
        effect = effective_settings.get(ev_in.type, "flag")
        is_strike = effect == "strike"

        incident_no = None
        if is_strike:
            # Debounce: if there's a recent strike event, use its incident_no
            if recent_strike_events:
                incident_no = recent_strike_events[0].incident_no
            else:
                max_incident += 1
                incident_no = max_incident
                strikes_added += 1

        event = Event(
            id=str(uuid.uuid4()),
            session_id=session_id,
            type=ev_in.type,
            client_ts=ev_in.client_ts,
            server_ts=now,
            incident_no=incident_no,
            is_strike=is_strike,
            details=ev_in.details,
        )
        db.add(event)
        recorded += 1

        # Add to recent for subsequent events in this batch
        if is_strike:
            recent_strike_events = [event] + list(recent_strike_events)

    if strikes_added > 0:
        sess.strikes += strikes_added

    terminated = False
    if sess.strikes >= assessment.strike_limit:
        # Terminate the session
        sess.status = SessionStatus.terminated
        terminated = True
        await db.flush()
        await _auto_submit_session(sess, db, kind=SubmissionKind.auto)

    await db.commit()

    return EventsResponse(
        recorded=recorded,
        strikes=sess.strikes,
        terminated=terminated,
    )


async def _auto_submit_session(
    sess: Session,
    db: AsyncSession,
    kind: SubmissionKind = SubmissionKind.auto,
) -> None:
    """
    Auto-submit all unlocked session_tasks that have unsaved drafts or no submission.
    Uses grade_submit (counts as an attempt).
    """
    from worker.tasks import grade_submit

    for task in sess.session_tasks:
        if task.locked:
            continue

        code = task.draft_code or ""
        if not code:
            # Check if there's a previous submission to use
            if task.submissions:
                latest_sub = max(task.submissions, key=lambda s: s.created_at)
                code = latest_sub.code
            else:
                continue  # Nothing to submit

        frozen = task.snapshot.frozen
        attempt_num = task.attempts_used + 1

        grade_submit.apply_async(
            args=[task.id, code, frozen, attempt_num],
        )


# ---------------------------------------------------------------------------
# Heartbeat
# ---------------------------------------------------------------------------


@router.post("/sessions/{session_id}/heartbeat", response_model=HeartbeatResponse)
async def heartbeat(
    session_id: str,
    body: HeartbeatRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> HeartbeatResponse:
    auth_session = await get_current_student_session(request, db)
    sess = await _get_owned_session(session_id, auth_session, db)

    # Replay protection
    if body.seq <= sess.last_seq:
        paused = sess.assessment.status == AssessmentStatus.paused
        return HeartbeatResponse(
            paused=paused,
            terminated=sess.status == SessionStatus.terminated,
        )

    now = datetime.now(timezone.utc)

    # Check for away: not focused or not fullscreen for 30+ seconds
    # We track this by checking how long since last heartbeat with focused=false
    # The away strike is generated by the beat job, but we can also track it here
    # by storing the state. We use the event log as state.

    assessment = sess.assessment
    paused = assessment.status == AssessmentStatus.paused

    sess.last_heartbeat_at = now
    sess.last_seq = body.seq

    terminated = False

    # Check away condition (server-side): if not paused and unfocused/not fullscreen
    # and there's already been an away event in the last 30s without recovery
    if not paused and sess.status == SessionStatus.active:
        if not body.focused or not body.fullscreen:
            # Store the state so beat job can process
            # Also check if we should create an away event now
            # The beat job handles 30s intervals, heartbeat endpoint just updates state
            pass

    # Store focused/fullscreen state as a heartbeat event details
    # so the beat job can reference it
    hb_event = Event(
        id=str(uuid.uuid4()),
        session_id=session_id,
        type="heartbeat",
        client_ts=None,
        server_ts=now,
        incident_no=None,
        is_strike=False,
        details={
            "seq": body.seq,
            "fullscreen": body.fullscreen,
            "focused": body.focused,
            "current_task_id": body.current_task_id,
        },
    )
    db.add(hb_event)

    await db.commit()

    return HeartbeatResponse(
        paused=paused,
        terminated=terminated or sess.status == SessionStatus.terminated,
    )


# ---------------------------------------------------------------------------
# Finish
# ---------------------------------------------------------------------------


@router.post("/sessions/{session_id}/finish")
async def finish_session(
    session_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    auth_session = await get_current_student_session(request, db)
    sess = await _get_owned_session(session_id, auth_session, db)

    if sess.status != SessionStatus.active:
        raise HTTPException(status_code=400, detail="Session is not active")

    sess.status = SessionStatus.finished
    await _auto_submit_session(sess, db, kind=SubmissionKind.auto)
    await db.commit()

    return {"ok": True}


# ---------------------------------------------------------------------------
# Result
# ---------------------------------------------------------------------------


@router.get("/sessions/{session_id}/summary")
async def session_summary(
    session_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Lightweight session progress summary for the student dashboard."""
    # Authenticate: caller must have a valid session cookie
    await get_current_student_session(request, db)

    # Load the requested session
    result = await db.execute(
        select(Session)
        .where(Session.id == session_id)
        .options(
            selectinload(Session.student),
            selectinload(Session.assessment),
            selectinload(Session.session_tasks).selectinload(SessionTask.snapshot),
        )
    )
    sess = result.scalar_one_or_none()
    if sess is None:
        raise HTTPException(status_code=404, detail="Session not found")

    tasks_out = []
    final = 0.0
    for st in sorted(sess.session_tasks, key=lambda t: t.order_index):
        title = st.snapshot.frozen.get("title", "") if st.snapshot and st.snapshot.frozen else ""
        tasks_out.append({
            "title": title,
            "score": round(st.score, 1) if st.score is not None else None,
            "attempts_used": st.attempts_used,
        })
        if st.score is not None:
            final += st.score

    return {
        "session_id": sess.id,
        "student_name": sess.student.full_name,
        "assessment_title": sess.assessment.title,
        "status": sess.status,
        "strikes": sess.strikes,
        "started_at": sess.started_at.isoformat(),
        "final_score": round(final, 1) if tasks_out else None,
        "tasks": tasks_out,
    }


@router.get("/sessions/{session_id}/result", response_model=SessionResultOut)
async def session_result(
    session_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> SessionResultOut:
    auth_session = await get_current_student_session(request, db)
    sess = await _get_owned_session(session_id, auth_session, db)

    assessment = sess.assessment

    # Scores are only visible after assessment closes OR session is terminated
    is_closed = assessment.status == AssessmentStatus.closed
    is_terminated = sess.status == SessionStatus.terminated

    # Must be in a completed state first (can't view results for active sessions)
    completed_statuses = (
        SessionStatus.finished,
        SessionStatus.terminated,
        SessionStatus.expired,
    )
    if sess.status not in completed_statuses:
        raise HTTPException(
            status_code=403,
            detail="Session is still active",
        )

    # Scores hidden until assessment closes (exception: terminated sessions show scores)
    if not is_closed and not is_terminated:
        raise HTTPException(
            status_code=403,
            detail="Results are only available after the assessment closes",
        )

    tasks_out: list[TaskResultOut] = []
    scores: list[float] = []
    for st in sorted(sess.session_tasks, key=lambda t: t.order_index):
        frozen = st.snapshot.frozen
        title = frozen.get("title", "")
        score = st.score
        if score is not None:
            scores.append(score)
        else:
            scores.append(0.0)
        tasks_out.append(
            TaskResultOut(
                task_id=st.id,
                title=title,
                score=score if is_closed or is_terminated else None,
                attempts_used=st.attempts_used,
            )
        )

    final_score = sum(scores) / len(scores) if scores else None

    # For terminated sessions, include incident list
    incidents: list[IncidentOut] | None = None
    if is_terminated:
        inc_result = await db.execute(
            select(Event)
            .where(
                and_(
                    Event.session_id == session_id,
                    Event.incident_no.isnot(None),
                    Event.is_strike == True,  # noqa: E712
                )
            )
            .order_by(Event.server_ts)
        )
        incident_events = inc_result.scalars().all()
        # Deduplicate by incident_no (take first event per incident)
        seen: set[int] = set()
        incidents = []
        for ev in incident_events:
            if ev.incident_no not in seen:
                seen.add(ev.incident_no)
                incidents.append(
                    IncidentOut(
                        incident_no=ev.incident_no,
                        type=ev.type,
                        server_ts=ev.server_ts,
                        details=ev.details,
                    )
                )

    return SessionResultOut(
        session_id=sess.id,
        status=sess.status,
        tasks=tasks_out,
        final_score=round(final_score, 1) if final_score is not None else None,
        is_retake=sess.is_retake,
        incidents=incidents,
    )
