"""中间件层：请求链路追踪（X-Request-Id / X-Trace-Id）与网关请求体上限。"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.response import new_request_id, new_trace_id, request_id_var, trace_id_var
from app.runtime import runtime_working

settings = get_settings()


def install_tracing_middleware(app: FastAPI) -> None:
    """注册链路追踪中间件。"""

    @app.middleware("http")
    async def tracing(request: Request, call_next):
        rid = request.headers.get("X-Request-Id") or new_request_id()
        tid = request.headers.get("X-Trace-Id") or new_trace_id()
        r_token = request_id_var.set(rid)
        t_token = trace_id_var.set(tid)
        try:
            if request.url.path.startswith("/v1/"):
                length = int(request.headers.get("content-length") or 0)
                max_bytes = int(runtime_working.get("max_body_bytes", settings.max_request_body_bytes))
                if length > max_bytes:
                    return JSONResponse(
                        {"error": {"code": "PARAM_INVALID", "message": "请求体超过上限", "request_id": rid}},
                        status_code=413,
                    )
            response = await call_next(request)
            response.headers["X-Request-Id"] = rid
            response.headers["X-Trace-Id"] = tid
            return response
        finally:
            request_id_var.reset(r_token)
            trace_id_var.reset(t_token)
