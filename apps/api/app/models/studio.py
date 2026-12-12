"""Phase 4 Content Studio & Script Intelligence models."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from sqlalchemy.types import JSON

from app.database import Base

_JSON_COL = JSON().with_variant(JSONB(), "postgresql")


def _uuid_str() -> str:
    return str(uuid.uuid4())


class ContentStrategy(Base):
    __tablename__ = "content_strategies"

    id = Column("id", String(36), primary_key=True, nullable=False, index=True, default=_uuid_str)
    workspace_id = Column("workspace_id", String(36), ForeignKey("workspaces.id"), nullable=False, index=True)
    niche_id = Column("niche_id", String(36), ForeignKey("niches.id"), nullable=False, index=True)
    topic_id = Column("topic_id", String(36), ForeignKey("discovered_topics.id"), nullable=False, index=True)
    research_report_id = Column(
        "research_report_id", String(36), ForeignKey("research_reports.id"), nullable=False, index=True
    )

    platform = Column(String(40), nullable=False)
    content_format = Column(String(60), nullable=False)
    target_audience = Column(String(300), nullable=False)
    target_duration_seconds = Column(Integer, nullable=False)
    tone = Column(String(100), nullable=False)
    language = Column(String(50), nullable=False, default="English")
    content_objective = Column(String(300), nullable=False)
    cta_preference = Column(String(300), nullable=True)
    custom_instructions = Column(String(2000), nullable=True)

    primary_angle = Column(String(1000), nullable=True)
    audience_problem = Column(String(1000), nullable=True)
    core_message = Column(String(1000), nullable=True)
    narrative_direction = Column(String(2000), nullable=True)
    differentiation = Column(String(1500), nullable=True)
    proposed_hook = Column(String(500), nullable=True)
    intended_outcome = Column(String(1000), nullable=True)
    suggested_cta = Column(String(500), nullable=True)
    hooks_payload = Column(_JSON_COL, nullable=True)
    selected_hook = Column(_JSON_COL, nullable=True)

    provider = Column(String(50), nullable=False)
    model = Column(String(120), nullable=False)
    status = Column(String(20), nullable=False, default="succeeded", index=True)
    agent_run_id = Column("agent_run_id", String(36), ForeignKey("agent_runs.id"), nullable=True)
    error_code = Column(String(100), nullable=True)
    error_message = Column(String(1000), nullable=True)
    idempotency_key = Column(String(64), nullable=True, index=True)
    celery_task_id = Column(String(36), nullable=True)
    lease_expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class Script(Base):
    __tablename__ = "scripts"

    id = Column("id", String(36), primary_key=True, nullable=False, index=True, default=_uuid_str)
    workspace_id = Column("workspace_id", String(36), ForeignKey("workspaces.id"), nullable=False, index=True)
    niche_id = Column("niche_id", String(36), ForeignKey("niches.id"), nullable=False, index=True)
    topic_id = Column("topic_id", String(36), ForeignKey("discovered_topics.id"), nullable=False, index=True)
    research_report_id = Column(
        "research_report_id", String(36), ForeignKey("research_reports.id"), nullable=False, index=True
    )
    strategy_id = Column(
        "strategy_id", String(36), ForeignKey("content_strategies.id"), nullable=True, index=True
    )

    title = Column(String(300), nullable=False)
    platform = Column(String(40), nullable=False, index=True)
    content_format = Column(String(60), nullable=False)
    language = Column(String(50), nullable=False, default="English")
    target_audience = Column(String(300), nullable=False)
    tone = Column(String(100), nullable=False)
    target_duration_seconds = Column(Integer, nullable=False)
    content_objective = Column(String(300), nullable=False)

    current_version_number = Column(Integer, nullable=False, default=1)
    revision = Column(Integer, nullable=False, default=1)
    latest_edit_source = Column(String(20), nullable=False, default="ai")
    status = Column(String(20), nullable=False, default="draft", index=True)

    active_sections = Column(_JSON_COL, nullable=False, default=list)
    quality_metadata = Column(_JSON_COL, nullable=True)
    source_warnings = Column(_JSON_COL, nullable=True)
    chosen_hook = Column(_JSON_COL, nullable=True)
    input_payload = Column(_JSON_COL, nullable=False)

    provider = Column(String(50), nullable=False)
    model = Column(String(120), nullable=False)
    agent_run_id = Column("agent_run_id", String(36), ForeignKey("agent_runs.id"), nullable=True)
    error_code = Column(String(100), nullable=True)
    error_message = Column(String(1000), nullable=True)
    attempt = Column(Integer, nullable=False, default=1)
    retry_of_id = Column("retry_of_id", String(36), nullable=True)
    idempotency_key = Column(String(64), nullable=True, index=True)
    celery_task_id = Column(String(36), nullable=True)
    lease_expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    versions = relationship(
        "ScriptVersion",
        backref="script",
        cascade="all, delete-orphan",
        order_by="ScriptVersion.version_number.desc()",
    )
    storyboard_scenes = relationship(
        "StoryboardScene",
        backref="script",
        cascade="all, delete-orphan",
        order_by="StoryboardScene.scene_number.asc()",
    )
    metadata_items = relationship(
        "ContentMetadata",
        backref="script",
        cascade="all, delete-orphan",
    )


class ScriptVersion(Base):
    __tablename__ = "script_versions"

    id = Column("id", String(36), primary_key=True, nullable=False, index=True, default=_uuid_str)
    workspace_id = Column("workspace_id", String(36), ForeignKey("workspaces.id"), nullable=False, index=True)
    script_id = Column(
        "script_id", String(36), ForeignKey("scripts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number = Column(Integer, nullable=False)
    title = Column(String(300), nullable=False)
    sections = Column(_JSON_COL, nullable=False)
    quality_metadata = Column(_JSON_COL, nullable=True)
    source_warnings = Column(_JSON_COL, nullable=True)
    change_summary = Column(String(500), nullable=True)
    edit_source = Column(String(20), nullable=False, default="ai")
    restored_from_version = Column(Integer, nullable=True)
    changed_section_ids = Column(_JSON_COL, nullable=True)
    agent_run_id = Column("agent_run_id", String(36), ForeignKey("agent_runs.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        UniqueConstraint("script_id", "version_number", name="uq_script_versions_script_num"),
    )


class StoryboardScene(Base):
    __tablename__ = "storyboard_scenes"

    id = Column("id", String(36), primary_key=True, nullable=False, index=True, default=_uuid_str)
    workspace_id = Column("workspace_id", String(36), ForeignKey("workspaces.id"), nullable=False, index=True)
    script_id = Column(
        "script_id", String(36), ForeignKey("scripts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    script_version_number = Column(Integer, nullable=True)
    scene_number = Column(Integer, nullable=False)
    section_id = Column(String(64), nullable=False)
    scene_purpose = Column(String(500), nullable=False)
    narration_excerpt = Column(String(2000), nullable=False)
    visual_concept = Column(String(1500), nullable=False)
    shot_type = Column(String(100), nullable=False)
    camera_movement = Column(String(100), nullable=False)
    on_screen_text = Column(String(500), nullable=True)
    transition = Column(String(200), nullable=True)
    estimated_duration_seconds = Column(Integer, nullable=False, default=5)
    stock_keywords = Column(_JSON_COL, nullable=True)
    image_prompt = Column(String(1000), nullable=True)
    edit_source = Column(String(20), nullable=False, default="ai")
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class ContentMetadata(Base):
    __tablename__ = "content_metadata"

    id = Column("id", String(36), primary_key=True, nullable=False, index=True, default=_uuid_str)
    workspace_id = Column("workspace_id", String(36), ForeignKey("workspaces.id"), nullable=False, index=True)
    script_id = Column(
        "script_id", String(36), ForeignKey("scripts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    platform = Column(String(40), nullable=False)
    title_options = Column(_JSON_COL, nullable=False, default=list)
    description = Column(String(5000), nullable=True)
    opening_summary = Column(String(1000), nullable=True)
    captions = Column(_JSON_COL, nullable=True)
    chapters = Column(_JSON_COL, nullable=True)
    hashtags = Column(_JSON_COL, nullable=True)
    keywords = Column(_JSON_COL, nullable=True)
    cta_text = Column(String(500), nullable=True)
    pinned_comment = Column(String(1000), nullable=True)
    edit_source = Column(String(20), nullable=False, default="ai")
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
