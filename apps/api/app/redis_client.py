from redis import Redis

from app.config import settings

_client: Redis | None = None


def get_redis() -> Redis:
    """Shared sync Redis client for rate limiting and health checks.

    Redis is never used as the permanent application history.
    """
    global _client
    if _client is None:
        _client = Redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
    return _client
