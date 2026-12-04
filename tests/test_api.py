import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.db import database
from app.main import app
from app.repositories.device_repository import InMemoryDeviceRepository
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.routes.devices import get_device_service
from app.services.device_service import DeviceService


@pytest.fixture(params=["memory", "sqlite"])
def client(request, override_session, override_admin):
    if request.param == "memory":
        service = DeviceService(InMemoryDeviceRepository())
        app.dependency_overrides[get_device_service] = lambda: service
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def test_endpoints_and_transition(client: TestClient) -> None:
    device = {
        "device_id": "RTR101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
        "status": "online",
    }
    assert client.get("/health").json() == {"status": "ok"}
    assert client.post("/devices", json=device).status_code == 201
    assert client.post("/devices", json=device).status_code == 409
    assert client.get("/devices").json() == [device]
    assert client.get("/devices/RTR101").json() == device
    assert client.get("/devices/missing").status_code == 404
    assert (
        client.patch("/devices/missing/status", json={"status": "offline"}).status_code
        == 404
    )
    for _ in range(2):
        response = client.patch("/devices/RTR101/status", json={"status": "offline"})
        assert response.status_code == 200
        assert response.json()["status"] == "offline"
    alerts = client.get("/alerts").json()
    assert len(alerts) == 1
    assert alerts[0]["device_id"] == "RTR101"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("ip_address", "::1"),
        ("ip_address", "999.1.1.1"),
        ("device_type", "desktop"),
        ("status", "unknown"),
        ("device_id", ""),
        ("device_id", "   "),
        ("device_id", "RTR-101"),
        ("device_id", "RTR_101"),
        ("device_id", "123456"),
        ("device_id", "Router"),
        ("device_id", "A" * 33),
        ("name", ""),
        ("name", "   "),
        ("name", "N" * 101),
        ("name", "Bad\nName"),
        ("name", "Bad\u0085Name"),
        ("name", 123),
        ("device_type", 42),
        ("ip_address", 1234),
    ],
)
def test_invalid_device_returns_422(client: TestClient, field: str, value: str) -> None:
    device = {
        "device_id": "RTR101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
        "status": "online",
    }
    device[field] = value
    assert client.post("/devices", json=device).status_code == 422


def test_registration_cleans_name_and_rejects_unknown_fields(
    client: TestClient,
) -> None:
    device = {
        "device_id": "RTR201",
        "name": "  Branch   Router  ",
        "device_type": "router",
        "ip_address": "192.168.20.1",
    }
    response = client.post("/devices", json=device)
    assert response.status_code == 201
    assert response.json()["name"] == "Branch Router"
    assert response.json()["status"] == "online"

    device["unexpected"] = "ignored fields should not be accepted"
    assert client.post("/devices", json=device).status_code == 422


