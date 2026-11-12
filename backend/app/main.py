from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.student import router as student_router
from app.api.auth import router as auth_router
from app.api.tasks import router as tasks_router
from app.api.admin import router as admin_router
from app.api.assessments import router as assessments_router

app = FastAPI(title="Code Checker API")

app.include_router(health_router, prefix="/api")
app.include_router(student_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(tasks_router, prefix="/api")
app.include_router(admin_router, prefix="/api")
app.include_router(assessments_router, prefix="/api")
