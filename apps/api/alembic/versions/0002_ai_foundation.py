"""Phase 2 AI foundation: agent_runs and provider_usage.

New migration only; 0001_initial is never modified.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import JSON

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_runs",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("workspace_id", sa.String(36), nullable=False),
        sa.Column("niche_id", sa.String(36), nullable=True),
        sa.Column("agent_name", sa.String(100), nullable=False),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("model", sa.String(120), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("input_payload", JSON().with_variant(JSONB(), "postgresql"), nullable=False),
        sa.Column("output_payload", JSON().with_variant(JSONB(), "postgresql"), nullable=True),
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
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_agent_runs_workspace"),
        sa.ForeignKeyConstraint(["niche_id"], ["niches.id"], name="fk_agent_runs_niche"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("id", "workspace_id", "niche_id", "agent_name", "status"):
        op.create_index(f"ix_agent_runs_{column}", "agent_runs", [column], unique=False)

    op.create_table(
        "provider_usage",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("model", sa.String(120), nullable=False),
        sa.Column("request_id", sa.String(200), nullable=True),
        sa.Column("agent_run_id", sa.String(36), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column("estimated_cost", sa.Numeric(12, 6), nullable=False, server_default="0"),
        sa.Column("actual_cost", sa.Numeric(12, 6), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False, server_default="succeeded"),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["agent_run_id"], ["agent_runs.id"], name="fk_usage_agent_run"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("id", "provider", "agent_run_id", "timestamp"):
        op.create_index(f"ix_provider_usage_{column}", "provider_usage", [column], unique=False)


def downgrade() -> None:
    for column in ("id", "provider", "agent_run_id", "timestamp"):
        op.drop_index(f"ix_provider_usage_{column}", table_name="provider_usage")
    op.drop_table("provider_usage")
    for column in ("id", "workspace_id", "niche_id", "agent_name", "status"):
        op.drop_index(f"ix_agent_runs_{column}", table_name="agent_runs")
    op.drop_table("agent_runs")