def test_openapi_contract(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert sum(len(methods) for methods in paths.values()) == 11
    assert "get" in paths["/analytics/devices"]
    assert "post" in paths["/auth/login"]
    assert "get" in paths["/auth/me"]
    assert "get" in paths["/devices/summary"]
    assert "get" in paths["/devices/{device_id}/probe"]
    assert "409" in paths["/devices"]["post"]["responses"]
    assert "404" in paths["/devices/{device_id}"]["get"]["responses"]
    assert "404" in paths["/devices/{device_id}/status"]["patch"]["responses"]
    assert client.get("/docs").status_code == 200


def test_summary_probe_and_errors(client: TestClient) -> None:
    router = {
        "device_id": "RTR101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
        "status": "online",
    }
    switch = {
        "device_id": "SW102",
        "name": "Floor Switch",
        "device_type": "switch",
        "ip_address": "192.168.10.2",
        "status": "online",
    }
    assert client.get("/devices/summary").json() == {
        "total_devices": 0,
        "online_count": 0,
        "offline_count": 0,
        "device_types": [],
    }
    assert client.post("/devices", json=router).status_code == 201
    assert client.post("/devices", json=switch).status_code == 201
    duplicate_ip = client.post(
        "/devices",
        json={
            "device_id": "RTR103",
            "name": "Another Router",
            "device_type": "router",
            "ip_address": "192.168.10.1",
            "status": "online",
        },
    )
    assert duplicate_ip.status_code == 409
    assert duplicate_ip.json() == {
        "detail": "Device IP address 192.168.10.1 already exists"
    }

    duplicate = client.post("/devices", json=router)
    assert duplicate.status_code == 409
    assert duplicate.json() == {"detail": "Device RTR101 already exists"}
    assert client.get("/devices/summary").json() == {
        "total_devices": 2,
        "online_count": 2,
        "offline_count": 0,
        "device_types": ["router", "switch"],
    }
    assert (
        client.patch("/devices/RTR101/status", json={"status": "unknown"}).status_code
        == 422
    )
    for _ in range(2):
        assert (
            client.patch(
                "/devices/RTR101/status", json={"status": "offline"}
            ).status_code
            == 200
        )
    assert client.get("/devices/summary").json() == {
        "total_devices": 2,
        "online_count": 1,
        "offline_count": 1,
        "device_types": ["router", "switch"],
    }
    alerts = client.get("/alerts").json()
    assert len(alerts) == 1
    assert client.get("/devices/RTR101/probe").json() == {
        "device_id": "RTR101",
        "reachable": True,
        "simulated": True,
    }
    assert client.get("/devices/RTR101").json()["status"] == "offline"
    assert client.get("/alerts").json() == alerts
    missing = client.get("/devices/missing/probe")
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Device missing not found"}


def test_commit_failure_does_not_send_success(
    session_factory, override_session, override_admin, monkeypatch
) -> None:
    class FailingSession(Session):
        def commit(self) -> None:
            self.flush()
            raise RuntimeError("commit failed")

    monkeypatch.setattr(
        database,
        "SessionLocal",
        sessionmaker(bind=session_factory.kw["bind"], class_=FailingSession),
    )
    device = {
        "device_id": "RTR101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
        "status": "online",
    }
    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.post("/devices", json=device).status_code == 500
    with session_factory() as session:
        assert DeviceService(SQLAlchemyDeviceRepository(session)).list() == []


def test_device_list_filters_and_pagination(client: TestClient) -> None:
    for index in reversed(range(12)):
        response = client.post(
            "/devices",
            json={
                "device_id": f"DEV{index:02}",
                "name": f"{'Cisco' if index % 2 == 0 else 'Branch'}-{index:02}",
                "device_type": "router" if index % 2 == 0 else "switch",
                "ip_address": f"192.168.10.{index + 1}",
                "status": "offline" if index % 3 == 0 else "online",
            },
        )
        assert response.status_code == 201

    all_devices = client.get("/devices").json()
    assert [device["device_id"] for device in all_devices] == [
        f"DEV{index:02}" for index in range(12)
    ]
    assert len(client.get("/devices", params={"status": "offline"}).json()) == 4
    assert len(client.get("/devices", params={"device_type": "router"}).json()) == 6
    assert len(client.get("/devices", params={"search": "cIsCo"}).json()) == 6
    assert len(client.get("/devices", params={"search": "DEV0"}).json()) == 10
    assert client.get(
        "/devices", params={"status": "offline", "device_type": "router"}
    ).json() == [all_devices[0], all_devices[6]]
    assert client.get(
        "/devices",
        params={"status": "offline", "device_type": "router", "search": "cisco-06"},
    ).json() == [all_devices[6]]
    assert client.get("/devices", params={"search": "NoSuchDevice"}).json() == []
    assert (
        client.get("/devices", params={"limit": 5, "offset": 5}).json()
        == all_devices[5:10]
    )
    assert client.get("/devices", params={"limit": 5}).json() == all_devices[:5]
    assert client.get("/devices", params={"offset": 0}).json() == all_devices[:10]
    assert client.get("/devices", params={"offset": 5}).json() == all_devices[5:]
    assert client.get("/devices", params={"offset": 99}).json() == []
    for params in ({"limit": 0}, {"limit": 101}, {"offset": -1}):
        assert client.get("/devices", params=params).status_code == 422
