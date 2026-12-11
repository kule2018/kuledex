"""业务逻辑层：网关安全策略（出口 IP 白名单、工作时间、风险阈值）。

策略保存在 system_setting 的 limits 分组，热更新后立即生效。
"""

from __future__ import annotations

import ipaddress
from datetime import datetime

from app.core.errors import ForbiddenError
from app.runtime import runtime_limits

# 命中的风险类型 → 风险分值映射
RISK_SCORE = {
    "burst_traffic": 85,
    "credential_leak": 92,
    "high_cost": 76,
    "failure_rate": 68,
    "off_hours": 55,
}


def egress_cidrs() -> list[str]:
    """当前生效的公司出口 IP 段白名单。"""
    raw = runtime_limits.get("egress_ip_cidrs", [])
    if isinstance(raw, str):
        return [part.strip() for part in raw.replace("\n", ",").split(",") if part.strip()]
    if isinstance(raw, list):
        return [str(part).strip() for part in raw if str(part).strip()]
    return []


def normalize_cidrs(raw: object) -> list[str]:
    """把多行文本或逗号分隔的 IP 段规范化为去重后的列表。"""
    if isinstance(raw, list):
        parts = [str(item).strip() for item in raw]
    else:
        parts = str(raw or "").replace("\r", "").replace("\n", ",").split(",")
    result: list[str] = []
    for part in parts:
        value = part.strip()
        if value and value not in result:
            result.append(value)
    return result


def work_hours() -> tuple[int, int]:
    """当前生效的工作时间区间（本地小时）。"""
    start = int(runtime_limits.get("work_hours_start", 9))
    end = int(runtime_limits.get("work_hours_end", 21))
    return max(0, min(24, start)), max(0, min(24, end))


def risk_alert_threshold() -> int:
    """当前生效的风险告警阈值（分）。"""
    return int(runtime_limits.get("risk_alert_threshold", 70))


def ip_in_egress(ip: str) -> bool:
    """判断来源 IP 是否落在公司出口 IP 段白名单内。

    白名单为空表示不启用该策略；解析失败的 IP 视为不命中。
    """
    cidrs = egress_cidrs()
    if not cidrs or not ip:
        return False
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    for cidr in cidrs:
        try:
            if address in ipaddress.ip_network(cidr, strict=False):
                return True
        except ValueError:
            continue
    return False


def assert_egress_allowed(ip: str) -> None:
    """非公司出口 IP 的调用直接拒绝。"""
    cidrs = egress_cidrs()
    if not cidrs:
        return
    if not ip_in_egress(ip):
        raise ForbiddenError("来源 IP 不在公司出口 IP 段白名单内，已拒绝")


def is_off_hours(now: datetime | None = None) -> bool:
    """判断当前是否处于非工作时间（跨零点区间同样成立）。"""
    start, end = work_hours()
    if start == end:
        return False
    current = (now or datetime.now()).hour
    if start < end:
        return not (start <= current < end)
    return not (current >= start or current < end)
