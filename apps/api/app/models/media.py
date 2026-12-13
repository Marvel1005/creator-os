"""Phase 5 Media Generation Engine models."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from sqlalchemy.types import JSON

from app.database import Base

_JSON_COL = JSON().with_variant(JSONB(), "postgresql")


def _uuid_str() -> str:
    return str(uuid.uuid4())


class MediaAsset(Base):
    """A persisted media asset (voiceover, image, or stock media) linked to a
    script section and/or storyboard scene."""

    __tablename__ = "media_assets"

    id = Column("id", String(36), primary_key=True, nullable=False, index=True, default=_uuid_str)
    workspace_id = Column("workspace_id", String(36), ForeignKey("workspaces.id"), nullable=False, index=True)
    script_id = Column(
        "script_id", String(36), ForeignKey("scripts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    section_id = Column("section_id", String(64), nullable=True, index=True)
    scene_id = Column("scene_id", String(36), nullable=True, index=True)

    asset_type = Column(String(20), nullable=False, index=True)  # tts | image | stock
    provider = Column(String(50), nullable=False)
    model = Column(String(120), nullable=False)

    storage_path = Column(String(500), nullable=False)  # filesystem/object path
    storage_url = Column(String(500), nullable=True)     # public/proxy URL if any
    mime_type = Column(String(60), nullable=False)
    file_size_bytes = Column(Integer, nullable=True)

    width = Column(Integer, nullable=True)
    height = Column(Integer, nullable=True)
    duration_seconds = Column(Integer, nullable=True)  # audio/video duration

    cost = Column(Integer, nullable=True)  # stored as minor currency? keep float-friendly via JSON? use Integer cents
    generation_settings = Column(_JSON_COL, nullable=True)

    status = Column(String(20), nullable=False, default="pending", index=True)  # pending|generating|ready|failed
    error_code = Column(String(100), nullable=True)
    error_message = Column(String(1000), nullable=True)

    source_url = Column(String(1000), nullable=True)        # stock asset source URL
    source_creator = Column(String(200), nullable=True)
    source_license = Column(String(100), nullable=True)
    source_provenance = Column(_JSON_COL, nullable=True)

    idempotency_key = Column(String(64), nullable=True, index=True)
    celery_task_id = Column(String(36), nullable=True)

    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    script = relationship("Script", backref="media_assets")

    __table_args__ = (
        # Regeneration creates a new row instead of overwriting so history is
        # preserved. Idempotency keys prevent duplicate generation for identical
        # requests within the configured window.
    )
