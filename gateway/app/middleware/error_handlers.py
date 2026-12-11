"""中间件层：统一异常处理。

管理面返回 {code, data, msg, trace_id}，网关面返回 {error:{code,message,request_id}}。
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.errors import AppError
from app.core.response import new_request_id, new_trace_id, trace_id_var


def install_exception_handlers(app: FastAPI) -> None:
    """注册业务异常与参数校验异常的处理器。"""

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        rid = request.headers.get("X-Request-Id") or new_request_id()
        if request.url.path.startswith("/v1"):
            return JSONResponse({"error": exc.payload(rid)}, status_code=exc.status_code)
        return JSONResponse(
            {"code": exc.code, "data": None, "msg": exc.message, "trace_id": trace_id_var.get() or new_trace_id()},
            status_code=exc.status_code,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        rid = request.headers.get("X-Request-Id") or new_request_id()
        message = "；".join(str(e.get("msg", "")) for e in exc.errors()[:3])
        if request.url.path.startswith("/v1"):
            return JSONResponse(
                {"error": {"code": "PARAM_INVALID", "message": message, "request_id": rid}}, status_code=400
            )
        return JSONResponse(
            {"code": "PARAM_INVALID", "data": None, "msg": message, "trace_id": trace_id_var.get() or new_trace_id()},
            status_code=400,
        )
