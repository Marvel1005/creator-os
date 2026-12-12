"""Phase 3 Discovery & Research models."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from sqlalchemy.types import JSON

from app.database import Base


def _uuid_str() -> str:
    return str(uuid.uuid4())


class DiscoveredTopic(Base):
    __tablename__ = "discovered_topics"

    id = Column(
        "id",
        String(36),
        primary_key=True,
        nullable=False,
        index=True,
        default=_uuid_str,
    )
    workspace_id = Column(
        "workspace_id",
        String(36),
        ForeignKey("workspaces.id"),
        nullable=False,
        index=True,
    )
    niche_id = Column(
        "niche_id",
        String(36),
        ForeignKey("niches.id"),
        nullable=False,
        index=True,
    )
    title = Column(String(300), nullable=False)
    description = Column(String(1000), nullable=True)
    content_angle = Column(String(1000), nullable=True)
    suggested_format = Column(String(100), nullable=True)
    target_audience = Column(String(300), nullable=True)
    potential_hook = Column(String(500), nullable=True)
    why_relevant = Column(String(1000), nullable=True)
    research_status = Column(String(30), nullable=False, server_default="pending")
    topic_status = Column(String(30), nullable=False, server_default="saved")
    opportunity_score = Column(Numeric(5, 2), nullable=True)
    score_factors = Column(
        JSON().with_variant(JSONB(), "postgresql"), nullable=True
    )
    source_keywords = Column(
        JSON().with_variant(JSONB(), "postgresql"), nullable=True
    )
    input_payload = Column(
        JSON().with_variant(JSONB(), "postgresql"), nullable=False
    )
    idempotency_key = Column("idempotency_key", String(64), nullable=True, index=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class ResearchReport(Base):
    __tablename__ = "research_reports"

    id = Column(
        "id",
        String(36),
        primary_key=True,
        nullable=False,
        index=True,
        default=_uuid_str,
    )
    workspace_id = Column(
        "workspace_id",
        String(36),
        ForeignKey("workspaces.id"),
        nullable=False,
        index=True,
    )
    niche_id = Column(
        "niche_id",
        String(36),
        ForeignKey("niches.id"),
        nullable=False,
        index=True,
    )
    topic_id = Column(
        "topic_id",
        String(36),
        ForeignKey("discovered_topics.id"),
        nullable=False,
        index=True,
    )
    provider = Column(String(50), nullable=False)
    model = Column(String(120), nullable=False)
    research_question = Column(String(500), nullable=True)
    topic_overview = Column(String(3000), nullable=True)
    key_findings = Column(
        JSON().with_variant(JSONB(), "postgresql"), nullable=True
    )
    knowledge_gaps = Column(
        JSON().with_variant(JSONB(), "postgresql"), nullable=True
    )
    conflicting_information = Column(
        JSON().with_variant(JSONB(), "postgresql"), nullable=True
    )
    research_confidence = Column(String(30), nullable=True)
    coverage_limitation = Column(String(1000), nullable=True)
    input_payload = Column(
        JSON().with_variant(JSONB(), "postgresql"), nullable=False
    )
    output_payload = Column(
        JSON().with_variant(JSONB(), "postgresql"), nullable=True
    )
    status = Column(String(20), nullable=False, server_default="running", index=True)
    error_code = Column(String(100), nullable=True)
    error_message = Column(String(1000), nullable=True)
    input_tokens = Column(Integer, nullable=True)
    output_tokens = Column(Integer, nullable=True)
    total_tokens = Column(Integer, nullable=True)
    estimated_cost = Column(
        Numeric(12, 6), nullable=False, server_default="0"
    )
    actual_cost = Column(Numeric(12, 6), nullable=True)
    duration_ms = Column(Integer, nullable=False, server_default="0")
    started_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    attempt = Column(Integer, nullable=False, server_default="1")
    retry_of_id = Column("retry_of_id", String(36), nullable=True)
    idempotency_key = Column("idempotency_key", String(64), nullable=True, index=True)
    celery_task_id = Column("celery_task_id", String(36), nullable=True)
    lease_expires_at = Column("lease_expires_at", DateTime(timezone=True), nullable=True)
    sources = relationship("ResearchSource", backref="report", cascade="all, delete-orphan")
    claims = relationship("ResearchClaim", backref="report", cascade="all, delete-orphan")


class ResearchSource(Base):
    __tablename__ = "research_sources"

    id = Column(
        "id",
        String(36),
        primary_key=True,
        nullable=False,
        index=True,
        default=_uuid_str,
    )
    workspace_id = Column(
        "workspace_id",
        String(36),
        ForeignKey("workspaces.id"),
        nullable=False,
        index=True,
    )
    research_report_id = Column(
        "research_report_id",
        String(36),
        ForeignKey("research_reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    url = Column(String(2000), nullable=False)
    title = Column(String(500), nullable=True)
    publisher = Column(String(300), nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    retrieved_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    retrieved_from = Column(String(100), nullable=True)
    access_status = Column(String(30), nullable=True)
    content_excerpt = Column(String(4000), nullable=True)
    source_metadata = Column(
        JSON().with_variant(JSONB(), "postgresql"), nullable=True
    )


class ResearchClaim(Base):
    __tablename__ = "research_claims"

    id = Column(
        "id",
        String(36),
        primary_key=True,
        nullable=False,
        index=True,
        default=_uuid_str,
    )
    workspace_id = Column(
        "workspace_id",
        String(36),
        ForeignKey("workspaces.id"),
        nullable=False,
        index=True,
    )
    research_report_id = Column(
        "research_report_id",
        String(36),
        ForeignKey("research_reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    claim_text = Column(String(2000), nullable=False)
    claim_type = Column(String(30), nullable=False, index=True)
    confidence = Column(String(30), nullable=True)
    source_summary = Column(String(1000), nullable=True)
    evidence_excerpt = Column(String(2000), nullable=True)
    verification_note = Column(String(1000), nullable=True)
    claim_metadata = Column(
        JSON().with_variant(JSONB(), "postgresql"), nullable=True
    )
