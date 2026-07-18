from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Sequence


@dataclass(frozen=True)
class RuleValues:
    watch_level_mm: float
    close_level_mm: float
    reopen_level_mm: float
    rapid_rise_mm_min: float
    close_eta_seconds: int
    sensor_stale_seconds: int
    video_stale_seconds: int


@dataclass(frozen=True)
class Evaluation:
    state: str
    action: str
    rule_code: str
    data_quality: str
    evidence: tuple[str, ...]
    rise_rate_mm_min: float
    eta_seconds: int | None

    def to_dict(self) -> dict:
        data = asdict(self)
        data["evidence"] = list(self.evidence)
        return data


def calculate_rise_rate(history: Sequence[tuple[float, float]]) -> float:
    """Return least-squares water rise rate in millimetres per minute."""
    if len(history) < 2:
        return 0.0
    start = history[0][0]
    points = [(timestamp - start, level) for timestamp, level in history]
    if points[-1][0] < 1.5:
        return 0.0
    mean_x = sum(point[0] for point in points) / len(points)
    mean_y = sum(point[1] for point in points) / len(points)
    denominator = sum((point[0] - mean_x) ** 2 for point in points)
    if denominator <= 0:
        return 0.0
    slope_mm_second = sum(
        (point[0] - mean_x) * (point[1] - mean_y) for point in points
    ) / denominator
    return round(slope_mm_second * 60, 2)


def evaluate(
    *,
    water_level_mm: float | None,
    history: Sequence[tuple[float, float]],
    sensor_age_seconds: float | None,
    vehicle_count: int | None,
    video_age_seconds: float | None,
    gate_state: str,
    rules: RuleValues,
) -> Evaluation:
    evidence: list[str] = []
    rise_rate = calculate_rise_rate(history)

    if water_level_mm is None or sensor_age_seconds is None:
        return Evaluation(
            state="DATA_MISSING",
            action="CHECK_SENSOR",
            rule_code="NO_SENSOR_DATA",
            data_quality="C",
            evidence=("尚未收到水位设备数据",),
            rise_rate_mm_min=0.0,
            eta_seconds=None,
        )

    data_quality = "A"
    if sensor_age_seconds > rules.sensor_stale_seconds:
        return Evaluation(
            state="DATA_ERROR",
            action="CHECK_SENSOR",
            rule_code="SENSOR_STALE",
            data_quality="C",
            evidence=(f"水位数据已中断 {sensor_age_seconds:.1f} 秒",),
            rise_rate_mm_min=rise_rate,
            eta_seconds=None,
        )

    if video_age_seconds is None or video_age_seconds > rules.video_stale_seconds:
        data_quality = "B"
        evidence.append("车辆视频数据不可用或已过期")

    eta_seconds = None
    if rise_rate > 0.5 and water_level_mm < rules.close_level_mm:
        eta_seconds = max(
            0,
            round((rules.close_level_mm - water_level_mm) / rise_rate * 60),
        )

    evidence.append(f"当前水位 {water_level_mm:.1f} mm")
    evidence.append(f"上涨速度 {rise_rate:.1f} mm/min")
    if eta_seconds is not None:
        evidence.append(f"预计 {eta_seconds} 秒到达封闭线")
    if vehicle_count is not None:
        evidence.append(f"隧道内剩余车辆 {vehicle_count} 辆")

    if gate_state == "CLOSED":
        if water_level_mm <= rules.reopen_level_mm and rise_rate <= 0:
            return Evaluation(
                "REOPEN_CHECK",
                "VERIFY_REOPEN",
                "REOPEN_LEVEL_STABLE",
                data_quality,
                tuple(evidence),
                rise_rate,
                eta_seconds,
            )
        return Evaluation(
            "CLOSED",
            "KEEP_CLOSED",
            "GATE_ALREADY_CLOSED",
            data_quality,
            tuple(evidence),
            rise_rate,
            eta_seconds,
        )

    close_triggered = (
        water_level_mm >= rules.close_level_mm
        or (eta_seconds is not None and eta_seconds <= rules.close_eta_seconds)
    )
    if close_triggered:
        if vehicle_count is None or vehicle_count > 0:
            return Evaluation(
                "EVACUATE",
                "CLEAR_VEHICLES",
                "CLOSE_TRIGGER_VEHICLES_PRESENT",
                data_quality,
                tuple(evidence),
                rise_rate,
                eta_seconds,
            )
        return Evaluation(
            "CLOSE_RECOMMENDED",
            "REQUEST_CLOSE",
            "CLOSE_TRIGGER_TUNNEL_CLEAR",
            data_quality,
            tuple(evidence),
            rise_rate,
            eta_seconds,
        )

    if water_level_mm >= rules.watch_level_mm or rise_rate >= rules.rapid_rise_mm_min:
        return Evaluation(
            "VERIFY",
            "LIMIT_AND_VERIFY",
            "WATCH_OR_RAPID_RISE",
            data_quality,
            tuple(evidence),
            rise_rate,
            eta_seconds,
        )

    return Evaluation(
        "NORMAL",
        "KEEP_OPEN",
        "BELOW_WATCH_LEVEL",
        data_quality,
        tuple(evidence),
        rise_rate,
        eta_seconds,
    )
