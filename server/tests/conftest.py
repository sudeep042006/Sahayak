"""Pytest fixtures providing isolated SQLite databases per test."""

from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

SERVER_ROOT = Path(__file__).resolve().parents[1]
if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVER_ROOT))

from app.config import database as db_config  # noqa: E402
from app.config.settings import settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.seed.seeder import seed_database  # noqa: E402


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, request):
    """Create a TestClient backed by an isolated temporary SQLite file with seeded data."""
    db_file = tmp_path / "test_sahayak.db"
    test_engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestingSessionLocal = sessionmaker(
        bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    monkeypatch.setattr(db_config, "engine", test_engine)
    monkeypatch.setattr(db_config, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr("app.main.SessionLocal", TestingSessionLocal)
    monkeypatch.setattr("app.main.init_db", lambda: db_config.Base.metadata.create_all(bind=test_engine))
    monkeypatch.setattr(settings, "SARVAM_API_KEY", "")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "")
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    app = create_app()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[db_config.get_db] = override_get_db
    # Existing service tests exercise multiple actors in a single scenario.
    # Session integration tests exercise the real policy with a cookie jar.
    if request.module.__name__.split(".")[-1] in {"test_sahayak", "test_workspace", "test_hands_free"}:
        from app.modules.workspace.session import guard
        app.dependency_overrides[guard] = lambda: None

    db_config.Base.metadata.create_all(bind=test_engine)
    with TestingSessionLocal() as db:
        seed_database(db)

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    test_engine.dispose()

