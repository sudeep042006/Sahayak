"""Dual-database SQLAlchemy connection manager (PostgreSQL / SQLite fallback)."""

from collections.abc import Generator
import logging
from pathlib import Path

from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config.settings import DATA_DIR, SERVER_DIR, settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Declarative base for all Sahayak ORM models."""


def resolve_database_url(raw_url: str | None = None) -> tuple[str, str]:
    """Return (sqlalchemy_url, db_mode) supporting Supabase URIs and zero-key SQLite."""
    configured = (raw_url if raw_url is not None else settings.DATABASE_URL).strip()
    if not configured:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        # Matches sqlite:///./data/sahayak.db relative to /server regardless of cwd
        sqlite_file = (DATA_DIR / "sahayak.db").resolve()
        return f"sqlite:///{sqlite_file.as_posix()}", "sqlite"

    if configured.startswith("postgres://"):
        return configured.replace("postgres://", "postgresql+psycopg://", 1), "postgresql"

    if configured.startswith("postgresql://"):
        return configured.replace("postgresql://", "postgresql+psycopg://", 1), "postgresql"

    if configured.startswith("postgresql+"):
        return configured, "postgresql"

    if configured.startswith("sqlite:///./"):
        rel_path = configured.removeprefix("sqlite:///./")
        target = (SERVER_DIR / rel_path).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{target.as_posix()}", "sqlite"

    if configured.startswith("sqlite"):
        if configured != "sqlite:///:memory:":
            raw_path = configured.removeprefix("sqlite:///")
            if raw_path:
                Path(raw_path).parent.mkdir(parents=True, exist_ok=True)
        return configured, "sqlite"

    return configured, "external"


def build_engine(raw_url: str | None = None) -> tuple[Engine, str]:
    """Create a SQLAlchemy engine for PostgreSQL or SQLite, falling back if PG host is unreachable."""
    resolved_url, db_mode = resolve_database_url(raw_url)
    if db_mode == "sqlite":
        eng = create_engine(
            resolved_url,
            future=True,
            connect_args={"check_same_thread": False},
        )
        return eng, "sqlite"

    kwargs: dict = {"future": True, "pool_pre_ping": True}
    if db_mode == "postgresql":
        kwargs["connect_args"] = {"connect_timeout": 4}
    eng = create_engine(resolved_url, **kwargs)
    if raw_url is None and db_mode == "postgresql":
        try:
            with eng.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception as exc:
            logger.warning(
                "Configured PostgreSQL DATABASE_URL unreachable (%s); falling back to local SQLite.",
                exc,
            )
            eng.dispose()
            fallback_url, _ = resolve_database_url("")
            sqlite_eng = create_engine(
                fallback_url,
                future=True,
                connect_args={"check_same_thread": False},
            )
            return sqlite_eng, "sqlite"
    return eng, db_mode


engine, DB_MODE = build_engine()
DB_FALLBACK_ACTIVE = bool(settings.DATABASE_URL.strip()) and DB_MODE == "sqlite"
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


ADDITIVE_COLUMN_MIGRATIONS: dict[str, list[tuple[str, str]]] = {
    "pharmacies": [("distance_km", "FLOAT NOT NULL DEFAULT 1.2")],
    "usual_medicines": [
        ("remaining_tablets", "INTEGER NOT NULL DEFAULT 4"),
        ("total_tablets", "INTEGER NOT NULL DEFAULT 15"),
        ("last_purchased_days_ago", "INTEGER NOT NULL DEFAULT 14"),
    ],
    "orders": [
        ("symptom_note", "TEXT"),
        ("delivery_captain", "VARCHAR(120)"),
        ("delivery_address", "TEXT"),
        ("eta_minutes", "INTEGER"),
        ("prescribing_doctor_name", "VARCHAR(150)"),
        ("doctor_reg_number", "VARCHAR(80)"),
        ("doctor_verified", "BOOLEAN NOT NULL DEFAULT 0"),
    ],
    "voice_turn_logs": [("session_id", "VARCHAR(80)")],
    "voice_call_sessions": [
        ("conversation_json", "TEXT NOT NULL DEFAULT '[]'"),
        ("active_language", "VARCHAR(16) NOT NULL DEFAULT 'en-IN'"),
    ],
}


def _ensure_additive_columns(active_engine: Engine) -> None:
    """Safely add newly introduced columns when upgrading an existing database file."""
    inspector = inspect(active_engine)
    existing_tables = set(inspector.get_table_names())
    with active_engine.begin() as conn:
        for table_name, columns in ADDITIVE_COLUMN_MIGRATIONS.items():
            if table_name not in existing_tables:
                continue
            existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
            for col_name, col_ddl in columns:
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_ddl}"))


def init_db(target_engine: Engine | None = None) -> None:
    """Create all ORM tables and apply additive column upgrades safely."""
    active_engine = target_engine or engine
    Base.metadata.create_all(bind=active_engine)
    _ensure_additive_columns(active_engine)

