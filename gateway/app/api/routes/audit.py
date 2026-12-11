"""路由层：调用审计与内容还原。"""

from __future__ import annotations

import csv
import uuid
from datetime import timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import BASE_DIR, get_settings
from app.core.crypto import decrypt_secret
from app.core.errors import ForbiddenError, NotFoundError
from app.core.response import ok
from app.core.security import CurrentUser
from app.dependencies.deps import get_current_user, get_db
from app.models.entities import AuditLog, ExportTask
from app.repositories.usage_repo import filtered_audits
from app.services.common import audit_visible, dec, iso, page_params, project_name, user_name, write_op

router = APIRouter(prefix="/api/admin", tags=["audit"])
settings = get_settings()


def _decrypt_blob(blob: str | None) -> str:
    """解密审计中存储的脱敏密文。"""
    if not blob:
        return "无可用密文（该记录仅保存脱敏摘要）"
    raw = bytes.fromhex(blob)
    if len(raw) < 28:
        return "密文格式无效"
    iv, tag, cipher = raw[:12], raw[12:28], raw[28:]
    try:
        return decrypt_secret(cipher, iv, tag, settings)
    except ValueError:
        return "密文解密失败"


@router.get("/audit/list")
def audit_list(
    page: int = 1,
    page_size: int = 20,
    request_id: str = "",
    status: str = "",
    user_id: int | None = None,
    project_id: int | None = None,
    model: str = "",
    start: str = "",
    end: str = "",
    level: str = "",
    db: Session = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """审计记录分页列表（已按数据范围过滤）。"""
    current.require("audit:read")
    rows = filtered_audits(
        db,
        current,
        request_id=request_id,
        status=status,
        user_id=user_id,
        project_id=project_id,
        model=model,
        start=start,
        end=end,
        level=level,
    )
    page, page_size = page_params(page, page_size)
    start_idx = (page - 1) * page_size
    result = [
        {
            "request_id": r.request_id,
            "time": iso(r.started_at),
            "user": user_name(db, r.user_id),
            "project": project_name(db, r.project_id),
            "model": r.alias or r.upstream_model,
            "status": r.status,
            "latency_ms": r.latency_ms,
            "ttft_ms": r.ttft_ms,
            "tokens": r.total_tokens,
            "cost": round(dec(r.cost), 6),
            "is_stream": r.is_stream,
            "error_code": r.error_code,
            "risk": "high" if r.status != "success" else "",
        }
        for r in rows[start_idx : start_idx + page_size]
    ]
    return ok({"list": result, "total": len(rows), "page": page, "page_size": page_size})


@router.post("/audit/export")
def audit_export(
    request: Request,
    request_id: str = "",
    status: str = "",
    user_id: int | None = None,
    model: str = "",
    start: str = "",
    end: str = "",
    db: Session = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """导出审计记录 CSV（同步生成）。"""
    current.require("audit:read")
    rows = filtered_audits(db, current, request_id=request_id, status=status, user_id=user_id, model=model, start=start, end=end)
    export_dir = BASE_DIR / "data" / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    task_id = uuid.uuid4().hex
    path = export_dir / f"audit-{task_id}.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["request_id", "time", "user", "project", "model", "status", "tokens", "cost", "error_code"])
        for row in rows:
            writer.writerow(
                [
                    row.request_id,
                    iso(row.started_at),
                    user_name(db, row.user_id),
                    project_name(db, row.project_id),
                    row.alias,
                    row.status,
                    row.total_tokens,
                    dec(row.cost),
                    row.error_code,
                ]
            )
    db.add(
        ExportTask(
            task_id=task_id,
            owner_id=current.id,
            status="success",
            filters={"request_id": request_id},
            row_count=len(rows),
            file_path=str(path),
        )
    )
    write_op(db, current, "audit:export", "export_task", task_id, request=request)
    db.commit()
    return ok({"task_id": task_id, "status": "success", "row_count": len(rows)})


@router.get("/export/{task_id}")
def download_export(
    task_id: str,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> Response:
    """下载导出任务文件。"""
    task = db.scalar(select(ExportTask).where(ExportTask.task_id == task_id))
    if task is None:
        raise NotFoundError("导出任务不存在")
    if task.owner_id != user.id and not user.is_platform_admin:
        raise ForbiddenError("无权下载该导出文件")
    path = Path(task.file_path)
    if not path.exists():
        raise NotFoundError("导出文件不存在")
    return FileResponse(path, filename=path.name, media_type="text/csv")


@router.get("/audit/{request_id}")
def audit_detail(
    request_id: str,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """审计记录详情。"""
    user.require("audit:read")
    row = db.scalar(select(AuditLog).where(AuditLog.request_id == request_id))
    if row is None:
        raise NotFoundError("调用记录不存在")
    if not audit_visible(db, user, row):
        raise ForbiddenError("无权查看该调用记录")
    return ok(
        {
            "request_id": row.request_id,
            "session_id": row.session_id,
            "trace_id": row.trace_id,
            "time": iso(row.started_at),
            "user": user_name(db, row.user_id),
            "project": project_name(db, row.project_id),
            "model": row.alias or row.upstream_model,
            "upstream_model": row.upstream_model,
            "fallback_from": row.fallback_from,
            "fallback_to": row.fallback_to,
            "status": row.status,
            "error_code": row.error_code,
            "latency_ms": row.latency_ms,
            "ttft_ms": row.ttft_ms,
            "prompt_tokens": row.prompt_tokens,
            "completion_tokens": row.completion_tokens,
            "total_tokens": row.total_tokens,
            "cost": round(dec(row.cost), 6),
            "is_stream": row.is_stream,
            "is_estimated": row.is_estimated,
            "prompt_digest": row.prompt_digest,
            "completion_digest": row.completion_digest,
            "reveal_count": row.reveal_count,
            "client_ip": row.client_ip,
        }
    )


@router.get("/audit/{request_id}/trace")
def audit_trace(
    request_id: str,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """调用链路分步视图。"""
    user.require("audit:read")
    row = db.scalar(select(AuditLog).where(AuditLog.request_id == request_id))
    if row is None:
        raise NotFoundError("调用记录不存在")
    if not audit_visible(db, user, row):
        raise ForbiddenError("无权查看该调用链路")
    base = row.started_at
    steps = [
        {"name": "鉴权", "status": "success", "duration_ms": 3, "at": iso(base)},
        {"name": "限流", "status": "success", "duration_ms": 2, "at": iso(base + timedelta(milliseconds=3))},
        {"name": "配额预扣", "status": "success", "duration_ms": 4, "at": iso(base + timedelta(milliseconds=5))},
        {"name": "路由", "status": "success", "duration_ms": 2, "at": iso(base + timedelta(milliseconds=9))},
        {
            "name": "上游调用",
            "status": row.status,
            "duration_ms": max(0, row.latency_ms - 20),
            "at": iso(base + timedelta(milliseconds=11)),
        },
        {"name": "成本核算与记账", "status": "success", "duration_ms": 3, "at": iso(base + timedelta(milliseconds=row.latency_ms))},
        {"name": "Outbox 投递", "status": "success", "duration_ms": 2, "at": iso(base + timedelta(milliseconds=row.latency_ms + 3))},
    ]
    return ok({"request_id": request_id, "trace_id": row.trace_id, "steps": steps})


@router.post("/audit/{request_id}/reveal")
def audit_reveal(
    request_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """还原脱敏后的 Prompt/Completion，需 audit:reveal 权限并留痕。"""
    user.require("audit:reveal")
    row = db.scalar(select(AuditLog).where(AuditLog.request_id == request_id))
    if row is None:
        raise NotFoundError("调用记录不存在")
    if not audit_visible(db, user, row):
        raise ForbiddenError("无权查看该调用记录")
    row.reveal_count += 1
    write_op(db, user, "audit:reveal", "audit_log", request_id, after=f"reveal_count={row.reveal_count}", request=request)
    db.commit()
    return ok(
        {
            "prompt": _decrypt_blob(row.prompt_cipher),
            "completion": _decrypt_blob(row.completion_cipher),
            "reveal_count": row.reveal_count,
        }
    )
