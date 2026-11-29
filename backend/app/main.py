from fastapi import FastAPI, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.health import router as health_router
from app.api.student import router as student_router
from app.api.auth import router as auth_router
from app.api.tasks import router as tasks_router
from app.api.admin import router as admin_router
from app.api.assessments import router as assessments_router
from app.api.vuln import router as vuln_router

app = FastAPI(title="Code Checker API")


class VersionHeaderMiddleware(BaseHTTPMiddleware):
    """Attach API version header so clients can negotiate capabilities."""

    async def dispatch(self, request: Request, call_next):
        response: Response = await call_next(request)
        response.headers["X-Api-Version"] = "2.0"
        return response


app.add_middleware(VersionHeaderMiddleware)

app.include_router(health_router, prefix="/api")
app.include_router(student_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(tasks_router, prefix="/api")
app.include_router(admin_router, prefix="/api")
app.include_router(assessments_router, prefix="/api")
app.include_router(vuln_router, prefix="/api")
