"""
Task bank CRUD and JSON import endpoints.
"""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_staff
from app.core.database import get_db
from app.models.models import StaffRole, StaffUser, Task, TaskType, TestCase
from app.schemas.staff import (
    TaskCreateRequest,
    TaskImportError,
    TaskImportResponse,
    TaskOut,
    TaskUpdateRequest,
    TestCaseOut,
)

router = APIRouter(tags=["tasks"])


def _task_to_out(task: Task) -> TaskOut:
    test_cases = sorted(task.test_cases, key=lambda t: t.position)
    return TaskOut(
        id=task.id,
        author_id=task.author_id,
        type=task.type,
        title=task.title,
        statement=task.statement,
        function_name=task.function_name,
        function_params=task.function_params,
        compare_mode=task.compare_mode,
        checks=task.checks,
        attempt_mode=task.attempt_mode,
        max_attempts=task.max_attempts,
        time_best=task.time_best,
        time_avg=task.time_avg,
        time_worst=task.time_worst,
        test_time_limit=task.test_time_limit,
        test_cases=[
            TestCaseOut(
                id=tc.id,
                args=tc.args,
                expected=tc.expected,
                visible=tc.visible,
                position=tc.position,
            )
            for tc in test_cases
        ],
    )


def _validate_task_data(data: dict, index: int = 0) -> list[TaskImportError]:
    """
    Validate a task dict. Returns a list of errors.
    """
    errors: list[TaskImportError] = []
    task_type = data.get("type")
    if not task_type:
        errors.append(TaskImportError(index=index, field="type", error="type is required"))
        return errors

    if task_type == TaskType.theoretical:
        checks = data.get("checks") or {}
        expected_stdout = checks.get("expected_stdout")
        ast_rules = checks.get("ast") or []
        if not expected_stdout and not ast_rules:
            errors.append(
                TaskImportError(
                    index=index,
                    field="checks",
                    error="Theoretical task must have expected_stdout or at least one AST rule",
                )
            )

    elif task_type == TaskType.algorithm:
        tests = data.get("tests") or []
        if not tests:
            errors.append(
                TaskImportError(
                    index=index,
                    field="tests",
                    error="Algorithm task must have at least one test case",
                )
            )

    return errors


async def _create_task_from_dict(
    data: dict,
    author_id: str,
    db: AsyncSession,
) -> Task:
    """Create a Task and its TestCase rows from a dict."""
    attempts_data = data.get("attempts") or {}
    attempt_mode = attempts_data.get("mode", data.get("attempt_mode", "limited"))
    max_attempts = attempts_data.get("max", data.get("max_attempts"))

    time_bands = attempts_data.get("time_bands_min") or {}
    time_best = time_bands.get("best") or data.get("time_best")
    time_avg = time_bands.get("average") or data.get("time_avg")
    time_worst = time_bands.get("worst") or data.get("time_worst")

    task = Task(
        id=str(uuid.uuid4()),
        author_id=author_id,
        type=data["type"],
        title=data["title"],
        statement=data["statement"],
        function_name=data.get("function_name"),
        function_params=data.get("function_params"),
        compare_mode=data.get("compare"),  # JSON format uses "compare" key
        checks=data.get("checks"),
        attempt_mode=attempt_mode,
        max_attempts=max_attempts,
        time_best=time_best,
        time_avg=time_avg,
        time_worst=time_worst,
        test_time_limit=float(data.get("test_time_limit_s", data.get("test_time_limit", 2.0))),
    )
    db.add(task)
    await db.flush()

    for i, tc in enumerate(data.get("tests") or []):
        test_case = TestCase(
            id=str(uuid.uuid4()),
            task_id=task.id,
            args=tc.get("args"),
            expected=tc["expected"],
            visible=tc.get("visible", False),
            position=tc.get("position", i),
        )
        db.add(test_case)

    return task


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


