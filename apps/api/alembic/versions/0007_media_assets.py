"""Phase 5 Media Generation Engine: media_assets table."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import JSON

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

_JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "media_assets",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("workspace_id", sa.String(36), nullable=False),
        sa.Column("script_id", sa.String(36), nullable=False),
        sa.Column("section_id", sa.String(64), nullable=True),
        sa.Column("scene_id", sa.String(36), nullable=True),
        sa.Column("asset_type", sa.String(20), nullable=False),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("model", sa.String(120), nullable=False),
        sa.Column("storage_path", sa.String(500), nullable=False),
        sa.Column("storage_url", sa.String(500), nullable=True),
        sa.Column("mime_type", sa.String(60), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("cost", sa.Integer(), nullable=True),
        sa.Column("generation_settings", _JSON_TYPE, nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("error_code", sa.String(100), nullable=True),
        sa.Column("error_message", sa.String(1000), nullable=True),
        sa.Column("source_url", sa.String(1000), nullable=True),
        sa.Column("source_creator", sa.String(200), nullable=True),
        sa.Column("source_license", sa.String(100), nullable=True),
        sa.Column("source_provenance", _JSON_TYPE, nullable=True),
        sa.Column("idempotency_key", sa.String(64), nullable=True),
        sa.Column("celery_task_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_media_assets_workspace"),
        sa.ForeignKeyConstraint(["script_id"], ["scripts.id"], name="fk_media_assets_script", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    for col in (
        "id",
        "workspace_id",
        "script_id",
        "section_id",
        "scene_id",
        "asset_type",
        "status",
        "idempotency_key",
    ):
        op.create_index(f"ix_media_assets_{col}", "media_assets", [col], unique=False)


def downgrade() -> None:
    for col in (
        "id",
        "workspace_id",
        "script_id",
        "section_id",
        "scene_id",
        "asset_type",
        "status",
        "idempotency_key",
    ):
        op.drop_index(f"ix_media_assets_{col}", table_name="media_assets")
    op.drop_table("media_assets")
