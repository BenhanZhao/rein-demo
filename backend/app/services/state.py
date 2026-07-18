from __future__ import annotations

import json
import threading
import time
from collections import deque
from datetime import datetime

from sqlalchemy.orm import Session

from ..config import settings
from ..db import SessionLocal
from ..models import (
    DecisionEvent,
    DeviceCommand,
    OperatorAction,
    RuleConfig,
    SensorReading,
    VehicleSnapshot,
)
from ..schemas import OperatorActionIn, RuleConfigIn, TelemetryIn
from .rules import Evaluation, RuleValues, evaluate


class RuntimeState:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._history: deque[tuple[float, float]] = deque(maxlen=120)
        self._device_id: str | None = None
        self._sequence: int | None = None
        self._uptime_ms: int | None = None
        self._distance_mm: float | None = None
        self._water_level_mm: float | None = None
        self._rssi: int | None = None
        self._last_sensor_at: datetime | None = None

        self._vehicle_count: int | None = None
        self._track_ids: list[int] = []
        self._video_status = "disabled" if not settings.video_enabled else "starting"
        self._last_video_at: datetime | None = None
        self._last_vehicle_persist = 0.0

        self._gate_state = "OPEN"
        self._decision_version = 0
        self._decision_signature: tuple[str, ...] | None = None
        self._evaluation: Evaluation | None = None
        self._agent_advice: dict | None = None
        self._rules = RuleValues(
            watch_level_mm=settings.watch_level_mm,
            close_level_mm=settings.close_level_mm,
            reopen_level_mm=settings.reopen_level_mm,
            rapid_rise_mm_min=settings.rapid_rise_mm_min,
            close_eta_seconds=settings.close_eta_seconds,
            sensor_stale_seconds=settings.sensor_stale_seconds,
            video_stale_seconds=settings.video_stale_seconds,
        )

    def initialize(self) -> None:
        with SessionLocal() as db, self._lock:
            rule_row = (
                db.query(RuleConfig)
                .filter(RuleConfig.tunnel_id == settings.tunnel_id)
                .one_or_none()
            )
            if rule_row is None:
                rule_row = RuleConfig(
                    id=1,
                    tunnel_id=settings.tunnel_id,
                    **self.rules_dict(),
                )
                db.add(rule_row)
            else:
                self._rules = self._rules_from_row(rule_row)

            latest_sensor = (
                db.query(SensorReading)
                .filter(SensorReading.tunnel_id == settings.tunnel_id)
                .order_by(SensorReading.received_at.desc())
                .first()
            )
            if latest_sensor:
                self._device_id = latest_sensor.device_id
                self._sequence = latest_sensor.sequence
                self._uptime_ms = latest_sensor.uptime_ms
                self._distance_mm = latest_sensor.distance_mm
                self._water_level_mm = latest_sensor.water_level_mm
                self._rssi = latest_sensor.rssi
                self._last_sensor_at = latest_sensor.received_at

            latest_vehicle = (
                db.query(VehicleSnapshot)
                .filter(VehicleSnapshot.tunnel_id == settings.tunnel_id)
                .order_by(VehicleSnapshot.captured_at.desc())
                .first()
            )
            if latest_vehicle:
                self._vehicle_count = latest_vehicle.vehicle_count
                self._track_ids = json.loads(latest_vehicle.track_ids_json or "[]")
                self._video_status = latest_vehicle.stream_status
                self._last_video_at = latest_vehicle.captured_at

            self._evaluate_locked(db, datetime.utcnow())
            db.commit()

    @staticmethod
    def _rules_from_row(row: RuleConfig) -> RuleValues:
        return RuleValues(
            watch_level_mm=row.watch_level_mm,
            close_level_mm=row.close_level_mm,
            reopen_level_mm=row.reopen_level_mm,
            rapid_rise_mm_min=row.rapid_rise_mm_min,
            close_eta_seconds=row.close_eta_seconds,
            sensor_stale_seconds=row.sensor_stale_seconds,
            video_stale_seconds=row.video_stale_seconds,
        )

    def rules_dict(self) -> dict:
        return {
            "watch_level_mm": self._rules.watch_level_mm,
            "close_level_mm": self._rules.close_level_mm,
            "reopen_level_mm": self._rules.reopen_level_mm,
            "rapid_rise_mm_min": self._rules.rapid_rise_mm_min,
            "close_eta_seconds": self._rules.close_eta_seconds,
            "sensor_stale_seconds": self._rules.sensor_stale_seconds,
            "video_stale_seconds": self._rules.video_stale_seconds,
        }

    def update_telemetry(self, db: Session, payload: TelemetryIn) -> dict:
        now = datetime.utcnow()
        with self._lock:
            duplicate = (
                db.query(SensorReading.id)
                .filter(
                    SensorReading.device_id == payload.device_id,
                    SensorReading.sequence == payload.seq,
                )
                .first()
                is not None
            )
            self._device_id = payload.device_id
            self._sequence = payload.seq
            self._uptime_ms = payload.uptime_ms
            self._distance_mm = payload.distance_mm
            self._water_level_mm = payload.water_level_mm
            self._rssi = payload.rssi
            self._last_sensor_at = now
            self._history.append((now.timestamp(), payload.water_level_mm))

            evaluation = self._evaluate_locked(db, now)
            if not duplicate:
                db.add(
                    SensorReading(
                        tunnel_id=settings.tunnel_id,
                        device_id=payload.device_id,
                        sequence=payload.seq,
                        uptime_ms=payload.uptime_ms,
                        distance_mm=payload.distance_mm,
                        water_level_mm=payload.water_level_mm,
                        rssi=payload.rssi,
                        quality=evaluation.data_quality,
                        received_at=now,
                    )
                )
            db.commit()
            snapshot = self._compose_snapshot_locked(now, evaluation)
            snapshot["accepted"] = True
            snapshot["duplicate"] = duplicate
            return snapshot

    def update_vehicle_count(
        self,
        vehicle_count: int,
        track_ids: list[int],
        stream_status: str = "online",
    ) -> None:
        now = datetime.utcnow()
        with SessionLocal() as db, self._lock:
            self._vehicle_count = max(0, int(vehicle_count))
            self._track_ids = sorted({int(track_id) for track_id in track_ids})
            self._video_status = stream_status
            self._last_video_at = now
            epoch = time.time()
            if epoch - self._last_vehicle_persist >= 1.0:
                db.add(
                    VehicleSnapshot(
                        tunnel_id=settings.tunnel_id,
                        vehicle_count=self._vehicle_count,
                        track_ids_json=json.dumps(self._track_ids),
                        stream_status=stream_status,
                        captured_at=now,
                    )
                )
                self._last_vehicle_persist = epoch
            self._evaluate_locked(db, now)
            db.commit()

    def update_video_status(self, status: str) -> None:
        with SessionLocal() as db, self._lock:
            self._video_status = status
            self._evaluate_locked(db, datetime.utcnow())
            db.commit()

    def get_snapshot(self) -> dict:
        now = datetime.utcnow()
        with SessionLocal() as db, self._lock:
            evaluation = self._evaluate_locked(db, now)
            db.commit()
            return self._compose_snapshot_locked(now, evaluation)

    def _evaluate_locked(self, db: Session, now: datetime) -> Evaluation:
        sensor_age = (
            (now - self._last_sensor_at).total_seconds()
            if self._last_sensor_at is not None
            else None
        )
        video_age = (
            (now - self._last_video_at).total_seconds()
            if self._last_video_at is not None
            else None
        )
        evaluation = evaluate(
            water_level_mm=self._water_level_mm,
            history=list(self._history),
            sensor_age_seconds=sensor_age,
            vehicle_count=self._vehicle_count,
            video_age_seconds=video_age,
            gate_state=self._gate_state,
            rules=self._rules,
        )
        signature = (
            evaluation.state,
            evaluation.action,
            evaluation.rule_code,
            evaluation.data_quality,
        )
        if signature != self._decision_signature:
            self._decision_signature = signature
            self._decision_version += 1
            self._agent_advice = None
            snapshot = self._compose_snapshot_locked(now, evaluation)
            db.add(
                DecisionEvent(
                    tunnel_id=settings.tunnel_id,
                    state=evaluation.state,
                    action=evaluation.action,
                    rule_code=evaluation.rule_code,
                    data_quality=evaluation.data_quality,
                    evidence_json=json.dumps(list(evaluation.evidence), ensure_ascii=False),
                    snapshot_json=json.dumps(snapshot, ensure_ascii=False),
                    created_at=now,
                )
            )
        self._evaluation = evaluation
        return evaluation

    def _compose_snapshot_locked(self, now: datetime, evaluation: Evaluation) -> dict:
        sensor_age = (
            round((now - self._last_sensor_at).total_seconds(), 2)
            if self._last_sensor_at
            else None
        )
        video_age = (
            round((now - self._last_video_at).total_seconds(), 2)
            if self._last_video_at
            else None
        )
        return {
            "tunnel_id": settings.tunnel_id,
            "server_time": now.isoformat(timespec="milliseconds") + "Z",
            "device": {
                "device_id": self._device_id,
                "sequence": self._sequence,
                "uptime_ms": self._uptime_ms,
                "rssi": self._rssi,
                "age_seconds": sensor_age,
                "online": sensor_age is not None and sensor_age <= self._rules.sensor_stale_seconds,
            },
            "water": {
                "level_mm": self._water_level_mm,
                "distance_mm": self._distance_mm,
                "rise_rate_mm_min": evaluation.rise_rate_mm_min,
                "eta_seconds": evaluation.eta_seconds,
            },
            "video": {
                "vehicle_count": self._vehicle_count,
                "track_ids": self._track_ids,
                "status": self._video_status,
                "age_seconds": video_age,
            },
            "decision": {
                "state": evaluation.state,
                "action": evaluation.action,
                "rule_code": evaluation.rule_code,
                "data_quality": evaluation.data_quality,
                "evidence": list(evaluation.evidence),
                "version": self._decision_version,
            },
            "gate": {"state": self._gate_state},
            "rules": self.rules_dict(),
            "agent": self._agent_advice,
        }

    def set_agent_advice(self, advice: dict) -> None:
        with self._lock:
            self._agent_advice = advice

    def update_rules(self, db: Session, payload: RuleConfigIn) -> dict:
        if not payload.reopen_level_mm < payload.watch_level_mm < payload.close_level_mm:
            raise ValueError("阈值必须满足：解封线 < 关注线 < 封闭线")
        with self._lock:
            self._rules = RuleValues(**payload.model_dump())
            row = (
                db.query(RuleConfig)
                .filter(RuleConfig.tunnel_id == settings.tunnel_id)
                .one_or_none()
            )
            if row is None:
                row = RuleConfig(id=1, tunnel_id=settings.tunnel_id)
                db.add(row)
            for key, value in payload.model_dump().items():
                setattr(row, key, value)
            row.updated_at = datetime.utcnow()
            self._evaluate_locked(db, row.updated_at)
            db.commit()
            return self.get_snapshot()

    def apply_operator_action(self, db: Session, payload: OperatorActionIn) -> dict:
        now = datetime.utcnow()
        accepted = False
        message = "操作未执行"
        command: DeviceCommand | None = None
        with self._lock:
            evaluation = self._evaluation or self._evaluate_locked(db, now)
            if payload.action == "CONFIRM_CLOSE":
                if self._vehicle_count is None:
                    message = "车辆检测数据不可用，禁止确认封闭"
                elif self._vehicle_count > 0:
                    message = f"隧道内仍有 {self._vehicle_count} 辆车，禁止落闸"
                elif evaluation.state not in {"CLOSE_RECOMMENDED", "EVACUATE"}:
                    message = "当前规则状态不支持封闭"
                else:
                    accepted = True
                    message = "封闭命令已下发"
                    self._gate_state = "CLOSED"
                    command = DeviceCommand(
                        tunnel_id=settings.tunnel_id,
                        device_id=payload.device_id,
                        command="CLOSE_GATE",
                        payload_json='{"gate":"closed","alarm":true}',
                    )
            elif payload.action == "CONFIRM_REOPEN":
                if self._gate_state != "CLOSED":
                    message = "道闸当前未关闭"
                elif self._water_level_mm is None or self._water_level_mm > self._rules.reopen_level_mm:
                    message = "水位尚未降到解封线"
                else:
                    accepted = True
                    message = "解封命令已下发"
                    self._gate_state = "OPEN"
                    command = DeviceCommand(
                        tunnel_id=settings.tunnel_id,
                        device_id=payload.device_id,
                        command="OPEN_GATE",
                        payload_json='{"gate":"open","alarm":false}',
                    )
            elif payload.action == "LIMIT_AND_VERIFY":
                accepted = True
                message = "已记录限行核查动作"
                command = DeviceCommand(
                    tunnel_id=settings.tunnel_id,
                    device_id=payload.device_id,
                    command="WARNING_MODE",
                    payload_json='{"yellow":true,"buzzer":true}',
                )
            elif payload.action == "REJECT_CLOSE":
                accepted = True
                message = "已记录暂不封闭及原因"

            db.add(
                OperatorAction(
                    tunnel_id=settings.tunnel_id,
                    operator=payload.operator,
                    action=payload.action,
                    reason=payload.reason,
                    accepted=accepted,
                    result_message=message,
                    created_at=now,
                )
            )
            if command is not None:
                db.add(command)
            evaluation = self._evaluate_locked(db, now)
            db.commit()
            return {
                "accepted": accepted,
                "message": message,
                "snapshot": self._compose_snapshot_locked(now, evaluation),
            }


runtime_state = RuntimeState()
