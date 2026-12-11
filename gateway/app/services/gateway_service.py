"""业务逻辑层：网关主链路（模型路由、熔断、配额、审计、信号）。"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from decimal import Decimal

import httpx
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import decrypt_secret, digest_text, encrypt_secret, redact_text
from app.core.errors import (
    AppError,
    ForbiddenError,
    ProviderError,
    QuotaExceededError,
    RouteError,
    ValidationError,
)
from app.models.entities import (
    AlertEvent,
    AuditLog,
    CallDetail,
    CircuitState,
    ModelConfig,
    ModelPrice,
    OutboxEvent,
    Provider,
    QuotaAccount,
    QuotaLedger,
    RequestCache,
    RiskEvent,
    RoutePolicy,
    RoutePolicyItem,
    VirtualKey,
)
from app.runtime import runtime_limits, runtime_working
from app.services import policy_service
from app.services.common import dec, local_now

settings = get_settings()

# 预扣占位：hold_id -> [(account_id, amount)]
_holds: dict[str, list[tuple[int, int]]] = {}


def accounts_for_vk(db: Session, vk: VirtualKey) -> list[QuotaAccount]:
    """取虚拟 Key 的三级配额账户，缺失时补建。"""
    from app.services.common import create_quota_for_vk

    accounts = list(
        db.scalars(
            select(QuotaAccount).where(QuotaAccount.subject_type == 5, QuotaAccount.subject_id == vk.id)
        ).all()
    )
    if not accounts:
        create_quota_for_vk(db, vk.id, 500_000, 10_000, 500)
        accounts = list(
            db.scalars(
                select(QuotaAccount).where(QuotaAccount.subject_type == 5, QuotaAccount.subject_id == vk.id)
            ).all()
        )
    return accounts


def reserve(
    db: Session,
    accounts: list[QuotaAccount],
    amount: int,
    hold_id: str,
    request_id: str,
    estimated_cost: Decimal,
) -> None:
    """乐观锁预扣配额与预算，并写入预扣流水。"""
    if amount <= 0:
        raise ValidationError("预扣 Token 数必须大于 0")
    for account in accounts:
        if Decimal(str(account.cost_used)) + estimated_cost > Decimal(str(account.budget_limit)):
            raise QuotaExceededError("预算额度不足")
        result = db.execute(
            update(QuotaAccount)
            .where(
                QuotaAccount.id == account.id,
                QuotaAccount.version == account.version,
                QuotaAccount.token_used + amount <= account.token_limit,
                QuotaAccount.request_used + 1 <= account.request_limit,
            )
            .values(
                token_used=QuotaAccount.token_used + amount,
                request_used=QuotaAccount.request_used + 1,
                version=QuotaAccount.version + 1,
            )
        )
        if result.rowcount != 1:
            raise QuotaExceededError("配额不足，请检查日/月/累计额度")
        _holds.setdefault(hold_id, []).append((account.id, amount))
        db.add(
            QuotaLedger(
                account_id=account.id,
                request_id=request_id,
                hold_id=hold_id,
                biz_type="reserve",
                delta_token=amount,
                delta_request=1,
                delta_cost=0,
                balance_after=account.token_used + amount,
                remark="调用预扣",
            )
        )


def release(db: Session, hold_id: str, request_id: str) -> None:
    """异常回滚：释放预占额度并写入释放流水。"""
    items = _holds.pop(hold_id, [])
    for account_id, amount in items:
        account = db.get(QuotaAccount, account_id)
        if account is None:
            continue
        account.token_used = max(0, account.token_used - amount)
        account.request_used = max(0, account.request_used - 1)
        account.version += 1
        db.add(
            QuotaLedger(
                account_id=account.id,
                request_id=request_id,
                hold_id=hold_id,
                biz_type="release",
                delta_token=-amount,
                delta_request=-1,
                delta_cost=0,
                balance_after=account.token_used,
                remark="异常释放",
            )
        )


def settle(
    db: Session,
    hold_id: str,
    accounts: list[QuotaAccount],
    actual_tokens: int,
    reserved: int,
    cost: Decimal,
    request_id: str,
) -> None:
    """按实际用量结算并累计成本。"""
    _holds.pop(hold_id, None)
    for account in accounts:
        account.token_used = max(0, account.token_used - reserved + actual_tokens)
        account.cost_used = Decimal(str(account.cost_used)) + cost
        account.version += 1
        db.add(
            QuotaLedger(
                account_id=account.id,
                request_id=request_id,
                hold_id=hold_id,
                biz_type="consume",
                delta_token=actual_tokens - reserved,
                delta_request=0,
                delta_cost=cost,
                balance_after=account.token_used,
                remark="按实际用量结算",
            )
        )


def circuit_state(db: Session, model: ModelConfig) -> CircuitState:
    """取熔断状态，冷却期结束后自动进入 HALF_OPEN。"""
    state = db.scalar(select(CircuitState).where(CircuitState.model_config_id == model.id))
    if state is None:
        state = CircuitState(model_config_id=model.id, state="CLOSED")
        db.add(state)
        db.flush()
    cooldown = int(runtime_limits.get("circuit_cooldown_seconds", settings.circuit_cooldown_seconds))
    if state.state == "OPEN" and state.opened_at and datetime.utcnow() - state.opened_at > timedelta(seconds=cooldown):
        state.state = "HALF_OPEN"
        state.probes = 0
        state.failures = 0
        state.samples = 0
    return state


def circuit(db: Session, model: ModelConfig) -> str:
    """当前熔断状态。"""
    return circuit_state(db, model).state


def circuit_record(db: Session, model: ModelConfig, success: bool) -> None:
    """CLOSED→OPEN→HALF_OPEN→CLOSED 完整状态机。"""
    state = circuit_state(db, model)
    if state.permanently_off:
        state.state = "OPEN"
        return
    threshold = float(runtime_limits.get("circuit_error_rate", settings.circuit_error_rate))
    min_samples = int(runtime_limits.get("circuit_min_samples", settings.circuit_min_samples))
    probes_limit = settings.circuit_half_open_probes
    if state.state == "HALF_OPEN":
        state.probes += 1
        state.samples += 1
        if not success:
            state.failures += 1
            state.state = "OPEN"
            state.opened_at = datetime.utcnow()
        elif state.probes >= probes_limit:
            state.state = "CLOSED"
            state.failures = 0
            state.samples = 0
            state.probes = 0
            state.opened_at = None
        return
    state.samples += 1
    if not success:
        state.failures += 1
    if state.samples >= min_samples and state.failures / state.samples >= threshold:
        state.state = "OPEN"
        state.opened_at = datetime.utcnow()
        state.probes = 0


def price_for(db: Session, model: ModelConfig) -> ModelPrice | None:
    """取当前生效的价格版本。"""
    return db.scalar(
        select(ModelPrice).where(ModelPrice.model_config_id == model.id, ModelPrice.effective_to.is_(None))
    )


def select_model(
    db: Session,
    alias: str,
    vk: VirtualKey,
    requested_max_tokens: int | None = None,
    *,
    visited: set[str] | None = None,
) -> tuple[ModelConfig, list[int], bool]:
    """按路由策略选择模型；返回 (模型, 候选链, 是否降级)。"""
    visited = visited or set()
    if alias in visited:
        raise RouteError("路由策略存在循环降级")
    visited.add(alias)
    allowed = set(vk.allowed_models)
    candidates: list[ModelConfig] = []
    unpriced = False
    policy = db.scalar(select(RoutePolicy).where(RoutePolicy.alias == alias, RoutePolicy.enabled.is_(True)))
    if policy:
        items = db.scalars(
            select(RoutePolicyItem).where(
                RoutePolicyItem.policy_id == policy.id, RoutePolicyItem.is_deleted.is_(False)
            ).order_by(RoutePolicyItem.priority)
        ).all()
        for item in items:
            model = db.get(ModelConfig, item.model_config_id)
            if model is None or model.status != "active":
                continue
            if "*" not in allowed and alias not in allowed and model.alias not in allowed and model.upstream_model not in allowed:
                continue
            if price_for(db, model) is None:
                unpriced = True
                continue
            candidates.append(model)
        if policy and not candidates and not unpriced:
            raise ForbiddenError(f"当前 Key 无权调用模型 {alias}，可用模型：{', '.join(vk.allowed_models)}")
        if policy.strategy == "cost":
            candidates.sort(key=lambda m: dec(price_for(db, m).input_price) + dec(price_for(db, m).output_price))
        elif policy.strategy == "weight":
            candidates.sort(key=lambda m: (m.weight <= 0, -m.weight))
        elif policy.strategy == "capability":
            if "vision" in alias.lower():
                candidates = [m for m in candidates if m.supports_vision]
            elif "tool" in alias.lower():
                candidates = [m for m in candidates if m.supports_tools]
    else:
        rows = db.scalars(select(ModelConfig).where(ModelConfig.status == "active")).all()
        for model in rows:
            if model.alias != alias and model.upstream_model != alias:
                continue
            if "*" not in allowed and alias not in allowed and model.alias not in allowed and model.upstream_model not in allowed:
                raise ForbiddenError(f"当前 Key 无权调用模型 {alias}，可用模型：{', '.join(vk.allowed_models)}")
            if price_for(db, model) is None:
                unpriced = True
                continue
            candidates.append(model)
    if requested_max_tokens:
        candidates = [m for m in candidates if requested_max_tokens <= m.context_window]
    if not candidates:
        if unpriced:
            raise ValidationError("该模型尚未配置价格，禁止调用，请联系管理员配置价格")
        raise RouteError("无可用模型：请检查模型状态、能力或熔断状态")
    available = [m for m in candidates if circuit(db, m) != "OPEN"]
    if not available:
        raise RouteError("all_models_unavailable：所有候选模型均已熔断", code="all_models_unavailable")
    chosen = available[0]
    if policy and policy.fallback_alias and chosen.id != candidates[0].id:
        try:
            fallback, chain, _ = select_model(db, policy.fallback_alias, vk, requested_max_tokens, visited=visited)
            return fallback, [candidates[0].id] + chain, True
        except AppError:
            pass
    return chosen, [m.id for m in candidates], False


def estimate_tokens(text: str) -> int:
    """按字符数粗略估算 Token 数。"""
    return max(1, int(len(text) / 2.2))


def mock_answer(prompt: str, model: ModelConfig) -> tuple[str, int, int]:
    """Mock Provider 的演示回答。"""
    answer = (
        f"我是 Kodex 统一网关，当前由 {model.upstream_model} 提供服务。"
        f"已收到你的问题：{prompt[:80]}。"
        "这是一条来自 Mock Provider 的演示回答，配置真实厂商 Key 后将自动切换为上游模型输出。"
    )
    return answer, estimate_tokens(prompt), estimate_tokens(answer)


def call_upstream(
    db: Session,
    model: ModelConfig,
    messages: list[dict[str, object]],
    max_tokens: int,
) -> tuple[str, int, int, int, bool, str]:
    """调用上游；返回 (回答, prompt_tokens, completion_tokens, ttft_ms, is_estimated, status)。

    未配置凭证或 base_url 时走 Mock Provider，不做任何 base_url 校验。
    """
    prompt = " ".join(str(m.get("content", "")) for m in messages if m.get("role") == "user")
    try:
        provider_row = db.get(Provider, model.provider_id)
        if provider_row is None:
            raise ProviderError("Provider 未配置")
        credential = ""
        if provider_row.credential_cipher:
            try:
                credential = decrypt_secret(
                    bytes.fromhex(provider_row.credential_cipher),
                    bytes.fromhex(provider_row.cipher_iv or ""),
                    bytes.fromhex(provider_row.cipher_tag or ""),
                    settings,
                    provider_row.key_version,
                )
            except ValueError:
                credential = ""
        if not credential or not provider_row.base_url:
            answer, pt, ct = mock_answer(prompt, model)
            circuit_record(db, model, True)
            db.commit()
            return answer, pt, ct, 12, True, "success"
        headers = {"Authorization": f"Bearer {credential}", "Content-Type": "application/json"}
        timeout = float(runtime_limits.get("timeout_ms", settings.http_timeout_seconds * 1000)) / 1000
        with httpx.Client(timeout=timeout, follow_redirects=False) as client:
            resp = client.post(
                f"{provider_row.base_url.rstrip('/')}/chat/completions",
                headers=headers,
                json={"model": model.upstream_model, "messages": messages, "max_tokens": max_tokens, "stream": False},
            )
        if resp.status_code >= 400:
            raise ProviderError(f"上游返回 HTTP {resp.status_code}")
        payload = resp.json()
        answer = str(payload["choices"][0]["message"]["content"])
        usage = payload.get("usage") or {}
        pt = int(usage.get("prompt_tokens") or 0)
        ct = int(usage.get("completion_tokens") or 0)
        estimated = pt <= 0 and ct <= 0
        if estimated:
            pt, ct = estimate_tokens(prompt), estimate_tokens(answer)
        finish = str(payload["choices"][0].get("finish_reason") or "stop")
        status = "interrupted" if finish == "length" and max_tokens <= ct else "success"
        circuit_record(db, model, status == "success")
        db.commit()
        return answer, pt, ct, 120, estimated, status
    except AppError:
        circuit_record(db, model, False)
        db.commit()
        raise
    except Exception as exc:
        circuit_record(db, model, False)
        db.commit()
        raise ProviderError(f"上游调用失败：{type(exc).__name__}") from exc


def write_audit(
    db: Session,
    *,
    request_id: str,
    session_id: str,
    trace_id: str,
    vk: VirtualKey,
    model: ModelConfig,
    alias: str,
    is_stream: bool,
    status: str,
    error_code: str,
    latency_ms: int,
    ttft_ms: int,
    prompt_tokens: int,
    completion_tokens: int,
    cost: Decimal,
    is_estimated: bool,
    prompt: str,
    completion: str,
    client_ip: str,
    fallback_from: str = "",
    fallback_to: str = "",
) -> None:
    """写审计、调用明细与 Outbox 事件（脱敏 + 加密存储）。"""
    redacted_prompt = redact_text(prompt)
    redacted_completion = redact_text(completion)
    prompt_cipher, p_iv, p_tag, key_ver = encrypt_secret(redacted_prompt, settings)
    completion_cipher, c_iv, c_tag, _ = encrypt_secret(redacted_completion, settings)
    prompt_blob = (p_iv + p_tag + prompt_cipher).hex()
    completion_blob = (c_iv + c_tag + completion_cipher).hex()
    db.add(
        AuditLog(
            request_id=request_id,
            session_id=session_id,
            trace_id=trace_id,
            vk_id=vk.id,
            user_id=vk.owner_user_id,
            dept_id=vk.dept_id,
            project_id=vk.project_id,
            alias=alias,
            fallback_from=fallback_from,
            fallback_to=fallback_to,
            model_config_id=model.id,
            upstream_model=model.upstream_model,
            is_stream=is_stream,
            status=status,
            error_code=error_code,
            latency_ms=latency_ms,
            ttft_ms=ttft_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            cost=cost,
            is_estimated=is_estimated,
            prompt_digest=digest_text(redacted_prompt),
            prompt_cipher=prompt_blob,
            completion_digest=digest_text(redacted_completion),
            completion_cipher=completion_blob,
            client_ip=client_ip,
            started_at=datetime.utcnow() - timedelta(milliseconds=latency_ms),
        )
    )
    provider_row = db.get(Provider, model.provider_id)
    db.add(
        CallDetail(
            request_id=request_id,
            session_id=session_id,
            trace_id=trace_id,
            virtual_key_id=vk.id,
            user_id=vk.owner_user_id,
            dept_id=vk.dept_id,
            project_id=vk.project_id,
            alias=alias,
            provider=provider_row.code if provider_row else "",
            upstream_model=model.upstream_model,
            is_stream=is_stream,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            cost=cost,
            latency_ms=latency_ms,
            ttft_ms=ttft_ms,
            status=status,
            error_code=error_code,
            finish_reason="stop" if status == "success" else "",
            client_ip=client_ip,
            is_estimated=is_estimated,
            model_config_id=model.id,
        )
    )
    db.add(
        OutboxEvent(
            aggregate_type="audit_log",
            aggregate_id=request_id,
            event_type="llm_call_recorded",
            payload={"request_id": request_id, "model": model.upstream_model, "cost": float(cost)},
            status="pending",
            partition_key=request_id,
            next_retry_at=datetime.utcnow(),
        )
    )


def record_runtime_signal(
    db: Session,
    *,
    vk: VirtualKey,
    request_id: str,
    estimated: bool,
    status: str,
    cost: Decimal,
) -> None:
    """简化版风险/告警评估：Usage 缺失、调用失败、非工作时间调用与高成本产生可审计事件。

    风险分值达到当前配置的告警阈值时，事件等级提升为 high 并额外触发告警。
    """
    threshold = policy_service.risk_alert_threshold()
    if estimated:
        fingerprint = f"usage-missing:{vk.id}:{local_now().strftime('%Y-%m-%d')}"
        existing = db.scalar(
            select(AlertEvent).where(
                AlertEvent.fingerprint == fingerprint, AlertEvent.status.in_(["firing", "silenced"])
            )
        )
        if existing is None:
            db.add(
                AlertEvent(
                    rule_id=2,
                    fingerprint=fingerprint,
                    level="warning",
                    status="firing",
                    value=1,
                    started_at=datetime.utcnow(),
                    handle_note="Usage 缺失｜平台已按分词器估算并打标，请检查上游返回",
                )
            )
    if status != "success":
        _add_risk(
            db,
            vk=vk,
            request_id=request_id,
            risk_type="failure_rate",
            score=policy_service.RISK_SCORE["failure_rate"],
            evidence={"request_id": request_id, "status": status},
        )
    if cost > Decimal("10"):
        _add_risk(
            db,
            vk=vk,
            request_id=request_id,
            risk_type="high_cost",
            score=policy_service.RISK_SCORE["high_cost"],
            evidence={"request_id": request_id, "cost": float(cost)},
        )
    if policy_service.is_off_hours():
        _add_risk(
            db,
            vk=vk,
            request_id=request_id,
            risk_type="off_hours",
            score=policy_service.RISK_SCORE["off_hours"],
            evidence={
                "request_id": request_id,
                "work_hours": list(policy_service.work_hours()),
                "called_at": local_now().strftime("%Y-%m-%d %H:%M:%S"),
            },
        )


def _add_risk(
    db: Session,
    *,
    vk: VirtualKey,
    request_id: str,
    risk_type: str,
    score: int,
    evidence: dict[str, object],
) -> None:
    """写入风险事件；分值达到告警阈值时升级等级并同步产生告警。"""
    threshold = policy_service.risk_alert_threshold()
    level = "high" if score >= threshold else "medium"
    db.add(
        RiskEvent(
            user_id=vk.owner_user_id,
            virtual_key_id=vk.id,
            type=risk_type,
            score=score,
            level=level,
            evidence=evidence,
            status="pending",
        )
    )
    if score < threshold:
        return
    fingerprint = f"risk:{risk_type}:{vk.id}:{local_now().strftime('%Y-%m-%d')}"
    existing = db.scalar(
        select(AlertEvent).where(
            AlertEvent.fingerprint == fingerprint, AlertEvent.status.in_(["firing", "silenced"])
        )
    )
    if existing is not None:
        return
    db.add(
        AlertEvent(
            rule_id=3,
            fingerprint=fingerprint,
            level="critical" if level == "high" else "warning",
            status="firing",
            value=score,
            started_at=datetime.utcnow(),
            handle_note=f"风险分值超阈值｜{risk_type} 得分 {score}，已超过告警阈值 {threshold}",
        )
    )


def cache_response(
    db: Session,
    request_id: str,
    user_id: int,
    payload: dict[str, object],
    headers: dict[str, str],
) -> None:
    """缓存响应实现 request_id 幂等。"""
    db.add(
        RequestCache(
            request_id=request_id,
            owner_user_id=user_id,
            response_json=json.dumps(payload, ensure_ascii=False),
            content_type="application/json",
            status_code=200,
            headers=headers,
        )
    )


def check_rate_limit(vk: VirtualKey, owner_id: int) -> None:
    """多维度限流：Key / 用户 / 项目 / 部门 的 RPM 与 Key / 用户 的并发。"""
    from app.runtime import acquire_concurrency, rate_check

    rpm = int(runtime_limits.get("rpm", settings.rate_limit_default_rpm))
    for dimension in (f"vk:{vk.id}", f"user:{owner_id}", f"project:{vk.project_id or 0}", f"dept:{vk.dept_id or 0}"):
        rate_check(dimension, rpm)
    limit = int(runtime_limits.get("max_concurrency", settings.rate_limit_default_concurrency))
    for dimension in (f"vk:{vk.id}", f"user:{owner_id}"):
        acquire_concurrency(dimension, limit)


def release_rate_limit(vk: VirtualKey, owner_id: int) -> None:
    """释放并发名额。"""
    from app.runtime import release_concurrency

    for dimension in (f"vk:{vk.id}", f"user:{owner_id}"):
        release_concurrency(dimension)


def max_messages_limit() -> int:
    """当前生效的最大消息条数。"""
    return int(runtime_working.get("max_messages", settings.max_messages))


def default_max_tokens() -> int:
    """当前生效的默认 max_tokens。"""
    return int(runtime_working.get("default_max_tokens", settings.default_max_tokens))
