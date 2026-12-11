"""第 6.1 节全部核心表的 SQLAlchemy 2.x 声明式定义。

金额 numeric(18,6) 人民币；Token bigint；时间 UTC；所有表预留 tenant_id。
SQLite 模式下用 call_detail 承载 ClickHouse 宽表的本地等价数据。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    """统一使用无时区 UTC 时间存储，避免 SQLite 混合时区比较。"""
    return datetime.utcnow()


class Base(DeclarativeBase):
    pass


class CommonMixin:
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    tenant_id: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class Department(CommonMixin, Base):
    __tablename__ = "department"
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    parent_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    path: Mapped[str] = mapped_column(String(255), default="", nullable=False, index=True)
    leader_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quota_account_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class User(CommonMixin, Base):
    __tablename__ = "user"
    username: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    dept_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    is_system_account: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Project(CommonMixin, Base):
    __tablename__ = "project"
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    dept_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    owner_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    quota_account_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class ProjectMember(CommonMixin, Base):
    __tablename__ = "project_member"
    project_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(32), default="member", nullable=False)


class Role(CommonMixin, Base):
    __tablename__ = "role"
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    scope: Mapped[str] = mapped_column(String(32), default="self", nullable=False)


class Permission(CommonMixin, Base):
    __tablename__ = "permission"
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(255), default="", nullable=False)


class RolePermission(CommonMixin, Base):
    __tablename__ = "role_permission"
    role_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    permission_id: Mapped[int] = mapped_column(Integer, nullable=False)


class UserRole(CommonMixin, Base):
    __tablename__ = "user_role"
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    role_id: Mapped[int] = mapped_column(Integer, nullable=False)


class Provider(CommonMixin, Base):
    __tablename__ = "provider"
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    base_url: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    auth_type: Mapped[str] = mapped_column(String(32), default="bearer", nullable=False)
    credential_cipher: Mapped[str | None] = mapped_column(Text, nullable=True)
    cipher_iv: Mapped[str | None] = mapped_column(Text, nullable=True)
    cipher_tag: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)


class ModelConfig(CommonMixin, Base):
    __tablename__ = "model_config"
    provider_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    upstream_model: Mapped[str] = mapped_column(String(128), nullable=False)
    alias: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    model_type: Mapped[str] = mapped_column(String(32), default="chat", nullable=False)
    context_window: Mapped[int] = mapped_column(Integer, default=8192, nullable=False)
    supports_stream: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    supports_tools: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    supports_vision: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    weight: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    timeout_ms: Mapped[int] = mapped_column(Integer, default=60000, nullable=False)
    retry_times: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    health_score: Mapped[int] = mapped_column(Integer, default=100, nullable=False)


class ModelPrice(CommonMixin, Base):
    __tablename__ = "model_price"
    model_config_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    input_price: Mapped[object] = mapped_column(Numeric(18, 6), nullable=False)
    output_price: Mapped[object] = mapped_column(Numeric(18, 6), nullable=False)
    cache_read_price: Mapped[object] = mapped_column(Numeric(18, 6), default=0, nullable=False)
    cache_write_price: Mapped[object] = mapped_column(Numeric(18, 6), default=0, nullable=False)
    min_cost: Mapped[object] = mapped_column(Numeric(18, 6), default=0, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="CNY", nullable=False)
    effective_from: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class RoutePolicy(CommonMixin, Base):
    __tablename__ = "route_policy"
    alias: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    strategy: Mapped[str] = mapped_column(String(32), default="priority", nullable=False)
    fallback_alias: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    budget_guard: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class RoutePolicyItem(CommonMixin, Base):
    __tablename__ = "route_policy_item"
    policy_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    model_config_id: Mapped[int] = mapped_column(Integer, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    weight: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    max_tokens_limit: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    condition_expr: Mapped[str] = mapped_column(String(255), default="", nullable=False)


class VirtualKey(CommonMixin, Base):
    __tablename__ = "virtual_key"
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    key_cipher: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner_user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    dept_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    allowed_models: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    quota_account_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ip_whitelist: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    litellm_token_id: Mapped[str] = mapped_column(String(128), default="", nullable=False)


class QuotaAccount(CommonMixin, Base):
    __tablename__ = "quota_account"
    subject_type: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    subject_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    period_type: Mapped[str] = mapped_column(String(16), nullable=False)
    period_key: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    token_limit: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    request_limit: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    budget_limit: Mapped[object] = mapped_column(Numeric(18, 6), default=0, nullable=False)
    token_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    request_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cost_used: Mapped[object] = mapped_column(Numeric(18, 6), default=0, nullable=False)
    concurrency_limit: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    reset_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    __table_args__ = (
        UniqueConstraint("subject_type", "subject_id", "period_type", "period_key", name="uq_quota_account"),
    )


class QuotaLedger(CommonMixin, Base):
    __tablename__ = "quota_ledger"
    account_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    request_id: Mapped[str] = mapped_column(String(128), nullable=False)
    hold_id: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    biz_type: Mapped[str] = mapped_column(String(16), nullable=False)
    delta_token: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    delta_request: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    delta_cost: Mapped[object] = mapped_column(Numeric(18, 6), default=0, nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    operator_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    remark: Mapped[str] = mapped_column(Text, default="", nullable=False)
    __table_args__ = (
        # 文档要求 (request_id, biz_type) 幂等；四级账户需同时记账，因此扩展为三列组合。
        UniqueConstraint("request_id", "biz_type", "account_id", name="uq_ledger_request_biz"),
        Index("ix_ledger_account", "account_id", "id"),
    )


class PriceSnapshot(CommonMixin, Base):
    __tablename__ = "price_snapshot"
    request_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    model_config_id: Mapped[int] = mapped_column(Integer, nullable=False)
    price_version_id: Mapped[int] = mapped_column(Integer, nullable=False)
    input_price: Mapped[object] = mapped_column(Numeric(18, 6), nullable=False)
    output_price: Mapped[object] = mapped_column(Numeric(18, 6), nullable=False)
    min_cost: Mapped[object] = mapped_column(Numeric(18, 6), default=0, nullable=False)


class AuditLog(CommonMixin, Base):
    __tablename__ = "audit_log"
    request_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    session_id: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    trace_id: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    vk_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    dept_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    alias: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    fallback_from: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    fallback_to: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    model_config_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    upstream_model: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    is_stream: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    error_code: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ttft_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cost: Mapped[object] = mapped_column(Numeric(18, 6), default=0, nullable=False)
    is_estimated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    prompt_digest: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    prompt_cipher: Mapped[str | None] = mapped_column(Text, nullable=True)
    completion_digest: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    completion_cipher: Mapped[str | None] = mapped_column(Text, nullable=True)
    reveal_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    client_ip: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class CallDetail(CommonMixin, Base):
    """ClickHouse `llm_call_detail` 的 SQLite 本地等价宽表。"""

    __tablename__ = "call_detail"
    request_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    session_id: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    trace_id: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    virtual_key_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    dept_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    alias: Mapped[str] = mapped_column(String(128), default="", nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    upstream_model: Mapped[str] = mapped_column(String(128), default="", nullable=False, index=True)
    is_stream: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cost: Mapped[object] = mapped_column(Numeric(18, 6), default=0, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ttft_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="success", nullable=False)
    error_code: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    finish_reason: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    client_ip: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    is_estimated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    model_config_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class OperationLog(CommonMixin, Base):
    __tablename__ = "operation_log"
    operator_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    resource_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    before: Mapped[str] = mapped_column(Text, default="", nullable=False)
    after: Mapped[str] = mapped_column(Text, default="", nullable=False)
    ip: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    ua: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    result: Mapped[str] = mapped_column(String(32), default="success", nullable=False)


class AlertRule(CommonMixin, Base):
    __tablename__ = "alert_rule"
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    metric: Mapped[str] = mapped_column(String(64), nullable=False)
    operator: Mapped[str] = mapped_column(String(16), default=">=", nullable=False)
    threshold: Mapped[object] = mapped_column(Numeric(18, 6), default=0, nullable=False)
    duration: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    level: Mapped[str] = mapped_column(String(16), default="warning", nullable=False)
    notify_channel_ids: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    silence_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)


class AlertEvent(CommonMixin, Base):
    __tablename__ = "alert_event"
    rule_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    fingerprint: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    level: Mapped[str] = mapped_column(String(16), default="warning", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="firing", nullable=False)
    value: Mapped[object] = mapped_column(Numeric(18, 6), default=0, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    handle_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    handle_note: Mapped[str] = mapped_column(Text, default="", nullable=False)


class RiskEvent(CommonMixin, Base):
    __tablename__ = "risk_event"
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    virtual_key_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    level: Mapped[str] = mapped_column(String(16), default="medium", nullable=False)
    evidence: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    handler_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    handle_note: Mapped[str] = mapped_column(Text, default="", nullable=False)


class RiskPolicy(CommonMixin, Base):
    __tablename__ = "risk_policy"
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    params: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    action: Mapped[str] = mapped_column(String(32), default="log", nullable=False)
    level: Mapped[str] = mapped_column(String(16), default="medium", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class NotifyChannel(CommonMixin, Base):
    __tablename__ = "notify_channel"
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    config_cipher: Mapped[str | None] = mapped_column(Text, nullable=True)
    cipher_iv: Mapped[str | None] = mapped_column(Text, nullable=True)
    cipher_tag: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class OutboxEvent(CommonMixin, Base):
    __tablename__ = "outbox_event"
    aggregate_type: Mapped[str] = mapped_column(String(64), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    partition_key: Mapped[str] = mapped_column(String(128), default="", nullable=False, index=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ExportTask(CommonMixin, Base):
    __tablename__ = "export_task"
    task_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    owner_id: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    filters: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    error: Mapped[str] = mapped_column(Text, default="", nullable=False)


class RequestCache(CommonMixin, Base):
    """request_id 幂等缓存：缓存响应与.headers，避免重复计费。"""

    __tablename__ = "request_cache"
    request_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    owner_user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    response_json: Mapped[str] = mapped_column(Text, nullable=False)
    content_type: Mapped[str] = mapped_column(String(64), default="application/json", nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, default=200, nullable=False)
    headers: Mapped[dict[str, str]] = mapped_column(JSON, default=dict, nullable=False)


class CircuitState(CommonMixin, Base):
    """熔断器三状态机（CLOSED / OPEN / HALF_OPEN）。"""

    __tablename__ = "circuit_state"
    model_config_id: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    state: Mapped[str] = mapped_column(String(16), default="CLOSED", nullable=False)
    failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    samples: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    probes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    permanently_off: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class SystemSetting(CommonMixin, Base):
    __tablename__ = "system_setting"
    key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    value: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    description: Mapped[str] = mapped_column(String(255), default="", nullable=False)
