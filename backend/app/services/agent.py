from __future__ import annotations

import json
from typing import Any

import httpx

from ..config import settings


ALLOWED_ACTIONS = {
    "KEEP_OPEN",
    "LIMIT_AND_VERIFY",
    "CLEAR_VEHICLES",
    "REQUEST_CLOSE",
    "KEEP_CLOSED",
    "VERIFY_REOPEN",
    "CHECK_SENSOR",
}


def _fallback(snapshot: dict[str, Any], reason: str = "") -> dict[str, Any]:
    decision = snapshot["decision"]
    water = snapshot["water"]
    video = snapshot["video"]
    uncertainties: list[str] = []
    if decision["data_quality"] != "A":
        uncertainties.append("当前数据质量未达到 A 级")
    if video["vehicle_count"] is None:
        uncertainties.append("缺少有效车辆数量")
    if reason:
        uncertainties.append(reason)
    return {
        "recommended_action": decision["action"],
        "summary": (
            f"规则状态为 {decision['state']}。当前水位 "
            f"{water['level_mm'] if water['level_mm'] is not None else '-'} mm，"
            f"上涨速度 {water['rise_rate_mm_min']:.1f} mm/min，"
            f"剩余车辆 {video['vehicle_count'] if video['vehicle_count'] is not None else '-'} 辆。"
        ),
        "evidence": decision["evidence"],
        "uncertainties": uncertainties,
        "human_checklist": [
            "确认入口和出口通道状态",
            "核对隧道内车辆是否已经清空",
            "记录操作人、动作和处置原因",
        ],
        "source": "local-rule-fallback",
        "model": "deterministic",
    }


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]
        cleaned = cleaned.rsplit("```", 1)[0]
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("Agent did not return a JSON object")
    return json.loads(cleaned[start : end + 1])


async def analyze(snapshot: dict[str, Any]) -> dict[str, Any]:
    if not settings.agent_api_key:
        return _fallback(snapshot, "未配置在线 Agent，当前为本地规则解释")

    system_prompt = (
        "你是城市下穿隧道封控辅助研判助手。规则引擎是安全边界，你不能直接控制道闸，"
        "也不能否定硬阈值。请根据结构化快照输出 JSON，不要输出 Markdown。字段必须是："
        "recommended_action、summary、evidence、uncertainties、human_checklist。"
        f"recommended_action 只能是 {sorted(ALLOWED_ACTIONS)} 之一。"
    )
    url = settings.agent_base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": settings.agent_model,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": json.dumps(snapshot, ensure_ascii=False),
            },
        ],
    }
    try:
        async with httpx.AsyncClient(timeout=settings.agent_timeout_seconds) as client:
            response = await client.post(
                url,
                headers={
                    "Authorization": f"Bearer {settings.agent_api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
            body = response.json()
            result = _extract_json(body["choices"][0]["message"]["content"])
    except (httpx.HTTPError, KeyError, ValueError, json.JSONDecodeError) as exc:
        return _fallback(snapshot, f"在线 Agent 调用失败：{type(exc).__name__}")

    action = str(result.get("recommended_action", ""))
    rule_action = snapshot["decision"]["action"]
    if action not in ALLOWED_ACTIONS or (
        rule_action in {"REQUEST_CLOSE", "CLEAR_VEHICLES"}
        and action not in {"REQUEST_CLOSE", "CLEAR_VEHICLES", "CHECK_SENSOR"}
    ):
        action = rule_action
        result.setdefault("uncertainties", []).append("Agent 建议与硬规则冲突，已采用规则结果")

    result["recommended_action"] = action
    result["summary"] = str(result.get("summary", ""))
    result["evidence"] = list(result.get("evidence", snapshot["decision"]["evidence"]))
    result["uncertainties"] = list(result.get("uncertainties", []))
    result["human_checklist"] = list(result.get("human_checklist", []))
    result["source"] = "online-agent"
    result["model"] = settings.agent_model
    return result

