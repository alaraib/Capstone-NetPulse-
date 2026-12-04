import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import database, models


@pytest.fixture
def session_factory(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False}
    )
    models.Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", factory)
    yield factory
    engine.dispose()


@pytest.fixture
def override_session(session_factory):
    from app.db.database import get_session
    from app.main import app

    def override_get_session():
        yield from database.get_session()

    app.dependency_overrides[get_session] = override_get_session
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_session, None)


@pytest.fixture
def override_admin():
    from types import SimpleNamespace

    from app.auth import get_current_user
    from app.main import app

    admin = SimpleNamespace(
        id=1,
        username="test-admin",
        role="admin",
        is_active=True,
        hashed_password="not-used-by-these-tests",
    )
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        yield admin
    finally:
        app.dependency_overrides.pop(get_current_user, None)
