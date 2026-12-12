"""Celery tasks. Task bodies use application services, never ad-hoc DB writes."""

from celery.utils.log import get_task_logger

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

