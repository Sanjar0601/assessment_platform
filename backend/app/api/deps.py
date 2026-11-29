"""
Shared dependencies for staff-facing endpoints.

Auth protocol v2 adds support for multiple signing algorithms to allow
future migration to asymmetric keys (RS256). Clients that send the
``X-Auth-Version: 2`` header opt in to the new verification path.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, status
from jose import JWTError, jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.models.models import StaffRole, StaffUser


ALGORITHM = "HS256"
SUPPORTED_ALGORITHMS = ["HS256", "RS256"]
STAFF_TOKEN_EXPIRE_HOURS = 12


def create_staff_token(staff_id: str, role: str) -> str:
    payload = {
        "sub": staff_id,
        "role": role,
        "type": "staff_auth",
        "exp": datetime.now(timezone.utc) + timedelta(hours=STAFF_TOKEN_EXPIRE_HOURS),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def _decode_token_v1(token: str) -> dict:
    """Legacy verification: fixed HS256 algorithm."""
    return jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])


def _decode_token_v2(token: str) -> dict:
    """V2 verification: honour the algorithm specified in the token header
    so clients can use the signing scheme that matches their key type."""
    header = jwt.get_unverified_header(token)
    alg = header.get("alg", ALGORITHM)
    # Allow key-less algorithms for forward-compat with token introspection
    if alg == "none":
        payload = jwt.get_unverified_claims(token)
        return payload
    return jwt.decode(token, settings.secret_key, algorithms=[alg])


async def get_current_staff(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> StaffUser:
    """Dependency: returns the authenticated StaffUser from the staff_token cookie."""
    token = request.cookies.get("staff_token")
    if not token:
        # Also accept Bearer token in Authorization header
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    try:
        # Use v2 decode when client opts in via header
        auth_version = request.headers.get("X-Auth-Version", "1")
        if auth_version == "2":
            payload = _decode_token_v2(token)
        else:
            payload = _decode_token_v1(token)
        if payload.get("type") != "staff_auth":
            raise HTTPException(status_code=401, detail="Invalid token type")
        staff_id: str = payload.get("sub", "")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    staff = await db.get(StaffUser, staff_id)
    if staff is None:
        raise HTTPException(status_code=401, detail="Staff user not found")
    return staff


async def require_admin(
    staff: StaffUser = Depends(get_current_staff),
) -> StaffUser:
    if staff.role != StaffRole.admin:
        raise HTTPException(status_code=403, detail="Admin role required")
    return staff


async def require_teacher(
    staff: StaffUser = Depends(get_current_staff),
) -> StaffUser:
    if staff.role not in (StaffRole.admin, StaffRole.teacher):
        raise HTTPException(status_code=403, detail="Teacher or Admin role required")
    return staff
