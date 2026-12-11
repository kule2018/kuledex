"""路由层：Provider / 模型 / 价格 / 路由治理。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import encrypt_secret
from app.core.errors import ConflictError, NotFoundError
from app.core.response import ok
from app.core.security import CurrentUser
from app.dependencies.deps import get_current_user, get_db
from app.models.entities import (
    CircuitState,
    ModelConfig,
    ModelPrice,
    Provider,
    RoutePolicy,
    RoutePolicyItem,
)
from app.schemas.models_admin import (
    ModelConfigPayload,
    ModelPricePayload,
    ProviderPayload,
    RoutePolicyPayload,
)
from app.services.common import dec, iso, write_op
from app.services.gateway_service import price_for
from app.services.security_service import ssrf_check

router = APIRouter(prefix="/api/admin/models", tags=["models"])
settings = get_settings()


# ---------------------------------------------------------------------------
# Provider
# ---------------------------------------------------------------------------

@router.get("/providers")
def list_providers(
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """Provider 列表。"""
    user.require("model:write")
    rows = db.scalars(select(Provider).where(Provider.is_deleted.is_(False)).order_by(Provider.id)).all()
    return ok(
        {
            "list": [
                {
                    "id": r.id,
                    "code": r.code,
                    "name": r.name,
                    "base_url": r.base_url,
                    "auth_type": r.auth_type,
                    "status": r.status,
                    "key_version": r.key_version,
                    "credential_configured": bool(r.credential_cipher),
                    "credential": "******",
                }
                for r in rows
            ],
            "total": len(rows),
            "page": 1,
            "page_size": len(rows) or 20,
        }
    )


@router.post("/providers")
def create_provider(
    payload: ProviderPayload,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """新建 Provider，凭证密文入库。"""
    user.require("model:write")
    ssrf_check(payload.base_url)
    if db.scalar(select(Provider).where(Provider.code == payload.code)):
        raise ConflictError("Provider code 已存在")
    row = Provider(
        code=payload.code,
        name=payload.name,
        base_url=payload.base_url,
        auth_type=payload.auth_type,
        status=payload.status,
    )
    if payload.credential:
        cipher, iv, tag, ver = encrypt_secret(payload.credential, settings, key_version=1)
        row.credential_cipher, row.cipher_iv, row.cipher_tag, row.key_version = (
            cipher.hex(),
            iv.hex(),
            tag.hex(),
            ver,
        )
    db.add(row)
    db.flush()
    write_op(db, user, "provider:create", "provider", str(row.id), after=payload.model_dump_json(exclude={"credential"}), request=request)
    db.commit()
    return ok({"id": row.id})


@router.put("/providers/{provider_id}")
def update_provider(
    provider_id: int,
    payload: ProviderPayload,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """更新 Provider。"""
    user.require("model:write")
    row = db.get(Provider, provider_id)
    if row is None:
        raise NotFoundError("Provider 不存在")
    ssrf_check(payload.base_url)
    row.code, row.name, row.base_url, row.auth_type, row.status = (
        payload.code,
        payload.name,
        payload.base_url,
        payload.auth_type,
        payload.status,
    )
    if payload.credential:
        cipher, iv, tag, ver = encrypt_secret(payload.credential, settings, key_version=1)
        row.credential_cipher, row.cipher_iv, row.cipher_tag, row.key_version = (
            cipher.hex(),
            iv.hex(),
            tag.hex(),
            ver,
        )
    write_op(db, user, "provider:update", "provider", str(provider_id), after=payload.model_dump_json(exclude={"credential"}), request=request)
    db.commit()
    return ok({"id": provider_id})


@router.delete("/providers/{provider_id}")
def delete_provider(
    provider_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """删除 Provider；仍有模型时拒绝。"""
    user.require("model:write")
    row = db.get(Provider, provider_id)
    if row is None:
        raise NotFoundError("Provider 不存在")
    if db.scalar(
        select(func.count())
        .select_from(ModelConfig)
        .where(ModelConfig.provider_id == provider_id, ModelConfig.is_deleted.is_(False))
    ):
        raise ConflictError("该 Provider 下仍有模型，无法删除")
    row.is_deleted = True
    write_op(db, user, "provider:delete", "provider", str(provider_id), request=request)
    db.commit()
    return ok({"id": provider_id})


# ---------------------------------------------------------------------------
# 模型配置
# ---------------------------------------------------------------------------

@router.get("/configs")
def list_model_configs(
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """模型配置列表。"""
    user.require("model:write")
    rows = db.scalars(select(ModelConfig).where(ModelConfig.is_deleted.is_(False)).order_by(ModelConfig.id)).all()
    data = [
        {
            "id": r.id,
            "provider_id": r.provider_id,
            "upstream_model": r.upstream_model,
            "alias": r.alias,
            "model_type": r.model_type,
            "context_window": r.context_window,
            "supports_stream": r.supports_stream,
            "supports_tools": r.supports_tools,
            "supports_vision": r.supports_vision,
            "status": r.status,
            "weight": r.weight,
            "timeout_ms": r.timeout_ms,
            "retry_times": r.retry_times,
            "health_score": r.health_score,
            "price_configured": price_for(db, r) is not None,
        }
        for r in rows
    ]
    return ok({"list": data, "total": len(data), "page": 1, "page_size": len(data) or 20})


@router.post("/configs")
def create_model_config(
    payload: ModelConfigPayload,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """新建模型配置并初始化熔断器。"""
    user.require("model:write")
    row = ModelConfig(**payload.model_dump())
    db.add(row)
    db.flush()
    db.add(CircuitState(model_config_id=row.id, state="CLOSED"))
    write_op(db, user, "model:create", "model_config", str(row.id), after=payload.model_dump_json(), request=request)
    db.commit()
    return ok({"id": row.id})


@router.put("/configs/{model_id}")
def update_model_config(
    model_id: int,
    payload: ModelConfigPayload,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """更新模型配置。"""
    user.require("model:write")
    row = db.get(ModelConfig, model_id)
    if row is None:
        raise NotFoundError("模型不存在")
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    write_op(db, user, "model:update", "model_config", str(model_id), after=payload.model_dump_json(), request=request)
    db.commit()
    return ok({"id": model_id})


@router.delete("/configs/{model_id}")
def delete_model_config(
    model_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """删除模型配置（软删除并停用）。"""
    user.require("model:write")
    row = db.get(ModelConfig, model_id)
    if row is None:
        raise NotFoundError("模型不存在")
    row.is_deleted = True
    row.status = "disabled"
    write_op(db, user, "model:delete", "model_config", str(model_id), request=request)
    db.commit()
    return ok({"id": model_id})


# ---------------------------------------------------------------------------
# 价格
# ---------------------------------------------------------------------------

@router.get("/prices")
def list_model_prices(
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """价格版本列表。"""
    user.require("price:write")
    rows = db.scalars(select(ModelPrice).where(ModelPrice.is_deleted.is_(False)).order_by(ModelPrice.id)).all()
    data = [
        {
            "id": r.id,
            "model_config_id": r.model_config_id,
            "input_price": dec(r.input_price),
            "output_price": dec(r.output_price),
            "cache_read_price": dec(r.cache_read_price),
            "cache_write_price": dec(r.cache_write_price),
            "min_cost": dec(r.min_cost),
            "currency": r.currency,
            "effective_from": iso(r.effective_from),
            "effective_to": iso(r.effective_to),
        }
        for r in rows
    ]
    return ok({"list": data, "total": len(data), "page": 1, "page_size": len(data) or 20})


@router.post("/prices")
def create_model_price(
    payload: ModelPricePayload,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """新增价格版本，旧版本自动截止。"""
    user.require("price:write")
    if db.get(ModelConfig, payload.model_config_id) is None:
        raise NotFoundError("模型不存在")
    now = datetime.utcnow()
    for old in db.scalars(
        select(ModelPrice).where(
            ModelPrice.model_config_id == payload.model_config_id, ModelPrice.effective_to.is_(None)
        )
    ).all():
        old.effective_to = now
    effective_from = datetime.fromisoformat(payload.effective_from) if payload.effective_from else now
    row = ModelPrice(
        model_config_id=payload.model_config_id,
        input_price=Decimal(str(payload.input_price)),
        output_price=Decimal(str(payload.output_price)),
        cache_read_price=Decimal(str(payload.cache_read_price)),
        cache_write_price=Decimal(str(payload.cache_write_price)),
        min_cost=Decimal(str(payload.min_cost)),
        currency="CNY",
        effective_from=effective_from,
    )
    db.add(row)
    db.flush()
    write_op(db, user, "price:create", "model_price", str(row.id), after=payload.model_dump_json(), request=request)
    db.commit()
    return ok({"id": row.id})


@router.put("/prices/{price_id}")
def update_model_price(
    price_id: int,
    payload: ModelPricePayload,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """更新价格版本。"""
    user.require("price:write")
    row = db.get(ModelPrice, price_id)
    if row is None:
        raise NotFoundError("价格版本不存在")
    row.input_price = Decimal(str(payload.input_price))
    row.output_price = Decimal(str(payload.output_price))
    row.cache_read_price = Decimal(str(payload.cache_read_price))
    row.cache_write_price = Decimal(str(payload.cache_write_price))
    row.min_cost = Decimal(str(payload.min_cost))
    write_op(db, user, "price:update", "model_price", str(price_id), after=payload.model_dump_json(), request=request)
    db.commit()
    return ok({"id": price_id})


@router.delete("/prices/{price_id}")
def delete_model_price(
    price_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """删除价格版本（软删除并截止）。"""
    user.require("price:write")
    row = db.get(ModelPrice, price_id)
    if row is None:
        raise NotFoundError("价格版本不存在")
    row.is_deleted = True
    row.effective_to = datetime.utcnow()
    write_op(db, user, "price:delete", "model_price", str(price_id), request=request)
    db.commit()
    return ok({"id": price_id})


# ---------------------------------------------------------------------------
# 路由策略
# ---------------------------------------------------------------------------

@router.get("/routes")
def list_routes(
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """路由策略列表（含候选项）。"""
    user.require("model:write")
    rows = db.scalars(select(RoutePolicy).where(RoutePolicy.is_deleted.is_(False)).order_by(RoutePolicy.id)).all()
    data = []
    for r in rows:
        items = db.scalars(
            select(RoutePolicyItem)
            .where(RoutePolicyItem.policy_id == r.id, RoutePolicyItem.is_deleted.is_(False))
            .order_by(RoutePolicyItem.priority)
        ).all()
        data.append(
            {
                "id": r.id,
                "alias": r.alias,
                "strategy": r.strategy,
                "fallback_alias": r.fallback_alias,
                "budget_guard": r.budget_guard,
                "enabled": r.enabled,
                "items": [
                    {"id": i.id, "model_config_id": i.model_config_id, "priority": i.priority, "weight": i.weight}
                    for i in items
                ],
            }
        )
    return ok({"list": data, "total": len(data), "page": 1, "page_size": len(data) or 20})


@router.post("/routes")
def create_route(
    payload: RoutePolicyPayload,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """新建路由策略。"""
    user.require("model:write")
    row = RoutePolicy(
        alias=payload.alias,
        strategy=payload.strategy,
        fallback_alias=payload.fallback_alias,
        budget_guard=payload.budget_guard,
        enabled=payload.enabled,
    )
    db.add(row)
    db.flush()
    for item in payload.items:
        db.add(RoutePolicyItem(policy_id=row.id, **item.model_dump()))
    write_op(db, user, "route:create", "route_policy", str(row.id), after=payload.model_dump_json(), request=request)
    db.commit()
    return ok({"id": row.id})


@router.put("/routes/{policy_id}")
def update_route(
    policy_id: int,
    payload: RoutePolicyPayload,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """更新路由策略并重建候选项。"""
    user.require("model:write")
    row = db.get(RoutePolicy, policy_id)
    if row is None:
        raise NotFoundError("路由策略不存在")
    row.alias, row.strategy, row.fallback_alias = payload.alias, payload.strategy, payload.fallback_alias
    row.budget_guard, row.enabled = payload.budget_guard, payload.enabled
    for old in db.scalars(select(RoutePolicyItem).where(RoutePolicyItem.policy_id == policy_id)).all():
        old.is_deleted = True
    for item in payload.items:
        db.add(RoutePolicyItem(policy_id=policy_id, **item.model_dump()))
    write_op(db, user, "route:update", "route_policy", str(policy_id), after=payload.model_dump_json(), request=request)
    db.commit()
    return ok({"id": policy_id})


@router.delete("/routes/{policy_id}")
def delete_route(
    policy_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    """删除路由策略（软删除并停用）。"""
    user.require("model:write")
    row = db.get(RoutePolicy, policy_id)
    if row is None:
        raise NotFoundError("路由策略不存在")
    row.is_deleted = True
    row.enabled = False
    write_op(db, user, "route:delete", "route_policy", str(policy_id), request=request)
    db.commit()
    return ok({"id": policy_id})
