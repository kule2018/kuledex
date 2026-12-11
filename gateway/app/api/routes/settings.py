"""路由层：系统设置与操作日志。"""

from __future__ import annotations

import json
from datetime import datetime

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import encrypt_secret
from app.core.errors import NotFoundError
from app.core.response import ok
from app.core.security import CurrentUser
from app.dependencies.deps import get_current_user, get_db
from app.models.entities import NotifyChannel, OperationLog, OutboxEvent, SystemSetting
from app.runtime import runtime_limits, runtime_working
from app.schemas.admin import NotifyChannelPayload, SettingsPayload
from app.services import policy_service
from app.services.common import iso, page_params, user_name, write_op

router = APIRouter(prefix="/api/admin/settings", tags=["settings"])
settings = get_settings()


def settings_dict(db: Session) -> dict[str, object]:
    """全部系统配置项（key → value）。"""
    rows = db.scalars(select(SystemSetting).where(SystemSetting.is_deleted.is_(False))).all()
    return {r.key: r.value for r in rows}


@router.get("/global")
def settings_global(
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """主账号与全局配置。"""
    user.require("settings:read")
    return ok(settings_dict(db).get("global", {}))


@router.put("/global")
def update_settings_global(
    payload: SettingsPayload,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """更新主账号与全局配置。"""
    user.require("settings:write")
    row = db.scalar(select(SystemSetting).where(SystemSetting.key == "global"))
    if row is None:
        raise NotFoundError("配置不存在")
    row.value = payload.values
    write_op(db, user, "settings:global", "system_setting", "global", after=json.dumps(payload.values, default=str), request=request)
    db.commit()
    return ok(row.value)


@router.get("/working")
def settings_working(
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """API 与工时配置。"""
    user.require("settings:read")
    return ok(settings_dict(db).get("working", runtime_working))


@router.put("/working")
def update_settings_working(
    payload: SettingsPayload,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """更新 API 与工时配置（立即热生效）。"""
    user.require("settings:write")
    row = db.scalar(select(SystemSetting).where(SystemSetting.key == "working"))
    if row is None:
        raise NotFoundError("配置不存在")
    row.value = payload.values
    runtime_working.update(payload.values)
    write_op(db, user, "settings:working", "system_setting", "working", after=json.dumps(payload.values, default=str), request=request)
    db.commit()
    return ok(row.value)


@router.get("/limits")
def settings_limits(
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """安全与限流配置（合并运行时默认值，兼容旧库缺失字段）。"""
    user.require("settings:read")
    values = settings_dict(db)
    return ok({**runtime_limits, **values.get("limits", {}), **values.get("working", {})})


@router.put("/limits")
def update_settings_limits(
    payload: SettingsPayload,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """更新安全与限流配置（立即热生效）。"""
    user.require("settings:write")
    row = db.scalar(select(SystemSetting).where(SystemSetting.key == "limits"))
    if row is None:
        raise NotFoundError("配置不存在")
    values = dict(payload.values)
    # 出口 IP 段统一规范化为列表，避免多行文本导致策略失效
    if "egress_ip_cidrs" in values:
        values["egress_ip_cidrs"] = policy_service.normalize_cidrs(values["egress_ip_cidrs"])
    row.value = values
    runtime_limits.update(values)
    write_op(db, user, "settings:limits", "system_setting", "limits", after=json.dumps(values, default=str), request=request)
    db.commit()
    return ok(row.value)


@router.get("/notify-channels")
def notify_channels(
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """通知渠道列表（配置内容脱敏）。"""
    user.require("settings:read")
    rows = db.scalars(select(NotifyChannel).where(NotifyChannel.is_deleted.is_(False)).order_by(NotifyChannel.id)).all()
    return ok(
        {
            "list": [
                {
                    "id": r.id,
                    "type": r.type,
                    "name": r.name,
                    "config": {"endpoint": "******"},
                    "enabled": r.enabled,
                }
                for r in rows
            ]
        }
    )


@router.post("/notify-channels")
def create_notify_channel(
    payload: NotifyChannelPayload,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """新建通知渠道，配置密文入库。"""
    user.require("settings:write")
    cipher, iv, tag, ver = encrypt_secret(json.dumps(payload.config, ensure_ascii=False), settings)
    row = NotifyChannel(
        type=payload.type,
        name=payload.name,
        config_cipher=cipher.hex(),
        cipher_iv=iv.hex(),
        cipher_tag=tag.hex(),
        key_version=ver,
        enabled=payload.enabled,
    )
    db.add(row)
    db.commit()
    return ok({"id": row.id})


@router.delete("/notify-channels/{channel_id}")
def delete_notify_channel(
    channel_id: int,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """删除通知渠道（软删除）。"""
    user.require("settings:write")
    row = db.get(NotifyChannel, channel_id)
    if row is None:
        raise NotFoundError("通知渠道不存在")
    row.is_deleted = True
    db.commit()
    return ok({"id": channel_id})


@router.post("/notify-channels/{channel_id}/test")
def test_notify_channel(
    channel_id: int,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """发送通知渠道测试消息。"""
    user.require("settings:write")
    row = db.get(NotifyChannel, channel_id)
    if row is None:
        raise NotFoundError("通知渠道不存在")
    db.add(
        OutboxEvent(
            aggregate_type="notify_channel",
            aggregate_id=str(channel_id),
            event_type="channel_test",
            payload={"name": row.name, "operator": user.display_name},
            status="sent",
            partition_key=f"channel-{channel_id}",
            sent_at=datetime.utcnow(),
        )
    )
    db.commit()
    return ok({"sent": True})


@router.get("/operation-logs")
def operation_logs(
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """操作日志分页列表。"""
    user.require("settings:read")
    rows = list(db.scalars(select(OperationLog).order_by(OperationLog.created_at.desc())).all())
    page, page_size = page_params(page, page_size)
    start = (page - 1) * page_size
    result = [
        {
            "id": r.id,
            "time": iso(r.created_at),
            "operator": user_name(db, r.operator_id) or "系统",
            "action": r.action,
            "resource_type": r.resource_type,
            "resource_id": r.resource_id,
            "before": r.before,
            "after": r.after,
            "ip": r.ip,
            "result": r.result,
        }
        for r in rows[start : start + page_size]
    ]
    return ok({"list": result, "total": len(rows), "page": page, "page_size": page_size})
