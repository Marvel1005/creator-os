"""Phase 4 Content Studio: strategies, scripts, versions, storyboards, metadata."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import JSON

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

_JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "content_strategies",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("workspace_id", sa.String(36), nullable=False),
        sa.Column("niche_id", sa.String(36), nullable=False),
        sa.Column("topic_id", sa.String(36), nullable=False),
        sa.Column("research_report_id", sa.String(36), nullable=False),
        sa.Column("platform", sa.String(40), nullable=False),
        sa.Column("content_format", sa.String(60), nullable=False),
        sa.Column("target_audience", sa.String(300), nullable=False),
        sa.Column("target_duration_seconds", sa.Integer(), nullable=False),
        sa.Column("tone", sa.String(100), nullable=False),
        sa.Column("language", sa.String(50), nullable=False, server_default="English"),
        sa.Column("content_objective", sa.String(300), nullable=False),
        sa.Column("cta_preference", sa.String(300), nullable=True),
        sa.Column("custom_instructions", sa.String(2000), nullable=True),
        sa.Column("primary_angle", sa.String(1000), nullable=True),
        sa.Column("audience_problem", sa.String(1000), nullable=True),
        sa.Column("core_message", sa.String(1000), nullable=True),
        sa.Column("narrative_direction", sa.String(2000), nullable=True),
        sa.Column("differentiation", sa.String(1500), nullable=True),
        sa.Column("proposed_hook", sa.String(500), nullable=True),
        sa.Column("intended_outcome", sa.String(1000), nullable=True),
        sa.Column("suggested_cta", sa.String(500), nullable=True),
        sa.Column("hooks_payload", _JSON_TYPE, nullable=True),
        sa.Column("selected_hook", _JSON_TYPE, nullable=True),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("model", sa.String(120), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="succeeded"),
        sa.Column("agent_run_id", sa.String(36), nullable=True),
        sa.Column("error_code", sa.String(100), nullable=True),
        sa.Column("error_message", sa.String(1000), nullable=True),
        sa.Column("idempotency_key", sa.String(64), nullable=True),
        sa.Column("celery_task_id", sa.String(36), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_content_strategies_workspace"),
        sa.ForeignKeyConstraint(["niche_id"], ["niches.id"], name="fk_content_strategies_niche"),
        sa.ForeignKeyConstraint(["topic_id"], ["discovered_topics.id"], name="fk_content_strategies_topic"),
        sa.ForeignKeyConstraint(["research_report_id"], ["research_reports.id"], name="fk_content_strategies_report"),
        sa.ForeignKeyConstraint(["agent_run_id"], ["agent_runs.id"], name="fk_content_strategies_run"),
        sa.PrimaryKeyConstraint("id"),
    )
    for col in ("id", "workspace_id", "niche_id", "topic_id", "research_report_id", "status", "idempotency_key"):
        op.create_index(f"ix_content_strategies_{col}", "content_strategies", [col], unique=False)

    op.create_table(
        "scripts",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("workspace_id", sa.String(36), nullable=False),
        sa.Column("niche_id", sa.String(36), nullable=False),
        sa.Column("topic_id", sa.String(36), nullable=False),
        sa.Column("research_report_id", sa.String(36), nullable=False),
        sa.Column("strategy_id", sa.String(36), nullable=True),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("platform", sa.String(40), nullable=False),
        sa.Column("content_format", sa.String(60), nullable=False),
        sa.Column("language", sa.String(50), nullable=False, server_default="English"),
        sa.Column("target_audience", sa.String(300), nullable=False),
        sa.Column("tone", sa.String(100), nullable=False),
        sa.Column("target_duration_seconds", sa.Integer(), nullable=False),
        sa.Column("content_objective", sa.String(300), nullable=False),
        sa.Column("current_version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("latest_edit_source", sa.String(20), nullable=False, server_default="ai"),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("active_sections", _JSON_TYPE, nullable=False),
        sa.Column("quality_metadata", _JSON_TYPE, nullable=True),
        sa.Column("source_warnings", _JSON_TYPE, nullable=True),
        sa.Column("chosen_hook", _JSON_TYPE, nullable=True),
        sa.Column("input_payload", _JSON_TYPE, nullable=False),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("model", sa.String(120), nullable=False),
        sa.Column("agent_run_id", sa.String(36), nullable=True),
        sa.Column("error_code", sa.String(100), nullable=True),
        sa.Column("error_message", sa.String(1000), nullable=True),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("retry_of_id", sa.String(36), nullable=True),
        sa.Column("idempotency_key", sa.String(64), nullable=True),
        sa.Column("celery_task_id", sa.String(36), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_scripts_workspace"),
        sa.ForeignKeyConstraint(["niche_id"], ["niches.id"], name="fk_scripts_niche"),
        sa.ForeignKeyConstraint(["topic_id"], ["discovered_topics.id"], name="fk_scripts_topic"),
        sa.ForeignKeyConstraint(["research_report_id"], ["research_reports.id"], name="fk_scripts_report"),
        sa.ForeignKeyConstraint(["strategy_id"], ["content_strategies.id"], name="fk_scripts_strategy"),
        sa.ForeignKeyConstraint(["agent_run_id"], ["agent_runs.id"], name="fk_scripts_run"),
        sa.PrimaryKeyConstraint("id"),
    )
    for col in ("id", "workspace_id", "niche_id", "topic_id", "research_report_id", "strategy_id", "platform", "status", "idempotency_key"):
        op.create_index(f"ix_scripts_{col}", "scripts", [col], unique=False)

    op.create_table(
        "script_versions",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("workspace_id", sa.String(36), nullable=False),
        sa.Column("script_id", sa.String(36), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("sections", _JSON_TYPE, nullable=False),
        sa.Column("quality_metadata", _JSON_TYPE, nullable=True),
        sa.Column("source_warnings", _JSON_TYPE, nullable=True),
        sa.Column("change_summary", sa.String(500), nullable=True),
        sa.Column("edit_source", sa.String(20), nullable=False, server_default="ai"),
        sa.Column("restored_from_version", sa.Integer(), nullable=True),
        sa.Column("changed_section_ids", _JSON_TYPE, nullable=True),
        sa.Column("agent_run_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_script_versions_workspace"),
        sa.ForeignKeyConstraint(["script_id"], ["scripts.id"], name="fk_script_versions_script", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["agent_run_id"], ["agent_runs.id"], name="fk_script_versions_run"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("script_id", "version_number", name="uq_script_versions_script_num"),
    )
    for col in ("id", "workspace_id", "script_id"):
        op.create_index(f"ix_script_versions_{col}", "script_versions", [col], unique=False)

    op.create_table(
        "storyboard_scenes",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("workspace_id", sa.String(36), nullable=False),
        sa.Column("script_id", sa.String(36), nullable=False),
        sa.Column("script_version_number", sa.Integer(), nullable=True),
        sa.Column("scene_number", sa.Integer(), nullable=False),
        sa.Column("section_id", sa.String(64), nullable=False),
        sa.Column("scene_purpose", sa.String(500), nullable=False),
        sa.Column("narration_excerpt", sa.String(2000), nullable=False),
        sa.Column("visual_concept", sa.String(1500), nullable=False),
        sa.Column("shot_type", sa.String(100), nullable=False),
        sa.Column("camera_movement", sa.String(100), nullable=False),
        sa.Column("on_screen_text", sa.String(500), nullable=True),
        sa.Column("transition", sa.String(200), nullable=True),
        sa.Column("estimated_duration_seconds", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("stock_keywords", _JSON_TYPE, nullable=True),
        sa.Column("image_prompt", sa.String(1000), nullable=True),
        sa.Column("edit_source", sa.String(20), nullable=False, server_default="ai"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_storyboard_scenes_workspace"),
        sa.ForeignKeyConstraint(["script_id"], ["scripts.id"], name="fk_storyboard_scenes_script", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    for col in ("id", "workspace_id", "script_id"):
        op.create_index(f"ix_storyboard_scenes_{col}", "storyboard_scenes", [col], unique=False)

    op.create_table(
        "content_metadata",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("workspace_id", sa.String(36), nullable=False),
        sa.Column("script_id", sa.String(36), nullable=False),
        sa.Column("platform", sa.String(40), nullable=False),
        sa.Column("title_options", _JSON_TYPE, nullable=False),
        sa.Column("description", sa.String(5000), nullable=True),
        sa.Column("opening_summary", sa.String(1000), nullable=True),
        sa.Column("captions", _JSON_TYPE, nullable=True),
        sa.Column("chapters", _JSON_TYPE, nullable=True),
        sa.Column("hashtags", _JSON_TYPE, nullable=True),
        sa.Column("keywords", _JSON_TYPE, nullable=True),
        sa.Column("cta_text", sa.String(500), nullable=True),
        sa.Column("pinned_comment", sa.String(1000), nullable=True),
        sa.Column("edit_source", sa.String(20), nullable=False, server_default="ai"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_content_metadata_workspace"),
        sa.ForeignKeyConstraint(["script_id"], ["scripts.id"], name="fk_content_metadata_script", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    for col in ("id", "workspace_id", "script_id"):
        op.create_index(f"ix_content_metadata_{col}", "content_metadata", [col], unique=False)


def downgrade() -> None:
    for col in ("id", "workspace_id", "script_id"):
        op.drop_index(f"ix_content_metadata_{col}", table_name="content_metadata")
    op.drop_table("content_metadata")
    for col in ("id", "workspace_id", "script_id"):
        op.drop_index(f"ix_storyboard_scenes_{col}", table_name="storyboard_scenes")
    op.drop_table("storyboard_scenes")
    for col in ("id", "workspace_id", "script_id"):
        op.drop_index(f"ix_script_versions_{col}", table_name="script_versions")
    op.drop_table("script_versions")
    for col in ("id", "workspace_id", "niche_id", "topic_id", "research_report_id", "strategy_id", "platform", "status", "idempotency_key"):
        op.drop_index(f"ix_scripts_{col}", table_name="scripts")
    op.drop_table("scripts")
    for col in ("id", "workspace_id", "niche_id", "topic_id", "research_report_id", "status", "idempotency_key"):
        op.drop_index(f"ix_content_strategies_{col}", table_name="content_strategies")
    op.drop_table("content_strategies")
