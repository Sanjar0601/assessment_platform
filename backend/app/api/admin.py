"""
Admin and course management endpoints.
"""
from __future__ import annotations

import csv
import io
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import hash_password
from app.api.deps import get_current_staff, require_admin
from app.core.database import get_db
from app.models.models import (
    Course,
    CourseGroup,
    Group,
    StaffRole,
    StaffUser,
    Student,
)
from app.schemas.staff import (
    CourseCreateRequest,
    CourseOut,
    CourseUpdateRequest,
    EnrollGroupRequest,
    GroupCreateRequest,
    GroupImportResponse,
    GroupOut,
    GroupUpdateRequest,
    StaffCreateRequest,
    StaffOut,
    StaffUpdateRequest,
)

router = APIRouter(tags=["admin"])


# ---------------------------------------------------------------------------
# Groups (admin only)
# ---------------------------------------------------------------------------


@router.get("/admin/groups", response_model=list[GroupOut])
async def list_groups(
    staff: StaffUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[GroupOut]:
    result = await db.execute(select(Group).order_by(Group.code))
    return [GroupOut(id=g.id, code=g.code) for g in result.scalars().all()]


@router.post("/admin/groups", response_model=GroupOut, status_code=201)
async def create_group(
    body: GroupCreateRequest,
    staff: StaffUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> GroupOut:
    group = Group(id=str(uuid.uuid4()), code=body.code)
    db.add(group)
    await db.commit()
    return GroupOut(id=group.id, code=group.code)


@router.put("/admin/groups/{group_id}", response_model=GroupOut)
async def update_group(
    group_id: str,
    body: GroupUpdateRequest,
    staff: StaffUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> GroupOut:
    group = await db.get(Group, group_id)
    if group is None:
        raise HTTPException(status_code=404, detail="Group not found")
    if body.code is not None:
        group.code = body.code
    await db.commit()
    return GroupOut(id=group.id, code=group.code)


@router.delete("/admin/groups/{group_id}", status_code=204)
async def delete_group(
    group_id: str,
    staff: StaffUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    group = await db.get(Group, group_id)
    if group is None:
        raise HTTPException(status_code=404, detail="Group not found")
    await db.delete(group)
    await db.commit()


@router.post("/admin/groups/import", response_model=GroupImportResponse)
async def import_groups_csv(
    request: Request,
    staff: StaffUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> GroupImportResponse:
    """
    CSV import: columns full_name,group.
    Creates groups and students; idempotent.
    Accepts both raw CSV body and multipart/form-data file upload.
    """
    content_type = request.headers.get("content-type", "")
    if "multipart" in content_type:
        form = await request.form()
        upload = form.get("file")
        if upload is None:
            raise HTTPException(status_code=400, detail="No file uploaded")
        body = await upload.read()
    else:
        body = await request.body()
    text = body.decode("utf-8-sig")  # strip BOM if present
    reader = csv.DictReader(io.StringIO(text))

    groups_created = 0
    students_created = 0
    students_updated = 0

    # Cache groups by code to avoid multiple queries
    group_cache: dict[str, Group] = {}

    for row in reader:
        full_name = (row.get("full_name") or "").strip()
        group_code = (row.get("group") or "").strip()
        if not full_name or not group_code:
            continue

        # Get or create group
        if group_code not in group_cache:
            g_result = await db.execute(
                select(Group).where(Group.code == group_code)
            )
            group = g_result.scalar_one_or_none()
            if group is None:
                group = Group(id=str(uuid.uuid4()), code=group_code)
                db.add(group)
                await db.flush()
                groups_created += 1
            group_cache[group_code] = group
        else:
            group = group_cache[group_code]

        # Get or create student (idempotent by full_name + group_id)
        s_result = await db.execute(
            select(Student).where(
                Student.full_name == full_name,
                Student.group_id == group.id,
            )
        )
        student = s_result.scalar_one_or_none()
        if student is None:
            student = Student(
                id=str(uuid.uuid4()),
                full_name=full_name,
                group_id=group.id,
            )
            db.add(student)
            students_created += 1
        else:
            students_updated += 1

    await db.commit()
    return GroupImportResponse(
        groups_created=groups_created,
        students_created=students_created,
        students_updated=students_updated,
    )


# ---------------------------------------------------------------------------
# Staff CRUD (admin only)
# ---------------------------------------------------------------------------


@router.get("/admin/staff", response_model=list[StaffOut])
async def list_staff(
    staff: StaffUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[StaffOut]:
    result = await db.execute(select(StaffUser).order_by(StaffUser.full_name))
    return [
        StaffOut(id=s.id, email=s.email, full_name=s.full_name, role=s.role)
        for s in result.scalars().all()
    ]


@router.post("/admin/staff", response_model=StaffOut, status_code=201)
async def create_staff(
    body: StaffCreateRequest,
    staff: StaffUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> StaffOut:
    # Check email uniqueness
    existing = await db.execute(
        select(StaffUser).where(StaffUser.email == body.email)
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail="Email already in use")

    new_staff = StaffUser(
        id=str(uuid.uuid4()),
        email=body.email,
        password_hash=hash_password(body.password),
        full_name=body.full_name,
        role=body.role,
    )
    db.add(new_staff)
    await db.commit()
    return StaffOut(id=new_staff.id, email=new_staff.email, full_name=new_staff.full_name, role=new_staff.role)


@router.put("/admin/staff/{staff_id}", response_model=StaffOut)
async def update_staff(
    staff_id: str,
    body: StaffUpdateRequest,
    staff: StaffUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> StaffOut:
    target = await db.get(StaffUser, staff_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Staff not found")

    if body.email is not None:
        target.email = body.email
    if body.password is not None:
        target.password_hash = hash_password(body.password)
    if body.full_name is not None:
        target.full_name = body.full_name
    if body.role is not None:
        target.role = body.role

    await db.commit()
    return StaffOut(id=target.id, email=target.email, full_name=target.full_name, role=target.role)


@router.delete("/admin/staff/{staff_id}", status_code=204)
async def delete_staff(
    staff_id: str,
    staff: StaffUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    target = await db.get(StaffUser, staff_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Staff not found")
    await db.delete(target)
    await db.commit()


# ---------------------------------------------------------------------------
# Courses
# ---------------------------------------------------------------------------


@router.get("/courses", response_model=list[CourseOut])
async def list_courses(
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> list[CourseOut]:
    if staff.role == StaffRole.admin:
        result = await db.execute(select(Course).order_by(Course.name))
    else:
        result = await db.execute(
            select(Course).where(Course.owner_id == staff.id).order_by(Course.name)
        )
    return [CourseOut(id=c.id, name=c.name, owner_id=c.owner_id) for c in result.scalars().all()]


@router.post("/courses", response_model=CourseOut, status_code=201)
async def create_course(
    body: CourseCreateRequest,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> CourseOut:
    course = Course(id=str(uuid.uuid4()), name=body.name, owner_id=staff.id)
    db.add(course)
    await db.commit()
    return CourseOut(id=course.id, name=course.name, owner_id=course.owner_id)


@router.put("/courses/{course_id}", response_model=CourseOut)
async def update_course(
    course_id: str,
    body: CourseUpdateRequest,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> CourseOut:
    course = await db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    if staff.role != StaffRole.admin and course.owner_id != staff.id:
        raise HTTPException(status_code=403, detail="Forbidden")
    if body.name is not None:
        course.name = body.name
    await db.commit()
    return CourseOut(id=course.id, name=course.name, owner_id=course.owner_id)


@router.delete("/courses/{course_id}", status_code=204)
async def delete_course(
    course_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> None:
    course = await db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    if staff.role != StaffRole.admin and course.owner_id != staff.id:
        raise HTTPException(status_code=403, detail="Forbidden")
    await db.delete(course)
    await db.commit()


@router.post("/courses/{course_id}/enroll", status_code=201)
async def enroll_group(
    course_id: str,
    body: EnrollGroupRequest,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> dict:
    course = await db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    if staff.role != StaffRole.admin and course.owner_id != staff.id:
        raise HTTPException(status_code=403, detail="Forbidden")

    group = await db.get(Group, body.group_id)
    if group is None:
        raise HTTPException(status_code=404, detail="Group not found")

    # Check if already enrolled
    existing = await db.execute(
        select(CourseGroup).where(
            CourseGroup.course_id == course_id,
            CourseGroup.group_id == body.group_id,
        )
    )
    if existing.scalar_one_or_none() is not None:
        return {"ok": True, "message": "Already enrolled"}

    cg = CourseGroup(
        id=str(uuid.uuid4()),
        course_id=course_id,
        group_id=body.group_id,
    )
    db.add(cg)
    await db.commit()
    return {"ok": True}


@router.get("/courses/{course_id}/groups", response_model=list[GroupOut])
async def list_course_groups(
    course_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> list[GroupOut]:
    course = await db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    if staff.role != StaffRole.admin and course.owner_id != staff.id:
        raise HTTPException(status_code=403, detail="Forbidden")

    result = await db.execute(
        select(Group).join(CourseGroup, CourseGroup.group_id == Group.id).where(
            CourseGroup.course_id == course_id
        )
    )
    groups = result.scalars().all()
    return [GroupOut(id=g.id, code=g.code) for g in groups]


@router.delete("/courses/{course_id}/groups/{group_id}", status_code=204)
async def unenroll_group(
    course_id: str,
    group_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: AsyncSession = Depends(get_db),
) -> None:
    course = await db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    if staff.role != StaffRole.admin and course.owner_id != staff.id:
        raise HTTPException(status_code=403, detail="Forbidden")

    result = await db.execute(
        select(CourseGroup).where(
            CourseGroup.course_id == course_id,
            CourseGroup.group_id == group_id,
        )
    )
    cg = result.scalar_one_or_none()
    if cg is None:
        raise HTTPException(status_code=404, detail="Group not enrolled in course")
    await db.delete(cg)
    await db.commit()
