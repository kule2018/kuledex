"""幂等种子数据：部门、用户、模型、价格、VK、配额、历史明细与告警。"""
from __future__ import annotations

import hashlib
import random
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.crypto import encrypt_secret, hash_virtual_key
from app.core.security import ALL_PERMISSIONS, ROLE_PERMISSIONS, hash_password
from app.models.entities import (
    AlertEvent,
    AlertRule,
    AuditLog,
    CallDetail,
    CircuitState,
    Department,
    ModelConfig,
    ModelPrice,
    NotifyChannel,
    OutboxEvent,
    Permission,
    PriceSnapshot,
    Project,
    ProjectMember,
    Provider,
    QuotaAccount,
    QuotaLedger,
    RiskEvent,
    RiskPolicy,
    Role,
    RolePermission,
    RoutePolicy,
    RoutePolicyItem,
    SystemSetting,
    User,
    UserRole,
    VirtualKey,
)

DEMO_VK = "sk-lm-demo0123" + "a" * 32
ADMIN_PASSWORD = "Kodex123456"


def _now() -> datetime:
    return datetime.utcnow()


def _quota(
    session: Session,
    subject_type: int,
    subject_id: int,
    period: str,
    token_limit: int,
    request_limit: int,
    budget_limit: float,
    used_ratio: float = 0.0,
) -> QuotaAccount:
    key = _now().strftime("%Y-%m-%d") if period == "day" else (
        _now().strftime("%Y-%m") if period == "month" else "total"
    )
    account = QuotaAccount(
        subject_type=subject_type,
        subject_id=subject_id,
        period_type=period,
        period_key=key,
        token_limit=token_limit,
        request_limit=request_limit,
        budget_limit=budget_limit,
        token_used=int(token_limit * used_ratio),
        request_used=int(request_limit * used_ratio),
        cost_used=round(budget_limit * used_ratio, 6),
        concurrency_limit=10,
        reset_at=None,
        version=0,
    )
    session.add(account)
    session.flush()
    return account