@router.get("/tasks", response_model=list[TaskOut])
async def list_tasks(
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> list[TaskOut]:
    result = await db.execute(
        select(Task).options(selectinload(Task.test_cases)).order_by(Task.title)
    )
    tasks = result.scalars().all()
    return [_task_to_out(t) for t in tasks]


@router.post("/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(
    body: TaskCreateRequest,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> TaskOut:
    # Validate
    data = body.model_dump()
    # Adapt schema fields to dict expected by _validate_task_data
    data["tests"] = data.pop("tests", [])
    errors = _validate_task_data(data)
    if errors:
        raise HTTPException(
            status_code=422,
            detail=[e.model_dump() for e in errors],
        )

    task = Task(
        id=str(uuid.uuid4()),
        author_id=staff.id,
        type=body.type,
        title=body.title,
        statement=body.statement,
        function_name=body.function_name,
        function_params=body.function_params,
        compare_mode=body.compare_mode,
        checks=body.checks,
        attempt_mode=body.attempt_mode,
        max_attempts=body.max_attempts,
        time_best=body.time_best,
        time_avg=body.time_avg,
        time_worst=body.time_worst,
        test_time_limit=body.test_time_limit,
    )
    db.add(task)
    await db.flush()

    for i, tc_in in enumerate(body.tests):
        tc = TestCase(
            id=str(uuid.uuid4()),
            task_id=task.id,
            args=tc_in.args,
            expected=tc_in.expected,
            visible=tc_in.visible,
            position=tc_in.position if tc_in.position else i,
        )
        db.add(tc)

    await db.commit()
    await db.refresh(task)
    # Reload with test_cases
    result = await db.execute(
        select(Task)
        .where(Task.id == task.id)
        .options(selectinload(Task.test_cases))
    )
    task = result.scalar_one()
    return _task_to_out(task)


@router.get("/tasks/{task_id}", response_model=TaskOut)
async def get_task(
    task_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> TaskOut:
    result = await db.execute(
        select(Task)
        .where(Task.id == task_id)
        .options(selectinload(Task.test_cases))
    )
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return _task_to_out(task)


@router.put("/tasks/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: str,
    body: TaskUpdateRequest,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> TaskOut:
    result = await db.execute(
        select(Task)
        .where(Task.id == task_id)
        .options(selectinload(Task.test_cases))
    )
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    update_data = body.model_dump(exclude_none=True, exclude_unset=True)
    tests_data = update_data.pop("tests", None)

    for field, value in update_data.items():
        setattr(task, field, value)

    if tests_data is not None:
        # Delete old test cases
        for tc in list(task.test_cases):
            await db.delete(tc)
        await db.flush()
        # Add new ones
        for i, tc_in in enumerate(tests_data):
            tc = TestCase(
                id=str(uuid.uuid4()),
                task_id=task.id,
                args=tc_in.get("args") if isinstance(tc_in, dict) else tc_in.args,
                expected=tc_in.get("expected") if isinstance(tc_in, dict) else tc_in.expected,
                visible=tc_in.get("visible", False) if isinstance(tc_in, dict) else tc_in.visible,
                position=tc_in.get("position", i) if isinstance(tc_in, dict) else (tc_in.position or i),
            )
            db.add(tc)

    await db.commit()
    result = await db.execute(
        select(Task)
        .where(Task.id == task_id)
        .options(selectinload(Task.test_cases))
    )
    task = result.scalar_one()
    return _task_to_out(task)


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> None:
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    # Only author or admin can delete
    if staff.role != StaffRole.admin and task.author_id != staff.id:
        raise HTTPException(status_code=403, detail="Only the author or admin can delete this task")

    await db.delete(task)
    await db.commit()


@router.post("/tasks/import", response_model=TaskImportResponse)
async def import_tasks(
    body: list[dict] | dict,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> TaskImportResponse:
    """
    Import one task object or a list of them from JSON.
    Validates each; returns errors with field names.
    """
    if isinstance(body, dict):
        items = [body]
    else:
        items = body

    created = 0
    errors: list[TaskImportError] = []

    for i, item in enumerate(items):
        item_errors = _validate_task_data(item, index=i)
        if item_errors:
            errors.extend(item_errors)
            continue

        try:
            await _create_task_from_dict(item, staff.id, db)
            created += 1
        except Exception as exc:
            errors.append(TaskImportError(index=i, field="__all__", error=str(exc)))

    if created > 0:
        await db.commit()

    return TaskImportResponse(created=created, errors=errors)
