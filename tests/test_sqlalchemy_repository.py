from datetime import timedelta

import pytest

from app.db import database
from app.models import DeviceCreate
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService


def test_persistence_across_sessions(session_factory) -> None:
    unit = database.get_session()
    service = DeviceService(SQLAlchemyDeviceRepository(next(unit)))
    device = DeviceCreate(
        device_id="RTR101",
        name="Router",
        device_type="router",
        ip_address="192.168.10.1",
    )
    service.register(device)
    with pytest.raises(StopIteration):
        next(unit)

    unit = database.get_session()
    service = DeviceService(SQLAlchemyDeviceRepository(next(unit)))
    assert service.get("RTR101").status == "online"
    service.update_status("RTR101", "offline")
    service.update_status("RTR101", "offline")
    with pytest.raises(StopIteration):
        next(unit)

    with session_factory() as session:
        service = DeviceService(SQLAlchemyDeviceRepository(session))
        assert service.get_device_summary().model_dump() == {
            "total_devices": 1,
            "online_count": 0,
            "offline_count": 1,
            "device_types": ["router"],
        }
        alerts = service.list_alerts()
        assert len(alerts) == 1
        assert alerts[0].device_id == "RTR101"
        assert alerts[0].timestamp.utcoffset() == timedelta(0)


def test_status_and_alert_rollback_together(session_factory) -> None:
    with session_factory.begin() as session:
        DeviceService(SQLAlchemyDeviceRepository(session)).register(
            DeviceCreate(
                device_id="RTR101",
                name="Router",
                device_type="router",
                ip_address="192.168.10.1",
            )
        )

    unit = database.get_session()
    session = next(unit)
    service = DeviceService(SQLAlchemyDeviceRepository(session))
    service.update_status("RTR101", "offline")
    session.flush()
    with pytest.raises(RuntimeError, match="injected failure"):
        unit.throw(RuntimeError("injected failure"))

    with session_factory() as session:
        service = DeviceService(SQLAlchemyDeviceRepository(session))
        assert service.get("RTR101").status == "online"
        assert service.list_alerts() == []
