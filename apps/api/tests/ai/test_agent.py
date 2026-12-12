import uuid

import pytest

from app.ai.exceptions import InvalidInputError, ProviderUnavailableError
from app.ai.providers.mock import MockLLMProvider
from app.ai.schemas.agent_output import IdeaGenerationRequest
from app.ai.schemas.content_idea import IdeaGenerationResult
from app.ai.services import agent_service
from app.models.agent_run import AgentRun
from app.models.provider_usage import ProviderUsage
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
    workspace = create_workspace(db, user.id, WorkspaceCreate(name="Workspace"))
    niche = create_niche(db, workspace.id, NicheCreate(name="Technology"))
    return user, workspace, niche


def _request(workspace, niche, **overrides) -> IdeaGenerationRequest:
    data = {
        "workspace_id": str(workspace.id),
        "niche_id": str(niche.id),
        "topic": "AI tools for educators",
        "target_audience": "Teachers",
        "language": "English",
        "tone": "Practical",
        "number_of_ideas": 2,
    }
    data.update(overrides)
    return IdeaGenerationRequest(**data)


def test_successful_idea_generation_persists_run_and_usage(db):
    user, workspace, niche = _setup(db)
    result = agent_service.generate_ideas(
        db, _request(workspace, niche), str(user.id), lambda name, model: MockLLMProvider()
    )
    assert result.status == "succeeded"
    parsed = IdeaGenerationResult.model_validate(result.output)
    assert len(parsed.ideas) == 2
    run = db.query(AgentRun).filter(AgentRun.id == result.run_id).one()
    assert run.status == "succeeded"
    assert run.input_tokens == 100 and run.output_tokens == 50
    usage = db.query(ProviderUsage).filter(ProviderUsage.agent_run_id == run.id).all()
    assert len(usage) == 1 and usage[0].provider == "mock"


def test_invalid_structured_output_is_bounded_and_persisted(db):
    user, workspace, niche = _setup(db)
    result = agent_service.generate_ideas(
        db,
        _request(workspace, niche),
        str(user.id),
        lambda name, model: MockLLMProvider(malformed=True),
    )
    assert result.status == "failed"
    assert result.error_code == "STRUCTURED_OUTPUT_ERROR"
    run = db.query(AgentRun).filter(AgentRun.id == result.run_id).one()
    assert run.status == "failed" and run.output_payload is None


def test_missing_niche_and_invalid_workspace(db):
    user, workspace, niche = _setup(db)
    with pytest.raises(InvalidInputError):
        agent_service.generate_ideas(
            db,
            _request(workspace, niche, niche_id=str(uuid.uuid4())),
            str(user.id),
            lambda name, model: MockLLMProvider(),
        )
    with pytest.raises(InvalidInputError):
        agent_service.generate_ideas(
            db,
            _request(workspace, niche, workspace_id=str(uuid.uuid4())),
            str(user.id),
            lambda name, model: MockLLMProvider(),
        )


def test_provider_failure_is_persisted(db):
    user, workspace, niche = _setup(db)

    def unavailable(name, model):
        raise ProviderUnavailableError("Provider is offline")

    result = agent_service.generate_ideas(db, _request(workspace, niche), str(user.id), unavailable)
    assert result.status == "failed" and result.error_code == "PROVIDER_UNAVAILABLE"
    assert db.query(AgentRun).filter(AgentRun.id == result.run_id).one().status == "failed"


def test_retry_of_failed_run_is_bounded_and_successful(db):
    user, workspace, niche = _setup(db)
    failed = agent_service.generate_ideas(
        db,
        _request(workspace, niche),
        str(user.id),
        lambda name, model: MockLLMProvider(malformed=True),
    )
    assert failed.status == "failed"
    retried = agent_service.retry_run(
        db, failed.run_id, str(user.id), lambda name, model: MockLLMProvider()
    )
    assert retried.status == "succeeded"
    retry_row = db.query(AgentRun).filter(AgentRun.id == retried.run_id).one()
    assert retry_row.attempt == 2 and retry_row.retry_of_id == failed.run_id
    with pytest.raises(InvalidInputError):
        agent_service.retry_run(
            db, retried.run_id, str(user.id), lambda name, model: MockLLMProvider()
        )


