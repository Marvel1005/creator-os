import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, Numeric, String

from app.database import Base


def _uuid_str() -> str:
    return str(uuid.uuid4())


class ProviderUsage(Base):
    __tablename__ = "provider_usage"

    id = Column("id", String(36), primary_key=True, nullable=False, index=True, default=_uuid_str)
    provider = Column(String(50), nullable=False, index=True)
    model = Column(String(120), nullable=False)
    request_id = Column(String(200), nullable=True)
    agent_run_id = Column(
        "agent_run_id", String(36), ForeignKey("agent_runs.id"), nullable=False, index=True
    )
    input_tokens = Column(Integer, nullable=True)
    output_tokens = Column(Integer, nullable=True)
    total_tokens = Column(Integer, nullable=True)
    estimated_cost = Column(Numeric(12, 6), nullable=False, default=0)
    actual_cost = Column(Numeric(12, 6), nullable=True)
    duration_ms = Column(Integer, nullable=False, default=0)
    status = Column(String(20), nullable=False, default="succeeded")
    timestamp = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True
    )
