"""管理面统一响应封装与追踪上下文。"""

from __future__ import annotations

import uuid
from contextvars import ContextVar

from pydantic import BaseModel, Field

request_id_var: ContextVar[str] = ContextVar("request_id", default="")
trace_id_var: ContextVar[str] = ContextVar("trace_id", default="")


def new_request_id() -> str:
    return f"req-{uuid.uuid4().hex}"


def new_trace_id() -> str:
    return f"trc-{uuid.uuid4().hex}"


def current_request_id() -> str:
    return request_id_var.get() or new_request_id()


class Page(BaseModel):
    """统一分页结果。"""

    items: list[object] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 20

    def payload(self) -> dict[str, object]:
        return {
            "list": self.items,
            "total": self.total,
            "page": self.page,
            "page_size": self.page_size,
        }


def ok(data: object, *, message: str = "") -> dict[str, object]:
    return {
        "code": 0,
        "data": data,
        "msg": message,
        "trace_id": trace_id_var.get() or new_trace_id(),
    }
