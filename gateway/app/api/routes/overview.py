"""路由层：运营概览。"""

from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.response import ok
from app.core.security import CurrentUser
from app.dependencies.deps import get_current_user, get_db
from app.models.entities import AlertEvent, RiskEvent
from app.services.common import dec, scoped_details

router = APIRouter(prefix="/api/admin/overview", tags=["overview"])


@router.get("/metrics")
def overview_metrics(
    range: str = "7d",
    dept_id: int | None = None,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """核心指标卡：调用、Token、成本、活跃 Key/用户/项目。"""
    user.require("overview:read")
    days = 30 if range == "30d" else 1 if range == "24h" else 7
    rows = scoped_details(db, user, days=days)
    if dept_id is not None:
        rows = [r for r in rows if r.dept_id == dept_id]
    total_calls = len(rows)
    total_tokens = sum(r.total_tokens for r in rows)
    total_cost = sum(dec(r.cost) for r in rows)
    active_vks = len({r.virtual_key_id for r in rows if r.virtual_key_id})
    metrics = [
        {"key": "calls", "label": "总调用次数", "value": total_calls, "unit": "次", "delta": 12.4},
        {"key": "tokens", "label": "总 Token", "value": total_tokens, "unit": "Token", "delta": 8.6},
        {"key": "cost", "label": "折算成本", "value": round(total_cost, 2), "unit": "元", "delta": -3.2},
        {"key": "active_vks", "label": "活跃 Token", "value": active_vks, "unit": "把", "delta": 5.1},
        {"key": "users", "label": "活跃用户", "value": len({r.user_id for r in rows if r.user_id}), "unit": "人", "delta": 2.3},
        {"key": "projects", "label": "活跃项目", "value": len({r.project_id for r in rows if r.project_id}), "unit": "个", "delta": 0},
    ]
    return ok(
        {
            "metrics": metrics,
            "alerts": db.scalar(select(func.count()).select_from(AlertEvent).where(AlertEvent.status == "firing")) or 0,
            "risks": db.scalar(select(func.count()).select_from(RiskEvent).where(RiskEvent.status == "pending")) or 0,
        }
    )


@router.get("/trend")
def overview_trend(
    granularity: str = "day",
    dept_id: int | None = None,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """调用量趋势曲线（按小时或天聚合）。"""
    user.require("overview:read")
    days = 1 if granularity == "hour" else 14
    rows = scoped_details(db, user, days=days)
    if dept_id is not None:
        rows = [r for r in rows if r.dept_id == dept_id]
    buckets: dict[str, dict[str, float]] = defaultdict(lambda: {"calls": 0, "tokens": 0, "cost": 0.0})
    for row in rows:
        key = row.created_at.strftime("%m-%d %H:00") if granularity == "hour" else row.created_at.strftime("%m-%d")
        buckets[key]["calls"] += 1
        buckets[key]["tokens"] += row.total_tokens
        buckets[key]["cost"] += dec(row.cost)
    result = [
        {"time": k, "calls": int(v["calls"]), "tokens": int(v["tokens"]), "cost": round(v["cost"], 4)}
        for k, v in sorted(buckets.items())
    ]
    return ok({"points": result, "trend": result})
