"""路由层：OpenAI 兼容网关面。"""

from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from collections.abc import Iterator
from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError, ConflictError, ValidationError
from app.core.response import new_request_id, new_trace_id
from app.dependencies.deps import get_db, get_gateway_key
from app.models.entities import (
    ModelConfig,
    OutboxEvent,
    PriceSnapshot,
    Provider,
    RequestCache,
    User,
)
from app.runtime import runtime_limits
from app.schemas.gateway import ChatRequest, EmbeddingRequest
from app.services import gateway_service as svc
from app.services.common import dec

router = APIRouter(tags=["gateway"])

REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9._:\-]{1,128}")


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, object]:
    """健康检查。"""
    from sqlalchemy import func

    count = db.scalar(select(func.count()).select_from(User)) or 0
    return {
        "status": "ok",
        "components": {"database": "ok", "users": count, "redis": "in-memory", "clickhouse": "sqlite-fallback"},
    }


@router.get("/v1/models")
def v1_models(request: Request, db: Session = Depends(get_db)) -> dict[str, object]:
    """列出当前 Key 可用的模型。"""
    vk, _ = get_gateway_key(request, db)
    rows = db.scalars(select(ModelConfig).where(ModelConfig.status == "active").order_by(ModelConfig.id)).all()
    data = []
    for row in rows:
        provider = db.get(Provider, row.provider_id)
        data.append(
            {
                "id": row.alias,
                "object": "model",
                "owned_by": provider.code if provider else "kodex",
                "capabilities": {
                    "stream": row.supports_stream,
                    "tools": row.supports_tools,
                    "vision": row.supports_vision,
                },
            }
        )
        if row.alias not in vk.allowed_models and "*" not in vk.allowed_models:
            data.pop()
    return {"object": "list", "data": data}


@router.get("/v1/usage/self")
def v1_usage_self(request: Request, db: Session = Depends(get_db)) -> dict[str, object]:
    """当前 Key 的配额使用情况。"""
    vk, owner = get_gateway_key(request, db)
    accounts = svc.accounts_for_vk(db, vk)
    db.commit()
    return {
        "virtual_key": vk.name,
        "key_prefix": vk.key_prefix,
        "owner": owner.display_name,
        "allowed_models": vk.allowed_models,
        "quotas": [
            {
                "period": a.period_type,
                "period_key": a.period_key,
                "token_limit": a.token_limit,
                "token_used": a.token_used,
                "token_remaining": max(0, a.token_limit - a.token_used),
                "request_limit": a.request_limit,
                "request_used": a.request_used,
                "budget_limit": dec(a.budget_limit),
                "cost_used": dec(a.cost_used),
            }
            for a in accounts
        ],
    }


