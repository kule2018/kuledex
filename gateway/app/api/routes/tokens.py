"""路由层：虚拟 Key（Token）管理。"""

from __future__ import annotations

import json
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import generate_virtual_key, hash_virtual_key, mask_key
from app.core.errors import ConflictError, ForbiddenError
from app.core.response import ok
from app.core.security import CurrentUser
from app.dependencies.deps import get_current_user, get_db
from app.models.entities import Department, QuotaAccount, VirtualKey
from app.schemas.admin import TokenBatch, TokenCreate, TokenQuotaUpdate, TokenStatusUpdate
from app.services.common import (
    assert_vk_access,
    can_access_vk,
    create_quota_for_vk,
    scoped_vks,
    vk_dict,
    write_op,
)

router = APIRouter(prefix="/api/admin/tokens", tags=["tokens"])
settings = get_settings()


@router.get("")
def list_tokens(
    page: int = 1,
    page_size: int = 20,
    keyword: str = "",
    status: str = "",
    dept_id: int | None = None,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """分页列出当前用户数据范围内的虚拟 Key。"""
    user.require("token:read")
    rows = scoped_vks(db, user)
    if keyword:
        rows = [r for r in rows if keyword.lower() in r.name.lower() or keyword.lower() in r.key_prefix.lower()]
    if status:
        rows = [r for r in rows if r.status == status]
    if dept_id is not None:
        rows = [r for r in rows if r.dept_id == dept_id]
    rows.sort(key=lambda r: r.id, reverse=True)
    page, page_size = max(1, page), min(200, max(1, page_size))
    start = (page - 1) * page_size
    return ok(
        {
            "list": [vk_dict(db, r) for r in rows[start : start + page_size]],
            "total": len(rows),
            "page": page,
            "page_size": page_size,
        }
    )


@router.post("")
def admin_create_vk(
    payload: TokenCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """创建虚拟 Key；明文仅在创建时返回一次。"""
    user.require("token:create")
    dept = db.get(Department, payload.dept_id) if payload.dept_id else None
    if payload.dept_id is not None and not user.can_access_dept(payload.dept_id, dept.path if dept else ""):
        raise ForbiddenError("无权在该部门创建 Token")
    plain, prefix, _ = generate_virtual_key()
    vk = VirtualKey(
        name=payload.name,
        key_prefix=prefix,
        key_hash=hash_virtual_key(plain, settings),
        owner_user_id=payload.owner_user_id,
        dept_id=payload.dept_id,
        project_id=payload.project_id,
        allowed_models=payload.allowed_models,
        status="active",
        expires_at=payload.expires_at,
        ip_whitelist=payload.ip_whitelist,
        litellm_token_id=f"lm-{uuid.uuid4().hex[:12]}",
    )
    db.add(vk)
    db.flush()
    create_quota_for_vk(db, vk.id, payload.token_limit, payload.request_limit, payload.budget_limit)
    log_snapshot = vk_dict(db, vk)
    log_snapshot["key_prefix"] = mask_key(vk.key_prefix)
    write_op(db, user, "token:create", "virtual_key", str(vk.id), after=json.dumps(log_snapshot, ensure_ascii=False, default=str), request=request)
    db.commit()
    result = vk_dict(db, vk)
    result["plain_key"] = plain
    return ok(result, message="Token 创建成功，明文仅显示一次")


@router.get("/{token_id}")
def get_token(
    token_id: int,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """查看单个虚拟 Key 详情（不返回明文）。"""
    user.require("token:read")
    vk = assert_vk_access(db, user, token_id)
    return ok(vk_dict(db, vk))


@router.post("/batch")
def batch_tokens(
    payload: TokenBatch,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """批量启停/回收/删除虚拟 Key。"""
    user.require("token:update")
    succeeded: list[int] = []
    failed: list[dict[str, object]] = []
    for token_id in payload.ids:
        vk = db.get(VirtualKey, token_id)
        if vk is None or not can_access_vk(db, user, vk):
            failed.append({"id": token_id, "reason": "不存在或无权操作"})
            continue
        if payload.action == "resume" and vk.status == "revoked":
            failed.append({"id": token_id, "reason": "已回收的 Token 不可恢复"})
            continue
        if payload.action == "pause":
            vk.status = "paused"
        elif payload.action == "resume":
            vk.status = "active"
        elif payload.action == "revoke":
            vk.status = "revoked"
        elif payload.action == "delete":
            vk.is_deleted = True
        succeeded.append(token_id)
    write_op(db, user, "token:batch", "virtual_key", ",".join(map(str, payload.ids)), after=payload.action, request=request)
    db.commit()
    return ok({"succeeded": succeeded, "failed": failed, "success_count": len(succeeded), "fail_count": len(failed)})


@router.post("/{token_id}/reset-key")
def reset_token_key(
    token_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """重置密钥，旧密钥立即失效，新明文仅显示一次。"""
    user.require("token:reset")
    vk = assert_vk_access(db, user, token_id)
    plain, prefix, _ = generate_virtual_key()
    vk.key_prefix = prefix
    vk.key_hash = hash_virtual_key(plain, settings)
    vk.litellm_token_id = f"lm-{uuid.uuid4().hex[:12]}"
    write_op(db, user, "token:reset", "virtual_key", str(vk.id), before=mask_key(vk.key_prefix), request=request)
    db.commit()
    result = vk_dict(db, vk)
    result["plain_key"] = plain
    return ok(result, message="密钥已重置，旧密钥立即失效；新明文仅显示一次")


@router.patch("/{token_id}/status")
def update_token_status(
    token_id: int,
    payload: TokenStatusUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """启停/回收虚拟 Key；已回收的 Key 不可恢复。"""
    user.require("token:update")
    vk = assert_vk_access(db, user, token_id)
    if vk.status == "revoked" and payload.status != "revoked":
        raise ConflictError("已回收的 Token 不可恢复")
    before = vk.status
    vk.status = payload.status
    write_op(db, user, "token:status", "virtual_key", str(vk.id), before=before, after=payload.status, request=request)
    db.commit()
    return ok(vk_dict(db, vk))


@router.patch("/{token_id}/quota")
def update_token_quota(
    token_id: int,
    payload: TokenQuotaUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """调整虚拟 Key 的日/月/累计三级配额。"""
    user.require("token:update")
    vk = assert_vk_access(db, user, token_id)
    accounts = db.scalars(
        select(QuotaAccount).where(QuotaAccount.subject_type == 5, QuotaAccount.subject_id == vk.id)
    ).all()
    for account in accounts:
        factor = {"day": 0.1, "month": 1, "total": 3}[account.period_type]
        if payload.token_limit is not None:
            account.token_limit = int(payload.token_limit * factor)
        if payload.request_limit is not None:
            account.request_limit = int(payload.request_limit * factor)
        if payload.budget_limit is not None:
            account.budget_limit = Decimal(str(payload.budget_limit)) * Decimal(str(factor))
        account.version += 1
    write_op(db, user, "token:quota", "virtual_key", str(vk.id), after=payload.model_dump_json(), request=request)
    db.commit()
    return ok(vk_dict(db, vk))
