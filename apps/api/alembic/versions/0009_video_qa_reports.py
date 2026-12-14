"""Phase 7 Copyright and Quality Assurance: video_qa_reports table."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import JSON

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

_JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "video_qa_reports",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("workspace_id", sa.String(36), nullable=False, index=True),
        sa.Column("render_id", sa.String(36), nullable=False, index=True),
        sa.Column("script_id", sa.String(36), nullable=False, index=True),
        sa.Column("overall_status", sa.String(16), nullable=False, index=True),
        sa.Column("checks", _JSON_TYPE, nullable=False),
        sa.Column("report", _JSON_TYPE, nullable=False),
        sa.Column("checked_by", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name="fk_video_qa_reports_workspace"
        ),
        sa.ForeignKeyConstraint(
            ["render_id"],
            ["video_renders.id"],
            name="fk_video_qa_reports_render",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["script_id"], ["scripts.id"], name="fk_video_qa_reports_script"
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("video_qa_reports")
