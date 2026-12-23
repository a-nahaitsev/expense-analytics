"""Shared fixtures. Tests run on an in-memory SQLite database, never on Postgres."""

import os

# Must be set before `app.db` is imported: it builds the engine at import time.
# Assigned (not setdefault) so a real DATABASE_URL in the shell is never used.
os.environ["DATABASE_URL"] = "sqlite://"
# The tests check the production default: no API docs.
os.environ.pop("ENABLE_API_DOCS", None)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import require_user
from app.db import Base, get_session
from app.main import app, import_gate


@pytest.fixture
def session_factory():
    """A fresh, empty database for every test."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    # Same session settings as the app, because duplicate detection depends on them.
    yield sessionmaker(bind=engine, autoflush=False, autocommit=False)
    engine.dispose()


@pytest.fixture
def client(session_factory):
    def override_get_session():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    import_gate.reset()
    # Token checks have their own tests in test_auth.py.
    app.dependency_overrides[require_user] = lambda: "test-user"
    # No `with` block: that would run the startup hook against app.db.engine.
    yield TestClient(app)
    app.dependency_overrides.clear()
