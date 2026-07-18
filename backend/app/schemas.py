from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class TelemetryIn(BaseModel):
    device_id: str = Field(min_length=1, max_length=64)
    seq: int = Field(ge=0)
    uptime_ms: int | None = Field(default=None, ge=0)
    distance_mm: float | None = Field(default=None, ge=0, le=10000)
    water_level_mm: float = Field(ge=0, le=5000)
    rssi: int | None = Field(default=None, ge=-150, le=0)


class DemoTelemetryIn(BaseModel):
    water_level_mm: float = Field(ge=0, le=5000)
    vehicle_count: int | None = Field(default=None, ge=0, le=100)


class DemoVehicleIn(BaseModel):
    vehicle_count: int = Field(ge=0, le=100)


class OperatorActionIn(BaseModel):
    operator: str = Field(default="demo-operator", min_length=1, max_length=64)
    action: Literal["CONFIRM_CLOSE", "LIMIT_AND_VERIFY", "REJECT_CLOSE", "CONFIRM_REOPEN"]
    reason: str = Field(default="", max_length=500)
    device_id: str = Field(default="rein-node-01", min_length=1, max_length=64)


class RuleConfigIn(BaseModel):
    watch_level_mm: float = Field(ge=0, le=5000)
    close_level_mm: float = Field(ge=0, le=5000)
    reopen_level_mm: float = Field(ge=0, le=5000)
    rapid_rise_mm_min: float = Field(ge=0, le=5000)
    close_eta_seconds: int = Field(ge=5, le=3600)
    sensor_stale_seconds: int = Field(ge=1, le=300)
    video_stale_seconds: int = Field(ge=1, le=300)


class CommandAckIn(BaseModel):
    status: Literal["ACKNOWLEDGED", "FAILED"] = "ACKNOWLEDGED"
