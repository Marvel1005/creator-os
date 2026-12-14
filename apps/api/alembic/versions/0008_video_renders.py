"""Phase 6 Video Production Engine: video_renders table."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import JSON

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

_JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "video_renders",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("workspace_id", sa.String(36), nullable=False),
        sa.Column("script_id", sa.String(36), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="queued"),
        sa.Column("progress", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("preset", sa.String(16), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("fps", sa.Integer(), nullable=False),
        sa.Column("bitrate", sa.String(20), nullable=False),
        sa.Column("output_path", sa.String(500), nullable=True),
        sa.Column("output_url", sa.String(500), nullable=True),
        sa.Column("mime_type", sa.String(20), nullable=True),
        sa.Column("file_size_bytes", sa.Integer(), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("settings", _JSON_TYPE, nullable=True),
        sa.Column("error_code", sa.String(100), nullable=True),
        sa.Column("error_message", sa.String(1000), nullable=True),
        sa.Column("idempotency_key", sa.String(64), nullable=True),
        sa.Column("celery_task_id", sa.String(36), nullable=True),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("retry_of_id", sa.String(36), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("render_duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("agent_run_id", sa.String(36), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_video_renders_workspace"),
        sa.ForeignKeyConstraint(["script_id"], ["scripts.id"], name="fk_video_renders_script", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["agent_run_id"], ["agent_runs.id"], name="fk_video_renders_run"),
        sa.PrimaryKeyConstraint("id"),
    )
    for col in (
        "id",
        "workspace_id",
        "script_id",
        "status",
        "preset",
        "idempotency_key",
        "lease_expires_at",
    ):
        op.create_index(f"ix_video_renders_{col}", "video_renders", [col], unique=False)


def downgrade() -> None:
    for col in (
        "id",
        "workspace_id",
        "script_id",
        "status",
        "preset",
        "idempotency_key",
        "lease_expires_at",
    ):
        op.drop_index(f"ix_video_renders_{col}", table_name="video_renders")
    op.drop_table("video_renders")
