from __future__ import annotations

import structlog

from app.events import create_offline_alert
from app.logging_config import safe_device_id
from app.models import (
    AlertResponse,
    DeviceCreate,
    DeviceResponse,
    DeviceStatus,
    DeviceSummary,
    DeviceType,
)
from app.repositories.contracts import DeviceRepository

logger = structlog.get_logger("netpulse.service")
DEFAULT_PAGE_SIZE = 10


class DeviceAlreadyExistsError(Exception):
    def __init__(self, device_id: str) -> None:
        self.device_id = device_id
        super().__init__(f"Device {device_id} already exists")


class DeviceNotFoundError(Exception):
    def __init__(self, device_id: str) -> None:
        self.device_id = device_id
        super().__init__(f"Device {device_id} not found")


class DeviceIpAlreadyExistsError(Exception):
    def __init__(self, ip_address: str) -> None:
        self.ip_address = ip_address
        super().__init__(f"Device IP address {ip_address} already exists")


class DeviceService:
    def __init__(self, repository: DeviceRepository) -> None:
        self.repository = repository

    def register(self, device: DeviceCreate) -> DeviceResponse:
        if self.repository.get_device(device.device_id) is not None:
            raise DeviceAlreadyExistsError(device.device_id)
        ip_address = str(device.ip_address)
        if any(
            str(existing.ip_address) == ip_address
            for existing in self.repository.list_devices()
        ):
            raise DeviceIpAlreadyExistsError(ip_address)
        registered = self.repository.add_device(DeviceResponse(**device.model_dump()))
        logger.info("device_registered", device_id=safe_device_id(device.device_id))
        return registered

    def list(
        self,
        status: DeviceStatus | None = None,
        device_type: DeviceType | None = None,
        search: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> list[DeviceResponse]:
        devices = self.repository.list_devices()
        if status is not None:
            devices = [device for device in devices if device.status == status]
        if device_type is not None:
            devices = [
                device for device in devices if device.device_type == device_type
            ]
        if search:
            query = search.casefold()
            devices = [
                device
                for device in devices
                if any(
                    query in value.casefold()
                    for value in (
                        device.device_id,
                        device.name,
                        device.device_type,
                        str(device.ip_address),
                    )
                )
            ]
        devices.sort(key=lambda device: device.device_id)
        start = offset or 0
        if limit is None and offset is not None:
            limit = DEFAULT_PAGE_SIZE
        return devices[start:] if limit is None else devices[start : start + limit]

    def get_device_summary(self) -> DeviceSummary:
        devices = self.repository.list_devices()
        return DeviceSummary(
            total_devices=len(devices),
            online_count=sum(device.status == "online" for device in devices),
            offline_count=sum(device.status == "offline" for device in devices),
            device_types=sorted({device.device_type for device in devices}),
        )

    def get(self, device_id: str) -> DeviceResponse:
        device = self.repository.get_device(device_id)
        if device is None:
            raise DeviceNotFoundError(device_id)
        return device

    def update_status(self, device_id: str, status: DeviceStatus) -> DeviceResponse:
        previous = self.get(device_id)
        updated = self.repository.update_status(device_id, status)
        if previous.status != updated.status:
            logger.info(
                "device_status_changed",
                device_id=safe_device_id(device_id),
                status=updated.status,
            )
        if previous.status == "online" and updated.status == "offline":
            create_offline_alert(self.repository, device_id)
            logger.info("offline_alert_created", device_id=safe_device_id(device_id))
        return updated

    def list_alerts(self) -> list[AlertResponse]:
        return self.repository.list_alerts()
