from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.auth import router as auth_router
from app.api.v1.health import router as health_router
from app.api.v1.niches import router as niches_router
from app.api.v1.routes.ai import router as ai_router
from app.api.v1.routes.agents import router as agents_router
from app.api.v1.routes.discovery import router as discovery_router
from app.api.v1.routes.media import router as media_router
from app.api.v1.routes.studio import router as studio_router
from app.api.v1.routes.video import router as video_router
from app.api.v1.workspaces import router as workspaces_router
from app.ai.exceptions import AIError
from app.config import settings
from app.errors import APIError


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.validate_runtime()
    try:
        from app.ai.services.agent_service import recover_stale_runs
        from app.ai.studio.studio_service import recover_stale_scripts
        from app.ai.video.service import recover_stale_video_renders
        from app.database import SessionLocal, init_sqlite_db

        init_sqlite_db()
        db = SessionLocal()
        try:
            recover_stale_runs(db)
            recover_stale_scripts(db)
            recover_stale_video_renders(db)
        finally:
            db.close()
    except Exception:
        pass
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    debug=settings.debug,
    lifespan=lifespan,
)

cors_origins = settings.cors_origin_list()
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials="*" not in cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(APIError)
async def api_error_handler(request, exc: APIError):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.error_code,
                "message": exc.message,
                "details": exc.details,
            }
        },
    )


@app.exception_handler(AIError)
async def ai_error_handler(request, exc: AIError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message, "details": exc.details}},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Request validation failed",
                "details": exc.errors(),
            }
        },
    )


app.include_router(health_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(workspaces_router, prefix="/api/v1")
app.include_router(niches_router, prefix="/api/v1")
app.include_router(ai_router, prefix="/api/v1")
app.include_router(agents_router, prefix="/api/v1")
app.include_router(discovery_router, prefix="/api/v1")
app.include_router(studio_router, prefix="/api/v1")
app.include_router(media_router, prefix="/api/v1")
app.include_router(video_router, prefix="/api/v1")
