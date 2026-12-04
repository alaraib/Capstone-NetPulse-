import argparse
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete, select

from app.db import database
from app.db.models import AlertRow, DeviceRow


DEMO_PREFIX = "[H7-DEMO-"
DEMO_MESSAGES = (
    "[H7-DEMO-01] Analytics demonstration alert: threshold exceeded",
    "[H7-DEMO-02] Analytics demonstration alert: device unreachable",
    "[H7-DEMO-03] Analytics demonstration alert: recovery observed",
    "[H7-DEMO-04] Analytics demonstration alert: repeat condition",
)


def _demo_targets(devices: list[DeviceRow]) -> list[DeviceRow]:
    primary = next((device for device in devices if device.device_id == "RTR-401"), None)
    if primary is None:
        primary = next(
            (device for device in devices if device.device_type == "router"), devices[0]
        )

    others = [device for device in devices if device.device_id != primary.device_id]
    secondary = next(
        (device for device in others if device.device_type == "switch"),
        others[0] if others else primary,
    )
    remaining = [
        device
        for device in others
        if device.device_id != secondary.device_id
    ]
    tertiary = next(
        (device for device in remaining if device.device_type == "server"),
        remaining[0] if remaining else primary,
    )
    return [primary, secondary, tertiary, primary]


def seed_demo_alerts() -> tuple[list[int], int]:
    with contextmanager(database.get_session)() as session:
        devices = list(
            session.scalars(select(DeviceRow).order_by(DeviceRow.device_id))
        )
        if not devices:
            raise RuntimeError("Cannot seed demo alerts: no devices exist")

        existing_messages = {
            alert.message
            for alert in session.scalars(select(AlertRow))
            if alert.message.startswith(DEMO_PREFIX)
        }
        targets = _demo_targets(devices)
        now = datetime.now(UTC)
        new_alerts = []
        skipped = 0
        for index, (message, device) in enumerate(zip(DEMO_MESSAGES, targets, strict=True)):
            if message in existing_messages:
                skipped += 1
                continue
            alert = AlertRow(
                device_id=device.device_id,
                message=message,
                timestamp=now + timedelta(seconds=index),
            )
            session.add(alert)
            new_alerts.append(alert)

        session.flush()
        return [alert.id for alert in new_alerts], skipped


def cleanup_demo_alerts() -> int:
    with contextmanager(database.get_session)() as session:
        demo_ids = [
            alert.id
            for alert in session.scalars(select(AlertRow))
            if alert.message.startswith(DEMO_PREFIX)
        ]
        if not demo_ids:
            return 0
        result = session.execute(delete(AlertRow).where(AlertRow.id.in_(demo_ids)))
        return result.rowcount or 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed or remove Hands-on 7 demo alerts")
    parser.add_argument(
        "--cleanup",
        action="store_true",
        help="remove only alerts marked with the [H7-DEMO- prefix",
    )
    args = parser.parse_args()
    if args.cleanup:
        print(f"Removed demo alerts: {cleanup_demo_alerts()}")
    else:
        alert_ids, skipped = seed_demo_alerts()
        print(f"Inserted demo alert IDs: {alert_ids}; skipped: {skipped}")


if __name__ == "__main__":
    main()