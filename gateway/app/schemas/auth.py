"""请求/响应模型层：认证相关。"""

from __future__ import annotations

from app.schemas.common import StrictModel


class LoginPayload(StrictModel):
    """登录请求体。"""

    username: str
    password: str


class RefreshPayload(StrictModel):
    """刷新令牌请求体。"""

    refresh_token: str


class ExportStatus(StrictModel):
    """导出任务状态查询参数。"""

    task_id: str
