import sys
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import database, models
from app.logging_config import configure_logging
from app.models import DeviceCreate
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService

DEMO_DEVICES = [
    ("Cisco-Core-Router-01", "router", "192.168.60.11", "online"),
    ("Branch-Router-02", "router", "192.168.60.12", "offline"),
    ("Office-Router-03", "router", "192.168.60.13", "online"),
    ("Edge-Router-04", "router", "192.168.60.14", "online"),
    ("Lab-Router-05", "router", "192.168.60.15", "offline"),
    ("Cisco-Edge-Switch-01", "switch", "10.20.60.21", "online"),
    ("Floor-Switch-02", "switch", "10.20.60.22", "online"),
    ("Branch-Switch-03", "switch", "10.20.60.23", "offline"),
    ("Lab-Switch-04", "switch", "10.20.60.24", "online"),
    ("Access-Switch-05", "switch", "10.20.60.25", "online"),
    ("App-Server-01", "server", "172.16.60.31", "online"),
    ("Database-Server-02", "server", "172.16.60.32", "online"),
    ("Backup-Server-03", "server", "172.16.60.33", "offline"),
    ("File-Server-04", "server", "172.16.60.34", "online"),
    ("Monitoring-Server-05", "server", "172.16.60.35", "online"),
]


def seed_devices() -> tuple[int, int]:
    models.Base.metadata.create_all(bind=database.engine)
    inserted = 0
    skipped = 0
    with contextmanager(database.get_session)() as session:
        service = DeviceService(SQLAlchemyDeviceRepository(session))
        existing = service.list()
        names = {device.name for device in existing}
        addresses = {str(device.ip_address) for device in existing}
        for name, device_type, ip_address, status in DEMO_DEVICES:
            if name in names or ip_address in addresses:
                skipped += 1
                continue
            service.register(
                DeviceCreate(
                    device_id=f"DEMO{uuid4().hex[:24]}1",
                    name=name,
                    device_type=device_type,
                    ip_address=ip_address,
                    status=status,
                )
            )
            names.add(name)
            addresses.add(ip_address)
            inserted += 1
    return inserted, skipped


if __name__ == "__main__":
    configure_logging()
    inserted, skipped = seed_devices()
    print(f"Inserted: {inserted}; skipped: {skipped}")
