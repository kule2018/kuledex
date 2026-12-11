"""结构化 JSON 日志（禁止输出密钥与完整 Prompt）。"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from app.core.response import request_id_var, trace_id_var
from app.core.security import CurrentUser


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": datetime.now(tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_var.get(),
            "trace_id": trace_id_var.get(),
        }
        if isinstance(record.msg, dict):
            payload.update(record.msg)
        for key in ("request_id", "user_id", "vk_id", "alias", "model", "status", "latency_ms", "tokens", "cost"):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())


def log_call(user: CurrentUser | None, **fields: object) -> None:
    """审计关联日志：只接受白名单字段，杜绝密钥误打印。"""
    allowed = {
        "vk_id",
        "alias",
        "model",
        "status",
        "latency_ms",
        "tokens",
        "cost",
        "error_code",
        "request_id",
    }
    logger = logging.getLogger("lm.gateway")
    logger.info(
        {
            "user_id": user.id if user else None,
            **{key: value for key, value in fields.items() if key in allowed},
        }
    )
