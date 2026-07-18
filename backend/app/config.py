from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / ".env")


def _as_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _as_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _as_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


def _as_int_list(name: str, default: tuple[int, ...]) -> tuple[int, ...]:
    raw = os.getenv(name, "")
    if not raw.strip():
        return default
    try:
        return tuple(int(item.strip()) for item in raw.split(",") if item.strip())
    except ValueError:
        return default


def _as_roi(name: str) -> tuple[tuple[float, float], ...]:
    default = ((0.02, 0.02), (0.98, 0.02), (0.98, 0.98), (0.02, 0.98))
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        points = json.loads(raw)
        return tuple((float(point[0]), float(point[1])) for point in points)
    except (TypeError, ValueError, json.JSONDecodeError, IndexError):
        return default


@dataclass(frozen=True)
class Settings:
    app_name: str = "REIN Tunnel Control Demo"
    tunnel_id: str = os.getenv("TUNNEL_ID", "rein-demo-tunnel")
    database_url: str = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{(BASE_DIR / 'data' / 'rein.db').as_posix()}",
    )
    device_api_key: str = os.getenv("DEVICE_API_KEY", "rein-demo-device-key")
    demo_mode: bool = _as_bool("DEMO_MODE", True)
    cors_origins: tuple[str, ...] = tuple(
        item.strip()
        for item in os.getenv(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",")
        if item.strip()
    )

    watch_level_mm: float = _as_float("WATCH_LEVEL_MM", 40.0)
    close_level_mm: float = _as_float("CLOSE_LEVEL_MM", 80.0)
    reopen_level_mm: float = _as_float("REOPEN_LEVEL_MM", 20.0)
    rapid_rise_mm_min: float = _as_float("RAPID_RISE_MM_MIN", 30.0)
    close_eta_seconds: int = _as_int("CLOSE_ETA_SECONDS", 60)
    sensor_stale_seconds: int = _as_int("SENSOR_STALE_SECONDS", 5)
    video_stale_seconds: int = _as_int("VIDEO_STALE_SECONDS", 4)

    video_enabled: bool = _as_bool("VIDEO_ENABLED", False)
    camera_source: str = os.getenv("CAMERA_SOURCE", "0")
    yolo_model: str = os.getenv("YOLO_MODEL", str(BASE_DIR.parent / "weights" / "toy_car.pt"))
    yolo_confidence: float = _as_float("YOLO_CONFIDENCE", 0.45)
    yolo_class_ids: tuple[int, ...] = _as_int_list("YOLO_CLASS_IDS", (0,))
    tunnel_roi: tuple[tuple[float, float], ...] = _as_roi("TUNNEL_ROI")

    agent_api_key: str = os.getenv("AGENT_API_KEY", "")
    agent_base_url: str = os.getenv("AGENT_BASE_URL", "https://api.deepseek.com/v1")
    agent_model: str = os.getenv("AGENT_MODEL", "deepseek-chat")
    agent_timeout_seconds: int = _as_int("AGENT_TIMEOUT_SECONDS", 20)


settings = Settings()

