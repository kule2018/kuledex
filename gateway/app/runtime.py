"""运行时热更新参数与进程内限流器。

本地演示模式使用进程内字典实现 RPM 滑窗与并发计数；
生产环境可整体替换为 Redis + Lua 原子脚本，对外接口保持不变。
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from app.core.config import get_settings
from app.core.errors import RateLimitError

settings = get_settings()

# 管理面热更新后的运行时参数；网关主链路读取此处而非启动快照。
runtime_limits: dict[str, object] = {
    "max_concurrency": settings.rate_limit_default_concurrency,
    "rpm": settings.rate_limit_default_rpm,
    "timeout_ms": settings.http_timeout_seconds * 1000,
    "retry_times": 1,
    "circuit_error_rate": settings.circuit_error_rate,
    "circuit_min_samples": settings.circuit_min_samples,
    "circuit_cooldown_seconds": settings.circuit_cooldown_seconds,
    # 网关安全策略：公司出口 IP 段（白名单，逗号或换行分隔）
    "egress_ip_cidrs": ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.1/32"],
    # 工作时间区间（本地小时，0-24；用于非工作时间调用的风险判定）
    "work_hours_start": 9,
    "work_hours_end": 21,
    # 风险告警阈值（分，>= 阈值触发告警）
    "risk_alert_threshold": 70,
}
runtime_working: dict[str, object] = {
    "default_max_tokens": settings.default_max_tokens,
    "max_messages": settings.max_messages,
    "max_body_bytes": settings.max_request_body_bytes,
}

_rate_lock = threading.Lock()
_rate_windows: dict[str, deque[float]] = defaultdict(deque)
_concurrency: dict[str, int] = defaultdict(int)


def rate_check(key: str, limit: int, window: int = 60) -> None:
    """固定窗口滑动计数，超过阈值直接抛出限流异常。"""
    now = time.time()
    with _rate_lock:
        bucket = _rate_windows[key]
        while bucket and bucket[0] <= now - window:
            bucket.popleft()
        if len(bucket) >= limit:
            raise RateLimitError("请求过于频繁，请稍后重试")
        bucket.append(now)


def acquire_concurrency(key: str, limit: int) -> None:
    """占用一个并发名额；超限抛错。"""
    with _rate_lock:
        if _concurrency[key] >= limit:
            raise RateLimitError("并发数超过限制")
        _concurrency[key] += 1


def release_concurrency(key: str) -> None:
    """释放并发名额（不会低于 0）。"""
    with _rate_lock:
        _concurrency[key] = max(0, _concurrency[key] - 1)
