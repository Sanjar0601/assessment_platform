"""
Assessment builder, live board, results, and Excel export endpoints.
"""
from __future__ import annotations

import io
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_staff
from app.core.database import get_db
from app.models.models import (
    Assessment,
    AssessmentStatus,
    Course,
    Event,
    Restore,
    Session,
    SessionStatus,
    SessionTask,
    Slot,
    SlotVariant,
    StaffRole,
    StaffUser,
    Student,
    Submission,
    SubmissionKind,
    Task,
    TaskSnapshot,
)
from app.schemas.staff import (
    AddVariantRequest,
    AssessmentCreateRequest,
    AssessmentOut,
    AssessmentResultsOut,
    AssessmentUpdateRequest,
    EventOut,
    ExtendRequest,
    LiveBoardOut,
    LiveStudentOut,
    RestoreRequest,
    ResultStudentOut,
    ResultTaskOut,
    RetakeRequest,
    SessionDetailOut,
    SessionTaskDetailOut,
    SlotCreateRequest,
    SlotOut,
    SlotVariantOut,
    SubmissionOut,
)

router = APIRouter(tags=["assessments"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _get_assessment_for_staff(
    assessment_id: str,
    staff: StaffUser,
    db: AsyncSession,
    *,
    load_slots: bool = False,
    load_sessions: bool = False,
) -> Assessment:
    """Load assessment, enforcing teacher/admin access control."""
    opts = []
    if load_slots:
        opts.append(
            selectinload(Assessment.slots).selectinload(Slot.variants)
        )
    if load_sessions:
        opts.append(
            selectinload(Assessment.sessions)
        )

    stmt = select(Assessment).where(Assessment.id == assessment_id)
    if opts:
        stmt = stmt.options(*opts)

    result = await db.execute(stmt)
    assessment = result.scalar_one_or_none()
    if assessment is None:
        raise HTTPException(status_code=404, detail="Assessment not found")

    # Access control: teachers can only see their own courses
    if staff.role != StaffRole.admin:
        course = await db.get(Course, assessment.course_id)
        if course is None or course.owner_id != staff.id:
            raise HTTPException(status_code=403, detail="Forbidden")

    return assessment


def _assessment_to_out(a: Assessment) -> AssessmentOut:
    return AssessmentOut(
        id=a.id,
        course_id=a.course_id,
        title=a.title,
        kind=a.kind,
        timer_min=a.timer_min,
        opens_at=a.opens_at,
        closes_at=a.closes_at,
        shuffle=a.shuffle,
        strike_limit=a.strike_limit,
        strike_settings=a.strike_settings,
        status=a.status,
    )


# ---------------------------------------------------------------------------
# Assessment CRUD
# ---------------------------------------------------------------------------


@router.get("/assessments", response_model=list[AssessmentOut])
async def list_assessments(
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> list[AssessmentOut]:
    if staff.role == StaffRole.admin:
        result = await db.execute(select(Assessment).order_by(Assessment.title))
    else:
        # Teacher: only assessments belonging to their courses
        result = await db.execute(
            select(Assessment)
            .join(Course, Course.id == Assessment.course_id)
            .where(Course.owner_id == staff.id)
            .order_by(Assessment.title)
        )
    return [_assessment_to_out(a) for a in result.scalars().all()]


@router.post("/assessments", response_model=AssessmentOut, status_code=201)
async def create_assessment(
    body: AssessmentCreateRequest,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> AssessmentOut:
    # Verify course access
    course = await db.get(Course, body.course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    if staff.role != StaffRole.admin and course.owner_id != staff.id:
        raise HTTPException(status_code=403, detail="Forbidden")

    assessment = Assessment(
        id=str(uuid.uuid4()),
        course_id=body.course_id,
        title=body.title,
        kind=body.kind,
        timer_min=body.timer_min,
        opens_at=body.opens_at,
        closes_at=body.closes_at,
        shuffle=body.shuffle,
        strike_limit=body.strike_limit,
        strike_settings=body.strike_settings,
        status=AssessmentStatus.draft,
    )
    db.add(assessment)
    await db.commit()
    return _assessment_to_out(assessment)


@router.get("/assessments/{assessment_id}", response_model=AssessmentOut)
async def get_assessment(
    assessment_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> AssessmentOut:
    assessment = await _get_assessment_for_staff(assessment_id, staff, db)
    return _assessment_to_out(assessment)


@router.put("/assessments/{assessment_id}", response_model=AssessmentOut)
async def update_assessment(
    assessment_id: str,
    body: AssessmentUpdateRequest,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> AssessmentOut:
    assessment = await _get_assessment_for_staff(assessment_id, staff, db)
    for field, value in body.model_dump(exclude_none=True, exclude_unset=True).items():
        setattr(assessment, field, value)
    await db.commit()
    return _assessment_to_out(assessment)


@router.delete("/assessments/{assessment_id}", status_code=204)
async def delete_assessment(
    assessment_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> None:
    assessment = await _get_assessment_for_staff(assessment_id, staff, db)
    await db.delete(assessment)
    await db.commit()


# ---------------------------------------------------------------------------
# Slots
# ---------------------------------------------------------------------------


@router.get("/assessments/{assessment_id}/slots", response_model=list[SlotOut])
async def list_slots(
    assessment_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> list[SlotOut]:
    assessment = await _get_assessment_for_staff(
        assessment_id, staff, db, load_slots=True
    )
    slots = sorted(assessment.slots, key=lambda s: s.position)
    return [
        SlotOut(
            id=s.id,
            assessment_id=s.assessment_id,
            position=s.position,
            variants=[
                SlotVariantOut(
                    id=v.id,
                    slot_id=v.slot_id,
                    snapshot_id=v.snapshot_id,
                    task_title=v.snapshot.frozen.get("title") if v.snapshot else None,
                )
                for v in s.variants
            ],
        )
        for s in slots
    ]


@router.post(
    "/assessments/{assessment_id}/slots",
    response_model=SlotOut,
    status_code=201,
)
async def create_slot(
    assessment_id: str,
    body: SlotCreateRequest,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> SlotOut:
    assessment = await _get_assessment_for_staff(assessment_id, staff, db)
    slot = Slot(
        id=str(uuid.uuid4()),
        assessment_id=assessment_id,
        position=body.position,
    )
    db.add(slot)
    await db.commit()
    return SlotOut(
        id=slot.id,
        assessment_id=slot.assessment_id,
        position=slot.position,
        variants=[],
    )


@router.delete("/assessments/{assessment_id}/slots/{slot_id}", status_code=204)
async def delete_slot(
    assessment_id: str,
    slot_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> None:
    await _get_assessment_for_staff(assessment_id, staff, db)
    slot = await db.get(Slot, slot_id)
    if slot is None or slot.assessment_id != assessment_id:
        raise HTTPException(status_code=404, detail="Slot not found")
    await db.delete(slot)
    await db.commit()


# ---------------------------------------------------------------------------
# Variants
# ---------------------------------------------------------------------------


@router.post(
    "/assessments/{assessment_id}/slots/{slot_id}/variants",
    response_model=SlotVariantOut,
    status_code=201,
)
async def add_variant(
    assessment_id: str,
    slot_id: str,
    body: AddVariantRequest,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> SlotVariantOut:
    await _get_assessment_for_staff(assessment_id, staff, db)

    slot = await db.get(Slot, slot_id)
    if slot is None or slot.assessment_id != assessment_id:
        raise HTTPException(status_code=404, detail="Slot not found")

    # Load task with test cases
    task_result = await db.execute(
        select(Task)
        .where(Task.id == body.task_id)
        .options(selectinload(Task.test_cases))
    )
    task = task_result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    # Create a frozen snapshot of the current task state
    frozen = {
        "type": task.type,
        "title": task.title,
        "statement": task.statement,
        "function_name": task.function_name,
        "function_params": task.function_params,
        "compare_mode": task.compare_mode,
        "checks": task.checks,
        "attempt_mode": task.attempt_mode,
        "max_attempts": task.max_attempts,
        "time_best": task.time_best,
        "time_avg": task.time_avg,
        "time_worst": task.time_worst,
        "test_time_limit": task.test_time_limit,
        "tests": [
            {
                "args": tc.args,
                "expected": tc.expected,
                "visible": tc.visible,
                "position": tc.position,
            }
            for tc in sorted(task.test_cases, key=lambda t: t.position)
        ],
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
        slot_id=slot_id,
        snapshot_id=snapshot.id,
    )
    db.add(variant)
    await db.commit()

    return SlotVariantOut(
        id=variant.id,
        slot_id=variant.slot_id,
        snapshot_id=variant.snapshot_id,
        task_title=task.title,
    )


@router.delete(
    "/assessments/{assessment_id}/slots/{slot_id}/variants/{variant_id}",
    status_code=204,
)
async def delete_variant(
    assessment_id: str,
    slot_id: str,
    variant_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> None:
    await _get_assessment_for_staff(assessment_id, staff, db)
    variant = await db.get(SlotVariant, variant_id)
    if variant is None or variant.slot_id != slot_id:
        raise HTTPException(status_code=404, detail="Variant not found")
    await db.delete(variant)
    await db.commit()


# ---------------------------------------------------------------------------
# Assessment lifecycle
# ---------------------------------------------------------------------------


@router.post("/assessments/{assessment_id}/open")
async def open_assessment(
    assessment_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> dict:
    assessment = await _get_assessment_for_staff(
        assessment_id, staff, db, load_slots=True
    )
    # Must have at least one slot with at least one variant
    has_slot_with_variant = any(
        len(slot.variants) > 0 for slot in assessment.slots
    )
    if not has_slot_with_variant:
        raise HTTPException(
            status_code=400,
            detail="Assessment must have at least one slot with at least one variant",
        )
    assessment.status = AssessmentStatus.open
    await db.commit()
    return {"ok": True}


@router.post("/assessments/{assessment_id}/pause")
async def pause_assessment(
    assessment_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> dict:
    assessment = await _get_assessment_for_staff(assessment_id, staff, db)
    if assessment.status != AssessmentStatus.open:
        raise HTTPException(status_code=400, detail="Assessment is not open")
    assessment.status = AssessmentStatus.paused
    # Record pause time in opens_at temporarily — we store it in a separate field
    # Actually SPEC says "record pause_start_at" but model has no such field.
    # We store the pause time in closes_at temporarily... no, that's wrong.
    # Decision: store pause_start_at in strike_settings as a workaround since
    # the model has no dedicated field. See DECISIONS.md.
    settings = assessment.strike_settings or {}
    settings["_pause_start_at"] = datetime.now(timezone.utc).isoformat()
    assessment.strike_settings = settings
    await db.commit()
    return {"ok": True}


@router.post("/assessments/{assessment_id}/resume")
async def resume_assessment(
    assessment_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> dict:
    assessment = await _get_assessment_for_staff(
        assessment_id, staff, db, load_sessions=True
    )
    if assessment.status != AssessmentStatus.paused:
        raise HTTPException(status_code=400, detail="Assessment is not paused")

    settings = assessment.strike_settings or {}
    pause_start_str = settings.pop("_pause_start_at", None)
    pause_duration = timedelta(0)
    if pause_start_str:
        pause_start = datetime.fromisoformat(pause_start_str)
        pause_duration = datetime.now(timezone.utc) - pause_start

    assessment.status = AssessmentStatus.open
    assessment.strike_settings = settings if settings else assessment.strike_settings

    # Extend all active sessions by pause duration
    if pause_duration.total_seconds() > 0:
        result = await db.execute(
            select(Session).where(
                and_(
                    Session.assessment_id == assessment_id,
                    Session.status == SessionStatus.active,
                    Session.ends_at.isnot(None),
                )
            )
        )
        active_sessions = result.scalars().all()
        for sess in active_sessions:
            if sess.ends_at is not None:
                sess.ends_at = sess.ends_at + pause_duration

    await db.commit()
    return {"ok": True}


@router.post("/assessments/{assessment_id}/extend")
async def extend_assessment(
    assessment_id: str,
    body: ExtendRequest,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _get_assessment_for_staff(assessment_id, staff, db)

    # Add N minutes to every active session's ends_at
    result = await db.execute(
        select(Session).where(
            and_(
                Session.assessment_id == assessment_id,
                Session.status == SessionStatus.active,
                Session.ends_at.isnot(None),
            )
        )
    )
    active_sessions = result.scalars().all()
    for sess in active_sessions:
        if sess.ends_at is not None:
            sess.ends_at = sess.ends_at + timedelta(minutes=body.minutes)

    await db.commit()
    return {"ok": True, "extended_sessions": len(active_sessions)}


@router.post("/assessments/{assessment_id}/close")
async def close_assessment(
    assessment_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> dict:
    assessment = await _get_assessment_for_staff(assessment_id, staff, db)
    assessment.status = AssessmentStatus.closed
    await db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Live board
# ---------------------------------------------------------------------------


@router.get("/assessments/{assessment_id}/live", response_model=LiveBoardOut)
async def live_board(
    assessment_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> LiveBoardOut:
    assessment = await _get_assessment_for_staff(assessment_id, staff, db)

    # Load all sessions for this assessment
    sessions_result = await db.execute(
        select(Session)
        .where(Session.assessment_id == assessment_id)
        .options(
            selectinload(Session.student),
            selectinload(Session.session_tasks).selectinload(SessionTask.snapshot),
            selectinload(Session.events),
        )
    )
    sessions = sessions_result.scalars().unique().all()

    students_out: list[LiveStudentOut] = []
    for sess in sessions:
        student = sess.student

        # Determine current task from latest heartbeat
        current_task: str | None = None
        heartbeats = [e for e in sess.events if e.type == "heartbeat"]
        if heartbeats:
            latest_hb = max(heartbeats, key=lambda e: e.server_ts)
            current_task_id = (latest_hb.details or {}).get("current_task_id")
            if current_task_id:
                for st in sess.session_tasks:
                    if st.id == current_task_id:
                        current_task = st.snapshot.frozen.get("title") if st.snapshot else None
                        break

        # Gather flags (non-strike events)
        flag_types = set()
        for ev in sess.events:
            if not ev.is_strike and ev.type not in ("heartbeat",):
                flag_types.add(ev.type)

        # Score: average of session task scores (None if not all done)
        scores = [st.score for st in sess.session_tasks]
        final_score: float | None = None
        if all(s is not None for s in scores) and scores:
            total = sum(s for s in scores if s is not None)
            final_score = total / len(scores)

        students_out.append(
            LiveStudentOut(
                student_id=student.id,
                full_name=student.full_name,
                session_id=sess.id,
                status=sess.status,
                current_task=current_task,
                strikes=sess.strikes,
                last_heartbeat_at=sess.last_heartbeat_at,
                flags=list(flag_types),
                score=final_score,
            )
        )

    return LiveBoardOut(status=assessment.status, students=students_out)


# ---------------------------------------------------------------------------
# Retake
# ---------------------------------------------------------------------------


@router.post("/assessments/{assessment_id}/retake")
async def create_retake(
    assessment_id: str,
    body: RetakeRequest,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> dict:
    import hashlib
    import random

    assessment = await _get_assessment_for_staff(
        assessment_id, staff, db, load_slots=True
    )

    if assessment.status not in (AssessmentStatus.open, AssessmentStatus.paused):
        raise HTTPException(status_code=400, detail="Assessment is not open")

    created_sessions = []
    for student_id in body.student_ids:
        student = await db.get(Student, student_id)
        if student is None:
            continue

        # Check if retake session already exists
        existing = await db.execute(
            select(Session).where(
                and_(
                    Session.assessment_id == assessment_id,
                    Session.student_id == student_id,
                    Session.is_retake == True,  # noqa: E712
                )
            )
        )
        if existing.scalar_one_or_none() is not None:
            continue

        raw_token = str(uuid.uuid4())
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        now = datetime.now(timezone.utc)
        ends_at = None
        if assessment.timer_min:
            ends_at = now + timedelta(minutes=assessment.timer_min)

        sess = Session(
            id=str(uuid.uuid4()),
            assessment_id=assessment_id,
            student_id=student_id,
            token_hash=token_hash,
            status=SessionStatus.active,
            is_retake=True,
            started_at=now,
            ends_at=ends_at,
            strikes=0,
            last_heartbeat_at=now,
            last_seq=0,
        )
        db.add(sess)
        await db.flush()

        # Create session tasks
        slots = sorted(assessment.slots, key=lambda s: s.position)
        order_indices = list(range(len(slots)))
        if assessment.shuffle:
            random.shuffle(order_indices)

        for slot, order_index in zip(slots, order_indices):
            variant_result = await db.execute(
                select(SlotVariant).where(SlotVariant.slot_id == slot.id)
            )
            variants = variant_result.scalars().all()
            if not variants:
                continue
            chosen = random.choice(variants)

            st = SessionTask(
                id=str(uuid.uuid4()),
                session_id=sess.id,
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

        created_sessions.append(sess.id)

    await db.commit()
    return {"ok": True, "created": len(created_sessions)}


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------


async def _build_results(assessment_id: str, staff: StaffUser, db: AsyncSession) -> AssessmentResultsOut:
    assessment = await _get_assessment_for_staff(
        assessment_id, staff, db, load_slots=True
    )

    # Collect task titles from slots (use first variant's snapshot title per slot)
    task_titles: list[str] = []
    for slot in sorted(assessment.slots, key=lambda s: s.position):
        title = "Unknown"
        if slot.variants:
            first_variant_result = await db.execute(
                select(SlotVariant)
                .where(SlotVariant.slot_id == slot.id)
                .options(selectinload(SlotVariant.snapshot))
                .limit(1)
            )
            variant = first_variant_result.scalar_one_or_none()
            if variant and variant.snapshot:
                title = variant.snapshot.frozen.get("title", "Unknown")
        task_titles.append(title)

    # Load all sessions with student, session_tasks
    sessions_result = await db.execute(
        select(Session)
        .where(Session.assessment_id == assessment_id)
        .options(
            selectinload(Session.student).selectinload(Student.group),
            selectinload(Session.session_tasks).selectinload(SessionTask.snapshot),
            selectinload(Session.session_tasks).selectinload(SessionTask.slot),
        )
    )
    sessions = sessions_result.scalars().unique().all()

    students_out: list[ResultStudentOut] = []
    for sess in sessions:
        student = sess.student

        # Build per-slot scores (align by slot position)
        slot_scores: dict[str, float | None] = {}
        slot_titles: dict[str, str] = {}
        for st in sess.session_tasks:
            slot_scores[st.slot_id] = st.score
            if st.snapshot:
                slot_titles[st.slot_id] = st.snapshot.frozen.get("title", "Unknown")

        task_results: list[ResultTaskOut] = []
        all_scores: list[float] = []
        for slot in sorted(assessment.slots, key=lambda s: s.position):
            score = slot_scores.get(slot.id)
            task_results.append(
                ResultTaskOut(
                    task_id=slot.id,
                    title=slot_titles.get(slot.id, "Unknown"),
                    score=score,
                )
            )
            all_scores.append(score if score is not None else 0.0)

        final_score = sum(all_scores) / len(all_scores) if all_scores else None
        # Cap retake score at 70
        if sess.is_retake and final_score is not None:
            final_score = min(final_score, 70.0)

        students_out.append(
            ResultStudentOut(
                student_id=student.id,
                full_name=student.full_name,
                group=student.group.code if student.group else "",
                session_id=sess.id,
                status=sess.status,
                tasks=task_results,
                final_score=round(final_score, 1) if final_score is not None else None,
                is_retake=sess.is_retake,
                is_terminated=sess.status == SessionStatus.terminated,
            )
        )

    students_out.sort(key=lambda s: (s.group, s.full_name))

    return AssessmentResultsOut(
        assessment_id=assessment_id,
        task_titles=task_titles,
        students=students_out,
    )


@router.get("/assessments/{assessment_id}/results", response_model=AssessmentResultsOut)
async def assessment_results(
    assessment_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> AssessmentResultsOut:
    return await _build_results(assessment_id, staff, db)


@router.get("/assessments/{assessment_id}/results.xlsx")
async def assessment_results_xlsx(
    assessment_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    import openpyxl

    results = await _build_results(assessment_id, staff, db)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Results"

    # Header row
    headers = ["Student Name", "Group"]
    headers.extend(results.task_titles)
    headers.extend(["Final Score", "Retake"])
    ws.append(headers)

    # Data rows
    for student in results.students:
        row: list[Any] = [student.full_name, student.group]
        for task in student.tasks:
            row.append(task.score)
        row.append(student.final_score)
        row.append("Yes" if student.is_retake else "No")
        ws.append(row)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="results_{assessment_id}.xlsx"'
        },
    )


# ---------------------------------------------------------------------------
# Session management
# ---------------------------------------------------------------------------


@router.post("/sessions/{session_id}/restore")
async def restore_session(
    session_id: str,
    body: RestoreRequest,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(Session)
        .where(Session.id == session_id)
        .options(selectinload(Session.assessment))
    )
    sess = result.scalar_one_or_none()
    if sess is None:
        raise HTTPException(status_code=404, detail="Session not found")

    # Check access: teacher must own the course
    if staff.role != StaffRole.admin:
        course = await db.get(Course, sess.assessment.course_id)
        if course is None or course.owner_id != staff.id:
            raise HTTPException(status_code=403, detail="Forbidden")

    # Restore: reset strikes to 0, keep old events, apply new timer
    sess.strikes = 0
    if sess.status == SessionStatus.terminated:
        sess.status = SessionStatus.active

    if body.new_timer_min is not None:
        now = datetime.now(timezone.utc)
        sess.ends_at = now + timedelta(minutes=body.new_timer_min)

    # Record the restore
    restore = Restore(
        id=str(uuid.uuid4()),
        session_id=session_id,
        teacher_id=staff.id,
        reason=body.reason,
        new_timer_min=body.new_timer_min,
        created_at=datetime.now(timezone.utc),
    )
    db.add(restore)
    await db.commit()
    return {"ok": True}


@router.post("/sessions/{session_id}/terminate")
async def terminate_session(
    session_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> dict:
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

    if staff.role != StaffRole.admin:
        course = await db.get(Course, sess.assessment.course_id)
        if course is None or course.owner_id != staff.id:
            raise HTTPException(status_code=403, detail="Forbidden")

    if sess.status not in (SessionStatus.active,):
        raise HTTPException(status_code=400, detail="Session is not active")

    sess.status = SessionStatus.terminated

    # Auto-submit unlocked tasks
    from worker.tasks import grade_submit

    for task in sess.session_tasks:
        if task.locked:
            continue
        code = task.draft_code or ""
        if not code and task.submissions:
            latest_sub = max(task.submissions, key=lambda s: s.created_at)
            code = latest_sub.code
        if not code:
            continue
        frozen = task.snapshot.frozen
        attempt_num = task.attempts_used + 1
        grade_submit.apply_async(args=[task.id, code, frozen, attempt_num])

    await db.commit()
    return {"ok": True}


@router.post("/students/{student_id}/release")
async def release_student(
    student_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> dict:
    student = await db.get(Student, student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found")

    # Find active session(s) for this student
    result = await db.execute(
        select(Session).where(
            and_(
                Session.student_id == student_id,
                Session.status == SessionStatus.active,
            )
        ).options(selectinload(Session.assessment))
    )
    active_sessions = result.scalars().all()

    if not active_sessions:
        return {"ok": True, "message": "No active sessions"}

    for sess in active_sessions:
        # Access control
        if staff.role != StaffRole.admin:
            course = await db.get(Course, sess.assessment.course_id)
            if course is None or course.owner_id != staff.id:
                continue
        sess.status = SessionStatus.expired

    await db.commit()
    return {"ok": True}


@router.get("/sessions/{session_id}/detail", response_model=SessionDetailOut)
async def session_detail(
    session_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> SessionDetailOut:
    result = await db.execute(
        select(Session)
        .where(Session.id == session_id)
        .options(
            selectinload(Session.student),
            selectinload(Session.assessment),
            selectinload(Session.session_tasks)
            .selectinload(SessionTask.snapshot),
            selectinload(Session.session_tasks)
            .selectinload(SessionTask.submissions),
            selectinload(Session.events),
        )
    )
    sess = result.scalar_one_or_none()
    if sess is None:
        raise HTTPException(status_code=404, detail="Session not found")

    if staff.role != StaffRole.admin:
        course = await db.get(Course, sess.assessment.course_id)
        if course is None or course.owner_id != staff.id:
            raise HTTPException(status_code=403, detail="Forbidden")

    tasks_out: list[SessionTaskDetailOut] = []
    for st in sorted(sess.session_tasks, key=lambda t: t.order_index):
        title = st.snapshot.frozen.get("title", "") if st.snapshot else ""
        submissions_out = [
            SubmissionOut(
                id=sub.id,
                kind=sub.kind,
                code=sub.code,
                passed=sub.passed,
                total=sub.total,
                feedback=sub.feedback,
                status=sub.status,
                created_at=sub.created_at,
            )
            for sub in sorted(st.submissions, key=lambda s: s.created_at)
        ]
        tasks_out.append(
            SessionTaskDetailOut(
                id=st.id,
                title=title,
                order_index=st.order_index,
                score=st.score,
                attempts_used=st.attempts_used,
                locked=st.locked,
                submissions=submissions_out,
            )
        )

    events_out = [
        EventOut(
            id=ev.id,
            type=ev.type,
            client_ts=ev.client_ts,
            server_ts=ev.server_ts,
            incident_no=ev.incident_no,
            is_strike=ev.is_strike,
            details=ev.details,
        )
        for ev in sorted(sess.events, key=lambda e: e.server_ts)
    ]

    return SessionDetailOut(
        session_id=sess.id,
        student_id=sess.student_id,
        student_name=sess.student.full_name,
        status=sess.status,
        is_retake=sess.is_retake,
        strikes=sess.strikes,
        started_at=sess.started_at,
        ends_at=sess.ends_at,
        tasks=tasks_out,
        events=events_out,
    )
