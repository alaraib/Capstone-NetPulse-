from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import AlertRow, DeviceRow
from app.main import app
from app.repositories.analytics_repository import SQLAlchemyAnalyticsRepository
from scripts.seed_h7_demo_alerts import cleanup_demo_alerts, seed_demo_alerts


def _insert_analytics_sample(session_factory) -> None:
    with session_factory.begin() as session:
        session.add_all(
            [
                DeviceRow(
                    device_id="RTR201",
                    name="Core Router",
                    device_type="router",
                    ip_address="192.168.20.1",
                    status="online",
                ),
                DeviceRow(
                    device_id="RTR202",
                    name="Backup Router",
                    device_type="router",
                    ip_address="192.168.20.2",
                    status="online",
                ),
                DeviceRow(
                    device_id="SW201",
                    name="Floor Switch",
                    device_type="switch",
                    ip_address="192.168.20.3",
                    status="offline",
                ),
                DeviceRow(
                    device_id="SRV201",
                    name="App Server",
                    device_type="server",
                    ip_address="192.168.20.4",
                    status="online",
                ),
            ]
        )
        session.add_all(
            [
                AlertRow(
                    device_id="RTR201",
                    message="First router alert",
                    timestamp=datetime(2026, 1, 1, tzinfo=UTC),
                ),
                AlertRow(
                    device_id="RTR201",
                    message="Latest router alert",
                    timestamp=datetime(2026, 1, 2, tzinfo=UTC),
                ),
                AlertRow(
                    device_id="SW201",
                    message="Switch alert",
                    timestamp=datetime(2026, 1, 3, tzinfo=UTC),
                ),
                AlertRow(
                    device_id="ORPHAN1",
                    message="Alert whose device row is absent",
                    timestamp=datetime(2026, 1, 4, tzinfo=UTC),
                ),
            ]
        )


def test_analytics_empty_database(session_factory) -> None:
    with session_factory() as session:
        result = SQLAlchemyAnalyticsRepository(session).get_device_analytics()

    assert result.total_devices == 0
    assert result.online_devices == 0
    assert result.offline_devices == 0
    assert result.total_alerts == 0
    assert result.repeated_alert_device_count == 0
    assert result.devices_by_type == []
    assert result.alert_counts_by_device == []
    assert result.repeated_alert_devices == []
    assert result.latest_alerts == []


def test_analytics_aggregates_joins_and_latest_alerts(session_factory) -> None:
    _insert_analytics_sample(session_factory)

    with session_factory() as session:
        result = SQLAlchemyAnalyticsRepository(session).get_device_analytics()

    assert result.total_devices == 4
    assert result.online_devices == 3
    assert result.offline_devices == 1
    assert result.total_alerts == 4
    assert result.repeated_alert_device_count == 1
    assert [row.model_dump() for row in result.devices_by_type] == [
        {
            "device_type": "router",
            "total_count": 2,
            "online_count": 2,
            "offline_count": 0,
        },
        {
            "device_type": "server",
            "total_count": 1,
            "online_count": 1,
            "offline_count": 0,
        },
        {
            "device_type": "switch",
            "total_count": 1,
            "online_count": 0,
            "offline_count": 1,
        },
    ]

    alert_counts = {row.device_id: row for row in result.alert_counts_by_device}
    assert alert_counts["RTR201"].alert_count == 2
    assert alert_counts["RTR201"].latest_alert.message == "Latest router alert"
    assert alert_counts["RTR202"].alert_count == 0
    assert alert_counts["RTR202"].latest_alert is None
    assert result.repeated_alert_devices[0].device_id == "RTR201"
    assert result.repeated_alert_devices[0].alert_count == 2
    assert result.latest_alerts[0].device_id == "ORPHAN1"
    assert result.latest_alerts[0].device_name is None
    assert result.latest_alerts[1].message == "Switch alert"
    assert all(alert.timestamp.tzinfo is not None for alert in result.latest_alerts)


def test_analytics_api_uses_isolated_session(
    session_factory, override_session, override_admin
) -> None:
    _insert_analytics_sample(session_factory)

    with TestClient(app) as client:
        response = client.get(
            "/analytics/devices", headers={"X-Request-ID": "analytics-test-1"}
        )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "analytics-test-1"
    body = response.json()
    assert body["total_devices"] == 4
    assert body["total_alerts"] == 4
    assert body["repeated_alert_device_count"] == 1
    assert body["repeated_alert_devices"][0]["device_id"] == "RTR201"


def test_demo_alert_seed_is_repeatable_and_cleanup_is_scoped(session_factory) -> None:
    with session_factory.begin() as session:
        session.add_all(
            [
                DeviceRow(
                    device_id="RTR401",
                    name="Demo Router",
                    device_type="router",
                    ip_address="192.168.40.1",
                    status="offline",
                ),
                DeviceRow(
                    device_id="SW401",
                    name="Demo Switch",
                    device_type="switch",
                    ip_address="192.168.40.2",
                    status="online",
                ),
                DeviceRow(
                    device_id="SRV401",
                    name="Demo Server",
                    device_type="server",
                    ip_address="192.168.40.3",
                    status="online",
                ),
            ]
        )
        session.add(
            AlertRow(
                device_id="RTR401",
                message="Original learner alert",
                timestamp=datetime(2026, 1, 1, tzinfo=UTC),
            )
        )

    inserted_ids, skipped = seed_demo_alerts()
    repeated_ids, repeated_skipped = seed_demo_alerts()
    assert len(inserted_ids) == 4
    assert skipped == 0
    assert repeated_ids == []
    assert repeated_skipped == 4

    with session_factory() as session:
        device_states = {
            row.device_id: row.status for row in session.scalars(select(DeviceRow))
        }
        alerts = list(session.scalars(select(AlertRow).order_by(AlertRow.id)))
        assert len(device_states) == 3
        assert device_states == {
            "RTR401": "offline",
            "SW401": "online",
            "SRV401": "online",
        }
        assert sum(alert.message.startswith("[H7-DEMO-") for alert in alerts) == 4
        assert sum(alert.message == "Original learner alert" for alert in alerts) == 1
        counts = {}
        for alert in alerts:
            counts[alert.device_id] = counts.get(alert.device_id, 0) + 1
        assert counts["RTR401"] == 3

    assert cleanup_demo_alerts() == 4
    with session_factory() as session:
        remaining = list(session.scalars(select(AlertRow)))
        assert [alert.message for alert in remaining] == ["Original learner alert"]
        assert session.query(DeviceRow).count() == 3