@router.post("/v1/chat/completions")
async def v1_chat(request: Request, db: Session = Depends(get_db)) -> Response:
    """OpenAI 兼容聊天补全主链路。

    顺序：鉴权 → 幂等 → 参数校验 → 限流 → 路由选模 → 配额预扣 → 上游调用
    → 成本结算 → 审计落库 → 响应（SSE 先落库再推流）。
    """
    request_id = request.headers.get("X-Request-Id") or new_request_id()
    session_id = request.headers.get("X-Session-Id", "")
    trace_id = request.headers.get("X-Trace-Id") or new_trace_id()
    if not REQUEST_ID_PATTERN.fullmatch(request_id):
        raise ValidationError("X-Request-Id 格式非法")
    vk, owner = get_gateway_key(request, db)
    cached = db.scalar(select(RequestCache).where(RequestCache.request_id == request_id))
    if cached:
        return Response(
            content=cached.response_json,
            media_type=cached.content_type,
            status_code=cached.status_code,
            headers=cached.headers,
        )

    raw = await request.json()
    for forbidden in ("user", "metadata", "api_key"):
        raw.pop(forbidden, None)
    payload = ChatRequest.model_validate(raw)
    if not payload.messages:
        raise ValidationError("messages 不能为空")
    max_messages = svc.max_messages_limit()
    if len(payload.messages) > max_messages:
        raise ValidationError("消息数量超过上限")
    messages = [m.model_dump() for m in payload.messages]

    svc.check_rate_limit(vk, owner.id)
    accounts = svc.accounts_for_vk(db, vk)
    reserved = min(payload.max_tokens or svc.default_max_tokens(), 1_000_000)
    hold_id = f"hold-{request_id}"
    committed = False
    try:
        model, candidate_ids, fallback_used = svc.select_model(db, payload.model, vk, reserved)
        price = svc.price_for(db, model)
        if price is None:
            raise ValidationError("该模型尚未配置价格，禁止调用，请联系管理员配置价格")
        estimated_cost = (
            Decimal(reserved) / Decimal(1_000_000) * Decimal(price.input_price)
            + Decimal(reserved) / Decimal(4_000_000) * Decimal(price.output_price)
        )
        svc.reserve(db, accounts, reserved, hold_id, request_id, estimated_cost)
        db.commit()

        started = time.monotonic()
        last_error: AppError | None = None
        result: tuple[str, int, int, int, bool, str] | None = None
        used_model = model
        retry_times = max(0, int(runtime_limits.get("retry_times", 1)))
        for candidate_id in candidate_ids[: retry_times + 1]:
            candidate = db.get(ModelConfig, candidate_id) or model
            try:
                result = svc.call_upstream(db, candidate, messages, reserved)
                used_model = candidate
                break
            except AppError as exc:
                last_error = exc
                continue
        if result is None:
            raise last_error or AppError("所有候选模型调用失败")
        answer, prompt_tokens, completion_tokens, ttft, estimated, call_status = result
        latency = int((time.monotonic() - started) * 1000)
        total_tokens = prompt_tokens + completion_tokens
        cost = max(
            Decimal(prompt_tokens) / Decimal(1_000_000) * Decimal(price.input_price)
            + Decimal(completion_tokens) / Decimal(1_000_000) * Decimal(price.output_price),
            Decimal(price.min_cost),
        )
        db.add(
            PriceSnapshot(
                request_id=request_id,
                model_config_id=used_model.id,
                price_version_id=price.id,
                input_price=price.input_price,
                output_price=price.output_price,
                min_cost=price.min_cost,
            )
        )
        svc.settle(db, hold_id, accounts, total_tokens, reserved, cost, request_id)
        if fallback_used:
            db.add(
                OutboxEvent(
                    aggregate_type="route",
                    aggregate_id=request_id,
                    event_type="route_fallback",
                    payload={"from": payload.model, "to": used_model.alias, "request_id": request_id},
                    status="pending",
                    partition_key=request_id,
                )
            )
        svc.write_audit(
            db,
            request_id=request_id,
            session_id=session_id,
            trace_id=trace_id,
            vk=vk,
            model=used_model,
            alias=payload.model,
            is_stream=payload.stream,
            status=call_status,
            error_code="",
            latency_ms=latency,
            ttft_ms=ttft,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost=cost,
            is_estimated=estimated,
            prompt=" ".join(str(m.get("content", "")) for m in messages),
            completion=answer,
            client_ip=request.client.host if request.client else "",
            fallback_from=payload.model if fallback_used else "",
            fallback_to=used_model.alias if fallback_used else "",
        )
        svc.record_runtime_signal(
            db, vk=vk, request_id=request_id, estimated=estimated, status=call_status, cost=cost
        )
        remaining = max(0, accounts[1].token_limit - accounts[1].token_used) if len(accounts) > 1 else 0
        headers = {
            "X-Request-Id": request_id,
            "X-LM-Model": used_model.upstream_model,
            "X-LM-Cost": f"{cost:.6f}",
            "X-LM-Balance": str(remaining),
        }
        completion_id = f"chatcmpl-{uuid.uuid4().hex}"
        created = int(time.time())
        if payload.stream:
            pieces = [answer[i : i + 24] for i in range(0, len(answer), 24)] or [""]

            def generate() -> Iterator[str]:
                for idx, piece in enumerate(pieces):
                    chunk = {
                        "id": completion_id,
                        "object": "chat.completion.chunk",
                        "created": created,
                        "model": used_model.alias,
                        "choices": [
                            {
                                "index": 0,
                                "delta": {"role": "assistant", "content": piece} if idx == 0 else {"content": piece},
                                "finish_reason": None,
                            }
                        ],
                    }
                    yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
                yield f"data: {json.dumps({'id': completion_id, 'object': 'chat.completion.chunk', 'created': created, 'model': used_model.alias, 'choices': [{'index': 0, 'delta': {}, 'finish_reason': 'stop'}]}, ensure_ascii=False)}\n\n"
                yield f"data: {json.dumps({'lm_usage': {'request_id': request_id, 'model': used_model.upstream_model, 'total_tokens': total_tokens, 'cost': f'{cost:.6f}', 'latency_ms': latency, 'is_estimated': estimated}}, ensure_ascii=False)}\n\n"
                yield "data: [DONE]\n\n"

            db.commit()
            committed = True
            return StreamingResponse(generate(), media_type="text/event-stream", headers=headers)

        body = {
            "id": completion_id,
            "object": "chat.completion",
            "created": created,
            "model": used_model.alias,
            "choices": [
                {"index": 0, "message": {"role": "assistant", "content": answer}, "finish_reason": "stop"}
            ],
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                "is_estimated": estimated,
                "cost": f"{cost:.6f}",
            },
        }
        svc.cache_response(db, request_id, vk.owner_user_id, body, headers)
        db.commit()
        committed = True
        return Response(content=json.dumps(body, ensure_ascii=False), media_type="application/json", headers=headers)
    except AppError as exc:
        db.rollback()
        svc.release(db, hold_id, request_id)
        db.commit()
        raise exc
    except IntegrityError:
        db.rollback()
        cached = db.scalar(select(RequestCache).where(RequestCache.request_id == request_id))
        if cached:
            return Response(
                content=cached.response_json,
                media_type=cached.content_type,
                status_code=cached.status_code,
                headers=cached.headers,
            )
        raise ConflictError("重复请求正在处理中，请稍后重试")
    finally:
        svc.release_rate_limit(vk, owner.id)
        if not committed:
            db.rollback()


@router.post("/v1/embeddings")
async def v1_embeddings(request: Request, db: Session = Depends(get_db)) -> dict[str, object]:
    """向量接口（本地演示实现，返回确定性伪向量）。"""
    vk, owner = get_gateway_key(request, db)
    try:
        raw = await request.json()
    except Exception as exc:
        raise ValidationError("请求体必须是 JSON") from exc
    payload = EmbeddingRequest.model_validate(raw)
    inputs = [payload.input] if isinstance(payload.input, str) else payload.input
    tokens = sum(svc.estimate_tokens(item) for item in inputs)
    data = []
    for idx, item in enumerate(inputs):
        digest = hashlib.sha256(item.encode("utf-8")).digest()
        data.append(
            {"object": "embedding", "index": idx, "embedding": [(digest[i] - 128) / 128 for i in range(16)]}
        )
    db.commit()
    return {
        "object": "list",
        "model": payload.model,
        "data": data,
        "usage": {"prompt_tokens": tokens, "total_tokens": tokens, "is_estimated": True},
    }
