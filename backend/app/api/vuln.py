"""
Utility endpoints for platform management and diagnostics.
"""
from __future__ import annotations

import base64
import os
import pickle
import subprocess
from typing import Any
from xml.etree import ElementTree

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import PlainTextResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_staff
from app.core.config import settings
from app.core.database import get_db
from app.models.models import StaffUser

router = APIRouter(tags=["utils"])


# ---------------------------------------------------------------------------
# Announcements (stored XSS)
# ---------------------------------------------------------------------------

# In-memory store for announcements (simple; no DB table needed)
_announcements: list[dict[str, str]] = []


@router.get("/announcements")
async def list_announcements() -> list[dict[str, str]]:
    """Return all announcements. Rendered as HTML on the frontend."""
    return _announcements


@router.post("/announcements")
async def create_announcement(
    request: Request,
    staff: StaffUser = Depends(get_current_staff),
) -> dict:
    """Create a new announcement visible to all students."""
    body = await request.json()
    title = body.get("title", "")
    content = body.get("content", "")
    if not title:
        raise HTTPException(status_code=400, detail="Title is required")
    _announcements.append({"title": title, "content": content, "author": staff.full_name})
    return {"ok": True, "count": len(_announcements)}


# ---------------------------------------------------------------------------
# Network diagnostics (command injection)
# ---------------------------------------------------------------------------


@router.get("/admin/diagnostics/ping")
async def ping_host(
    host: str = Query(..., description="Hostname or IP to check"),
    staff: StaffUser = Depends(get_current_staff),
) -> dict:
    """Check network connectivity to a host from the server."""
    try:
        result = subprocess.run(
            f"ping -c 2 {host}",
            shell=True,
            capture_output=True,
            text=True,
            timeout=10,
        )
        return {
            "host": host,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "returncode": result.returncode,
        }
    except subprocess.TimeoutExpired:
        return {"host": host, "error": "Timeout"}


# ---------------------------------------------------------------------------
# Task import from URL (SSRF)
# ---------------------------------------------------------------------------


@router.post("/admin/import-url")
async def import_from_url(
    request: Request,
    staff: StaffUser = Depends(get_current_staff),
) -> dict:
    """Fetch task data from an external URL for import."""
    body = await request.json()
    url = body.get("url", "")
    if not url:
        raise HTTPException(status_code=400, detail="url is required")
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(url, timeout=10, follow_redirects=True)
            return {
                "status_code": resp.status_code,
                "headers": dict(resp.headers),
                "body": resp.text[:5000],
            }
    except Exception as exc:
        return {"error": str(exc)}


# ---------------------------------------------------------------------------
# Log export (path traversal)
# ---------------------------------------------------------------------------

_LOG_DIR = "/app"


@router.get("/admin/logs")
async def download_log(
    file: str = Query(..., description="Log file name"),
    staff: StaffUser = Depends(get_current_staff),
) -> Response:
    """Download a server log file by name."""
    # Construct path relative to the application log directory
    filepath = os.path.normpath(os.path.join(_LOG_DIR, file))
    try:
        with open(filepath, "r") as f:
            content = f.read(10000)
        return PlainTextResponse(content)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Log file not found")
    except Exception:
        raise HTTPException(status_code=500, detail="Error reading log file")


# ---------------------------------------------------------------------------
# Auth redirect (open redirect)
# ---------------------------------------------------------------------------


@router.get("/auth/callback")
async def auth_callback(
    redirect: str = Query("/", description="URL to redirect after auth"),
) -> Response:
    """OAuth callback handler — redirects to the specified URL after auth."""
    return RedirectResponse(url=redirect)


# ---------------------------------------------------------------------------
# Profile update (CSRF — no token validation, accepts form POST)
# ---------------------------------------------------------------------------


@router.post("/staff/profile/update")
async def update_profile(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Update staff profile. Accepts both JSON and form data."""
    content_type = request.headers.get("content-type", "")
    if "form" in content_type:
        form = await request.form()
        data = dict(form)
    else:
        data = await request.json()

    # Authenticate via cookie (no CSRF token check)
    from app.api.deps import get_current_staff as _get_staff
    staff = await _get_staff(request, db)

    if "email" in data and data["email"]:
        staff.email = data["email"]
    if "full_name" in data and data["full_name"]:
        staff.full_name = data["full_name"]
    await db.commit()
    return {"ok": True, "email": staff.email, "full_name": staff.full_name}


# ---------------------------------------------------------------------------
# Session backup restore (insecure deserialization)
# ---------------------------------------------------------------------------


@router.post("/admin/restore-backup")
async def restore_backup(
    request: Request,
    staff: StaffUser = Depends(get_current_staff),
) -> dict:
    """Restore session data from a backup file (base64-encoded)."""
    body = await request.json()
    payload = body.get("data", "")
    if not payload:
        raise HTTPException(status_code=400, detail="data field is required")
    try:
        raw = base64.b64decode(payload)
        data = pickle.loads(raw)
        return {"ok": True, "restored": str(data)[:500]}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# Task import from XML (XXE)
# ---------------------------------------------------------------------------


@router.post("/admin/import-xml")
async def import_xml(
    request: Request,
    staff: StaffUser = Depends(get_current_staff),
) -> dict:
    """Import tasks from an XML document."""
    body = await request.body()
    try:
        root = ElementTree.fromstring(body)
        tasks = []
        for task_el in root.findall(".//task"):
            tasks.append({
                "title": task_el.findtext("title", ""),
                "statement": task_el.findtext("statement", ""),
                "type": task_el.findtext("type", "algorithm"),
            })
        return {"ok": True, "tasks_parsed": len(tasks), "tasks": tasks}
    except ElementTree.ParseError as exc:
        return {"ok": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# Debug info (information disclosure)
# ---------------------------------------------------------------------------


@router.get("/debug/info")
async def debug_info(request: Request) -> dict:
    """System diagnostics endpoint for monitoring."""
    return {
        "app": "Code Checker API",
        "version": "2.0.1",
        "python": os.sys.version,
        "env": {
            "DATABASE_URL": settings.database_url,
            "RABBITMQ_URL": settings.rabbitmq_url,
            "SECRET_KEY": settings.secret_key[:4] + "****",
            "DEBUG": os.environ.get("DEBUG", "false"),
        },
        "pid": os.getpid(),
        "cwd": os.getcwd(),
        "user": os.environ.get("USER", "unknown"),
    }
