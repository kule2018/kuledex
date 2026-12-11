"""请求/响应模型层：网关面（OpenAI 兼容）。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class GatewayModel(BaseModel):
    """extra=ignore：业务方传入的 user / metadata / api_key 被静默剔除。"""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class ChatMessage(GatewayModel):
    """对话消息。"""

    role: str = Field(min_length=1, max_length=32)
    content: str = Field(default="", max_length=100_000)


class ChatRequest(GatewayModel):
    """聊天补全请求体（主实现）。"""

    model: str = Field(default="llm-chat-pro", min_length=1, max_length=128)
    messages: list[ChatMessage] = Field(default_factory=list, max_length=100)
    stream: bool = False
    max_tokens: int | None = Field(default=None, ge=1, le=1_000_000)
    temperature: float | None = Field(default=None, ge=0, le=2)


class ChatCompletionRequest(GatewayModel):
    """聊天补全请求体（兼容旧字段集）。"""

    model: str = Field(min_length=1, max_length=128)
    messages: list[ChatMessage] = Field(default_factory=list, max_length=100)
    stream: bool = False
    temperature: float | None = Field(default=None, ge=0, le=2)
    top_p: float | None = Field(default=None, ge=0, le=1)
    max_tokens: int | None = Field(default=None, ge=1, le=1_000_000)
    n: int | None = Field(default=None, ge=1, le=10)
    stop: str | list[str] | None = None


class EmbeddingRequest(GatewayModel):
    """向量请求体。"""

    model: str = Field(default="llm-embedding", min_length=1, max_length=128)
    input: str | list[str] = Field(min_length=1)
    encoding_format: str = "float"


class ModelCard(GatewayModel):
    """模型卡片。"""

    id: str
    object: str = "model"
    owned_by: str = ""
    capabilities: list[str] = Field(default_factory=list)
    context_window: int = 0
