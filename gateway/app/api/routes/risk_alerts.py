"""路由层：风险事件、风险策略与告警。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.response import ok
from app.core.security import CurrentUser
from app.dependencies.deps import get_current_user, get_db
from app.models.entities import AlertEvent, AlertRule, OutboxEvent, RiskEvent, RiskPolicy, VirtualKey
from app.schemas.admin import AlertRulePayload, AlertTest, RiskHandle, RiskPolicyPayload
from app.services.common import dec, iso, page_params, user_name, write_op

router = APIRouter(prefix="/api/admin", tags=["risk-alerts"])


# ---------------------------------------------------------------------------
# 风险
# ---------------------------------------------------------------------------

@router.get("/risk/list")
def risk_list(
    page: int = 1,
    page_size: int = 20,
    level: str = "",
    status: str = "",
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """风险事件分页列表。"""
    user.require("risk:read")
    rows = list(db.scalars(select(RiskEvent).order_by(RiskEvent.created_at.desc())).all())
    if level:
        rows = [r for r in rows if r.level == level]
    if status:
        rows = [r for r in rows if r.status == status]
    page, page_size = page_params(page, page_size)
    start = (page - 1) * page_size
    result = []
    for r in rows[start : start + page_size]:
        vk = db.get(VirtualKey, r.virtual_key_id) if r.virtual_key_id else None
        result.append(
            {
                "id": r.id,
                "time": iso(r.created_at),
                "type": r.type,
                "user": user_name(db, r.user_id),
                "virtual_key": vk.name if vk else "",
                "score": r.score,
                "level": r.level,
                "evidence": r.evidence,
                "status": r.status,
                "handle_note": r.handle_note,
            }
        )
    return ok({"list": result, "total": len(rows), "page": page, "page_size": page_size})


@router.post("/risk/{risk_id}/handle")
def risk_handle(
    risk_id: int,
    payload: RiskHandle,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """处置风险事件（标记为已解决或忽略）。"""
    user.require("risk:handle")
    row = db.get(RiskEvent, risk_id)
    if row is None:
        raise NotFoundError("风险事件不存在")
    row.status = payload.status
    row.handle_note = payload.note
    row.handler_id = user.id
    write_op(db, user, "risk:handle", "risk_event", str(risk_id), after=payload.status, request=request)
    db.commit()
    return ok({"id": risk_id, "status": row.status})


@router.get("/risk/policies")
def risk_policies(
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """风险策略列表。"""
    user.require("risk:read")
    rows = db.scalars(select(RiskPolicy).where(RiskPolicy.is_deleted.is_(False)).order_by(RiskPolicy.id)).all()
    return ok(
        {
            "list": [
                {
                    "id": r.id,
                    "name": r.name,
                    "type": r.type,
                    "params": r.params,
                    "action": r.action,
                    "level": r.level,
                    "enabled": r.enabled,
                }
                for r in rows
            ]
        }
    )


@router.post("/risk/policies")
def create_risk_policy(
    payload: RiskPolicyPayload,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """新建风险策略。"""
    user.require("risk:config")
    row = RiskPolicy(**payload.model_dump())
    db.add(row)
    db.commit()
    return ok({"id": row.id})


@router.put("/risk/policies/{policy_id}")
def update_risk_policy(
    policy_id: int,
    payload: RiskPolicyPayload,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """更新风险策略。"""
    user.require("risk:config")
    row = db.get(RiskPolicy, policy_id)
    if row is None:
        raise NotFoundError("风险策略不存在")
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    db.commit()
    return ok({"id": row.id})


@router.delete("/risk/policies/{policy_id}")
def delete_risk_policy(
    policy_id: int,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """删除风险策略（软删除）。"""
    user.require("risk:config")
    row = db.get(RiskPolicy, policy_id)
    if row is None:
        raise NotFoundError("风险策略不存在")
    row.is_deleted = True
    db.commit()
    return ok({"id": policy_id})


# ---------------------------------------------------------------------------
# 告警
# ---------------------------------------------------------------------------

@router.get("/alerts/events")
def alert_events(
    page: int = 1,
    page_size: int = 20,
    status: str = "",
    level: str = "",
    type: str = "",
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """告警事件分页列表。"""
    user.require("alert:read")
    rows = list(db.scalars(select(AlertEvent).order_by(AlertEvent.started_at.desc())).all())
    if status:
        rows = [r for r in rows if r.status == status]
    if level:
        rows = [r for r in rows if r.level == level]
    if type:
        rows = [r for r in rows if type.lower() in (r.handle_note or "").lower()]
    page, page_size = page_params(page, page_size)
    start = (page - 1) * page_size
    result = []
    for r in rows[start : start + page_size]:
        rule = db.get(AlertRule, r.rule_id) if r.rule_id else None
        result.append(
            {
                "id": r.id,
                "time": iso(r.started_at),
                "type": rule.metric if rule else "alert",
                "title": (r.handle_note.split("｜")[0] if r.handle_note else "告警事件"),
                "description": (r.handle_note.split("｜")[-1] if r.handle_note else ""),
                "level": r.level,
                "channel": "平台内 / 邮件",
                "status": r.status,
                "value": dec(r.value),
            }
        )
    return ok({"list": result, "total": len(rows), "page": page, "page_size": page_size})


@router.post("/alerts/events/{event_id}/handle")
def handle_alert_event(
    event_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """静默告警事件。"""
    user.require("alert:read")
    row = db.get(AlertEvent, event_id)
    if row is None:
        raise NotFoundError("告警事件不存在")
    row.status = "silenced"
    row.handle_by = user.id
    write_op(db, user, "alert:handle", "alert_event", str(event_id), after="silenced", request=request)
    db.commit()
    return ok({"id": event_id, "status": row.status})


@router.post("/alerts/events/{event_id}/resolve")
def resolve_alert_event(
    event_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """解决告警事件。"""
    user.require("alert:read")
    row = db.get(AlertEvent, event_id)
    if row is None:
        raise NotFoundError("告警事件不存在")
    row.status = "resolved"
    row.resolved_at = datetime.utcnow()
    row.handle_by = user.id
    write_op(db, user, "alert:resolve", "alert_event", str(event_id), after="resolved", request=request)
    db.commit()
    return ok({"id": event_id, "status": row.status})


@router.post("/alerts/events/{event_id}/retry")
def retry_alert_event(
    event_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """重投告警通知（写入 Outbox）。"""
    user.require("alert:read")
    row = db.get(AlertEvent, event_id)
    if row is None:
        raise NotFoundError("告警事件不存在")
    db.add(
        OutboxEvent(
            aggregate_type="alert_event",
            aggregate_id=str(event_id),
            event_type="alert_notify_retry",
            payload={"event_id": event_id, "operator": user.display_name},
            status="pending",
            partition_key=f"alert-{event_id}",
            next_retry_at=datetime.utcnow(),
        )
    )
    write_op(db, user, "alert:retry", "alert_event", str(event_id), request=request)
    db.commit()
    return ok({"id": event_id, "retry": True})


@router.get("/alerts/rules")
def alert_rules(
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """告警规则列表。"""
    user.require("alert:read")
    rows = db.scalars(select(AlertRule).where(AlertRule.is_deleted.is_(False)).order_by(AlertRule.id)).all()
    return ok(
        {
            "list": [
                {
                    "id": r.id,
                    "name": r.name,
                    "metric": r.metric,
                    "operator": r.operator,
                    "threshold": dec(r.threshold),
                    "duration": r.duration,
                    "level": r.level,
                    "notify_channel_ids": r.notify_channel_ids,
                    "silence_minutes": r.silence_minutes,
                    "status": r.status,
                }
                for r in rows
            ]
        }
    )


@router.post("/alerts/rules")
def create_alert_rule(
    payload: AlertRulePayload,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """新建告警规则。"""
    user.require("alert:config")
    data = payload.model_dump()
    data["threshold"] = Decimal(str(data["threshold"]))
    row = AlertRule(**data)
    db.add(row)
    db.commit()
    return ok({"id": row.id})


@router.put("/alerts/rules/{rule_id}")
def update_alert_rule(
    rule_id: int,
    payload: AlertRulePayload,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """更新告警规则。"""
    user.require("alert:config")
    row = db.get(AlertRule, rule_id)
    if row is None:
        raise NotFoundError("告警规则不存在")
    data = payload.model_dump()
    data["threshold"] = Decimal(str(data["threshold"]))
    for key, value in data.items():
        setattr(row, key, value)
    db.commit()
    return ok({"id": row.id})


@router.delete("/alerts/rules/{rule_id}")
def delete_alert_rule(
    rule_id: int,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """删除告警规则（软删除）。"""
    user.require("alert:config")
    row = db.get(AlertRule, rule_id)
    if row is None:
        raise NotFoundError("告警规则不存在")
    row.is_deleted = True
    db.commit()
    return ok({"id": rule_id})


@router.post("/alerts/rules/{rule_id}/test")
def test_alert_rule(
    rule_id: int,
    payload: AlertTest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """发送告警测试通知。"""
    user.require("alert:config")
    if db.get(AlertRule, rule_id) is None:
        raise NotFoundError("告警规则不存在")
    db.add(
        OutboxEvent(
            aggregate_type="alert_rule",
            aggregate_id=str(rule_id),
            event_type="alert_test",
            payload={"message": payload.message, "operator": user.display_name},
            status="sent",
            partition_key=f"rule-{rule_id}",
            sent_at=datetime.utcnow(),
        )
    )
    db.commit()
    return ok({"sent": True, "message": payload.message})
