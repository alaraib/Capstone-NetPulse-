import json
import re
from concurrent.futures import ThreadPoolExecutor

import pytest
import structlog
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.db import database
from app.logging_config import configure_logging
from app.main import app
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService


@pytest.fixture
def tracing_client(override_session, override_admin):
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


def read_events(capfd):
    return [
        json.loads(line)
        for line in capfd.readouterr().err.splitlines()
        if line.startswith("{")
    ]


@pytest.fixture
def device():
    return {
        "device_id": "RTR401",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.41",
        "status": "online",
    }


def test_rendered_logs_redact_sensitive_fields(capfd) -> None:
    configure_logging()
    structlog.get_logger("netpulse.test").info(
        "redaction_test",
        token="DEMO-DO-NOT-USE",
        device_id="RTR-TEST",
        Password="FAKE-PASSWORD",
    )
    output = capfd.readouterr().err
    assert "DEMO-DO-NOT-USE" not in output
    assert "FAKE-PASSWORD" not in output
    event = json.loads(output)
    assert event["token"] == event["Password"] == "***"
    assert event["device_id"] == "RTR-TEST"
    assert event["event"] == "redaction_test"
    assert event["level"] == "info"
    assert event["timestamp"]


def test_request_id_validation_and_context_cleanup(tracing_client, capfd) -> None:
    generated = tracing_client.get("/health")
    generated_id = generated.headers["X-Request-ID"]
    assert re.fullmatch(r"[0-9a-f]{32}", generated_id)
    assert read_events(capfd)[-1]["request_id"] == generated_id

    supplied = tracing_client.get(
        "/health?token=DEMO-DO-NOT-USE", headers={"X-Request-ID": "lab-trace-101"}
    )
    assert supplied.headers["X-Request-ID"] == "lab-trace-101"
    events = read_events(capfd)
    assert len(events) == 1
    assert events[0]["request_id"] == "lab-trace-101"
    assert events[0]["path"] == "/health"
    assert "DEMO-DO-NOT-USE" not in json.dumps(events)

    invalid = tracing_client.get("/health", headers={"X-Request-ID": "bad/request-id"})
    replacement = invalid.headers["X-Request-ID"]
    assert re.fullmatch(r"[0-9a-f]{32}", replacement)
    assert replacement not in {generated_id, "lab-trace-101"}
    events = read_events(capfd)
    assert events[0]["request_id"] == replacement
    assert "bad/request-id" not in json.dumps(events)


def test_concurrent_requests_keep_distinct_contexts(tracing_client, capfd) -> None:
    request_ids = [f"concurrent-{index}" for index in range(8)]

    def make_request(request_id):
        return tracing_client.get("/health", headers={"X-Request-ID": request_id})

    with ThreadPoolExecutor(max_workers=8) as executor:
        responses = list(executor.map(make_request, request_ids))
    assert [response.headers["X-Request-ID"] for response in responses] == request_ids
    events = read_events(capfd)
    assert len(events) == len(request_ids)
    assert {event["request_id"] for event in events} == set(request_ids)
    assert all(event["event"] == "request_completed" for event in events)


@pytest.mark.parametrize("invalid_id", ["", "x" * 65, "contains space", "bad/id"])
def test_invalid_request_ids_are_replaced(tracing_client, capfd, invalid_id) -> None:
    response = tracing_client.get("/health", headers={"X-Request-ID": invalid_id})
    replacement = response.headers["X-Request-ID"]
    assert re.fullmatch(r"[0-9a-f]{32}", replacement)
    assert read_events(capfd)[0]["request_id"] == replacement


def test_request_body_and_unsafe_device_id_not_logged(
    tracing_client, device, capfd
) -> None:
    device["device_id"] = "unsafe device id"
    device["name"] = "DEMO-PRIVATE-BODY"
    response = tracing_client.post("/devices", json=device)
    assert response.status_code == 422
    output = capfd.readouterr().err
    assert "DEMO-PRIVATE-BODY" not in output
    assert "unsafe device id" not in output

    device["status"] = "invalid"
    assert tracing_client.post("/devices", json=device).status_code == 422
    assert "DEMO-PRIVATE-BODY" not in capfd.readouterr().err


