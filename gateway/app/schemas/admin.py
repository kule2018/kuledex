"""管理面请求模型（严格类型，不使用 Any）。"""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from app.schemas.common import StrictModel


class TokenCreate(StrictModel):
    name: str = Field(min_length=1, max_length=128)
    owner_user_id: int
    dept_id: int | None = None
    project_id: int | None = None
    allowed_models: list[str] = Field(default_factory=list)
    token_limit: int = Field(default=1_000_000, ge=0)
    request_limit: int = Field(default=10_000, ge=0)
    budget_limit: float = Field(default=100.0, ge=0)
    ip_whitelist: list[str] = Field(default_factory=list)
    expires_at: datetime | None = None
    alias: str = Field(default="llm-chat-pro", min_length=1)


class TokenQuotaUpdate(StrictModel):
    token_limit: int | None = Field(default=None, ge=0)
    request_limit: int | None = Field(default=None, ge=0)
    budget_limit: float | None = Field(default=None, ge=0)


class TokenStatusUpdate(StrictModel):
    status: str = Field(pattern="^(active|paused|revoked)$")


class TokenBatch(StrictModel):
    ids: list[int] = Field(min_length=1)
    action: str = Field(pattern="^(pause|resume|revoke|delete)$")


class UsageQuery(StrictModel):
    start: str = ""
    end: str = ""
    dept_id: int | None = None
    project_id: int | None = None
    virtual_key_id: int | None = None
    model: str = ""
    by: str = Field(default="dept", pattern="^(dept|project|token|model)$")
    granularity: str = Field(default="day", pattern="^(hour|day)$")
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=200)


class UsageExport(UsageQuery):
    pass


class RiskHandle(StrictModel):
    status: str = Field(pattern="^(resolved|ignored)$")
    note: str = Field(default="", max_length=1000)


class RiskPolicyPayload(StrictModel):
    name: str = Field(min_length=1, max_length=128)
    type: str = Field(min_length=1, max_length=64)
    params: dict[str, object] = Field(default_factory=dict)
    action: str = Field(default="log", pattern="^(log|throttle|disable_key|notify)$")
    level: str = Field(default="medium", pattern="^(low|medium|high|critical)$")
    enabled: bool = True


class AlertRulePayload(StrictModel):
    name: str = Field(min_length=1, max_length=128)
    metric: str = Field(min_length=1, max_length=64)
    operator: str = Field(default=">=", pattern="^(>=|<=|==|>|<)$")
    threshold: float = Field(default=1, ge=0)
    duration: int = Field(default=60, ge=0)
    level: str = Field(default="warning", pattern="^(info|warning|critical)$")
    notify_channel_ids: list[int] = Field(default_factory=list)
    silence_minutes: int = Field(default=30, ge=0)
    status: str = Field(default="active", pattern="^(active|paused)$")


class AlertTest(StrictModel):
    message: str = Field(default="这是一条来自 Kodex 治理平台的测试告警", max_length=500)


class DepartmentPayload(StrictModel):
    name: str = Field(min_length=1, max_length=128)
    parent_id: int | None = None
    leader_id: int | None = None
    token_limit: int = Field(default=5_000_000, ge=0)
    request_limit: int = Field(default=50_000, ge=0)
    budget_limit: float = Field(default=1000.0, ge=0)


class UserPayload(StrictModel):
    username: str = Field(min_length=1, max_length=128)
    display_name: str = Field(min_length=1, max_length=128)
    password: str = Field(default="Kodex123456", min_length=8, max_length=256)
    dept_id: int | None = None
    status: str = Field(default="active", pattern="^(active|disabled)$")
    roles: list[str] = Field(default_factory=list)
    token_limit: int = Field(default=500_000, ge=0)
    request_limit: int = Field(default=5_000, ge=0)
    budget_limit: float = Field(default=100.0, ge=0)


class ProjectPayload(StrictModel):
    name: str = Field(min_length=1, max_length=128)
    dept_id: int
    owner_id: int | None = None
    description: str = Field(default="", max_length=1000)
    status: str = Field(default="active", pattern="^(active|disabled)$")


class ProjectQuota(StrictModel):
    token_limit: int = Field(ge=0)
    request_limit: int = Field(default=10_000, ge=0)
    budget_limit: float = Field(default=200.0, ge=0)


class NotifyChannelPayload(StrictModel):
    type: str = Field(pattern="^(email|wecom|feishu|webhook)$")
    name: str = Field(min_length=1, max_length=128)
    config: dict[str, str] = Field(default_factory=dict)
    enabled: bool = True


class SettingsPayload(StrictModel):
    values: dict[str, object] = Field(default_factory=dict)
