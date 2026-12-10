import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import JSON

from app.database import Base


def _uuid_str() -> str:
    return str(uuid.uuid4())


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id = Column("id", String(36), primary_key=True, nullable=False, index=True, default=_uuid_str)
    workspace_id = Column(
        "workspace_id", String(36), ForeignKey("workspaces.id"), nullable=False, index=True
    )
    niche_id = Column(
        "niche_id", String(36), ForeignKey("niches.id"), nullable=True, index=True
    )
    agent_name = Column(String(100), nullable=False, index=True)
    provider = Column(String(50), nullable=False)
    model = Column(String(120), nullable=False)
    status = Column(String(20), nullable=False, index=True, default="running")
    input_payload = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=False)
    output_payload = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=True)
    error_code = Column(String(100), nullable=True)
    error_message = Column(String(1000), nullable=True)
    input_tokens = Column(Integer, nullable=True)
    output_tokens = Column(Integer, nullable=True)
    total_tokens = Column(Integer, nullable=True)
    estimated_cost = Column(Numeric(12, 6), nullable=False, default=0)
    actual_cost = Column(Numeric(12, 6), nullable=True)
    duration_ms = Column(Integer, nullable=False, default=0)
    started_at = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    attempt = Column(Integer, nullable=False, default=1)
    retry_of_id = Column("retry_of_id", String(36), nullable=True)
    idempotency_key = Column("idempotency_key", String(64), nullable=True, index=True)
    celery_task_id = Column("celery_task_id", String(36), nullable=True)
    lease_expires_at = Column("lease_expires_at", DateTime(timezone=True), nullable=True)
