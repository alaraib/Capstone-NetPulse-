from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.models import Base, DeviceRow


def main() -> None:
    with TemporaryDirectory() as directory:
        engine = create_engine(f"sqlite:///{Path(directory) / 'crud.db'}")
        try:
            Base.metadata.create_all(engine)
            sessions = sessionmaker(bind=engine)
            with sessions.begin() as session:
                session.add(
                    DeviceRow(
                        device_id="DEMO-1",
                        name="Demo Router",
                        device_type="router",
                        ip_address="192.168.10.1",
                        status="online",
                    )
                )
                print("Create: added DEMO-1")
            with sessions.begin() as session:
                device = session.get(DeviceRow, "DEMO-1")
                assert device is not None
                print(f"Read: {device.device_id} is {device.status}")
                device.status = "offline"
                print(f"Update: {device.device_id} is {device.status}")
            with sessions.begin() as session:
                device = session.get(DeviceRow, "DEMO-1")
                assert device is not None
                session.delete(device)
                print(f"Delete: removed {device.device_id}")
            with sessions() as session:
                assert session.get(DeviceRow, "DEMO-1") is None
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