def test_correlated_business_events_and_single_alert(
    tracing_client, device, capfd
) -> None:
    headers = {"X-Request-ID": "registration-401"}
    assert (
        tracing_client.post("/devices", json=device, headers=headers).status_code == 201
    )
    events = read_events(capfd)
    assert [event["event"] for event in events] == [
        "device_registration_requested",
        "device_registered",
        "request_completed",
    ]
    assert all(event["request_id"] == "registration-401" for event in events)
    assert all(event["level"] == "info" and event["timestamp"] for event in events)

    headers = {"X-Request-ID": "lab-trace-401"}
    response = tracing_client.patch(
        "/devices/RTR401/status", json={"status": "offline"}, headers=headers
    )
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "lab-trace-401"
    events = read_events(capfd)
    assert [event["event"] for event in events] == [
        "device_status_changed",
        "offline_alert_created",
        "request_completed",
    ]
    assert all(event["request_id"] == "lab-trace-401" for event in events)
    assert events[-1]["path"] == "/devices/{device_id}/status"
    assert events[-1]["status_code"] == 200 and events[-1]["duration_ms"] >= 0
    assert (
        tracing_client.patch(
            "/devices/RTR401/status", json={"status": "offline"}
        ).status_code
        == 200
    )
    assert [event["event"] for event in read_events(capfd)] == ["request_completed"]
    assert len(tracing_client.get("/alerts").json()) == 1


def test_handled_errors_logged_once(tracing_client, device, capfd) -> None:
    missing = tracing_client.get(
        "/devices/unknown-404", headers={"X-Request-ID": "lab-trace-301"}
    )
    assert missing.status_code == 404
    events = read_events(capfd)
    assert [event["event"] for event in events] == [
        "device_not_found",
        "request_completed",
    ]
    assert events[0]["level"] == "warning" and events[0]["device_id"] == "unknown-404"
    assert events[0]["error_type"] == "DeviceNotFoundError"
    assert events[1]["status_code"] == 404
    assert all(event["request_id"] == "lab-trace-301" for event in events)

    assert tracing_client.post("/devices", json=device).status_code == 201
    read_events(capfd)
    assert tracing_client.post("/devices", json=device).status_code == 409
    events = read_events(capfd)
    assert [event["event"] for event in events] == [
        "device_registration_requested",
        "device_already_exists",
        "request_completed",
    ]
    assert (
        events[1]["level"] == "warning"
        and events[1]["error_type"] == "DeviceAlreadyExistsError"
    )


def test_commit_failure_logs_safe_error_and_returns_request_id(
    tracing_client, session_factory, monkeypatch, device, capfd
) -> None:
    class FailingSession(Session):
        def commit(self) -> None:
            self.flush()
            raise RuntimeError("DEMO-SECRET-DO-NOT-LOG")

    monkeypatch.setattr(
        database,
        "SessionLocal",
        sessionmaker(bind=session_factory.kw["bind"], class_=FailingSession),
    )
    response = tracing_client.post(
        "/devices", json=device, headers={"X-Request-ID": "failed-401"}
    )
    assert response.status_code == 500
    assert response.headers["X-Request-ID"] == "failed-401"
    events = read_events(capfd)
    assert "DEMO-SECRET-DO-NOT-LOG" not in json.dumps(events)
    failed = [event for event in events if event["event"] == "request_failed"]
    completed = [event for event in events if event["event"] == "request_completed"]
    assert len(failed) == len(completed) == 1
    assert failed[0]["level"] == "error" and failed[0]["error_type"] == "RuntimeError"
    assert failed[0]["stack_trace"] and failed[0]["request_id"] == "failed-401"
    assert (
        completed[0]["status_code"] == 500
        and completed[0]["request_id"] == "failed-401"
    )
    with session_factory() as session:
        assert DeviceService(SQLAlchemyDeviceRepository(session)).list() == []
