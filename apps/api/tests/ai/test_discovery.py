"""Discovery service tests."""

import uuid

import pytest

from app.ai.exceptions import InvalidInputError
from app.ai.providers.mock import MockLLMProvider
from app.ai.research.providers.mock import MockResearchProvider
from app.ai.research.schemas.agent_output import TopicDiscoveryRequest
from app.ai.research.services import discovery_service
from app.errors import NotFoundError
from app.models.discovery import DiscoveredTopic
from app.schemas.auth import UserCreate
from app.schemas.niche import NicheCreate
from app.schemas.workspace import WorkspaceCreate
from app.services.auth_service import create_user
from app.services.niche_service import create_niche
from app.services.workspace_service import create_workspace


def _setup(db):
    user = create_user(
        db, UserCreate(email=f"user-{uuid.uuid4()}@example.com", password="password123")
    )
    workspace = create_workspace(db, user.id, WorkspaceCreate(name="Discovery WS"))
    niche = create_niche(db, workspace.id, NicheCreate(name="Technology"))
    return user, workspace, niche


def _request(workspace, niche, **overrides) -> TopicDiscoveryRequest:
    data = {
        "workspace_id": str(workspace.id),
        "niche_id": str(niche.id),
        "keywords": ["AI", "automation"],
        "target_audience": "Developers",
        "language": "English",
        "tone": "Informative",
        "number_of_topics": 3,
    }
    data.update(overrides)
    return TopicDiscoveryRequest(**data)


def test_discovery_success_persists_topics(db):
    user, workspace, niche = _setup(db)
    result = discovery_service.discover_topics(
        db, _request(workspace, niche), str(user.id),
        lambda name, model: MockLLMProvider(),
    )
    assert "topics" in result
    assert len(result["topics"]) == 3
    topics = db.query(DiscoveredTopic).filter(
        DiscoveredTopic.workspace_id == str(workspace.id)
    ).all()
    assert len(topics) == 3
    for t in topics:
        assert t.topic_status == "saved"
        assert t.research_status == "pending"


def test_discovery_missing_niche_and_workspace(db):
    user, workspace, niche = _setup(db)
    with pytest.raises(InvalidInputError):
        discovery_service.discover_topics(
            db,
            _request(workspace, niche, niche_id=str(uuid.uuid4())),
            str(user.id),
            lambda name, model: MockLLMProvider(),
        )
    with pytest.raises(InvalidInputError):
        discovery_service.discover_topics(
            db,
            _request(workspace, niche, workspace_id=str(uuid.uuid4())),
            str(user.id),
            lambda name, model: MockLLMProvider(),
        )


def test_discovery_idempotency(db):
    user, workspace, niche = _setup(db)
    req = _request(workspace, niche)
    first = discovery_service.discover_topics(
        db, req, str(user.id), lambda name, model: MockLLMProvider()
    )
    second = discovery_service.discover_topics(
        db, req, str(user.id), lambda name, model: MockLLMProvider()
    )
    assert len(second["topics"]) == 1
    assert second["topics"][0]["id"] in [t["id"] for t in first["topics"]]
    count = db.query(DiscoveredTopic).filter(
        DiscoveredTopic.workspace_id == str(workspace.id)
    ).count()
    assert count == len(first["topics"])


def test_list_topics_ownership_isolation(db):
    user, workspace, niche = _setup(db)
    other_user = create_user(
        db, UserCreate(email=f"other-{uuid.uuid4()}@example.com", password="password123")
    )
    other_workspace = create_workspace(
        db, other_user.id, WorkspaceCreate(name="Other WS")
    )
    discovery_service.discover_topics(
        db, _request(workspace, niche), str(user.id),
        lambda name, model: MockLLMProvider(),
    )
    other_niche = create_niche(
        db, other_workspace.id, NicheCreate(name="Other Niche")
    )
    discovery_service.discover_topics(
        db, _request(other_workspace, other_niche), str(other_user.id),
        lambda name, model: MockLLMProvider(),
    )
    user_topics = discovery_service.list_topics(db, [str(workspace.id)])
    other_topics = discovery_service.list_topics(db, [str(other_workspace.id)])
    assert all(t["workspace_id"] == str(workspace.id) for t in user_topics)
    assert all(t["workspace_id"] == str(other_workspace.id) for t in other_topics)