def seed_database(session: Session, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    if session.scalar(select(User).limit(1)) is not None:
        return

    roles: dict[str, Role] = {}
    for code, name, scope in [
        ("platform_admin", "平台超管", "all"),
        ("dept_admin", "部门管理员", "dept"),
        ("project_owner", "项目负责人", "project"),
        ("normal_user", "普通用户", "self"),
        ("auditor", "只读审计员", "scope"),
    ]:
        role = Role(code=code, name=name, scope=scope)
        session.add(role)
        roles[code] = role
    session.flush()
    for code in ALL_PERMISSIONS:
        session.add(Permission(code=code, description=code))
    session.flush()
    for code, role in roles.items():
        for perm in ROLE_PERMISSIONS.get(code, ()):  # type: ignore[arg-type]
            p = session.scalar(select(Permission).where(Permission.code == perm))
            if p is not None:
                session.add(RolePermission(role_id=role.id, permission_id=p.id))

    dept_specs = [
        (1, None, "管理层", "/1/"),
        (2, 1, "技术中心", "/1/2/"),
        (3, 2, "产品研发部", "/1/2/3/"),
        (4, 2, "数据算法部", "/1/2/4/"),
        (5, 2, "业务研发部", "/1/2/5/"),
        (6, 2, "平台支撑部", "/1/2/6/"),
    ]
    for did, parent, name, path in dept_specs:
        session.add(Department(id=did, name=name, parent_id=parent, path=path, leader_id=None))

    user_specs = [
        (1, "admin@kodex.local", "管理员", 1, "platform_admin"),
        (2, "deptadmin@kodex.local", "赵磊", 3, "dept_admin"),
        (3, "developer@kodex.local", "李娜", 3, "normal_user"),
        (4, "auditor@kodex.local", "审计员", 2, "auditor"),
        (5, "chen@kodex.local", "陈静", 4, "project_owner"),
        (6, "liuyang@kodex.local", "刘洋", 5, "normal_user"),
        (7, "wangqiang@kodex.local", "王强", 6, "normal_user"),
    ]
    users: dict[int, User] = {}
    for uid, username, display, dept_id, role in user_specs:
        user = User(
            id=uid,
            username=username,
            password_hash=hash_password(ADMIN_PASSWORD),
            display_name=display,
            dept_id=dept_id,
            status="active",
            is_system_account=uid in (1, 4),
        )
        session.add(user)
        users[uid] = user
        session.add(UserRole(user_id=uid, role_id=roles[role].id))
    session.flush()

    project_specs = [
        (1, "Kodex 统一网关", 3, 3, "统一 AI 接入与治理"),
        (2, "数据洞察平台", 4, 5, "经营数据分析"),
        (3, "风控引擎", 5, 6, "实时风险识别"),
        (4, "智能客服", 3, 7, "客服问答助手"),
    ]
    for pid, name, dept_id, owner_id, desc in project_specs:
        session.add(Project(id=pid, name=name, dept_id=dept_id, owner_id=owner_id, status="active", description=desc))
        session.add(ProjectMember(project_id=pid, user_id=owner_id, role="owner"))
    for uid in (1, 2, 3, 4):
        for pid in (1, 2, 3, 4):
            session.add(ProjectMember(project_id=pid, user_id=uid, role="member"))
    session.flush()

    provider_specs = [
        ("openai", "OpenAI", "https://api.openai.com/v1"),
        ("deepseek", "DeepSeek", "https://api.deepseek.com/v1"),
        ("google", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai"),
        ("anthropic", "Anthropic", "https://api.anthropic.com/v1"),
        ("dashscope", "阿里云通义千问", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
        ("volcano", "火山方舟", "https://ark.cn-beijing.volces.com/api/v3"),
    ]
    providers: dict[str, Provider] = {}
    for code, name, base_url in provider_specs:
        provider = Provider(code=code, name=name, base_url=base_url, auth_type="bearer", status="active")
        session.add(provider)
        providers[code] = provider
    session.flush()

    cipher, iv, tag, ver = encrypt_secret("demo-provider-credential", settings)
    providers["deepseek"].credential_cipher = cipher.hex()
    providers["deepseek"].cipher_iv = iv.hex()
    providers["deepseek"].cipher_tag = tag.hex()
    providers["deepseek"].key_version = ver

    model_specs = [
        (1, "openai", "gpt-4o-mini", "llm-chat-pro", "chat", 128000, 1.20, 3.60, True, False, 10),
        (2, "deepseek", "deepseek-chat", "llm-chat-pro", "chat", 64000, 0.80, 2.40, True, True, 9),
        (3, "deepseek", "deepseek-reasoner", "llm-reasoning", "reasoning", 64000, 2.00, 8.00, True, False, 5),
        (4, "google", "gemini-2.0-flash", "llm-fast", "chat", 1000000, 0.30, 0.90, True, True, 8),
        (5, "anthropic", "claude-3-5-sonnet", "llm-vision-pro", "vision", 200000, 10.00, 30.00, True, True, 3),
        (6, "dashscope", "qwen-max", "llm-qwen", "chat", 32000, 1.60, 4.00, True, True, 6),
        (7, "volcano", "doubao-pro-32k", "llm-doubao", "chat", 32000, 0.90, 2.00, True, False, 7),
    ]
    for mid, provider, upstream, alias, mtype, ctx, in_price, out_price, stream, tools, weight in model_specs:
        model = ModelConfig(
            id=mid,
            provider_id=providers[provider].id,
            upstream_model=upstream,
            alias=alias,
            model_type=mtype,
            context_window=ctx,
            supports_stream=stream,
            supports_tools=tools,
            supports_vision=mtype == "vision",
            status="active",
            weight=weight,
            timeout_ms=60000,
            retry_times=1,
            health_score=100,
        )
        session.add(model)
        session.add(
            ModelPrice(
                model_config_id=mid,
                input_price=in_price,
                output_price=out_price,
                cache_read_price=0,
                cache_write_price=0,
                min_cost=0.0001,
                currency="CNY",
            )
        )
        session.add(CircuitState(model_config_id=mid, state="CLOSED"))
    session.flush()

    policy_specs = [
        ("llm-chat-pro", "priority", [1, 2, 4], "llm-fast"),
        ("llm-reasoning", "priority", [3], "llm-chat-pro"),
        ("llm-fast", "cost", [4, 7, 1], "llm-chat-pro"),
        ("llm-vision-pro", "capability", [5], "llm-chat-pro"),
        ("llm-qwen", "weight", [6, 2], "llm-fast"),
        ("llm-doubao", "priority", [7], "llm-fast"),
    ]
    for idx, (alias, strategy, ids, fallback) in enumerate(policy_specs, start=1):
        policy = RoutePolicy(
            id=idx, alias=alias, strategy=strategy, fallback_alias=fallback, budget_guard=True, enabled=True
        )
        session.add(policy)
        session.flush()
        for priority, mid in enumerate(ids, start=1):
            session.add(
                RoutePolicyItem(
                    policy_id=policy.id, model_config_id=mid, priority=priority, weight=10, max_tokens_limit=0
                )
            )

    vk_specs = [
        (1, "管理员联调密钥", 1, 1, 1, ["llm-chat-pro", "llm-fast", "llm-reasoning", "llm-vision-pro", "llm-qwen", "llm-doubao"], 500000, 10000, 500.0),
        (2, "测试专用密钥", 2, 3, 1, ["llm-fast"], 80000, 2000, 80.0),
        (3, "数据洞察密钥", 3, 5, 2, ["llm-chat-pro", "llm-qwen"], 250000, 5000, 250.0),
        (4, "风控策略密钥", 4, 6, 3, ["llm-reasoning", "llm-chat-pro"], 120000, 3000, 120.0),
        (5, "客服联通密钥", 5, 7, 4, ["llm-chat-pro", "llm-fast"], 100000, 4000, 100.0),
        (6, "机器人密钥", 6, 7, 4, ["llm-doubao", "llm-fast"], 300000, 8000, 300.0),
        (7, "临时调试密钥", 7, 3, 1, ["llm-chat-pro"], 50000, 1000, 50.0),
        (8, "代码助手密钥", 8, 3, 1, ["llm-vision-pro"], 150000, 3000, 150.0),
    ]
    vk_ids: dict[int, int] = {}
    for idx, (vid, name, owner, dept, project, models, t_limit, r_limit, b_limit) in enumerate(vk_specs):
        plain = DEMO_VK if idx == 0 else f"sk-lm-{uuid.uuid4().hex}"
        prefix = plain[:14]
        key = VirtualKey(
            id=vid,
            name=name,
            key_prefix=prefix,
            key_hash=hash_virtual_key(plain, settings),
            owner_user_id=owner,
            dept_id=dept,
            project_id=project,
            allowed_models=models,
            status="active",
            expires_at=_now() + timedelta(days=90) if idx in (1, 5) else None,
            ip_whitelist=[],
            litellm_token_id=f"lm-{vid}",
        )
        session.add(key)
        vk_ids[vid] = vid
        session.flush()
        ratio = [0.12, 0.35, 0.08, 0.42, 0.21, 0.67, 0.03, 0.18][idx]
        _quota(session, 5, vid, "day", t_limit // 10, r_limit // 10, b_limit / 10, ratio)
        _quota(session, 5, vid, "month", t_limit, r_limit, b_limit, ratio)
        _quota(session, 5, vid, "total", t_limit * 3, r_limit * 3, b_limit * 3, ratio / 2)

    for dept_id in (1, 2, 3, 4, 5, 6):
        _quota(session, 2, dept_id, "day", 2_000_000, 20_000, 2000.0, 0.15)
        _quota(session, 2, dept_id, "month", 20_000_000, 200_000, 20000.0, 0.22)
    for project_id in (1, 2, 3, 4):
        _quota(session, 3, project_id, "month", 5_000_000, 50_000, 5000.0, 0.28)
    _quota(session, 1, 1, "month", 100_000_000, 1_000_000, 100000.0, 0.19)

    random.seed(20261210)
    users_list = [1, 2, 3, 5, 6, 7]
    projects_list = [1, 2, 3, 4]
    vks_list = [1, 2, 3, 4, 5, 6, 7, 8]
    models_list = [1, 2, 3, 4, 5, 6, 7]
    aliases_list = ["llm-chat-pro", "llm-fast", "llm-reasoning", "llm-vision-pro", "llm-qwen", "llm-doubao"]
    status_pool = ["success"] * 18 + ["error", "interrupted"]
    for i in range(320):
        days_ago = random.randint(0, 13)
        started = _now() - timedelta(days=days_ago, hours=random.randint(0, 23), minutes=random.randint(0, 59))
        uid = random.choice(users_list)
        pid = random.choice(projects_list)
        mid = random.choice(models_list)
        alias = aliases_list[mid - 1] if mid <= len(aliases_list) else "llm-chat-pro"
        prompt_tokens = random.randint(20, 900)
        completion_tokens = random.randint(10, 600)
        total = prompt_tokens + completion_tokens
        cost = round(total * random.uniform(0.000002, 0.000012), 6)
        status = random.choice(status_pool)
        latency = random.randint(300, 4000)
        request_id = f"req-seed-{i:04d}-{uuid.uuid4().hex[:8]}"
        session.add(
            CallDetail(
                request_id=request_id,
                session_id=f"sess-{i:04d}",
                trace_id=f"trc-seed-{i:04d}",
                virtual_key_id=random.choice(vks_list),
                user_id=uid,
                dept_id=users[uid].dept_id,
                project_id=pid,
                alias=alias,
                provider=providers[list(providers)[mid % len(providers)]].code,
                upstream_model=session.get(ModelConfig, mid).upstream_model,
                is_stream=random.random() < 0.35,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total,
                cost=cost,
                latency_ms=latency,
                ttft_ms=max(80, latency // 4),
                status=status,
                error_code="" if status == "success" else "PROVIDER_TIMEOUT",
                finish_reason="stop" if status == "success" else "",
                client_ip="10.20.30.40",
                is_estimated=False,
                model_config_id=mid,
                created_at=started,
            )
        )
        session.add(
            AuditLog(
                request_id=request_id,
                session_id=f"sess-{i:04d}",
                trace_id=f"trc-seed-{i:04d}",
                vk_id=random.choice(vks_list),
                user_id=uid,
                dept_id=users[uid].dept_id,
                project_id=pid,
                alias=alias,
                model_config_id=mid,
                upstream_model=session.get(ModelConfig, mid).upstream_model,
                is_stream=random.random() < 0.35,
                status=status,
                error_code="" if status == "success" else "PROVIDER_TIMEOUT",
                latency_ms=latency,
                ttft_ms=max(80, latency // 4),
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total,
                cost=cost,
                prompt_digest=hashlib.sha256(f"prompt-{i}".encode()).hexdigest(),
                completion_digest=hashlib.sha256(f"completion-{i}".encode()).hexdigest(),
                client_ip="10.20.30.40",
                started_at=started,
                created_at=started,
            )
        )
        if i % 7 == 0:
            session.add(
                PriceSnapshot(
                    request_id=request_id,
                    model_config_id=mid,
                    price_version_id=1,
                    input_price=1.2,
                    output_price=3.6,
                    min_cost=0.0001,
                )
            )
        if i % 5 == 0:
            session.add(
                OutboxEvent(
                    aggregate_type="audit_log",
                    aggregate_id=request_id,
                    event_type="llm_call_recorded",
                    payload={"request_id": request_id, "model": alias},
                    status="sent",
                    partition_key=request_id,
                    sent_at=started,
                )
            )
    session.flush()

    for idx, (name, metric, operator, threshold, level) in enumerate(
        [
            ("Token 日额度预警", "token_used_ratio", ">=", 0.85, "warning"),
            ("调用失败率告警", "error_rate", ">=", 0.3, "critical"),
            ("单 VK 并发超限", "concurrency", ">=", 10, "warning"),
            ("成本预算预警", "cost_ratio", ">=", 0.9, "warning"),
        ],
        start=1,
    ):
        session.add(
            AlertRule(
                id=idx,
                name=name,
                metric=metric,
                operator=operator,
                threshold=threshold,
                duration=60,
                level=level,
                notify_channel_ids=[1, 2],
                silence_minutes=30,
                status="active",
            )
        )
    alert_specs = [
        (1, "token_expire", "Token 已过期", "赵磊 的 Token kx_demo_zha... 已过期，将无法继续调用，请续期或回收。", "提示", "平台内 / 邮件", "pending"),
        (2, "token_expire", "Token 已过期", "李娜 的 Token kx_demo_lina... 已过期，将无法继续调用，请续期或回收。", "提示", "平台内 / 邮件", "pending"),
        (3, "burst_traffic", "疑似恶意流量（多 IP 使用）", "李娜 的 Token kx_demo_li... 近 30 分钟来自 3 个不同 IP，请确认使用范围。", "严重", "平台内 / 邮件 / 企业微信", "pending"),
        (4, "quota_warning", "Token 额度预警", "王强 的 Token kx_demo_wan... 本月已使用 93.2%，请关注剩余用量。", "警告", "邮件 / 平台内", "pending"),
        (5, "risk_event", "风控风险分级", "刘洋 命中调用风险规则（85 分 / High）：公司 IP、非工作时间高频调用。", "严重", "邮件 / 企业微信 / 飞书 / 平台内", "pending"),
    ]
    for idx, (rule_id, typ, title, desc, level, channel, status) in enumerate(alert_specs, start=1):
        session.add(
            AlertEvent(
                id=idx,
                rule_id=rule_id,
                fingerprint=f"{rule_id}-{typ}-{idx}",
                level=level,
                status="firing",
                value=85 if typ == "risk_event" else 93.2,
                started_at=_now() - timedelta(hours=idx * 5),
                handle_by=None,
                handle_note=title + "｜" + desc,
            )
        )

    risk_specs = [
        (1, 2, "burst_traffic", 85, "high", {"ips": 3, "window_minutes": 30, "baseline": 12}, "pending"),
        (2, 6, "credential_leak", 92, "critical", {"failed_401": 8, "countries": 2}, "pending"),
        (3, 7, "high_cost", 76, "high", {"estimated_cost": 128.5, "limit": 100}, "pending"),
        (4, 5, "failure_rate", 68, "medium", {"rate": 0.34, "samples": 42}, "resolved"),
        (5, 3, "off_hours", 55, "medium", {"hour": 3, "calls": 190}, "pending"),
    ]
    for idx, (uid, vid, typ, score, level, evidence, status) in enumerate(risk_specs, start=1):
        session.add(
            RiskEvent(
                id=idx,
                user_id=uid,
                virtual_key_id=vid,
                type=typ,
                score=score,
                level=level,
                evidence=evidence,
                status=status,
            )
        )
    for idx, (name, typ, action) in enumerate(
        [
            ("突发流量检测", "burst_traffic", "notify"),
            ("失败率检测", "failure_rate", "notify"),
            ("单请求成本超限", "high_cost", "throttle"),
            ("疑似密钥泄露", "credential_leak", "notify"),
        ],
        start=1,
    ):
        session.add(
            RiskPolicy(
                id=idx,
                name=name,
                type=typ,
                params={"threshold": 3 if idx == 1 else 0.3, "window_minutes": 5},
                action=action,
                level="high" if idx in (3, 4) else "medium",
                enabled=True,
            )
        )

    for idx, (typ, name) in enumerate(
        [(1, "邮件通知"), (2, "企业微信机器人"), (3, "飞书机器人")], start=1
    ):
        cipher, iv, tag, ver = encrypt_secret("demo-channel-secret", settings)
        session.add(
            NotifyChannel(
                id=idx,
                type=["email", "wecom", "feishu"][idx - 1],
                name=name,
                config_cipher=cipher.hex(),
                cipher_iv=iv.hex(),
                cipher_tag=tag.hex(),
                key_version=ver,
                enabled=True,
            )
        )

    for key, value, desc in [
        ("global", {"api_base_url": "https://api.openai.com/v1", "timezone": "Asia/Shanghai", "environment": "production"}, "主账号配置"),
        ("limits", {"max_concurrency": 10, "rpm": 60, "timeout_ms": 60000, "retry_times": 1, "circuit_error_rate": 0.5, "circuit_min_samples": 10, "circuit_cooldown_seconds": 30, "egress_ip_cidrs": ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.1/32"], "work_hours_start": 9, "work_hours_end": 21, "risk_alert_threshold": 70}, "安全与限流"),
        ("working", {"default_max_tokens": 1024, "max_messages": 100, "max_body_bytes": 2097152}, "API 与工时"),
    ]:
        session.add(SystemSetting(key=key, value=value, description=desc))

    for vid in range(1, 9):
        account = session.scalar(
            select(QuotaAccount).where(QuotaAccount.subject_type == 5, QuotaAccount.subject_id == vid, QuotaAccount.period_type == "month")
        )
        session.add(
            QuotaLedger(
                account_id=account.id if account else vid,
                request_id=f"req-seed-ledger-{vid}",
                hold_id=f"hold-seed-{vid}",
                biz_type="adjust",
                delta_token=random.randint(1000, 50000),
                delta_request=0,
                delta_cost=0,
                balance_after=100000,
                operator_id=1,
                remark="种子数据初始配额",
            )
        )
    session.commit()
