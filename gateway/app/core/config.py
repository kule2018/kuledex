"""集中配置（敏感项只从环境变量读取）。"""

from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """应用配置；所有可热调整的运行参数均有安全默认值。"""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "LM Governance Gateway"
    env: str = "local"
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "INFO"

    database_url: str = "sqlite:///./data/gateway.db"
    jwt_secret: str = "dev-only-change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 120
    refresh_token_expire_days: int = 7
    master_key_b64: str = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
    master_key_previous_b64: str = ""
    vk_hash_salt: str = "dev-only-vk-salt"

    default_max_tokens: int = 1024
    stream_abort_wait_ms: int = 5000
    rate_limit_default_rpm: int = 60
    rate_limit_default_concurrency: int = 10
    circuit_error_rate: float = 0.5
    circuit_min_samples: int = 10
    circuit_cooldown_seconds: int = 30
    circuit_half_open_probes: int = 5
    hold_ttl_seconds: int = 1800

    call_detail_retention_days: int = 180
    audit_retention_days: int = 365
    operation_log_retention_days: int = 730
    timezone: str = "Asia/Shanghai"

    provider_openai_api_key: str = ""
    provider_deepseek_api_key: str = ""
    http_timeout_seconds: int = 60

    @field_validator("master_key_b64")
    @classmethod
    def validate_master_key(cls, value: str) -> str:
        try:
            raw = base64.b64decode(value, validate=True)
        except Exception as exc:  # pragma: no cover - 配置错误时启动即失败
            raise ValueError("MASTER_KEY_B64 不是合法的 base64") from exc
        if len(raw) != 32:
            raise ValueError("MASTER_KEY_B64 必须解码为 32 字节")
        return value

    @field_validator("master_key_previous_b64")
    @classmethod
    def validate_previous_key(cls, value: str) -> str:
        if not value:
            return value
        raw = base64.b64decode(value, validate=True)
        if len(raw) != 32:
            raise ValueError("MASTER_KEY_PREVIOUS_B64 必须解码为 32 字节")
        return value

    @property
    def sqlite_path(self) -> Path | None:
        """返回 SQLite 文件绝对路径（仅用于创建 data 目录）。"""
        prefix = "sqlite:///"
        if not self.database_url.startswith(prefix):
            return None
        raw = self.database_url[len(prefix) :]
        if raw.startswith("/"):
            return Path(raw)
        return (BASE_DIR / raw).resolve()

    @property
    def max_request_body_bytes(self) -> int:
        return 2 * 1024 * 1024

    @property
    def max_messages(self) -> int:
        return 100


@lru_cache(maxsize=8)
def get_settings() -> Settings:
    return Settings()
