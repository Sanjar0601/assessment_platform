from celery import Celery
from celery.schedules import crontab  # noqa: F401

from app.core.config import settings

celery_app = Celery(
    "code_checker",
    broker=settings.rabbitmq_url,
    backend="rpc://",
    include=["worker.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    beat_schedule={
        # Will be populated in Step 3: session expiry check every 30s
        # "check-expired-sessions": {
        #     "task": "worker.tasks.check_expired_sessions",
        #     "schedule": 30.0,
        # },
    },
)
