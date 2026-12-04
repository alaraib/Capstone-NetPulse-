from datetime import datetime
from ipaddress import IPv4Address
from typing import Literal
from unicodedata import category

from pydantic import BaseModel, ConfigDict, Field, field_validator

DeviceType = Literal["router", "switch", "server"]
DeviceStatus = Literal["online", "offline"]


class DeviceCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "device_id": "RTR101",
                "name": "Branch Router",
                "device_type": "router",
                "ip_address": "192.168.10.1",
                "status": "online",
            }
        },
    )

    device_id: str = Field(min_length=2, max_length=32, strict=True)
    name: str = Field(min_length=1, max_length=100, strict=True)
    device_type: DeviceType
    ip_address: IPv4Address
    status: DeviceStatus = "online"

    @field_validator("device_id")
    @classmethod
    def require_alphanumeric_device_id(cls, value: str) -> str:
        if (
            not value.isascii()
            or not value.isalnum()
            or not any(character.isalpha() for character in value)
            or not any(character.isdigit() for character in value)
        ):
            raise ValueError("Device ID must contain letters and numbers")
        return value

    @field_validator("ip_address", mode="before")
    @classmethod
    def require_ip_string(cls, value: object) -> object:
        if not isinstance(value, str):
            raise ValueError("IP address must be provided as a string")
        return value

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        if any(category(character) == "Cc" for character in value):
            raise ValueError("Name must not contain control characters")
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Name must not be blank")
        if len(cleaned) > 100:
            raise ValueError("Name must be at most 100 characters")
        return cleaned


class DeviceResponse(BaseModel):
    device_id: str
    name: str
    device_type: DeviceType
    ip_address: IPv4Address
    status: DeviceStatus


class DeviceSummary(BaseModel):
    total_devices: int
    online_count: int
    offline_count: int
    device_types: list[DeviceType]


class ProbeResponse(BaseModel):
    device_id: str
    reachable: bool
    simulated: bool


class StatusUpdate(BaseModel):
    model_config = ConfigDict(json_schema_extra={"example": {"status": "offline"}})

    status: DeviceStatus


class AlertResponse(BaseModel):
    device_id: str
    message: str
    timestamp: datetime


class AnalyticsAlertResponse(BaseModel):
    alert_id: int
    device_id: str
    device_name: str | None
    device_type: DeviceType | None
    message: str
    timestamp: datetime


class DeviceTypeAnalytics(BaseModel):
    device_type: DeviceType
    total_count: int
    online_count: int
    offline_count: int


class DeviceAlertAnalytics(BaseModel):
    device_id: str
    device_name: str
    device_type: DeviceType
    alert_count: int
    latest_alert: AnalyticsAlertResponse | None


class DeviceAnalyticsResponse(BaseModel):
    total_devices: int
    online_devices: int
    offline_devices: int
    total_alerts: int
    repeated_alert_device_count: int
    devices_by_type: list[DeviceTypeAnalytics]
    alert_counts_by_device: list[DeviceAlertAnalytics]
    repeated_alert_devices: list[DeviceAlertAnalytics]
    latest_alerts: list[AnalyticsAlertResponse]
