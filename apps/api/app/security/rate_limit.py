import time

from fastapi import HTTPException, Request

from app.config import settings
from app.errors import APIError
from app.redis_client import get_redis
from app.utils.jwt import decode_access_token


def _rate_limit_subject(request: Request) -> str:
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        if token:
            try:
                return f"user:{decode_access_token(token)}"
            except Exception:
                pass
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return f"ip:{forwarded}"
    return f"ip:{request.client.host if request.client else 'unknown'}"


def enforce_rate_limit(request: Request) -> None:
    """Per-identity, per-endpoint fixed-window counter backed by Redis.

    Rate limiting is enabled by default; unit tests can disable it with
    RATE_LIMIT_ENABLED=false. When RATE_LIMIT_FAIL_OPEN=true (lite/dev mode),
    a missing local Redis instance does not take down the API.
    """
    if not settings.rate_limit_enabled:
        return
    subject = _rate_limit_subject(request)
    window = max(1, settings.rate_limit_window_seconds)
    bucket = int(time.time() // window)
    key = f"creatoros:ratelimit:{request.url.path}:{subject}:{bucket}"
    try:
        redis = get_redis()
        pipe = redis.pipeline()
        pipe.incr(key)
        pipe.expire(key, window, nx=True)
        count = pipe.execute()[0]
    except Exception as exc:
        if settings.rate_limit_fail_open:
            return
        raise APIError(
            status_code=503,
            error_code="RATE_LIMITER_UNAVAILABLE",
            message="Rate limiter is unavailable",
            details={"reason": exc.__class__.__name__},
        ) from exc
    if count > settings.rate_limit_per_minute:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(window)},
        )