def test_code_fences_stripped_and_correction_preserves_context_and_accumulates_tokens(db):
    import json
    from app.ai.providers.mock import _default_for_schema

    user, workspace, niche = _setup(db)
    schema_two = IdeaGenerationResult.model_json_schema()
    schema_two["properties"]["ideas"]["minItems"] = 2
    schema_two["properties"]["ideas"]["maxItems"] = 2
    valid_json = json.dumps(_default_for_schema(schema_two))

    # 1. Markdown fences should succeed on first attempt without correction
    fenced_provider = MockLLMProvider(
        content=f"```json\n{valid_json}\n```",
        input_tokens=40,
        output_tokens=20,
    )
    fenced_res = agent_service.generate_ideas(
        db, _request(workspace, niche), str(user.id), lambda name, model: fenced_provider
    )
    assert fenced_res.status == "succeeded"
    assert fenced_res.input_tokens == 40

    # 2. Correction prompt must receive original topic & tokens must accumulate across both calls
    seen_prompts = []

    class _CapturingMock(MockLLMProvider):
        def generate(self, messages, config):
            seen_prompts.append("\n".join(m.content for m in messages))
            return super().generate(messages, config)

    correcting = _CapturingMock(
        responses=["{invalid json", valid_json],
        input_tokens=50,
        output_tokens=25,
    )
    corr_res = agent_service.generate_ideas(
        db,
        _request(workspace, niche, topic="Quantum batteries"),
        str(user.id),
        lambda name, model: correcting,
    )
    assert corr_res.status == "succeeded"
    assert len(seen_prompts) == 2
    assert "Quantum batteries" in seen_prompts[1]
    assert corr_res.input_tokens == 100
    assert corr_res.output_tokens == 50
    assert corr_res.total_tokens == 150


def test_free_fallback_and_daily_quota_limit(db):
    from app.ai.exceptions import ProviderRateLimitError
    from app.config import settings

    user, workspace, niche = _setup(db)

    class _RateLimitedMock(MockLLMProvider):
        name = "groq"

        def generate(self, messages, config):
            raise ProviderRateLimitError("429 limit")

    class _FreeFallbackMock(MockLLMProvider):
        name = "openrouter"

    cfg = settings.model_copy(
        update={
            "llm_provider": "groq",
            "llm_fallback_providers": "openrouter",
            "free_tier_daily_run_limit": 2,
        }
    )

    def factory(name, model):
        if name == "openrouter":
            return _FreeFallbackMock(model="meta-llama/llama-3.3-70b-instruct:free")
        return _RateLimitedMock(model="llama-3.1-8b-instant")

    res = agent_service.generate_ideas(
        db, _request(workspace, niche, provider="groq"), str(user.id), factory, cfg=cfg
    )
    assert res.status == "succeeded"
    assert res.provider == "openrouter"

    # Second run allowed (count becomes 2), third blocked by daily limit
    agent_service.generate_ideas(
        db, _request(workspace, niche, provider="groq"), str(user.id), factory, cfg=cfg
    )
    with pytest.raises(ProviderRateLimitError):
        agent_service.generate_ideas(
            db, _request(workspace, niche, provider="groq"), str(user.id), factory, cfg=cfg
        )


def test_exact_idea_count_correction_and_failure(db):
    import json
    from app.ai.providers.mock import _default_for_schema

    user, workspace, niche = _setup(db)
    one_idea = _default_for_schema(IdeaGenerationResult.model_json_schema())
    schema_two = IdeaGenerationResult.model_json_schema()
    schema_two["properties"]["ideas"]["minItems"] = 2
    schema_two["properties"]["ideas"]["maxItems"] = 2
    two_ideas = _default_for_schema(schema_two)

    seen_prompts = []

    class _CapturingMock(MockLLMProvider):
        def generate(self, messages, config):
            seen_prompts.append("\n".join(m.content for m in messages))
            return super().generate(messages, config)

    # 1 idea returned when 2 requested -> triggers bounded correction -> succeeds with accumulated tokens
    correcting = _CapturingMock(
        responses=[json.dumps(one_idea), json.dumps(two_ideas)],
        input_tokens=45,
        output_tokens=20,
    )
    ok_res = agent_service.generate_ideas(
        db,
        _request(workspace, niche, topic="Exact Count Success", number_of_ideas=2),
        str(user.id),
        lambda name, model: correcting,
    )
    assert ok_res.status == "succeeded"
    assert len(ok_res.output["ideas"]) == 2
    assert len(seen_prompts) == 2
    assert "Expected exactly 2 ideas, got 1" in seen_prompts[1]
    assert ok_res.input_tokens == 90 and ok_res.output_tokens == 40 and ok_res.total_tokens == 130

    # Still returns 1 idea after bounded correction -> fails clearly, never succeeds incomplete
    failing = MockLLMProvider(
        responses=[json.dumps(one_idea), json.dumps(one_idea)],
        input_tokens=30,
        output_tokens=15,
    )
    fail_res = agent_service.generate_ideas(
        db,
        _request(workspace, niche, topic="Exact Count Fail", number_of_ideas=2),
        str(user.id),
        lambda name, model: failing,
    )
    assert fail_res.status == "failed"
    assert fail_res.error_code == "STRUCTURED_OUTPUT_ERROR"
    assert "Expected exactly 2 ideas, got 1" in (fail_res.error_message or "")
    assert fail_res.input_tokens == 60 and fail_res.output_tokens == 30 and fail_res.total_tokens == 90
