"""统一错误码与异常类型。"""

from __future__ import annotations


class AppError(Exception):
    """业务异常：路由层统一转换为管理面/网关面对应的错误结构。"""

    status_code: int = 400
    code: str = "SYS_ERROR"
    message: str = "系统错误"

    def __init__(
        self,
        message: str | None = None,
        *,
        status_code: int | None = None,
        code: str | None = None,
        details: dict[str, object] | None = None,
    ) -> None:
        super().__init__(message or self.message)
        self.message = message or self.message
        if status_code is not None:
            self.status_code = status_code
        if code is not None:
            self.code = code
        self.details = details or {}

    def payload(self, request_id: str = "") -> dict[str, object]:
        result: dict[str, object] = {"code": self.code, "message": self.message}
        if self.details:
            result["details"] = self.details
        if request_id:
            result["request_id"] = request_id
        return result


class AuthError(AppError):
    status_code = 401
    code = "AUTH_INVALID_CREDENTIAL"


class ForbiddenError(AppError):
    status_code = 403
    code = "PERM_DENIED"


class NotFoundError(AppError):
    status_code = 404
    code = "SYS_NOT_FOUND"


class ValidationError(AppError):
    status_code = 400
    code = "PARAM_INVALID"


class ConflictError(AppError):
    status_code = 409
    code = "SYS_CONFLICT"


class RateLimitError(AppError):
    status_code = 429
    code = "LIMIT_EXCEEDED"


class QuotaExceededError(AppError):
    status_code = 429
    code = "QUOTA_EXCEEDED"


class RouteError(AppError):
    status_code = 503
    code = "ROUTE_UNAVAILABLE"


class ProviderError(AppError):
    status_code = 502
    code = "PROVIDER_ERROR"
