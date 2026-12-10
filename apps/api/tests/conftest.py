import pytest
from fastapi.testclient import TestClient

from app.ai.providers.factory import get_provider_factory
from app.ai.providers.mock import MockLLMProvider
from app.config import settings
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app import models  # noqa: F401  (register models on Base.metadata)


SQLALCHEMY_DATABASE_URL = "sqlite://"


@pytest.fixture()
def db():
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    Base.metadata.create_all(bind=engine)
    connection = engine.connect()
    transaction = connection.begin()
    session = TestingSessionLocal(bind=connection)

    def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db
    yield session
    app.dependency_overrides.clear()
    transaction.rollback()
    session.close()
    connection.close()


@pytest.fixture()
def client(db) -> TestClient:
    return TestClient(app)


@pytest.fixture(autouse=True)
def disable_rate_limit(monkeypatch):
    """Unit tests exercise rate limiting separately with a controlled Redis client."""
    monkeypatch.setattr(settings, "rate_limit_enabled", False)


@pytest.fixture()
def mock_factory():
    """Explicit test-only provider injection; never used in production."""
    holder = {"provider": MockLLMProvider()}

    def factory(name=None, model=None):
        return holder["provider"]

    app.dependency_overrides[get_provider_factory] = lambda: factory
    yield holder
    app.dependency_overrides.pop(get_provider_factory, None)
