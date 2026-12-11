"""业务逻辑层：通用工具与数据范围判定。"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ForbiddenError, NotFoundError
from app.core.security import CurrentUser
from app.models.entities import (
    AuditLog,
    CallDetail,
    Department,
    Project,
    QuotaAccount,
    User,
    VirtualKey,
)
from app.repositories.auth_repo import AuthRepository

settings = get_settings()


def dec(value: object) -> float:
    """把 Decimal / None 统一转成 float。"""
    return float(value) if isinstance(value, Decimal) else float(value or 0)


def iso(value: datetime | None) -> str:
    """统一时间序列化格式。"""
    return value.strftime("%Y-%m-%d %H:%M:%S") if value else ""


def page_params(page: int, page_size: int) -> tuple[int, int]:
    """分页参数收敛到安全区间。"""
    return max(1, page), min(200, max(1, page_size))


def local_now() -> datetime:
    """按配置时区生成自然日/自然月周期键。"""
    return datetime.now(ZoneInfo(settings.timezone)).replace(tzinfo=None)


def period_key(period: str, now: datetime | None = None) -> str:
    """按周期类型生成配额周期键。"""
    now = now or local_now()
    if period == "day":
        return now.strftime("%Y-%m-%d")
    if period == "month":
        return now.strftime("%Y-%m")
    return "total"


def write_op(
    db: Session,
    user: CurrentUser | None,
    action: str,
    resource_type: str = "",
    resource_id: str = "",
    before: str = "",
    after: str = "",
    request: Request | None = None,
) -> None:
    """写入操作日志。"""
    AuthRepository(db).write_operation_log(
        operator_id=user.id if user else None,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        before=before,
        after=after,
        ip=request.client.host if request and request.client else "",
        ua=request.headers.get("User-Agent", "")[:255] if request else "",
    )


def dept_name(db: Session, dept_id: int | None) -> str:
    """部门名称。"""
    if dept_id is None:
        return ""
    dept = db.get(Department, dept_id)
    return dept.name if dept else ""


def user_name(db: Session, user_id: int | None) -> str:
    """用户展示名。"""
    if user_id is None:
        return ""
    user = db.get(User, user_id)
    return user.display_name if user else ""


def project_name(db: Session, project_id: int | None) -> str:
    """项目名称。"""
    if project_id is None:
        return ""
    project = db.get(Project, project_id)
    return project.name if project else ""


def dept_visible(db: Session, user: CurrentUser, dept_id: int | None) -> bool:
    """部门数据范围判定。"""
    if user.is_platform_admin:
        return True
    dept = db.get(Department, dept_id) if dept_id else None
    return user.can_access_dept(dept_id, dept.path if dept else "")


def project_visible(db: Session, user: CurrentUser, project_id: int | None) -> bool:
    """项目数据范围判定。"""
    if user.is_platform_admin:
        return True
    if project_id is None:
        return False
    project = db.get(Project, project_id)
    if project is None:
        return False
    if "dept_admin" in user.roles:
        return dept_visible(db, user, project.dept_id)
    return user.can_access_project(project_id)


def scoped_vks(db: Session, user: CurrentUser) -> list[VirtualKey]:
    """当前用户可见的虚拟 Key 列表。"""
    rows = list(db.scalars(select(VirtualKey).where(VirtualKey.is_deleted.is_(False))).all())
    if user.is_platform_admin:
        return rows
    result: list[VirtualKey] = []
    for vk in rows:
        if "normal_user" in user.roles and vk.owner_user_id != user.id:
            continue
        if dept_visible(db, user, vk.dept_id) and project_visible(db, user, vk.project_id):
            result.append(vk)
    return result


def scoped_details(db: Session, user: CurrentUser, *, days: int = 30) -> list[CallDetail]:
    """当前用户可见的调用明细。"""
    start = datetime.utcnow() - timedelta(days=days)
    rows = list(db.scalars(select(CallDetail).where(CallDetail.created_at >= start)).all())
    if user.is_platform_admin:
        return rows
    result: list[CallDetail] = []
    for row in rows:
        if "normal_user" in user.roles and row.user_id != user.id:
            continue
        if dept_visible(db, user, row.dept_id) and project_visible(db, user, row.project_id):
            result.append(row)
    return result


def can_access_vk(db: Session, user: CurrentUser, vk: VirtualKey | None) -> bool:
    """单个虚拟 Key 的操作权限判定。"""
    if vk is None:
        return False
    if user.is_platform_admin:
        return True
    return dept_visible(db, user, vk.dept_id) and project_visible(db, user, vk.project_id)


def assert_vk_access(db: Session, user: CurrentUser, token_id: int) -> VirtualKey:
    """取虚拟 Key 并校验数据范围，越权直接抛错。"""
    vk = db.get(VirtualKey, token_id)
    if vk is None or vk.is_deleted:
        raise NotFoundError("Token 不存在")
    if not can_access_vk(db, user, vk):
        raise ForbiddenError("无权操作该 Token")
    return vk


def validate_grantable_roles(user: CurrentUser, roles: list[str]) -> list[str]:
    """部门管理员不能授予平台级角色，防止垂直越权。"""
    allowed = list(dict.fromkeys(roles or ["normal_user"]))
    if not user.is_platform_admin:
        elevated = {"platform_admin", "auditor"} & set(allowed)
        if elevated:
            raise ForbiddenError("无权授予平台级角色：" + ", ".join(sorted(elevated)))
        allowed = [r for r in allowed if r in {"normal_user", "project_owner", "dept_admin"}]
        if "dept_admin" in allowed and "dept_admin" not in user.roles:
            allowed.remove("dept_admin")
    return allowed or ["normal_user"]


def audit_visible(db: Session, user: CurrentUser, row: AuditLog) -> bool:
    """审计记录的数据范围判定。"""
    if user.is_platform_admin:
        return True
    if "normal_user" in user.roles and row.user_id != user.id:
        return False
    return dept_visible(db, user, row.dept_id) and project_visible(db, user, row.project_id)


def vk_dict(db: Session, vk: VirtualKey) -> dict[str, object]:
    """虚拟 Key 的管理面序列化结果。"""
    accounts = db.scalars(
        select(QuotaAccount).where(QuotaAccount.subject_type == 5, QuotaAccount.subject_id == vk.id)
    ).all()
    by_period = {a.period_type: a for a in accounts}
    day = by_period.get("day")
    month = by_period.get("month")
    return {
        "id": vk.id,
        "name": vk.name,
        "key_prefix": vk.key_prefix,
        "owner": user_name(db, vk.owner_user_id),
        "owner_user_id": vk.owner_user_id,
        "dept_id": vk.dept_id,
        "dept_name": dept_name(db, vk.dept_id),
        "project_id": vk.project_id,
        "project_name": project_name(db, vk.project_id),
        "today_used": day.token_used if day else 0,
        "today_limit": day.token_limit if day else 0,
        "month_used": month.token_used if month else 0,
        "month_limit": month.token_limit if month else 0,
        "month_request_limit": month.request_limit if month else 0,
        "month_budget_limit": dec(month.budget_limit) if month else 0,
        "allowed_models": vk.allowed_models,
        "status": vk.status,
        "expires_at": iso(vk.expires_at),
        "last_used_at": iso(vk.last_used_at),
        "created_at": iso(vk.created_at),
        "ip_whitelist": vk.ip_whitelist,
    }


def create_quota_for_vk(
    db: Session, vk_id: int, token_limit: int, request_limit: int, budget_limit: float
) -> None:
    """为虚拟 Key 建立日/月/累计三级配额账户。"""
    for period, t, r, b in [
        ("day", token_limit // 10, request_limit // 10, budget_limit / 10),
        ("month", token_limit, request_limit, budget_limit),
        ("total", token_limit * 3, request_limit * 3, budget_limit * 3),
    ]:
        db.add(
            QuotaAccount(
                subject_type=5,
                subject_id=vk_id,
                period_type=period,
                period_key=period_key(period),
                token_limit=t,
                request_limit=r,
                budget_limit=b,
                token_used=0,
                request_used=0,
                cost_used=0,
                concurrency_limit=10,
            )
        )
        db.flush()


def create_quota_account(
    db: Session,
    subject_type: int,
    subject_id: int,
    period_type: str,
    token_limit: int,
    request_limit: int,
    budget_limit: float,
) -> QuotaAccount:
    """建立单个周期的配额账户（用户/项目维度使用）。"""
    account = QuotaAccount(
        subject_type=subject_type,
        subject_id=subject_id,
        period_type=period_type,
        period_key=period_key(period_type),
        token_limit=token_limit,
        request_limit=request_limit,
        budget_limit=Decimal(str(budget_limit)),
        token_used=0,
        request_used=0,
        cost_used=0,
        concurrency_limit=10,
    )
    db.add(account)
    db.flush()
    return account

