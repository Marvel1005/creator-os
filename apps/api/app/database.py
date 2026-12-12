from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings

_is_sqlite = settings.database_url.startswith("sqlite")
if _is_sqlite and "///" in settings.database_url and ":memory:" not in settings.database_url:
    _sqlite_path = Path(settings.database_url.split("///", 1)[1].split("?", 1)[0])
    _sqlite_path.parent.mkdir(parents=True, exist_ok=True)

_engine_kwargs: dict = {"pool_pre_ping": True}
if _is_sqlite:
    _engine_kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}

engine = create_engine(settings.database_url, **_engine_kwargs)

if _is_sqlite:
    @event.listens_for(engine, "connect")
    def _configure_sqlite(dbapi_conn, _connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_sqlite_db(target_engine=None) -> list[int]:
    """Ensure tables exist and apply versioned SQLite upgrades in Lite Mode."""
    active_engine = target_engine or engine
    if active_engine.dialect.name != "sqlite":
        return []
    import app.models  # noqa: F401
    from app.sqlite_migrations import run_sqlite_migrations

    Base.metadata.create_all(bind=active_engine)
    return run_sqlite_migrations(active_engine)
