"""
Staff authentication endpoints.
"""
from __future__ import annotations

from typing import Any

import bcrypt
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import create_staff_token, get_current_staff
from app.core.database import get_db
from app.models.models import StaffUser
from app.schemas.staff import StaffLoginRequest, StaffLoginResponse

router = APIRouter(tags=["auth"])


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode(), hashed.encode())


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()


@router.post("/auth/staff", response_model=StaffLoginResponse)
async def staff_login(
    body: StaffLoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> Any:
    result = await db.execute(
        select(StaffUser).where(StaffUser.email == body.email)
    )
    staff = result.scalar_one_or_none()

    if staff is None or not verify_password(body.password, staff.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    token = create_staff_token(staff.id, staff.role)
    response.set_cookie(
        key="staff_token",
        value=token,
        httponly=True,
        samesite="lax",
    )
    return StaffLoginResponse(
        staff_id=staff.id,
        role=staff.role,
        full_name=staff.full_name,
    )


@router.get("/auth/staff/me")
async def staff_me(
    staff: StaffUser = Depends(get_current_staff),
) -> Any:
    return {
        "id": str(staff.id),
        "role": staff.role.value if hasattr(staff.role, "value") else staff.role,
        "full_name": staff.full_name,
    }
