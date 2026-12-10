from fastapi import HTTPException, Request

from app.config import settings
from app.errors import APIError
from app.redis_client import get_redis


def enforce_rate_limit(request: Request) -> None:
    """Per-client, per-endpoint sliding-window counter backed by Redis.

    Rate limiting is enabled by default in real deployments; unit tests can
    disable it explicitly with RATE_LIMIT_ENABLED=false.
    """
    if not settings.rate_limit_enabled:
        return
    client_ip = request.client.host if request.client else "unknown"
    key = f"creatoros:ratelimit:{request.url.path}:{client_ip}"
    try:
        redis = get_redis()
        pipe = redis.pipeline()
        pipe.incr(key)
        pipe.expire(key, settings.rate_limit_window_seconds, nx=True)
        count = pipe.execute()[0]
    except Exception as exc:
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
            headers={"Retry-After": str(settings.rate_limit_window_seconds)},
        )
