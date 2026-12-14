"""Celery tasks. Task bodies use application services, never ad-hoc DB writes."""

from celery.utils.log import get_task_logger

from app.config import settings
from app.workers.celery_app import celery_app

logger = get_task_logger(__name__)


@celery_app.task(
    bind=True,
    name="creatoros.generate_ideas",
    max_retries=2,
    default_retry_delay=2,
)
def generate_ideas_task(self, run_id: str, user_id: str) -> dict:
    """Execute one persisted idea-generation run (idempotent by run state)."""
    from app.ai.providers.factory import get_provider
    from app.ai.services import agent_service
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        result = agent_service.execute_run(db, run_id, get_provider)
        logger.info("agent run %s finished with status %s", run_id, result.status)
        return {
            "run_id": run_id,
            "status": result.status,
            "error_code": result.error_code,
        }
    except Exception as exc:  # transient infrastructure failures only
        logger.warning("agent run %s failed: %s", run_id, exc.__class__.__name__)
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=2 ** (self.request.retries + 1))
        agent_service.mark_failed_run(
            db, run_id, "WORKER_FAILURE", exc.__class__.__name__
        )
        raise
    finally:
        db.close()


@celery_app.task(name="creatoros.ping")
def ping_task() -> str:
    """Lightweight worker liveness probe."""
    return "pong"


@celery_app.task(
    bind=True,
    name="creatoros.research_topic",
    max_retries=2,
    default_retry_delay=2,
)
def research_topic_task(self, report_id: str, user_id: str) -> dict:
    """Execute one persisted research report (idempotent by report state)."""
    from app.ai.providers.factory import get_provider
    from app.ai.research.services import research_service
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        result = research_service.execute_report(db, report_id, user_id, get_provider)
        logger.info("research report %s finished with status %s", report_id, result["status"])
        return {
            "report_id": report_id,
            "status": result["status"],
            "error_code": result.get("error_code"),
        }
    except Exception as exc:  # transient infrastructure failures only
        logger.warning("research report %s failed: %s", report_id, exc.__class__.__name__)
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=2 ** (self.request.retries + 1))
        research_service.mark_failed_run(
            db, report_id, "WORKER_FAILURE", exc.__class__.__name__
        )
        raise
    finally:
        db.close()


@celery_app.task(
    bind=True,
    name="creatoros.studio_script",
    max_retries=2,
    default_retry_delay=2,
)
def studio_script_task(self, script_id: str, user_id: str) -> dict:
    """Execute one persisted Content Studio script generation run."""
    from app.ai.providers.factory import get_provider
    from app.ai.studio import studio_service
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        result = studio_service.execute_script(db, script_id, user_id, get_provider)
        logger.info("studio script %s finished with status %s", script_id, result["status"])
        return {
            "script_id": script_id,
            "status": result["status"],
            "error_code": result.get("error_code"),
        }
    except Exception as exc:
        logger.warning("studio script %s failed: %s", script_id, exc.__class__.__name__)
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=2 ** (self.request.retries + 1))
        studio_service.mark_failed_script(
            db, script_id, "WORKER_FAILURE", exc.__class__.__name__
        )
        raise
    finally:
        db.close()


@celery_app.task(
    bind=True,
    name="creatoros.media_generation",
    max_retries=2,
    default_retry_delay=2,
)
def media_generation_task(self, script_id: str, user_id: str) -> dict:
    """Execute one persisted media generation run for a script."""
    from app.ai.media import media_service
    from app.ai.providers.factory import get_provider
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        result = media_service.execute_media_generation(db, script_id, user_id, get_provider)
        logger.info("media generation %s complete: %d generated, %d errors", script_id, len(result.get("generated", [])), len(result.get("errors", [])))
        return {
            "script_id": script_id,
            "generated": len(result.get("generated", [])),
            "errors": len(result.get("errors", [])),
            "complete": result.get("complete", False),
        }
    except Exception as exc:
        logger.warning("media generation %s failed: %s", script_id, exc.__class__.__name__)
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=2 ** (self.request.retries + 1))
        raise
    finally:
        db.close()


@celery_app.task(
    bind=True,
    name="creatoros.video_render",
    max_retries=2,
    default_retry_delay=2,
    soft_time_limit=settings.video_render_timeout_seconds,
    time_limit=settings.video_render_timeout_seconds + 60,
)
def video_render_task(
    self, render_id: str, script_id: str, user_id: str, preset_name: str
) -> dict:
    """Execute one persisted video render job."""
    from app.ai.video import video_service
    from app.ai.video.renderer import FFmpegNotFoundError, RenderCancelledError
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        result = video_service.execute_render(db, render_id, user_id, preset_name=preset_name)
        logger.info(
            "video render %s finished with status %s", render_id, result["status"]
        )
        return {
            "render_id": render_id,
            "script_id": script_id,
            "status": result["status"],
            "error_code": result.get("error_code"),
        }
    except (FFmpegNotFoundError, RenderCancelledError) as exc:
        logger.warning("video render %s stopped (%s)", render_id, exc.code)
        raise
    except Exception as exc:
        logger.warning("video render %s failed: %s", render_id, exc.__class__.__name__)
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=2 ** (self.request.retries + 1))
        raise
    finally:
        db.close()

