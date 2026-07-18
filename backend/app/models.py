from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String, Text, UniqueConstraint

from .db import Base


def utcnow() -> datetime:
    return datetime.utcnow()


class SensorReading(Base):
    __tablename__ = "sensor_readings"
    __table_args__ = (UniqueConstraint("device_id", "sequence", name="uq_device_sequence"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    tunnel_id = Column(String(64), nullable=False, index=True)
    device_id = Column(String(64), nullable=False, index=True)
    sequence = Column(Integer, nullable=False)
    uptime_ms = Column(Integer, nullable=True)
    distance_mm = Column(Float, nullable=True)
    water_level_mm = Column(Float, nullable=False)
    rssi = Column(Integer, nullable=True)
    quality = Column(String(8), nullable=False, default="A")
    received_at = Column(DateTime, nullable=False, default=utcnow, index=True)


class VehicleSnapshot(Base):
    __tablename__ = "vehicle_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tunnel_id = Column(String(64), nullable=False, index=True)
    vehicle_count = Column(Integer, nullable=False)
    track_ids_json = Column(Text, nullable=False, default="[]")
    stream_status = Column(String(32), nullable=False)
    captured_at = Column(DateTime, nullable=False, default=utcnow, index=True)


class RuleConfig(Base):
    __tablename__ = "rule_configs"

    id = Column(Integer, primary_key=True, default=1)
    tunnel_id = Column(String(64), nullable=False, unique=True)
    watch_level_mm = Column(Float, nullable=False)
    close_level_mm = Column(Float, nullable=False)
    reopen_level_mm = Column(Float, nullable=False)
    rapid_rise_mm_min = Column(Float, nullable=False)
    close_eta_seconds = Column(Integer, nullable=False)
    sensor_stale_seconds = Column(Integer, nullable=False)
    video_stale_seconds = Column(Integer, nullable=False)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class DecisionEvent(Base):
    __tablename__ = "decision_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tunnel_id = Column(String(64), nullable=False, index=True)
    state = Column(String(32), nullable=False, index=True)
    action = Column(String(32), nullable=False)
    rule_code = Column(String(64), nullable=False)
    data_quality = Column(String(8), nullable=False)
    evidence_json = Column(Text, nullable=False)
    snapshot_json = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)


class OperatorAction(Base):
    __tablename__ = "operator_actions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tunnel_id = Column(String(64), nullable=False, index=True)
    operator = Column(String(64), nullable=False)
    action = Column(String(32), nullable=False)
    reason = Column(String(500), nullable=False, default="")
    accepted = Column(Boolean, nullable=False)
    result_message = Column(String(500), nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)


class DeviceCommand(Base):
    __tablename__ = "device_commands"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tunnel_id = Column(String(64), nullable=False, index=True)
    device_id = Column(String(64), nullable=False, index=True)
    command = Column(String(32), nullable=False)
    payload_json = Column(Text, nullable=False, default="{}")
    status = Column(String(16), nullable=False, default="PENDING", index=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    acknowledged_at = Column(DateTime, nullable=True)


class AgentAssessment(Base):
    __tablename__ = "agent_assessments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tunnel_id = Column(String(64), nullable=False, index=True)
    source = Column(String(32), nullable=False)
    model = Column(String(128), nullable=False)
    recommendation = Column(String(32), nullable=False)
    request_json = Column(Text, nullable=False)
    result_json = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)
