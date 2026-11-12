"""
CLI commands for the Code Checker platform.

Usage (inside the api container):
    python -m app.cli create-admin admin@example.com secretpassword
    python -m app.cli seed
"""
from __future__ import annotations

import asyncio
import csv
import glob
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import bcrypt
import click
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings

SAMPLES_DIR = Path(__file__).parent.parent.parent / "samples"
# When running in Docker with backend mounted as /app, samples are at /app/../samples
# but the repo root may differ; check both locations.
_ALT_SAMPLES = Path(__file__).parent.parent / "samples"
if not SAMPLES_DIR.exists() and _ALT_SAMPLES.exists():
    SAMPLES_DIR = _ALT_SAMPLES


def _hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def _make_engine() -> tuple:
    engine = create_async_engine(settings.database_url, echo=False)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return engine, session_factory


# ---------------------------------------------------------------------------
# create-admin
# ---------------------------------------------------------------------------


async def _create_admin(email: str, password: str) -> None:
    from app.models.models import StaffUser

    engine, session_factory = _make_engine()
    async with session_factory() as session:
        result = await session.execute(
            select(StaffUser).where(StaffUser.email == email)
        )
        existing = result.scalar_one_or_none()
        if existing:
            click.echo(f"Admin with email '{email}' already exists — skipping.")
            await engine.dispose()
            return

        admin = StaffUser(
            role="admin",
            email=email,
            password_hash=_hash_password(password),
            full_name="Admin",
        )
        session.add(admin)
        await session.commit()
        click.echo(f"Created admin: {email}")
    await engine.dispose()


@click.command("create-admin")
@click.argument("email")
@click.argument("password")
def create_admin(email: str, password: str) -> None:
    """Create a staff_user with role=admin."""
    asyncio.run(_create_admin(email, password))


# ---------------------------------------------------------------------------
# seed
# ---------------------------------------------------------------------------


