"""请求/响应模型层：Provider / 模型 / 价格 / 路由治理。"""

from __future__ import annotations

from pydantic import Field

from app.schemas.common import StrictModel


class ProviderPayload(StrictModel):
    """Provider 配置请求体。"""

    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    base_url: str = Field(default="", max_length=512)
    auth_type: str = "bearer"
    credential: str = ""
    status: str = "active"


class ModelConfigPayload(StrictModel):
    """模型配置请求体。"""

    provider_id: int
    upstream_model: str = Field(min_length=1, max_length=128)
    alias: str = Field(min_length=1, max_length=128)
    model_type: str = "chat"
    context_window: int = Field(default=8192, ge=1)
    supports_stream: bool = True
    supports_tools: bool = False
    supports_vision: bool = False
    status: str = "active"
    weight: int = 10
    timeout_ms: int = 60000
    retry_times: int = 1
    health_score: int = 100


class ModelPricePayload(StrictModel):
    """模型价格版本请求体。"""

    model_config_id: int
    input_price: float = Field(ge=0)
    output_price: float = Field(ge=0)
    cache_read_price: float = 0
    cache_write_price: float = 0
    min_cost: float = Field(default=0, ge=0)
    effective_from: str = ""


class RouteItemPayload(StrictModel):
    """路由策略候选项请求体。"""

    model_config_id: int
    priority: int = 1
    weight: int = 10
    max_tokens_limit: int = 0
    condition_expr: str = ""


class RoutePolicyPayload(StrictModel):
    """路由策略请求体。"""

    alias: str = Field(min_length=1, max_length=128)
    strategy: str = Field(default="priority", pattern="^(priority|cost|weight|capability)$")
    fallback_alias: str = ""
    budget_guard: bool = True
    enabled: bool = True
    items: list[RouteItemPayload] = Field(default_factory=list)
