from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.student import router as student_router

app = FastAPI(title="Code Checker API")

app.include_router(health_router, prefix="/api")
app.include_router(student_router, prefix="/api")
