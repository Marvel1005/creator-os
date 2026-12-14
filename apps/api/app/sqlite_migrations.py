"""Lightweight, versioned SQLite schema migration runner for Lite Mode.

PostgreSQL Full Mode uses Alembic (`alembic upgrade head`) as its source of truth.
Because migration `0001_initial.py` contains an un-batched `create_unique_constraint`
that SQLite cannot execute (and already-applied migrations are never modified),
Lite Mode creates tables with `Base.metadata.create_all()` and upgrades existing
persistent SQLite databases through idempotent, versioned migrations recorded in
`lite_schema_migrations` and `PRAGMA user_version`.
"""

from collections.abc import Callable
from datetime import datetime, timezone
import re
from typing import NamedTuple

from sqlalchemy import Engine, text

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class SQLiteMigration(NamedTuple):
    version: int
    name: str
    apply: Callable[[object], None]


def _safe_ident(name: str) -> str:
    if not _IDENT_RE.match(name):
        raise ValueError(f"Unsafe SQL identifier: {name!r}")
    return f'"{name}"'


def _table_exists(conn, table: str) -> bool:
    row = conn.execute(
        text("SELECT 1 FROM sqlite_master WHERE type='table' AND name = :name"),
        {"name": table},
    ).first()
    return row is not None


def _table_columns(conn, table: str) -> set[str]:
    rows = conn.execute(text(f"PRAGMA table_info({_safe_ident(table)})")).fetchall()
    return {str(r[1]) for r in rows}


def _ensure_column(conn, table: str, column: str, column_ddl: str) -> None:
    if not _table_exists(conn, table):
        return
    if column not in _table_columns(conn, table):
        conn.execute(
            text(f"ALTER TABLE {_safe_ident(table)} ADD COLUMN {_safe_ident(column)} {column_ddl}")
        )


def _ensure_index(conn, index_name: str, table: str, columns: list[str]) -> None:
    if not _table_exists(conn, table):
        return
    cols_sql = ", ".join(_safe_ident(col) for col in columns)
    conn.execute(
        text(f"CREATE INDEX IF NOT EXISTS {_safe_ident(index_name)} ON {_safe_ident(table)} ({cols_sql})")
    )


def _m1_agent_runs_worker_tracking(conn) -> None:
    _ensure_column(conn, "agent_runs", "idempotency_key", "VARCHAR(64)")
    _ensure_column(conn, "agent_runs", "celery_task_id", "VARCHAR(36)")
    _ensure_index(conn, "ix_agent_runs_idempotency_key", "agent_runs", ["idempotency_key"])
    _ensure_index(
        conn,
        "ix_agent_runs_workspace_idempotency",
        "agent_runs",
        ["workspace_id", "idempotency_key"],
    )


def _m2_agent_runs_lease_expires_at(conn) -> None:
    _ensure_column(conn, "agent_runs", "lease_expires_at", "DATETIME")
    _ensure_index(conn, "ix_agent_runs_status_lease", "agent_runs", ["status", "lease_expires_at"])


def _m3_discovery_research_columns(conn) -> None:
    _ensure_column(conn, "discovered_topics", "idempotency_key", "VARCHAR(64)")
    _ensure_index(
        conn, "ix_discovered_topics_idempotency_key", "discovered_topics", ["idempotency_key"]
    )
    _ensure_column(conn, "research_reports", "attempt", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(conn, "research_reports", "retry_of_id", "VARCHAR(36)")
    _ensure_column(conn, "research_reports", "idempotency_key", "VARCHAR(64)")
    _ensure_column(conn, "research_reports", "celery_task_id", "VARCHAR(36)")
    _ensure_column(conn, "research_reports", "lease_expires_at", "DATETIME")
    _ensure_column(conn, "research_claims", "verification_note", "VARCHAR(1000)")
    _ensure_column(conn, "research_claims", "claim_metadata", "JSON")


def _m4_content_studio_parity(conn) -> None:
    _ensure_column(conn, "content_strategies", "hooks_payload", "JSON")
    _ensure_column(conn, "content_strategies", "selected_hook", "JSON")
    _ensure_column(conn, "content_strategies", "lease_expires_at", "DATETIME")
    _ensure_column(conn, "scripts", "revision", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(conn, "scripts", "latest_edit_source", "VARCHAR(20) NOT NULL DEFAULT 'ai'")
    _ensure_column(conn, "scripts", "lease_expires_at", "DATETIME")
    _ensure_column(conn, "script_versions", "restored_from_version", "INTEGER")
    _ensure_column(conn, "script_versions", "changed_section_ids", "JSON")
    _ensure_index(conn, "ix_scripts_workspace_id", "scripts", ["workspace_id"])
    _ensure_index(conn, "ix_script_versions_script_id", "script_versions", ["script_id"])
    _ensure_index(conn, "ix_storyboard_scenes_script_id", "storyboard_scenes", ["script_id"])
    _ensure_index(conn, "ix_content_metadata_script_id", "content_metadata", ["script_id"])


def _m5_media_and_video_parity(conn) -> None:
    _ensure_column(conn, "media_assets", "source_provenance", "JSON")
    _ensure_index(conn, "ix_media_assets_script_id", "media_assets", ["script_id"])
    _ensure_column(conn, "video_renders", "attempt", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(conn, "video_renders", "retry_of_id", "VARCHAR(36)")
    _ensure_column(conn, "video_renders", "lease_expires_at", "DATETIME")
    _ensure_column(conn, "video_renders", "render_duration_ms", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "video_renders", "agent_run_id", "VARCHAR(36)")
    _ensure_index(conn, "ix_video_renders_script_id", "video_renders", ["script_id"])
    _ensure_index(conn, "ix_video_renders_lease_expires_at", "video_renders", ["lease_expires_at"])


SQLITE_MIGRATIONS: tuple[SQLiteMigration, ...] = (
    SQLiteMigration(1, "0003_agent_runs_worker_tracking", _m1_agent_runs_worker_tracking),
    SQLiteMigration(2, "0004_agent_runs_lease_expires_at", _m2_agent_runs_lease_expires_at),
    SQLiteMigration(3, "0005_discovery_research_columns", _m3_discovery_research_columns),
    SQLiteMigration(4, "0006_content_studio_parity", _m4_content_studio_parity),
    SQLiteMigration(5, "0007_0008_media_and_video_parity", _m5_media_and_video_parity),
)

LATEST_SQLITE_SCHEMA_VERSION = SQLITE_MIGRATIONS[-1].version


def run_sqlite_migrations(target_engine: Engine) -> list[int]:
    """Apply any pending Lite Mode SQLite migrations and return applied version numbers."""
    if target_engine.dialect.name != "sqlite":
        return []

    applied_now: list[int] = []
    with target_engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS lite_schema_migrations ("
                "version INTEGER PRIMARY KEY, "
                "name VARCHAR(200) NOT NULL, "
                "applied_at VARCHAR(64) NOT NULL)"
            )
        )
        rows = conn.execute(text("SELECT version FROM lite_schema_migrations")).fetchall()
        existing = {int(r[0]) for r in rows}

        for migration in SQLITE_MIGRATIONS:
            if migration.version in existing:
                continue
            migration.apply(conn)
            conn.execute(
                text(
                    "INSERT INTO lite_schema_migrations (version, name, applied_at) "
                    "VALUES (:version, :name, :applied_at)"
                ),
                {
                    "version": migration.version,
                    "name": migration.name,
                    "applied_at": datetime.now(timezone.utc).isoformat(),
                },
            )
            conn.execute(text(f"PRAGMA user_version = {int(migration.version)}"))
            applied_now.append(migration.version)

    return applied_now
