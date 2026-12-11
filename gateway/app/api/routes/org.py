"""路由层：组织管理（部门 / 用户 / 项目）。"""

from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import generate_virtual_key, hash_virtual_key
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.response import ok
from app.core.security import CurrentUser, hash_password
from app.dependencies.deps import get_current_user, get_db
from app.models.entities import (
    Department,
    Project,
    QuotaAccount,
    Role,
    User,
    UserRole,
    VirtualKey,
)
from app.repositories.auth_repo import AuthRepository
from app.schemas.admin import (
    DepartmentPayload,
    ProjectPayload,
    ProjectQuota,
    UserPayload,
)
from app.services.common import (
    create_quota_account,
    dec,
    dept_name,
    dept_visible,
    iso,
    page_params,
    project_visible,
    user_name,
    validate_grantable_roles,
    write_op,
)

router = APIRouter(prefix="/api/admin/org", tags=["org"])
settings = get_settings()


# ---------------------------------------------------------------------------
# 部门
# ---------------------------------------------------------------------------

@router.get("/departments")
def list_departments(
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """部门列表（含用户数与项目数统计）。"""
    user.require("org:read")
    rows = db.scalars(select(Department).where(Department.is_deleted.is_(False)).order_by(Department.id)).all()
    return ok(
        {
            "list": [
                {
                    "id": r.id,
                    "name": r.name,
                    "parent_id": r.parent_id,
                    "path": r.path,
                    "leader": user_name(db, r.leader_id),
                    "user_count": db.scalar(
                        select(func.count()).select_from(User).where(User.dept_id == r.id, User.is_deleted.is_(False))
                    )
                    or 0,
                    "project_count": db.scalar(
                        select(func.count()).select_from(Project).where(Project.dept_id == r.id, Project.is_deleted.is_(False))
                    )
                    or 0,
                }
                for r in rows
            ]
        }
    )


@router.post("/departments")
def create_department(
    payload: DepartmentPayload,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """新建部门。"""
    user.require("org:write")
    parent = db.get(Department, payload.parent_id) if payload.parent_id else None
    row = Department(name=payload.name, parent_id=payload.parent_id, path="", leader_id=payload.leader_id)
    db.add(row)
    db.flush()
    row.path = f"{parent.path}{row.id}/" if parent else f"/{row.id}/"
    db.commit()
    return ok({"id": row.id})


@router.put("/departments/{dept_id}")
def update_department(
    dept_id: int,
    payload: DepartmentPayload,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """更新部门。"""
    user.require("org:write")
    row = db.get(Department, dept_id)
    if row is None:
        raise NotFoundError("部门不存在")
    row.name = payload.name
    row.parent_id = payload.parent_id
    row.leader_id = payload.leader_id
    db.commit()
    return ok({"id": row.id})


@router.delete("/departments/{dept_id}")
def delete_department(
    dept_id: int,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """删除部门；存在子部门/用户/项目时拒绝。"""
    user.require("org:write")
    if db.scalar(
        select(func.count()).select_from(Department).where(Department.parent_id == dept_id, Department.is_deleted.is_(False))
    ):
        raise ConflictError("该部门存在子部门，无法删除")
    if db.scalar(select(func.count()).select_from(User).where(User.dept_id == dept_id, User.is_deleted.is_(False))):
        raise ConflictError("该部门存在用户，无法删除")
    if db.scalar(select(func.count()).select_from(Project).where(Project.dept_id == dept_id, Project.is_deleted.is_(False))):
        raise ConflictError("该部门存在项目，无法删除")
    row = db.get(Department, dept_id)
    if row is None:
        raise NotFoundError("部门不存在")
    row.is_deleted = True
    db.commit()
    return ok({"id": dept_id})


# ---------------------------------------------------------------------------
# 用户
# ---------------------------------------------------------------------------

@router.get("/users")
def list_users(
    page: int = 1,
    page_size: int = 20,
    dept_id: int | None = None,
    keyword: str = "",
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """用户列表（按部门数据范围过滤）。"""
    user.require("org:read")
    rows = list(db.scalars(select(User).where(User.is_deleted.is_(False)).order_by(User.id)).all())
    if dept_id is not None:
        rows = [r for r in rows if r.dept_id == dept_id]
    if keyword:
        rows = [r for r in rows if keyword.lower() in (r.username + r.display_name).lower()]
    if not user.is_platform_admin:
        rows = [r for r in rows if dept_visible(db, user, r.dept_id)]
    page, page_size = page_params(page, page_size)
    start = (page - 1) * page_size
    result = []
    for r in rows[start : start + page_size]:
        roles = AuthRepository(db).roles_for(r.id)
        result.append(
            {
                "id": r.id,
                "username": r.username,
                "display_name": r.display_name,
                "dept_id": r.dept_id,
                "dept_name": dept_name(db, r.dept_id),
                "role": roles[0] if roles else "",
                "status": r.status,
                "is_system_account": r.is_system_account,
                "created_at": iso(r.created_at),
            }
        )
    return ok({"list": result, "total": len(rows), "page": page, "page_size": page_size})


@router.post("/users")
def create_user(
    payload: UserPayload,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """新建用户；非超管不能授予平台级角色。"""
    user.require("org:write")
    if db.scalar(select(User).where(User.username == payload.username)):
        raise ConflictError("用户名已存在")
    if not dept_visible(db, user, payload.dept_id):
        raise ForbiddenError("无权在该部门创建用户")
    roles = validate_grantable_roles(user, payload.roles)
    row = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name,
        dept_id=payload.dept_id,
        status=payload.status,
    )
    db.add(row)
    db.flush()
    for role_code in roles:
        role = db.scalar(select(Role).where(Role.code == role_code))
        if role:
            db.add(UserRole(user_id=row.id, role_id=role.id))
    db.commit()
    return ok({"id": row.id})


@router.put("/users/{user_id}")
def update_user(
    user_id: int,
    payload: UserPayload,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """更新用户资料与角色。"""
    user.require("org:write")
    row = db.get(User, user_id)
    if row is None:
        raise NotFoundError("用户不存在")
    if row.is_system_account and not user.is_platform_admin:
        raise ForbiddenError("系统账号仅平台超管可修改")
    if not dept_visible(db, user, row.dept_id) or not dept_visible(db, user, payload.dept_id):
        raise ForbiddenError("无权修改该用户")
    roles = validate_grantable_roles(user, payload.roles)
    row.display_name = payload.display_name
    row.dept_id = payload.dept_id
    row.status = payload.status
    if payload.password:
        row.password_hash = hash_password(payload.password)
    db.query(UserRole).filter(UserRole.user_id == user_id).delete()
    for role_code in roles:
        role = db.scalar(select(Role).where(Role.code == role_code))
        if role:
            db.add(UserRole(user_id=row.id, role_id=role.id))
    db.commit()
    return ok({"id": row.id})


@router.delete("/users/{user_id}")
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """删除用户（软删除）；系统账号不可删除。"""
    user.require("org:write")
    row = db.get(User, user_id)
    if row is None:
        raise NotFoundError("用户不存在")
    if row.is_system_account:
        raise ConflictError("系统账号不可删除")
    row.is_deleted = True
    db.commit()
    return ok({"id": user_id})


@router.post("/users/{user_id}/reset-key")
def reset_user_keys(
    user_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """重置该用户名下全部虚拟 Key，旧 Key 立即失效。"""
    user.require("org:write")
    target = db.get(User, user_id)
    if target is None or not dept_visible(db, user, target.dept_id):
        raise ForbiddenError("无权操作该用户")
    keys = db.scalars(
        select(VirtualKey).where(VirtualKey.owner_user_id == user_id, VirtualKey.is_deleted.is_(False))
    ).all()
    count = 0
    for vk in keys:
        plain, prefix, _ = generate_virtual_key()
        vk.key_prefix = prefix
        vk.key_hash = hash_virtual_key(plain, settings)
        vk.litellm_token_id = f"lm-{uuid.uuid4().hex[:12]}"
        count += 1
    write_op(db, user, "org:user_reset_key", "user", str(user_id), after=f"reset_count={count}", request=request)
    db.commit()
    return ok({"user_id": user_id, "reset_count": count, "message": "该用户名下虚拟 Key 已全部重置，旧 Key 立即失效"})


@router.post("/users/{user_id}/quota")
def set_user_quota(
    user_id: int,
    payload: ProjectQuota,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """设置用户月度配额。"""
    user.require("org:write")
    target = db.get(User, user_id)
    if target is None or not dept_visible(db, user, target.dept_id):
        raise ForbiddenError("无权操作该用户")
    account = db.scalar(
        select(QuotaAccount).where(
            QuotaAccount.subject_type == 4,
            QuotaAccount.subject_id == user_id,
            QuotaAccount.period_type == "month",
        )
    )
    if account is None:
        account = create_quota_account(
            db, subject_type=4, subject_id=user_id, period_type="month", token_limit=0, request_limit=0, budget_limit=0
        )
    account.token_limit = payload.token_limit
    account.request_limit = payload.request_limit
    account.budget_limit = Decimal(str(payload.budget_limit))
    account.version += 1
    write_op(db, user, "org:user_quota", "user", str(user_id), after=payload.model_dump_json(), request=request)
    db.commit()
    return ok({"user_id": user_id, "token_limit": account.token_limit})


# ---------------------------------------------------------------------------
# 项目
# ---------------------------------------------------------------------------

@router.get("/projects")
def list_projects(
    page: int = 1,
    page_size: int = 20,
    dept_id: int | None = None,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """项目列表（按项目数据范围过滤）。"""
    user.require("org:read")
    rows = list(db.scalars(select(Project).where(Project.is_deleted.is_(False)).order_by(Project.id)).all())
    if dept_id is not None:
        rows = [r for r in rows if r.dept_id == dept_id]
    if not user.is_platform_admin:
        rows = [r for r in rows if project_visible(db, user, r.id)]
    page, page_size = page_params(page, page_size)
    start = (page - 1) * page_size
    result = []
    for r in rows[start : start + page_size]:
        account = db.scalar(
            select(QuotaAccount).where(
                QuotaAccount.subject_type == 3,
                QuotaAccount.subject_id == r.id,
                QuotaAccount.period_type == "month",
            )
        )
        result.append(
            {
                "id": r.id,
                "name": r.name,
                "dept_id": r.dept_id,
                "dept_name": dept_name(db, r.dept_id),
                "owner": user_name(db, r.owner_id),
                "status": r.status,
                "description": r.description,
                "token_limit": account.token_limit if account else 0,
                "token_used": account.token_used if account else 0,
                "budget_limit": dec(account.budget_limit) if account else 0,
            }
        )
    return ok({"list": result, "total": len(rows), "page": page, "page_size": page_size})


@router.post("/projects")
def create_project(
    payload: ProjectPayload,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """新建项目并同步创建月度配额账户。"""
    user.require("org:write")
    row = Project(**payload.model_dump(), quota_account_id=None)
    db.add(row)
    db.flush()
    account = create_quota_account(
        db,
        subject_type=3,
        subject_id=row.id,
        period_type="month",
        token_limit=5_000_000,
        request_limit=50_000,
        budget_limit=5000,
    )
    row.quota_account_id = account.id
    db.commit()
    return ok({"id": row.id})


@router.put("/projects/{project_id}")
def update_project(
    project_id: int,
    payload: ProjectPayload,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """更新项目。"""
    user.require("org:write")
    row = db.get(Project, project_id)
    if row is None:
        raise NotFoundError("项目不存在")
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    db.commit()
    return ok({"id": row.id})


@router.delete("/projects/{project_id}")
def delete_project(
    project_id: int,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """删除项目（软删除）。"""
    user.require("org:write")
    row = db.get(Project, project_id)
    if row is None:
        raise NotFoundError("项目不存在")
    row.is_deleted = True
    db.commit()
    return ok({"id": project_id})


@router.post("/projects/{project_id}/quota")
def project_quota(
    project_id: int,
    payload: ProjectQuota,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """设置项目月度配额。"""
    user.require("org:write")
    row = db.get(Project, project_id)
    if row is None:
        raise NotFoundError("项目不存在")
    account = db.scalar(
        select(QuotaAccount).where(
            QuotaAccount.subject_type == 3,
            QuotaAccount.subject_id == project_id,
            QuotaAccount.period_type == "month",
        )
    )
    if account is None:
        raise NotFoundError("配额账户不存在")
    account.token_limit = payload.token_limit
    account.request_limit = payload.request_limit
    account.budget_limit = Decimal(str(payload.budget_limit))
    account.version += 1
    db.commit()
    return ok({"id": project_id, "token_limit": account.token_limit})
