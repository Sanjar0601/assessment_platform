"""
Celery beat tasks for periodic session management.
Runs every 30 seconds.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, select
from sqlalchemy.orm import Session as SyncSession, selectinload

from app.core.database import get_sync_db
from app.models.models import (
    Assessment,
    AssessmentStatus,
    Event,
    Session,
    SessionStatus,
    SessionTask,
    SubmissionKind,
)
from worker.celery_app import celery_app

# Default strike settings (keep in sync with student.py)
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


def _auto_submit_session_sync(sess: Session, db: SyncSession) -> None:
    """Auto-submit unlocked session_tasks that have drafts (sync version for Celery)."""
    from worker.tasks import grade_submit

    for task in sess.session_tasks:
        if task.locked:
            continue

        code = task.draft_code or ""
        if not code:
            if task.submissions:
                latest_sub = max(task.submissions, key=lambda s: s.created_at)
                code = latest_sub.code
            else:
                continue

        frozen = task.snapshot.frozen
        attempt_num = task.attempts_used + 1

        grade_submit.apply_async(
            args=[task.id, code, frozen, attempt_num],
        )


def _get_max_incident_no(session_id: str, db: SyncSession) -> int:
    """Get the current maximum incident_no for a session."""
    result = db.execute(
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
    row = result.scalar_one_or_none()
    return row or 0


def _add_strike_event(
    session_id: str,
    event_type: str,
    details: dict,
    db: SyncSession,
) -> int:
    """Add a strike event and return the new incident_no."""
    now = datetime.now(timezone.utc)
    incident_no = _get_max_incident_no(session_id, db) + 1

    event = Event(
        id=str(uuid.uuid4()),
        session_id=session_id,
        type=event_type,
        client_ts=None,
        server_ts=now,
        incident_no=incident_no,
        is_strike=True,
        details=details,
    )
    db.add(event)
    return incident_no


def _add_flag_event(
    session_id: str,
    event_type: str,
    details: dict,
    db: SyncSession,
) -> None:
    """Add a flag-only event (no strike)."""
    now = datetime.now(timezone.utc)

    event = Event(
        id=str(uuid.uuid4()),
        session_id=session_id,
        type=event_type,
        client_ts=None,
        server_ts=now,
        incident_no=None,
        is_strike=False,
        details=details,
    )
    db.add(event)


@celery_app.task(name="worker.beat_tasks.check_expired_sessions")
def check_expired_sessions() -> dict:
    """
    1. Find sessions where ends_at < now() and status=active → expire them
    2. Find sessions where last_heartbeat_at < now()-20s → heartbeat_gap flag
    3. Find sessions where last_heartbeat_at < now()-30s and not paused
       and had unfocused/not-fullscreen heartbeat → away strike
    """
    db = get_sync_db()
    now = datetime.now(timezone.utc)
    stats = {"expired": 0, "heartbeat_gap": 0, "away": 0}

    try:
        # ----------------------------------------------------------------
        # 1. Expire sessions past their timer
        # ----------------------------------------------------------------
        expired_result = db.execute(
            select(Session)
            .where(
                and_(
                    Session.status == SessionStatus.active,
                    Session.ends_at.isnot(None),
                    Session.ends_at < now,
                )
            )
            .options(
                selectinload(Session.session_tasks).selectinload(SessionTask.snapshot),
                selectinload(Session.session_tasks).selectinload(SessionTask.submissions),
                selectinload(Session.assessment),
            )
        )
        expired_sessions = expired_result.scalars().all()

        for sess in expired_sessions:
            # Auto-submit unlocked tasks with drafts
            _auto_submit_session_sync(sess, db)
            sess.status = SessionStatus.expired
            stats["expired"] += 1

        if expired_sessions:
            db.commit()

        # ----------------------------------------------------------------
        # 2. heartbeat_gap: no heartbeat for > 20s
        # ----------------------------------------------------------------
        gap_threshold = now - timedelta(seconds=20)

        gap_result = db.execute(
            select(Session)
            .where(
                and_(
                    Session.status == SessionStatus.active,
                    Session.last_heartbeat_at.isnot(None),
                    Session.last_heartbeat_at < gap_threshold,
                )
            )
            .options(selectinload(Session.assessment))
        )
        gap_sessions = gap_result.scalars().all()

        for sess in gap_sessions:
            # Only flag if not paused
            if sess.assessment.status == AssessmentStatus.paused:
                continue
            _add_flag_event(
                sess.id,
                "heartbeat_gap",
                {"gap_seconds": int((now - sess.last_heartbeat_at).total_seconds())},
                db,
            )
            stats["heartbeat_gap"] += 1

        if gap_sessions:
            db.commit()

        # ----------------------------------------------------------------
        # 3. away strike: heartbeat gap > 30s AND last heartbeat shows
        #    unfocused or not fullscreen
        # ----------------------------------------------------------------
        away_threshold = now - timedelta(seconds=30)

        away_result = db.execute(
            select(Session)
            .where(
                and_(
                    Session.status == SessionStatus.active,
                    Session.last_heartbeat_at.isnot(None),
                    Session.last_heartbeat_at < away_threshold,
                )
            )
            .options(selectinload(Session.assessment))
        )
        away_sessions = away_result.scalars().all()

        for sess in away_sessions:
            assessment = sess.assessment
            if assessment.status == AssessmentStatus.paused:
                continue

            # Check effective strike settings for 'away'
            custom = assessment.strike_settings or {}
            effective = {**DEFAULT_STRIKE_SETTINGS, **custom}
            if effective.get("away", "strike") != "strike":
                continue

            # Check if the most recent heartbeat showed unfocused/not fullscreen
            last_hb_result = db.execute(
                select(Event)
                .where(
                    and_(
                        Event.session_id == sess.id,
                        Event.type == "heartbeat",
                    )
                )
                .order_by(Event.server_ts.desc())
                .limit(1)
            )
            last_hb = last_hb_result.scalar_one_or_none()

            if last_hb and last_hb.details:
                focused = last_hb.details.get("focused", True)
                fullscreen = last_hb.details.get("fullscreen", True)
                if not focused or not fullscreen:
                    # Avoid duplicate away strikes within 30s
                    recent_away = db.execute(
                        select(Event)
                        .where(
                            and_(
                                Event.session_id == sess.id,
                                Event.type == "away",
                                Event.server_ts >= now - timedelta(seconds=30),
                            )
                        )
                        .limit(1)
                    )
                    if recent_away.scalar_one_or_none() is not None:
                        continue  # Already have an away strike recently

                    _add_strike_event(
                        sess.id,
                        "away",
                        {
                            "focused": focused,
                            "fullscreen": fullscreen,
                            "gap_seconds": int(
                                (now - sess.last_heartbeat_at).total_seconds()
                            ),
                        },
                        db,
                    )
                    sess.strikes += 1
                    stats["away"] += 1

                    # Check termination
                    if sess.strikes >= assessment.strike_limit:
                        sess.status = SessionStatus.terminated
                        db.flush()
                        _auto_submit_session_sync(sess, db)

        if away_sessions:
            db.commit()

    finally:
        db.close()

    return stats
