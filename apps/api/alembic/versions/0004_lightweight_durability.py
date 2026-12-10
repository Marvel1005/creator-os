"""Phase 2.6: add execution lease expiration for durable crash recovery."""

from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "agent_runs",
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_agent_runs_status_lease",
        "agent_runs",
        ["status", "lease_expires_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_agent_runs_status_lease", table_name="agent_runs")
    op.drop_column("agent_runs", "lease_expires_at")
