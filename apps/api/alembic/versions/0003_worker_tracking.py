"""Phase 2.5: add idempotency and Celery task tracking to agent_runs."""

from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_runs", sa.Column("idempotency_key", sa.String(64), nullable=True))
    op.add_column("agent_runs", sa.Column("celery_task_id", sa.String(36), nullable=True))
    op.create_index("ix_agent_runs_idempotency_key", "agent_runs", ["idempotency_key"], unique=False)
    op.create_index(
        "ix_agent_runs_workspace_idempotency",
        "agent_runs",
        ["workspace_id", "idempotency_key"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_agent_runs_workspace_idempotency", table_name="agent_runs")
    op.drop_index("ix_agent_runs_idempotency_key", table_name="agent_runs")
    op.drop_column("agent_runs", "celery_task_id")
    op.drop_column("agent_runs", "idempotency_key")
