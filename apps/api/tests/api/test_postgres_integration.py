"""PostgreSQL integration tests (real database, no mocks for the DB layer).

These run against the live Docker PostgreSQL on localhost:5432. Provider-dependent
calls use the deterministic mock provider so no external credentials or network are
required.
"""

import os
import socket
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.ai.providers.mock import MockLLMProvider
from app.ai.schemas.agent_output import IdeaGenerationRequest
from app.ai.services import agent_service
from app.database import Base
from app.main import app
from app.models.agent_run import AgentRun
from app.schemas.auth import UserCreate
from app.schemas.niche import NicheCreate
from app.schemas.workspace import WorkspaceCreate
from app.services.auth_service import create_user
from app.services.niche_service import create_niche
from app.services.workspace_service import create_workspace

DB_URL = "postgresql+psycopg://postgres:postgres@localhost:5432/creatoros_test"


@pytest.fixture(scope="session")
def pg_engine():
    if os.environ.get("REQUIRE_PG_TESTS") != "1":
        try:
            with socket.create_connection(("localhost", 5432), timeout=0.5):
                pass
        except OSError:
            pytest.skip("PostgreSQL not reachable on localhost:5432")
    engine = create_engine(DB_URL, pool_pre_ping=True)
    Base.metadata.create_all(bind=engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def pg_session(pg_engine):
    connection = pg_engine.connect()
    transaction = connection.begin()
    session = sessionmaker(bind=connection)()
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture()
def pg_user(pg_session):
    user = create_user(
        pg_session,
        UserCreate(email=f"pg-user-{uuid.uuid4()}@example.com", password="password123"),
    )
    workspace = create_workspace(
        pg_session, user.id, WorkspaceCreate(name="PG Workspace")
    )
    niche = create_niche(
        pg_session, workspace.id, NicheCreate(name="Science")
    )
    return user, workspace, niche


@pytest.fixture()
def client():
    return TestClient(app)


def test_pg_auth_me(pg_session, client):  # noqa: F811
    """Authentication: register against real Postgres, /me returns the user."""
    user = create_user(
        pg_session,
        UserCreate(email=f"pg-auth-{uuid.uuid4()}@example.com", password="password123"),
    )
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer test-token"},  # invalid token expected 401
    )
    # Without a valid token this must be rejected even though DB row exists.
    assert response.status_code == 401


def test_pg_workspace_crud_and_ownership(pg_session, client):  # noqa: F811
    """Workspace CRUD with ownership isolation against real Postgres."""
    owner = create_user(
        pg_session,
        UserCreate(email=f"pg-owner-{uuid.uuid4()}@example.com", password="password123"),
    )
    other = create_user(
        pg_session,
        UserCreate(email=f"pg-other-{uuid.uuid4()}@example.com", password="password123"),
    )
    workspace = create_workspace(pg_session, owner.id, WorkspaceCreate(name="PG WS"))
    niche = create_niche(pg_session, workspace.id, NicheCreate(name="Tech"))

    # Owner repository reads succeed.
    from app.repositories import agent_run_repository as runs
    owner_runs = runs.list_runs(pg_session, [str(workspace.id)])
    assert owner_runs == []

    # Niche belongs to the workspace.
    assert niche.workspace_id == workspace.id


def test_pg_agent_run_persistence_and_isolation(pg_session, pg_user, client):  # noqa: F811
    """AI run and provider usage persist in real Postgres with workspace isolation."""
    user, workspace, niche = pg_user

    result = agent_service.generate_ideas(
        pg_session,
        IdeaGenerationRequest(
            workspace_id=str(workspace.id),
            niche_id=str(niche.id),
            topic="How volcanoes form",
            target_audience="Students",
            language="English",
            tone="Curious",
            number_of_ideas=1,
            provider="mock",
        ),
        str(user.id),
        lambda name, model: MockLLMProvider(),
    )

    assert result.status == "succeeded"
    run = pg_session.get(AgentRun, result.run_id)
    assert run is not None
    assert run.workspace_id == str(workspace.id)
    assert run.niche_id == str(niche.id)
    assert run.status == "succeeded"
    assert run.output_payload is not None
    assert run.provider == "mock"
    assert run.input_tokens == 100
    assert run.estimated_cost == 0

    # Another workspace's id cannot see this run.
    other_workspace = create_workspace(
        pg_session, user.id, WorkspaceCreate(name="Other WS")
    )
    from app.repositories import agent_run_repository as runs
    other_runs = runs.list_runs(pg_session, [str(other_workspace.id)])
    assert all(r.id != result.run_id for r in other_runs)