def test_get_topic_unauthorized(db):
    user, workspace, niche = _setup(db)
    result = discovery_service.discover_topics(
        db, _request(workspace, niche), str(user.id),
        lambda name, model: MockLLMProvider(),
    )
    topic_id = result["topics"][0]["id"]
    other_user = create_user(
        db, UserCreate(email=f"other2-{uuid.uuid4()}@example.com", password="password123")
    )
    topic = discovery_service.get_topic(db, topic_id, str(other_user.id))
    assert topic is None


def test_update_topic_status(db):
    user, workspace, niche = _setup(db)
    result = discovery_service.discover_topics(
        db, _request(workspace, niche), str(user.id),
        lambda name, model: MockLLMProvider(),
    )
    topic_id = result["topics"][0]["id"]
    updated = discovery_service.update_topic_status(
        db, topic_id, str(user.id), "approved"
    )
    assert updated["topic_status"] == "approved"
    topic = db.query(DiscoveredTopic).filter(DiscoveredTopic.id == topic_id).one()
    assert topic.topic_status == "approved"


def test_update_topic_status_unauthorized(db):
    user, workspace, niche = _setup(db)
    result = discovery_service.discover_topics(
        db, _request(workspace, niche), str(user.id),
        lambda name, model: MockLLMProvider(),
    )
    topic_id = result["topics"][0]["id"]
    other_user = create_user(
        db, UserCreate(email=f"other3-{uuid.uuid4()}@example.com", password="password123")
    )
    from app.errors import NotFoundError
    with pytest.raises(NotFoundError):
        discovery_service.update_topic_status(
            db, topic_id, str(other_user.id), "approved"
        )


def test_discovery_strips_fences_and_enforces_budget(db):
    import json
    from app.ai.exceptions import BudgetExceededError

    user, workspace, niche = _setup(db)
    payload = json.dumps({
        "topics": [{
            "title": "Fenced Topic Idea",
            "description": "A valid fenced description over ten chars.",
            "content_angle": "Practical guide",
            "why_relevant": "Fits niche",
        }]
    })
    fenced = discovery_service.discover_topics(
        db,
        _request(workspace, niche, keywords=["fenced"], number_of_topics=1),
        str(user.id),
        lambda name, model: MockLLMProvider(content=f"```json\n{payload}\n```"),
    )
    assert fenced["topics"][0]["title"] == "Fenced Topic Idea"

    paid_llm = MockLLMProvider()
    paid_llm.capabilities.paid = True
    with pytest.raises(BudgetExceededError):
        discovery_service.discover_topics(
            db,
            _request(workspace, niche, keywords=["paid"]),
            str(user.id),
            lambda name, model: paid_llm,
        )


def test_exact_topic_count_correction_and_failure(db):
    import json
    from app.ai.exceptions import StructuredOutputError

    user, workspace, niche = _setup(db)
    one_topic = json.dumps({
        "topics": [{
            "title": "Only One Topic",
            "description": "Description with more than ten characters.",
            "content_angle": "Deep dive",
            "why_relevant": "Fits niche",
        }]
    })
    two_topics = json.dumps({
        "topics": [
            {
                "title": "First Topic",
                "description": "First description over ten characters.",
                "content_angle": "Angle 1",
                "why_relevant": "Relevant 1",
            },
            {
                "title": "Second Topic",
                "description": "Second description over ten characters.",
                "content_angle": "Angle 2",
                "why_relevant": "Relevant 2",
            },
        ]
    })
    seen = []

    class _CapturingMock(MockLLMProvider):
        def generate(self, messages, config):
            seen.append("\n".join(m.content for m in messages))
            return super().generate(messages, config)

    res = discovery_service.discover_topics(
        db,
        _request(workspace, niche, keywords=["exact-ok"], number_of_topics=2),
        str(user.id),
        lambda name, model: _CapturingMock(responses=[one_topic, two_topics], input_tokens=40, output_tokens=20),
    )
    assert len(res["topics"]) == 2
    assert len(seen) == 2
    assert "Expected exactly 2 topics, got 1" in seen[1]
    assert res["input_tokens"] == 80 and res["output_tokens"] == 40 and res["total_tokens"] == 120

    with pytest.raises(StructuredOutputError, match="Expected exactly 2 topics, got 1"):
        discovery_service.discover_topics(
            db,
            _request(workspace, niche, keywords=["exact-fail"], number_of_topics=2),
            str(user.id),
            lambda name, model: MockLLMProvider(responses=[one_topic, one_topic]),
        )
    # Must not persist partial topics on failed exact-count discovery
    assert (
        db.query(DiscoveredTopic)
        .filter(DiscoveredTopic.workspace_id == str(workspace.id), DiscoveredTopic.title == "Only One Topic")
        .count()
        == 0
    )
