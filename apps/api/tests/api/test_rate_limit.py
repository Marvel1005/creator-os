"""Rate limiting tests (Redis-backed sliding window, no paid APIs)."""

from types import SimpleNamespace
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.providers.base import ProviderAvailability
from app.config import settings
from app.database import get_db
from app.main import app


class FakeRedis:
    """Minimal fake implementing the pipeline.incr/expire surface used by the limiter."""

    def __init__(self):
        self.store = {}

    def pipeline(self):
        return _FakePipeline(self.store)


class _FakePipeline:
    def __init__(self, store):
        self.store = store

    def incr(self, key):
        self.store[key] = self.store.get(key, 0) + 1
        return self

    def expire(self, key, seconds, nx=True):
        return self

    def execute(self):
        last_key = list(self.store.keys())[-1] if self.store else None
        return [self.store.get(last_key, 0)] if last_key is not None else [0]


@pytest.fixture()
def rate_limited_client(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_per_minute", 2)
    monkeypatch.setattr(settings, "rate_limit_window_seconds", 60)
    fake_redis = FakeRedis()
    monkeypatch.setattr("app.security.rate_limit.get_redis", lambda: fake_redis)
    monkeypatch.setattr(
        "app.security.rate_limit.time",
        SimpleNamespace(time=lambda: 1_700_000_000.0),
    )
    monkeypatch.setattr(
        "app.ai.providers.ollama.OllamaProvider.check_availability",
        lambda self: ProviderAvailability(
            configured=True,
            connected=False,
            models=[],
            detail="mocked offline",
        ),
    )

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    from app import models  # noqa: F401
    models.Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()

    def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        session.close()
        engine.dispose()


def test_rate_limit_blocks_after_threshold(rate_limited_client):
    email = f"ratelimit-{uuid.uuid4()}@example.com"
    reg = rate_limited_client.post(
        "/api/v1/auth/register", json={"email": email, "password": "password123"}
    )
    assert reg.status_code == 201, reg.text
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # First two requests succeed.
    for _ in range(2):
        response = rate_limited_client.get("/api/v1/ai/providers", headers=headers)
        assert response.status_code == 200, response.text

    # Third request is rate limited.
    response = rate_limited_client.get("/api/v1/ai/providers", headers=headers)
    assert response.status_code == 429, response.text
    assert "Rate limit exceeded" in response.json()["detail"]
