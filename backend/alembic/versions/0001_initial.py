"""Initial schema — all tables.

Revision ID: 0001
Revises:
Create Date: 2026-11-12 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ------------------------------------------------------------------ #
    # staff_user
    # ------------------------------------------------------------------ #
    op.create_table(
        "staff_user",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=False),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_staff_user_email"),
    )

    # ------------------------------------------------------------------ #
    # group
    # ------------------------------------------------------------------ #
    op.create_table(
        "group",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=False),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("code", sa.String(64), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_group_code"),
    )

    # ------------------------------------------------------------------ #
    # student
    # ------------------------------------------------------------------ #
    op.create_table(
        "student",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=False),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column(
            "group_id",
            postgresql.UUID(as_uuid=False),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["group_id"], ["group.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("full_name", "group_id", name="uq_student_name_group"),
    )
    op.create_index("ix_student_group_id", "student", ["group_id"])

    # ------------------------------------------------------------------ #
    # course
    # ------------------------------------------------------------------ #
    op.create_table(
        "course",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=False),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column(
            "owner_id",
            postgresql.UUID(as_uuid=False),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["owner_id"], ["staff_user.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_course_owner_id", "course", ["owner_id"])

    # ------------------------------------------------------------------ #
    # course_group
    # ------------------------------------------------------------------ #
    op.create_table(
        "course_group",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=False),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "course_id",
            postgresql.UUID(as_uuid=False),
            nullable=False,
        ),
        sa.Column(
            "group_id",
            postgresql.UUID(as_uuid=False),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["course_id"], ["course.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["group_id"], ["group.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("course_id", "group_id", name="uq_course_group"),
    )

    # ------------------------------------------------------------------ #
    # task
    # ------------------------------------------------------------------ #
    op.create_table(
        "task",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=False),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "author_id",
            postgresql.UUID(as_uuid=False),
            nullable=True,
        ),
        sa.Column("type", sa.String(32), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("statement", sa.Text(), nullable=False),
        sa.Column("function_name", sa.String(128), nullable=True),
        sa.Column("compare_mode", sa.String(32), nullable=True),
        sa.Column("checks", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "attempt_mode", sa.String(32), nullable=False, server_default="limited"
        ),
        sa.Column("max_attempts", sa.Integer(), nullable=True),
        sa.Column("time_best", sa.Integer(), nullable=True),
        sa.Column("time_avg", sa.Integer(), nullable=True),
        sa.Column("time_worst", sa.Integer(), nullable=True),
        sa.Column("test_time_limit", sa.Float(), nullable=False, server_default="2.0"),
        sa.ForeignKeyConstraint(
            ["author_id"], ["staff_user.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_task_author_id", "task", ["author_id"])

    # ------------------------------------------------------------------ #
    # test_case
    # ------------------------------------------------------------------ #
    op.create_table(
        "test_case",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=False),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "task_id",
            postgresql.UUID(as_uuid=False),
            nullable=False,
        ),
        sa.Column("args", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("expected", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("visible", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["task_id"], ["task.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_test_case_task_id", "test_case", ["task_id"])

    # ------------------------------------------------------------------ #
    # task_snapshot
    # ------------------------------------------------------------------ #
    op.create_table(
        "task_snapshot",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=False),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "source_task_id",
            postgresql.UUID(as_uuid=False),
            nullable=True,
        ),
        sa.Column(
            "frozen", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["source_task_id"], ["task.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_task_snapshot_source_task_id", "task_snapshot", ["source_task_id"]
    )

    # ------------------------------------------------------------------ #
    # assessment
    # ------------------------------------------------------------------ #
    op.create_table(
        "assessment",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=False),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "course_id",
            postgresql.UUID(as_uuid=False),
            nullable=False,
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("timer_min", sa.Integer(), nullable=True),
        sa.Column("opens_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closes_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("shuffle", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "strike_limit", sa.Integer(), nullable=False, server_default="3"
        ),
        sa.Column(
            "strike_settings",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "status", sa.String(16), nullable=False, server_default="draft"
        ),
        sa.ForeignKeyConstraint(["course_id"], ["course.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_assessment_course_id", "assessment", ["course_id"])
    op.create_index("ix_assessment_status", "assessment", ["status"])

    # ------------------------------------------------------------------ #
    # slot
    # ------------------------------------------------------------------ #
    op.create_table(
        "slot",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=False),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "assessment_id",
            postgresql.UUID(as_uuid=False),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["assessment_id"], ["assessment.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_slot_assessment_id", "slot", ["assessment_id"])

    # ------------------------------------------------------------------ #
    # slot_variant
    # ------------------------------------------------------------------ #
    op.create_table(
        "slot_variant",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=False),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "slot_id",
            postgresql.UUID(as_uuid=False),
            nullable=False,
        ),
        sa.Column(
            "snapshot_id",
            postgresql.UUID(as_uuid=False),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["slot_id"], ["slot.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["snapshot_id"], ["task_snapshot.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_slot_variant_slot_id", "slot_variant", ["slot_id"])

    # ------------------------------------------------------------------ #
    # session
    # ------------------------------------------------------------------ #
    op.create_table(
        "session",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=False),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "assessment_id",
            postgresql.UUID(as_uuid=False),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            postgresql.UUID(as_uuid=False),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(255), nullable=False),
        sa.Column(
            "status", sa.String(16), nullable=False, server_default="active"
        ),
        sa.Column(
            "is_retake", sa.Boolean(), nullable=False, server_default="false"
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("strikes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "last_seq", sa.BigInteger(), nullable=False, server_default="0"
        ),
        sa.ForeignKeyConstraint(
            ["assessment_id"], ["assessment.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["student_id"], ["student.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_session_token_hash"),
        sa.UniqueConstraint(
            "assessment_id",
            "student_id",
            "is_retake",
            name="uq_session_assessment_student_retake",
        ),
    )
    op.create_index("ix_session_assessment_id", "session", ["assessment_id"])
    op.create_index("ix_session_student_id", "session", ["student_id"])
    op.create_index("ix_session_status", "session", ["status"])

    # ------------------------------------------------------------------ #
    # session_task
    # ------------------------------------------------------------------ #
    op.create_table(
        "session_task",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=False),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=False),
            nullable=False,
        ),
        sa.Column(
            "slot_id",
            postgresql.UUID(as_uuid=False),
            nullable=False,
        ),
        sa.Column(
            "snapshot_id",
            postgresql.UUID(as_uuid=False),
            nullable=False,
        ),
        sa.Column("order_index", sa.Integer(), nullable=False),
        sa.Column("draft_code", sa.Text(), nullable=True),
        sa.Column("first_opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "attempts_used", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column("locked", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("score", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["session_id"], ["session.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["slot_id"], ["slot.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["snapshot_id"], ["task_snapshot.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_session_task_session_id", "session_task", ["session_id"])

    # ------------------------------------------------------------------ #
    # submission
    # ------------------------------------------------------------------ #
    op.create_table(
        "submission",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=False),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "session_task_id",
            postgresql.UUID(as_uuid=False),
            nullable=False,
        ),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("passed", sa.Integer(), nullable=True),
        sa.Column("total", sa.Integer(), nullable=True),
        sa.Column(
            "feedback", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
        sa.Column(
            "status", sa.String(16), nullable=False, server_default="pending"
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["session_task_id"], ["session_task.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_submission_session_task_id", "submission", ["session_task_id"]
    )
    op.create_index("ix_submission_created_at", "submission", ["created_at"])

    # ------------------------------------------------------------------ #
    # event
    # ------------------------------------------------------------------ #
    op.create_table(
        "event",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=False),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=False),
            nullable=False,
        ),
        sa.Column("type", sa.String(64), nullable=False),
        sa.Column("client_ts", sa.DateTime(timezone=True), nullable=True),
        sa.Column("server_ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("incident_no", sa.Integer(), nullable=True),
        sa.Column("is_strike", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "details", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
        sa.ForeignKeyConstraint(["session_id"], ["session.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_event_session_id", "event", ["session_id"])
    op.create_index("ix_event_server_ts", "event", ["server_ts"])

    # ------------------------------------------------------------------ #
    # restore
    # ------------------------------------------------------------------ #
    op.create_table(
        "restore",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=False),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=False),
            nullable=False,
        ),
        sa.Column(
            "teacher_id",
            postgresql.UUID(as_uuid=False),
            nullable=True,
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("new_timer_min", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["session.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["teacher_id"], ["staff_user.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_restore_session_id", "restore", ["session_id"])

    # ------------------------------------------------------------------ #
    # login_log
    # ------------------------------------------------------------------ #
    op.create_table(
        "login_log",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=False),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            postgresql.UUID(as_uuid=False),
            nullable=True,
        ),
        sa.Column("ip", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("result", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["student_id"], ["student.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_login_log_student_id", "login_log", ["student_id"])
    op.create_index("ix_login_log_created_at", "login_log", ["created_at"])


def downgrade() -> None:
    op.drop_table("login_log")
    op.drop_table("restore")
    op.drop_table("event")
    op.drop_table("submission")
    op.drop_table("session_task")
    op.drop_table("session")
    op.drop_table("slot_variant")
    op.drop_table("slot")
    op.drop_table("assessment")
    op.drop_table("task_snapshot")
    op.drop_table("test_case")
    op.drop_table("task")
    op.drop_table("course_group")
    op.drop_table("course")
    op.drop_table("student")
    op.drop_table("group")
    op.drop_table("staff_user")
