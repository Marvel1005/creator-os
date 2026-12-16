"""Lightweight task dispatcher supporting zero-Redis local execution and Celery."""

from concurrent.futures import ThreadPoolExecutor
import uuid

from app.config import settings

_local_executor: ThreadPoolExecutor | None = None


def _get_local_executor(max_workers: int) -> ThreadPoolExecutor:
    global _local_executor
    if _local_executor is None:
        _local_executor = ThreadPoolExecutor(
            max_workers=max(1, max_workers),
            thread_name_prefix="creatoros-local-worker",
        )
    return _local_executor


def _run_local(run_id: str) -> None:
    from app.ai.providers.factory import get_provider
    from app.ai.services import agent_service
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        agent_service.execute_run(db, run_id, get_provider)
    except Exception as exc:
        agent_service.mark_failed_run(db, run_id, "WORKER_FAILURE", exc.__class__.__name__)
    finally:
        db.close()


def _run_local_research(report_id: str, user_id: str) -> None:
    from app.ai.providers.factory import get_provider
    from app.ai.research.services import research_service
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        research_service.execute_report(db, report_id, user_id, get_provider)
    except Exception as exc:
        research_service.mark_failed_run(db, report_id, "WORKER_FAILURE", exc.__class__.__name__)
    finally:
        db.close()


def dispatch_idea_generation(run_id: str, user_id: str, cfg=settings) -> str:
    """Dispatch background idea generation via local thread pool or Celery."""
    backend = (cfg.task_backend or "local").lower()
    if backend == "celery":
        from app.workers.tasks import generate_ideas_task

        task_id = str(uuid.uuid4())
        generate_ideas_task.apply_async(args=[run_id, user_id], task_id=task_id)
        return task_id

    task_id = str(uuid.uuid4())
    _get_local_executor(cfg.local_worker_threads).submit(_run_local, run_id)
    return task_id


def _run_local_studio_script(script_id: str, user_id: str) -> None:
    from app.ai.providers.factory import get_provider
    from app.ai.studio import studio_service
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        studio_service.execute_script(db, script_id, user_id, get_provider)
    except Exception as exc:
        studio_service.mark_failed_script(db, script_id, "WORKER_FAILURE", exc.__class__.__name__)
    finally:
        db.close()


def dispatch_research_report(report_id: str, user_id: str, cfg=settings) -> str:
    """Dispatch background research report execution via local thread pool or Celery."""
    backend = (cfg.task_backend or "local").lower()
    if backend == "celery":
        from app.workers.tasks import research_topic_task

        task_id = str(uuid.uuid4())
        research_topic_task.apply_async(args=[report_id, user_id], task_id=task_id)
        return task_id

    task_id = str(uuid.uuid4())
    _get_local_executor(cfg.local_worker_threads).submit(_run_local_research, report_id, user_id)
    return task_id


def dispatch_studio_script(script_id: str, user_id: str, cfg=settings) -> str:
    """Dispatch background Content Studio script generation via local thread pool or Celery."""
    backend = (cfg.task_backend or "local").lower()
    if backend == "celery":
        from app.workers.tasks import studio_script_task

        task_id = str(uuid.uuid4())
        studio_script_task.apply_async(args=[script_id, user_id], task_id=task_id)
        return task_id

    task_id = str(uuid.uuid4())
    _get_local_executor(cfg.local_worker_threads).submit(
        _run_local_studio_script, script_id, user_id
    )
    return task_id


def _run_local_media_generation(script_id: str, user_id: str) -> None:
    from app.ai.media import media_service
    from app.ai.providers.factory import get_provider
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        media_service.execute_media_generation(db, script_id, user_id, get_provider)
    except Exception as exc:
        # Worker boundary: record failure on a best-effort basis. Individual
        # asset failures are already tracked inside execute_media_generation.
        raise
    finally:
        db.close()


def dispatch_media_generation(script_id: str, user_id: str, cfg=settings) -> str:
    """Dispatch background media generation for a script via local thread pool or Celery."""
    backend = (cfg.task_backend or "local").lower()
    if backend == "celery":
        from app.workers.tasks import media_generation_task

        task_id = str(uuid.uuid4())
        media_generation_task.apply_async(args=[script_id, user_id], task_id=task_id)
        return task_id

    task_id = str(uuid.uuid4())
    _get_local_executor(cfg.local_worker_threads).submit(
        _run_local_media_generation, script_id, user_id
    )
    return task_id


def _run_local_video_render(render_id: str, script_id: str, user_id: str, preset_name: str) -> None:
    from app.ai.video import video_service
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        video_service.execute_render(db, render_id, user_id, preset_name=preset_name)
    except Exception:
        # Worker boundary: failures are recorded inside execute_render.
        raise
    finally:
        db.close()


def dispatch_video_render(
    render_id: str, script_id: str, user_id: str, preset_name: str, cfg=settings
) -> str:
    """Dispatch background video rendering via local thread pool or Celery."""
    backend = (cfg.task_backend or "local").lower()
    if backend == "celery":
        from app.workers.tasks import video_render_task

        task_id = str(uuid.uuid4())
        video_render_task.apply_async(
            args=[render_id, script_id, user_id, preset_name], task_id=task_id
        )
        return task_id

    task_id = str(uuid.uuid4())
    _get_local_executor(cfg.local_worker_threads).submit(
        _run_local_video_render, render_id, script_id, user_id, preset_name
    )
    return task_id


def _run_local_animation_render(render_id: str, script_id: str, user_id: str, preset_name: str) -> None:
    from app.ai.video import animation as animation_service
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        animation_service.execute_animation_render(db, render_id, user_id, preset_name=preset_name)
    except Exception:
        raise
    finally:
        db.close()


def dispatch_animation_render(
    render_id: str, script_id: str, user_id: str, preset_name: str, cfg=settings
) -> str:
    """Dispatch background animation rendering via local thread pool or Celery."""
    backend = (cfg.task_backend or "local").lower()
    if backend == "celery":
        # Celery task would need to be added to workers/tasks.py for full Celery support.
        # For now, fall back to local execution.
        pass

    task_id = str(uuid.uuid4())
    _get_local_executor(cfg.local_worker_threads).submit(
        _run_local_animation_render, render_id, script_id, user_id, preset_name
    )
    return task_id