async def _seed() -> None:
    from app.models.models import (
        Assessment,
        Course,
        CourseGroup,
        Group,
        Slot,
        SlotVariant,
        StaffUser,
        Student,
        Task,
        TaskSnapshot,
        TestCase,
    )

    engine, session_factory = _make_engine()
    async with session_factory() as session:
        # ----------------------------------------------------------------
        # Ensure a seed teacher exists
        # ----------------------------------------------------------------
        result = await session.execute(
            select(StaffUser).where(StaffUser.email == "seed@example.com")
        )
        teacher = result.scalar_one_or_none()
        if teacher is None:
            teacher = StaffUser(
                role="teacher",
                email="seed@example.com",
                password_hash=_hash_password("seed1234"),
                full_name="Seed Teacher",
            )
            session.add(teacher)
            await session.flush()
            click.echo("Created seed teacher: seed@example.com")
        else:
            click.echo("Seed teacher already exists — skipping.")

        # ----------------------------------------------------------------
        # Load students.csv -> groups + students
        # ----------------------------------------------------------------
        students_csv = SAMPLES_DIR / "students.csv"
        groups_map: dict[str, Group] = {}
        students_created = 0

        if students_csv.exists():
            with open(students_csv, newline="", encoding="utf-8") as fh:
                reader = csv.DictReader(fh)
                for row in reader:
                    full_name = row["full_name"].strip()
                    group_code = row["group"].strip()

                    # find or create group
                    if group_code not in groups_map:
                        r = await session.execute(
                            select(Group).where(Group.code == group_code)
                        )
                        grp = r.scalar_one_or_none()
                        if grp is None:
                            grp = Group(code=group_code)
                            session.add(grp)
                            await session.flush()
                            click.echo(f"  Created group: {group_code}")
                        groups_map[group_code] = grp

                    grp = groups_map[group_code]

                    # find or create student
                    r = await session.execute(
                        select(Student).where(
                            Student.full_name == full_name,
                            Student.group_id == grp.id,
                        )
                    )
                    student = r.scalar_one_or_none()
                    if student is None:
                        student = Student(full_name=full_name, group_id=grp.id)
                        session.add(student)
                        students_created += 1

            click.echo(f"  Created {students_created} new students.")
            await session.flush()
        else:
            click.echo(f"  students.csv not found at {students_csv} — skipping.")

        # ----------------------------------------------------------------
        # Load task_*.json files -> tasks + test_cases
        # ----------------------------------------------------------------
        task_files = sorted(SAMPLES_DIR.glob("task_*.json"))
        tasks_map: dict[str, Task] = {}  # title -> Task

        for tf in task_files:
            with open(tf, encoding="utf-8") as fh:
                data = json.load(fh)

            title = data.get("title", tf.stem)

            r = await session.execute(select(Task).where(Task.title == title))
            existing_task = r.scalar_one_or_none()
            if existing_task is not None:
                click.echo(f"  Task '{title}' already exists — skipping.")
                tasks_map[tf.stem] = existing_task
                continue

            task_type = data.get("type", "algorithm")
            attempts_data = data.get("attempts", {})
            attempt_mode = attempts_data.get("mode", "limited")
            max_attempts = attempts_data.get("max") if attempt_mode == "limited" else None
            time_bands = attempts_data.get("time_bands_min", {})

            task = Task(
                author_id=teacher.id,
                type=task_type,
                title=title,
                statement=data.get("statement", ""),
                function_name=data.get("function_name"),
                compare_mode=data.get("compare"),
                checks=data.get("checks"),
                attempt_mode=attempt_mode,
                max_attempts=max_attempts,
                time_best=time_bands.get("best"),
                time_avg=time_bands.get("average"),
                time_worst=time_bands.get("worst"),
                test_time_limit=float(data.get("test_time_limit_s", 2.0)),
            )
            session.add(task)
            await session.flush()

            # test_cases
            for pos, tc in enumerate(data.get("tests", [])):
                test_case = TestCase(
                    task_id=task.id,
                    args=tc.get("args"),
                    expected=tc.get("expected"),
                    visible=bool(tc.get("visible", False)),
                    position=pos,
                )
                session.add(test_case)

            tasks_map[tf.stem] = task
            click.echo(f"  Created task: {title}")

        await session.flush()

        # ----------------------------------------------------------------
        # Create snapshots for all tasks (needed for assessment slots)
        # ----------------------------------------------------------------
        snapshots_map: dict[str, TaskSnapshot] = {}
        for key, task in tasks_map.items():
            # Build frozen JSON
            r = await session.execute(
                select(TestCase).where(TestCase.task_id == task.id)
            )
            test_cases = r.scalars().all()
            frozen = {
                "id": task.id,
                "type": task.type,
                "title": task.title,
                "statement": task.statement,
                "function_name": task.function_name,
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
                        "id": tc.id,
                        "args": tc.args,
                        "expected": tc.expected,
                        "visible": tc.visible,
                        "position": tc.position,
                    }
                    for tc in test_cases
                ],
            }
            snap = TaskSnapshot(source_task_id=task.id, frozen=frozen)
            session.add(snap)
            await session.flush()
            snapshots_map[key] = snap

        # ----------------------------------------------------------------
        # Load assessment_example.json
        # ----------------------------------------------------------------
        assessment_json = SAMPLES_DIR / "assessment_example.json"
        if assessment_json.exists():
            with open(assessment_json, encoding="utf-8") as fh:
                adata = json.load(fh)

            a_title = adata.get("title", "Sample Assessment")

            r = await session.execute(
                select(Assessment).where(Assessment.title == a_title)
            )
            existing_assessment = r.scalar_one_or_none()
            if existing_assessment is not None:
                click.echo(f"  Assessment '{a_title}' already exists — skipping.")
            else:
                # Ensure a sample course exists
                r = await session.execute(
                    select(Course).where(Course.name == "Sample Course")
                )
                course = r.scalar_one_or_none()
                if course is None:
                    course = Course(name="Sample Course", owner_id=teacher.id)
                    session.add(course)
                    await session.flush()

                    # Enrol all groups into this course
                    for grp in groups_map.values():
                        cg = CourseGroup(course_id=course.id, group_id=grp.id)
                        session.add(cg)
                    await session.flush()
                    click.echo("  Created sample course.")

                assessment = Assessment(
                    course_id=course.id,
                    title=a_title,
                    kind=adata.get("kind", "classwork"),
                    timer_min=adata.get("timer_min"),
                    shuffle=adata.get("shuffle", False),
                    strike_limit=adata.get("strike_limit", 3),
                    status="draft",
                )
                session.add(assessment)
                await session.flush()

                for slot_data in adata.get("slots", []):
                    slot = Slot(
                        assessment_id=assessment.id,
                        position=slot_data["position"],
                    )
                    session.add(slot)
                    await session.flush()

                    for variant_key in slot_data.get("variants", []):
                        snap = snapshots_map.get(variant_key)
                        if snap is None:
                            click.echo(
                                f"  Warning: snapshot for '{variant_key}' not found, skipping variant."
                            )
                            continue
                        sv = SlotVariant(slot_id=slot.id, snapshot_id=snap.id)
                        session.add(sv)

                click.echo(f"  Created assessment: {a_title}")

        await session.commit()
        click.echo("Seed complete.")
    await engine.dispose()


@click.command("seed")
def seed() -> None:
    """Load sample data from the samples/ directory."""
    asyncio.run(_seed())


# ---------------------------------------------------------------------------
# CLI group
# ---------------------------------------------------------------------------


@click.group()
def cli() -> None:
    """Code Checker management commands."""


cli.add_command(create_admin)
cli.add_command(seed)


if __name__ == "__main__":
    cli()
