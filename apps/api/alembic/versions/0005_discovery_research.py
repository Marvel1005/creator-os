"""Phase 3 Discovery & Research: topics, reports, sources, claims."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import JSON

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "discovered_topics",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("workspace_id", sa.String(36), nullable=False),
        sa.Column("niche_id", sa.String(36), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("description", sa.String(1000), nullable=True),
        sa.Column("content_angle", sa.String(1000), nullable=True),
        sa.Column("suggested_format", sa.String(100), nullable=True),
        sa.Column("target_audience", sa.String(300), nullable=True),
        sa.Column("potential_hook", sa.String(500), nullable=True),
        sa.Column("why_relevant", sa.String(1000), nullable=True),
        sa.Column("research_status", sa.String(30), nullable=False, server_default="pending"),
        sa.Column("topic_status", sa.String(30), nullable=False, server_default="saved"),
        sa.Column("opportunity_score", sa.Numeric(5, 2), nullable=True),
        sa.Column("score_factors", JSON().with_variant(JSONB(), "postgresql"), nullable=True),
        sa.Column("source_keywords", JSON().with_variant(JSONB(), "postgresql"), nullable=True),
        sa.Column("input_payload", JSON().with_variant(JSONB(), "postgresql"), nullable=False),
        sa.Column("idempotency_key", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name="fk_discovered_topics_workspace"
        ),
        sa.ForeignKeyConstraint(
            ["niche_id"], ["niches.id"], name="fk_discovered_topics_niche"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("id", "workspace_id", "niche_id", "research_status", "topic_status", "idempotency_key"):
        op.create_index(
            f"ix_discovered_topics_{column}", "discovered_topics", [column], unique=False
        )

    op.create_table(
        "research_reports",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("workspace_id", sa.String(36), nullable=False),
        sa.Column("niche_id", sa.String(36), nullable=False),
        sa.Column("topic_id", sa.String(36), nullable=False),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("model", sa.String(120), nullable=False),
        sa.Column("research_question", sa.String(500), nullable=True),
        sa.Column("topic_overview", sa.String(3000), nullable=True),
        sa.Column("key_findings", JSON().with_variant(JSONB(), "postgresql"), nullable=True),
        sa.Column("knowledge_gaps", JSON().with_variant(JSONB(), "postgresql"), nullable=True),
        sa.Column("conflicting_information", JSON().with_variant(JSONB(), "postgresql"), nullable=True),
        sa.Column("research_confidence", sa.String(30), nullable=True),
        sa.Column("coverage_limitation", sa.String(1000), nullable=True),
        sa.Column("input_payload", JSON().with_variant(JSONB(), "postgresql"), nullable=False),
        sa.Column("output_payload", JSON().with_variant(JSONB(), "postgresql"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="running"),
        sa.Column("error_code", sa.String(100), nullable=True),
        sa.Column("error_message", sa.String(1000), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column("estimated_cost", sa.Numeric(12, 6), nullable=False, server_default="0"),
        sa.Column("actual_cost", sa.Numeric(12, 6), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("retry_of_id", sa.String(36), nullable=True),
        sa.Column("idempotency_key", sa.String(64), nullable=True),
        sa.Column("celery_task_id", sa.String(36), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name="fk_research_reports_workspace"
        ),
        sa.ForeignKeyConstraint(
            ["niche_id"], ["niches.id"], name="fk_research_reports_niche"
        ),
        sa.ForeignKeyConstraint(
            ["topic_id"], ["discovered_topics.id"], name="fk_research_reports_topic"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("id", "workspace_id", "niche_id", "topic_id", "status"):
        op.create_index(
            f"ix_research_reports_{column}", "research_reports", [column], unique=False
        )

    op.create_table(
        "research_sources",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("workspace_id", sa.String(36), nullable=False),
        sa.Column("research_report_id", sa.String(36), nullable=False),
        sa.Column("url", sa.String(2000), nullable=False),
        sa.Column("title", sa.String(500), nullable=True),
        sa.Column("publisher", sa.String(300), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("retrieved_from", sa.String(100), nullable=True),
        sa.Column("access_status", sa.String(30), nullable=True),
        sa.Column("content_excerpt", sa.String(4000), nullable=True),
        sa.Column("source_metadata", JSON().with_variant(JSONB(), "postgresql"), nullable=True),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name="fk_research_sources_workspace"
        ),
        sa.ForeignKeyConstraint(
            ["research_report_id"],
            ["research_reports.id"],
            name="fk_research_sources_report",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("id", "workspace_id", "research_report_id"):
        op.create_index(
            f"ix_research_sources_{column}", "research_sources", [column], unique=False
        )

    op.create_table(
        "research_claims",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("workspace_id", sa.String(36), nullable=False),
        sa.Column("research_report_id", sa.String(36), nullable=False),
        sa.Column("claim_text", sa.String(2000), nullable=False),
        sa.Column("claim_type", sa.String(30), nullable=False),
        sa.Column("confidence", sa.String(30), nullable=True),
        sa.Column("source_summary", sa.String(1000), nullable=True),
        sa.Column("evidence_excerpt", sa.String(2000), nullable=True),
        sa.Column("verification_note", sa.String(1000), nullable=True),
        sa.Column("claim_metadata", JSON().with_variant(JSONB(), "postgresql"), nullable=True),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name="fk_research_claims_workspace"
        ),
        sa.ForeignKeyConstraint(
            ["research_report_id"],
            ["research_reports.id"],
            name="fk_research_claims_report",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("id", "workspace_id", "research_report_id", "claim_type"):
        op.create_index(
            f"ix_research_claims_{column}", "research_claims", [column], unique=False
        )


def downgrade() -> None:
    for column in ("id", "workspace_id", "research_report_id", "claim_type"):
        op.drop_index(f"ix_research_claims_{column}", table_name="research_claims")
    op.drop_table("research_claims")
    for column in ("id", "workspace_id", "research_report_id"):
        op.drop_index(f"ix_research_sources_{column}", table_name="research_sources")
    op.drop_table("research_sources")
    for column in ("id", "workspace_id", "niche_id", "topic_id", "status"):
        op.drop_index(f"ix_research_reports_{column}", table_name="research_reports")
    op.drop_table("research_reports")
    for column in ("id", "workspace_id", "niche_id", "research_status", "topic_status", "idempotency_key"):
        op.drop_index(f"ix_discovered_topics_{column}", table_name="discovered_topics")
    op.drop_table("discovered_topics")
