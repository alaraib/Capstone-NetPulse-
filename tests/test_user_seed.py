from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.db.models import AlertRow, DeviceRow, UserRow
from app.security import verify_password
from scripts.seed_users import seed_users


def test_seed_users_is_idempotent_and_preserves_device_data(
    session_factory, monkeypatch
) -> None:
    admin_password = "DemoAdminPass9!"
    viewer_password = "DemoViewerPass8!"
    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", admin_password)
    monkeypatch.setenv("DEMO_VIEWER_PASSWORD", viewer_password)

    with session_factory.begin() as session:
        session.add(
            DeviceRow(
                device_id="RTR801",
                name="Original Router",
                device_type="router",
                ip_address="192.168.80.1",
                status="online",
            )
        )
        session.add(
            AlertRow(
                device_id="RTR801",
                message="Original alert",
                timestamp=datetime.now(UTC),
            )
        )

    assert seed_users() == (["admin", "viewer"], [])
    assert seed_users() == ([], ["admin", "viewer"])

    with session_factory() as session:
        users = {
            user.username: user for user in session.scalars(select(UserRow))
        }
        assert set(users) == {"admin", "viewer"}
        assert users["admin"].role == "admin" and users["admin"].is_active
        assert users["viewer"].role == "viewer" and users["viewer"].is_active
        assert verify_password(admin_password, users["admin"].hashed_password)
        assert verify_password(viewer_password, users["viewer"].hashed_password)
        assert admin_password not in users["admin"].hashed_password
        assert viewer_password not in users["viewer"].hashed_password
        assert session.scalar(select(DeviceRow.device_id)) == "RTR801"
        assert session.scalar(select(AlertRow.message)) == "Original alert"


def test_seed_requires_distinct_reasonable_local_passwords(monkeypatch) -> None:
    monkeypatch.delenv("DEMO_ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("DEMO_VIEWER_PASSWORD", raising=False)
    with pytest.raises(ValueError, match="DEMO_ADMIN_PASSWORD"):
        seed_users()

    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", "short")
    monkeypatch.setenv("DEMO_VIEWER_PASSWORD", "DemoViewerPass8!")
    with pytest.raises(ValueError, match="12-128 characters"):
        seed_users()

    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", "SameDemoPassword9!")
    monkeypatch.setenv("DEMO_VIEWER_PASSWORD", "SameDemoPassword9!")
    with pytest.raises(ValueError, match="different local passwords"):
        seed_users()