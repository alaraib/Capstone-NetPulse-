from app.models import DeviceCreate
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService
from scripts.seed_devices import DEMO_DEVICES, seed_devices


def test_seed_is_idempotent_and_preserves_existing_devices(session_factory) -> None:
    with session_factory.begin() as session:
        service = DeviceService(SQLAlchemyDeviceRepository(session))
        original = service.register(
            DeviceCreate(
                device_id="existinguuidstyleid1",
                name="Original",
                device_type="router",
                ip_address="192.168.10.1",
                status="online",
            )
        )

    assert seed_devices() == (15, 0)
    assert seed_devices() == (0, 15)

    with session_factory() as session:
        service = DeviceService(SQLAlchemyDeviceRepository(session))
        devices = service.list()
        assert service.get(original.device_id) == original
        assert len(devices) == 16
        assert {
            (device.name, device.device_type, str(device.ip_address), device.status)
            for device in devices
            if device.device_id != original.device_id
        } == set(DEMO_DEVICES)
        assert service.get_device_summary().offline_count == 4
        assert service.list_alerts() == []


def test_seed_skips_name_or_address_conflicts(session_factory) -> None:
    with session_factory.begin() as session:
        service = DeviceService(SQLAlchemyDeviceRepository(session))
        service.register(
            DeviceCreate(
                device_id="originalname1",
                name="Cisco-Core-Router-01",
                device_type="server",
                ip_address="10.0.0.1",
                status="offline",
            )
        )
        service.register(
            DeviceCreate(
                device_id="originalip1",
                name="Unrelated",
                device_type="server",
                ip_address="192.168.60.12",
                status="online",
            )
        )

    assert seed_devices() == (13, 2)
    assert seed_devices() == (0, 15)
    with session_factory() as session:
        service = DeviceService(SQLAlchemyDeviceRepository(session))
        assert service.get("originalname1").ip_address.exploded == "10.0.0.1"
        assert service.get("originalip1").name == "Unrelated"
        assert len(service.list()) == 15
        assert service.list_alerts() == []
