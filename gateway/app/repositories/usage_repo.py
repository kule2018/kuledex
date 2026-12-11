"""数据访问层：调用明细与审计记录查询。"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import CurrentUser
from app.models.entities import AuditLog, CallDetail
from app.services.common import audit_visible, scoped_details


def filtered_details(
    db: Session,
    user: CurrentUser,
    start: str,
    end: str,
    dept_id: int | None,
    project_id: int | None,
    virtual_key_id: int | None,
    model: str,
) -> list[CallDetail]:
    """按时间/部门/项目/Key/模型过滤调用明细（已含数据范围）。"""
    rows = scoped_details(db, user, days=365)
    if start:
        try:
            start_dt = datetime.fromisoformat(start[:19])
            rows = [r for r in rows if r.created_at >= start_dt]
        except ValueError:
            pass
    if end:
        try:
            end_dt = datetime.fromisoformat(end[:19]) + timedelta(days=1)
            rows = [r for r in rows if r.created_at <= end_dt]
        except ValueError:
            pass
    if dept_id is not None:
        rows = [r for r in rows if r.dept_id == dept_id]
    if project_id is not None:
        rows = [r for r in rows if r.project_id == project_id]
    if virtual_key_id is not None:
        rows = [r for r in rows if r.virtual_key_id == virtual_key_id]
    if model:
        rows = [r for r in rows if model.lower() in (r.alias + r.upstream_model).lower()]
    return rows


def filtered_audits(
    db: Session,
    user: CurrentUser,
    *,
    request_id: str = "",
    status: str = "",
    user_id: int | None = None,
    project_id: int | None = None,
    model: str = "",
    start: str = "",
    end: str = "",
    level: str = "",
) -> list[AuditLog]:
    """按条件过滤审计记录（已含数据范围）。"""
    rows = list(
        db.scalars(
            select(AuditLog).where(AuditLog.is_deleted.is_(False)).order_by(AuditLog.started_at.desc())
        ).all()
    )
    if request_id:
        rows = [r for r in rows if request_id.lower() in r.request_id.lower()]
    if status:
        rows = [r for r in rows if r.status == status]
    if user_id is not None:
        rows = [r for r in rows if r.user_id == user_id]
    if project_id is not None:
        rows = [r for r in rows if r.project_id == project_id]
    if model:
        rows = [r for r in rows if model.lower() in (r.alias + r.upstream_model).lower()]
    if level:
        rows = [r for r in rows if ("high" if r.status != "success" else "low") == level]
    if start:
        try:
            start_dt = datetime.fromisoformat(start[:19])
            rows = [r for r in rows if r.started_at >= start_dt]
        except ValueError:
            pass
    if end:
        try:
            end_dt = datetime.fromisoformat(end[:19]) + timedelta(days=1)
            rows = [r for r in rows if r.started_at <= end_dt]
        except ValueError:
            pass
    return [r for r in rows if audit_visible(db, user, r)]
