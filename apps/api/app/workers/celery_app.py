"""Celery application for CreatorOS background work.

Redis is a broker and short-lived result cache only. PostgreSQL (via SQLAlchemy)
remains the permanent source of truth for agent runs and usage.
"""

from celery import Celery

from app.config import settings

celery_app = Celery(
    "creatoros",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    imports=["app.workers.tasks"],
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,  # requires idempotent tasks (guarded by agent_runs state)
    worker_prefetch_multiplier=1,
    worker_soft_shutdown_timeout=30,
    task_time_limit=settings.worker_task_time_limit,
    task_soft_time_limit=settings.worker_soft_time_limit,
    broker_transport_options={
        "global_keyprefix": "creatoros:",
        "visibility_timeout": 3600,
    },
    result_backend_transport_options={"global_keyprefix": "creatoros:"},
    result_expires=86400,
    task_routes={
        "creatoros.generate_ideas": {"queue": "ai"},
        "creatoros.research_topic": {"queue": "ai"},
        "creatoros.studio_script": {"queue": "ai"},
        "creatoros.media_generation": {"queue": "media"},
        "creatoros.video_render": {"queue": "video"},
    },
)
