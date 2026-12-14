"""Phase 8 Human Approval Centre: video_approvals table."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import JSON

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

_JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "video_approvals",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("workspace_id", sa.String(36), nullable=False, index=True),
        sa.Column("render_id", sa.String(36), nullable=False, index=True),
        sa.Column("script_id", sa.String(36), nullable=False, index=True),
        sa.Column("decision", sa.String(16), nullable=False, index=True),
        sa.Column("reviewer_id", sa.String(36), nullable=True, index=True),
        sa.Column("reviewer_name", sa.String(200), nullable=True),
        sa.Column("comments", sa.String(2000), nullable=True),
        sa.Column("decision_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("bound_render_id", sa.String(36), nullable=False),
        sa.Column("bound_script_revision", sa.Integer(), nullable=True),
        sa.Column("bound_script_version", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name="fk_video_approvals_workspace"
        ),
        sa.ForeignKeyConstraint(
            ["render_id"],
            ["video_renders.id"],
            name="fk_video_approvals_render",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["script_id"], ["scripts.id"], name="fk_video_approvals_script"
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("video_approvals")
