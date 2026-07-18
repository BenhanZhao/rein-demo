from __future__ import annotations

import asyncio
import json
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db, init_db
from .models import AgentAssessment, DecisionEvent, DeviceCommand, OperatorAction
from .schemas import (
    CommandAckIn,
    DemoTelemetryIn,
    DemoVehicleIn,
    OperatorActionIn,
    RuleConfigIn,
    TelemetryIn,
)
from .services.agent import analyze
from .services.state import runtime_state
from .services.video import video_worker


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    runtime_state.initialize()
    video_worker.start()
    yield
    video_worker.stop()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type", "X-Device-Key"],
)


def verify_device_key(x_device_key: str | None = Header(default=None, alias="X-Device-Key")) -> None:
    if settings.device_api_key and x_device_key != settings.device_api_key:
        raise HTTPException(status_code=401, detail="Invalid device key")


@app.get("/api/v1/health")
def health() -> dict:
    return {"status": "ok", "time": datetime.utcnow().isoformat() + "Z"}


@app.get("/api/v1/state")
def current_state() -> dict:
    return runtime_state.get_snapshot()


@app.post("/api/v1/telemetry/water", dependencies=[Depends(verify_device_key)])
def ingest_water(payload: TelemetryIn, db: Session = Depends(get_db)) -> dict:
    snapshot = runtime_state.update_telemetry(db, payload)
    command = (
        db.query(DeviceCommand)
        .filter(
            DeviceCommand.device_id == payload.device_id,
            DeviceCommand.status == "PENDING",
        )
        .order_by(DeviceCommand.id.desc())
        .first()
    )
    snapshot["pending_command"] = command_to_dict(command) if command else None
    return snapshot


@app.get("/api/v1/device/commands/latest", dependencies=[Depends(verify_device_key)])
def latest_command(device_id: str, db: Session = Depends(get_db)) -> dict:
    command = (
        db.query(DeviceCommand)
        .filter(
            DeviceCommand.device_id == device_id,
            DeviceCommand.status == "PENDING",
        )
        .order_by(DeviceCommand.id.desc())
        .first()
    )
    return {"command": command_to_dict(command) if command else None}


@app.post("/api/v1/device/commands/{command_id}/ack", dependencies=[Depends(verify_device_key)])
def acknowledge_command(
    command_id: int,
    payload: CommandAckIn,
    db: Session = Depends(get_db),
) -> dict:
    command = db.query(DeviceCommand).filter(DeviceCommand.id == command_id).one_or_none()
    if command is None:
        raise HTTPException(status_code=404, detail="Command not found")
    command.status = payload.status
    command.acknowledged_at = datetime.utcnow()
    db.commit()
    return {"accepted": True, "status": command.status}


@app.post("/api/v1/operator/actions")
def operator_action(payload: OperatorActionIn, db: Session = Depends(get_db)) -> dict:
    return runtime_state.apply_operator_action(db, payload)


@app.get("/api/v1/rules")
def get_rules() -> dict:
    return runtime_state.get_snapshot()["rules"]


@app.put("/api/v1/rules")
def update_rules(payload: RuleConfigIn, db: Session = Depends(get_db)) -> dict:
    try:
        return runtime_state.update_rules(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/agent/analyze")
async def analyze_state(db: Session = Depends(get_db)) -> dict:
    snapshot = runtime_state.get_snapshot()
    advice = await analyze(snapshot)
    runtime_state.set_agent_advice(advice)
    db.add(
        AgentAssessment(
            tunnel_id=settings.tunnel_id,
            source=advice["source"],
            model=advice["model"],
            recommendation=advice["recommended_action"],
            request_json=json.dumps(snapshot, ensure_ascii=False),
            result_json=json.dumps(advice, ensure_ascii=False),
        )
    )
    db.commit()
    return advice


@app.get("/api/v1/events")
def events(limit: int = 50, db: Session = Depends(get_db)) -> list[dict]:
    safe_limit = max(1, min(limit, 200))
    items: list[dict] = []
    decisions = db.query(DecisionEvent).order_by(DecisionEvent.id.desc()).limit(safe_limit).all()
    actions = db.query(OperatorAction).order_by(OperatorAction.id.desc()).limit(safe_limit).all()
    assessments = db.query(AgentAssessment).order_by(AgentAssessment.id.desc()).limit(safe_limit).all()

    for row in decisions:
        items.append(
            {
                "id": f"decision-{row.id}",
                "type": "decision",
                "title": row.state,
                "detail": row.rule_code,
                "status": row.data_quality,
                "created_at": row.created_at.isoformat() + "Z",
            }
        )
    for row in actions:
        items.append(
            {
                "id": f"operator-{row.id}",
                "type": "operator",
                "title": row.action,
                "detail": row.result_message,
                "status": "accepted" if row.accepted else "rejected",
                "created_at": row.created_at.isoformat() + "Z",
            }
        )
    for row in assessments:
        items.append(
            {
                "id": f"agent-{row.id}",
                "type": "agent",
                "title": row.recommendation,
                "detail": f"{row.source} / {row.model}",
                "status": row.source,
                "created_at": row.created_at.isoformat() + "Z",
            }
        )
    return sorted(items, key=lambda item: item["created_at"], reverse=True)[:safe_limit]


@app.post("/api/v1/demo/telemetry")
def demo_telemetry(payload: DemoTelemetryIn, db: Session = Depends(get_db)) -> dict:
    if not settings.demo_mode:
        raise HTTPException(status_code=404, detail="Demo controls are disabled")
    sequence = int(time.time() * 1000)
    runtime_state.update_telemetry(
        db,
        TelemetryIn(
            device_id="demo-simulator",
            seq=sequence,
            uptime_ms=sequence,
            distance_mm=None,
            water_level_mm=payload.water_level_mm,
            rssi=-42,
        ),
    )
    if payload.vehicle_count is not None:
        runtime_state.update_vehicle_count(
            payload.vehicle_count,
            list(range(1, payload.vehicle_count + 1)),
            "simulated",
        )
    return runtime_state.get_snapshot()


@app.post("/api/v1/demo/vehicle")
def demo_vehicle(payload: DemoVehicleIn) -> dict:
    if not settings.demo_mode:
        raise HTTPException(status_code=404, detail="Demo controls are disabled")
    runtime_state.update_vehicle_count(
        payload.vehicle_count,
        list(range(1, payload.vehicle_count + 1)),
        "simulated",
    )
    return runtime_state.get_snapshot()


@app.get("/api/v1/video/stream.mjpeg")
async def video_stream() -> StreamingResponse:
    if video_worker.latest_jpeg() is None:
        raise HTTPException(status_code=503, detail="Video stream is not ready")

    async def generate():
        while True:
            frame = video_worker.latest_jpeg()
            if frame:
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
            await asyncio.sleep(0.08)

    return StreamingResponse(
        generate(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.websocket("/ws/live")
async def live_socket(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        while True:
            await websocket.send_json(runtime_state.get_snapshot())
            await asyncio.sleep(0.5)
    except (WebSocketDisconnect, RuntimeError):
        return


def command_to_dict(command: DeviceCommand) -> dict:
    return {
        "id": command.id,
        "command": command.command,
        "payload": json.loads(command.payload_json or "{}"),
        "created_at": command.created_at.isoformat() + "Z",
    }


frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
