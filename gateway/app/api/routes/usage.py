"""路由层：用量统计与导出。"""

from __future__ import annotations

import csv
import threading
import uuid
from collections import defaultdict
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import BASE_DIR, get_settings
from app.core.errors import ForbiddenError, NotFoundError
from app.core.response import ok
from app.core.security import CurrentUser
from app.dependencies.deps import get_current_user, get_db
from app.models.entities import ExportTask, User, VirtualKey
from app.repositories.auth_repo import AuthRepository
from app.repositories.usage_repo import filtered_details
from app.schemas.admin import UsageExport
from app.services.common import dec, dept_name, iso, page_params, project_name, user_name, write_op

router = APIRouter(prefix="/api/admin/usage", tags=["usage"])
settings = get_settings()


@router.get("/summary")
def usage_summary(
    start: str = "",
    end: str = "",
    dept_id: int | None = None,
    project_id: int | None = None,
    virtual_key_id: int | None = None,
    model: str = "",
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """用量汇总卡片。"""
    user.require("usage:read")
    rows = filtered_details(db, user, start, end, dept_id, project_id, virtual_key_id, model)
    tokens = sum(r.total_tokens for r in rows)
    return ok(
        {
            "total_calls": len(rows),
            "total_tokens": tokens,
            "input_tokens": sum(r.prompt_tokens for r in rows),
            "output_tokens": sum(r.completion_tokens for r in rows),
            "total_cost": round(sum(dec(r.cost) for r in rows), 4),
            "active_tokens": len({r.virtual_key_id for r in rows if r.virtual_key_id}),
            "avg_latency_ms": int(sum(r.latency_ms for r in rows) / len(rows)) if rows else 0,
        }
    )


@router.get("/trend")
def usage_trend(
    start: str = "",
    end: str = "",
    granularity: str = "day",
    dept_id: int | None = None,
    project_id: int | None = None,
    virtual_key_id: int | None = None,
    model: str = "",
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """用量趋势曲线。"""
    user.require("usage:read")
    rows = filtered_details(db, user, start, end, dept_id, project_id, virtual_key_id, model)
    buckets: dict[str, dict[str, float]] = defaultdict(lambda: {"tokens": 0, "calls": 0, "cost": 0.0})
    for r in rows:
        key = r.created_at.strftime("%m-%d %H:00") if granularity == "hour" else r.created_at.strftime("%m-%d")
        buckets[key]["tokens"] += r.total_tokens
        buckets[key]["calls"] += 1
        buckets[key]["cost"] += dec(r.cost)
    points = [
        {"time": k, "tokens": int(v["tokens"]), "calls": int(v["calls"]), "cost": round(v["cost"], 4)}
        for k, v in sorted(buckets.items())
    ]
    return ok({"points": points, "trend": points})


@router.get("/ranking")
def usage_ranking(
    by: str = "dept",
    start: str = "",
    end: str = "",
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """按部门/项目/Token/模型的用量排行。"""
    user.require("usage:read")
    rows = filtered_details(db, user, start, end, None, None, None, "")
    counts: dict[str, dict[str, float]] = defaultdict(lambda: {"tokens": 0, "calls": 0, "cost": 0.0})
    for r in rows:
        if by == "project":
            name = project_name(db, r.project_id) or "未分配项目"
        elif by == "token":
            vk = db.get(VirtualKey, r.virtual_key_id) if r.virtual_key_id else None
            name = vk.name if vk else "未知 Token"
        elif by == "model":
            name = r.alias or r.upstream_model
        else:
            name = dept_name(db, r.dept_id) or "未分配部门"
        counts[name]["tokens"] += r.total_tokens
        counts[name]["calls"] += 1
        counts[name]["cost"] += dec(r.cost)
    result = [
        {"name": k, "tokens": int(v["tokens"]), "calls": int(v["calls"]), "cost": round(v["cost"], 4)}
        for k, v in sorted(counts.items(), key=lambda item: item[1]["tokens"], reverse=True)
    ]
    return ok({"list": result})


@router.get("/detail")
def usage_detail(
    page: int = 1,
    page_size: int = 20,
    start: str = "",
    end: str = "",
    dept_id: int | None = None,
    project_id: int | None = None,
    virtual_key_id: int | None = None,
    model: str = "",
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """调用明细分页列表。"""
    user.require("usage:read")
    rows = filtered_details(db, user, start, end, dept_id, project_id, virtual_key_id, model)
    rows.sort(key=lambda r: r.created_at, reverse=True)
    page, page_size = page_params(page, page_size)
    start_idx = (page - 1) * page_size
    detail = [
        {
            "request_id": r.request_id,
            "time": iso(r.created_at),
            "user": user_name(db, r.user_id),
            "project": project_name(db, r.project_id),
            "model": r.alias or r.upstream_model,
            "tokens": r.total_tokens,
            "prompt_tokens": r.prompt_tokens,
            "completion_tokens": r.completion_tokens,
            "cost": round(dec(r.cost), 6),
            "latency_ms": r.latency_ms,
            "status": r.status,
        }
        for r in rows[start_idx : start_idx + page_size]
    ]
    return ok({"list": detail, "total": len(rows), "page": page, "page_size": page_size})


@router.post("/export")
def usage_export(
    payload: UsageExport,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """提交异步导出任务，返回 task_id 供轮询与下载。"""
    user.require("usage:export")
    task_id = uuid.uuid4().hex
    export_dir = BASE_DIR / "data" / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    task = ExportTask(
        task_id=task_id,
        owner_id=user.id,
        status="pending",
        filters=payload.model_dump(mode="json"),
        row_count=0,
        file_path=str(export_dir / f"usage-{task_id}.csv"),
    )
    db.add(task)
    write_op(db, user, "usage:export", "export_task", task_id, before="pending", request=request)
    db.commit()

    def runner() -> None:
        with db.app.state.database.session() as export_db:
            try:
                task_row = export_db.scalar(select(ExportTask).where(ExportTask.task_id == task_id))
                if task_row is None:
                    return
                owner = export_db.get(User, task_row.owner_id)
                current = AuthRepository(export_db).build_current_user(owner) if owner else None
                if current is None:
                    raise RuntimeError("导出任务归属用户不存在")
                filters = task_row.filters
                rows = filtered_details(
                    export_db,
                    current,
                    str(filters.get("start", "")),
                    str(filters.get("end", "")),
                    None,
                    None,
                    None,
                    str(filters.get("model", "")),
                )
                with Path(task_row.file_path).open("w", encoding="utf-8-sig", newline="") as handle:
                    writer = csv.writer(handle)
                    writer.writerow(["request_id", "time", "user", "project", "model", "tokens", "cost", "status"])
                    for r in rows:
                        writer.writerow(
                            [
                                r.request_id,
                                iso(r.created_at),
                                user_name(export_db, r.user_id),
                                project_name(export_db, r.project_id),
                                r.alias or r.upstream_model,
                                r.total_tokens,
                                dec(r.cost),
                                r.status,
                            ]
                        )
                task_row.status = "success"
                task_row.row_count = len(rows)
            except Exception as exc:
                task_row.status = "failed"
                task_row.error = str(exc)[:500]
            export_db.commit()

    threading.Thread(target=runner, name=f"kodex-export-{task_id[:8]}", daemon=True).start()
    return ok({"task_id": task_id, "status": "pending", "message": "导出任务已提交，完成后可下载"})


@router.get("/export/{task_id}/status")
def usage_export_status(
    task_id: str,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """查询导出任务状态。"""
    user.require("usage:export")
    task = db.scalar(select(ExportTask).where(ExportTask.task_id == task_id))
    if task is None:
        raise NotFoundError("导出任务不存在")
    if task.owner_id != user.id and not user.is_platform_admin:
        raise ForbiddenError("无权查看该导出任务")
    return ok({"task_id": task_id, "status": task.status, "row_count": task.row_count, "error": task.error})


@router.get("/export/{task_id}")
def usage_download(
    task_id: str,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> Response:
    """下载导出 CSV 文件。"""
    user.require("usage:export")
    task = db.scalar(select(ExportTask).where(ExportTask.task_id == task_id))
    if task is None:
        raise NotFoundError("导出任务不存在")
    if task.owner_id != user.id and not user.is_platform_admin:
        raise ForbiddenError("无权下载该导出文件")
    path = Path(task.file_path)
    if not path.exists():
        raise NotFoundError("导出文件不存在")
    return FileResponse(path, filename=path.name, media_type="text/csv")
