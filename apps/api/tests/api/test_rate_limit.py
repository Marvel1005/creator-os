"""Rate limiting tests (Redis-backed fixed-window counter, no paid APIs)."""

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
    monkeypatch.setattr(settings, "trusted_proxies", "")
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

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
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


def test_x_forwarded_for_not_trusted_by_default(rate_limited_client):
    """Forged X-Forwarded-For must not evade rate limiting when no proxies are trusted.

    All requests share the direct client IP bucket regardless of the forged header.
    """
    email = f"spoof-{uuid.uuid4()}@example.com"
    reg = rate_limited_client.post(
        "/api/v1/auth/register", json={"email": email, "password": "password123"}
    )
    assert reg.status_code == 201, reg.text
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    # Two requests with distinct forged IPs still hit the same direct-IP bucket.
    for _ in range(2):
        response = rate_limited_client.get(
            "/api/v1/ai/providers",
            headers={**headers, "X-Forwarded-For": "9.9.9.9"},
        )
        assert response.status_code == 200, response.text
    # Third request (still forged) exceeds the per-minute limit.
    response = rate_limited_client.get(
        "/api/v1/ai/providers", headers={**headers, "X-Forwarded-For": "8.8.8.8"}
    )
    assert response.status_code == 429, response.text
    assert "Rate limit exceeded" in response.json()["detail"]


def test_x_forwarded_for_trusted_when_proxy_configured():
    """When the direct client is a trusted proxy, X-Forwarded-For is honored."""
    monkeypatch = pytest.MonkeyPatch()
    try:
        monkeypatch.setattr(settings, "rate_limit_enabled", True)
        monkeypatch.setattr(settings, "rate_limit_per_minute", 2)
        monkeypatch.setattr(settings, "rate_limit_window_seconds", 60)
        monkeypatch.setattr(settings, "trusted_proxies", "testclient")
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
        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        from app import models  # noqa: F401

        models.Base.metadata.create_all(bind=engine)
        TestingSessionLocal = sessionmaker(
            autocommit=False, autoflush=False, bind=engine
        )
        session = TestingSessionLocal()

        def override_get_db():
            yield session

        app.dependency_overrides[get_db] = override_get_db
        try:
            client = TestClient(app)
            # Register a user so /ai/providers requires a valid bearer token.
            reg = client.post(
                "/api/v1/auth/register",
                json={"email": "trusted@example.com", "password": "password123"},
            )
            assert reg.status_code == 201, reg.text
            headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
            # Two requests sharing one forged X-Forwarded-For IP fill the bucket.
            for _ in range(2):
                response = client.get(
                    "/api/v1/ai/providers",
                    headers={**headers, "X-Forwarded-For": "10.0.0.5"},
                )
                assert response.status_code == 200, response.text
            # Third request with the same forged IP is rate limited.
            response = client.get(
                "/api/v1/ai/providers",
                headers={**headers, "X-Forwarded-For": "10.0.0.5"},
            )
            assert response.status_code == 429, response.text
            assert "Rate limit exceeded" in response.json()["detail"]
        finally:
            app.dependency_overrides.clear()
            session.close()
            engine.dispose()
    finally:
        monkeypatch.undo()


def test_login_rate_limited(client):
    """Login is rate limited to protect against brute-force password guessing."""
    monkeypatch = pytest.MonkeyPatch()
    try:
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
        try:
            # First two failed logins succeed (return 401, not rate limited).
            for _ in range(2):
                response = client.post(
                    "/api/v1/auth/login",
                    json={"email": "user@example.com", "password": "wrong"},
                )
                assert response.status_code == 401, response.text
            # Third login attempt is rate limited.
            response = client.post(
                "/api/v1/auth/login",
                json={"email": "user@example.com", "password": "wrong"},
            )
            assert response.status_code == 429, response.text
            assert "Rate limit exceeded" in response.json()["detail"]
        finally:
            monkeypatch.undo()
    finally:
        monkeypatch.undo()
