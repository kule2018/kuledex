"""JWT、密码哈希与 RBAC（角色 × 部门树范围 × 资源 × 动作）。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

import bcrypt
import jwt
from pydantic import BaseModel, Field

from app.core.config import Settings
from app.core.errors import AuthError, ForbiddenError

ALL_PERMISSIONS: frozenset[str] = frozenset(
    {
        "overview:read",
        "token:read",
        "token:create",
        "token:update",
        "token:reset",
        "token:delete",
        "usage:read",
        "usage:export",
        "audit:read",
        "audit:reveal",
        "risk:read",
        "risk:handle",
        "risk:config",
        "alert:read",
        "alert:config",
        "org:read",
        "org:write",
        "settings:read",
        "settings:write",
        "model:write",
        "price:write",
    }
)

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "platform_admin": ALL_PERMISSIONS,
    "dept_admin": frozenset(
        {
            "overview:read",
            "token:read",
            "token:create",
            "token:update",
            "token:reset",
            "token:delete",
            "usage:read",
            "usage:export",
            "audit:read",
            "risk:read",
            "risk:handle",
            "risk:config",
            "alert:read",
            "alert:config",
            "org:read",
            "org:write",
            "settings:read",
        }
    ),
    "project_owner": frozenset(
        {
            "overview:read",
            "token:read",
            "token:create",
            "token:update",
            "token:reset",
            "usage:read",
            "audit:read",
            "risk:read",
            "alert:read",
            "org:read",
        }
    ),
    "normal_user": frozenset({"overview:read", "usage:read", "audit:read"}),
    "auditor": frozenset(
        {
            "overview:read",
            "usage:read",
            "audit:read",
            "audit:reveal",
            "risk:read",
            "alert:read",
            "org:read",
            "settings:read",
        }
    ),
}

TokenType = Literal["access", "refresh"]


class CurrentUser(BaseModel):
    """已认证的管理面用户及其数据范围。"""

    id: int
    username: str
    display_name: str
    dept_id: int | None = None
    dept_path: str = ""
    roles: list[str] = Field(default_factory=list)
    project_ids: list[int] = Field(default_factory=list)
    permissions: frozenset[str] = Field(default_factory=frozenset)
    is_system_account: bool = False

    @property
    def is_platform_admin(self) -> bool:
        return "platform_admin" in self.roles

    @property
    def is_auditor(self) -> bool:
        return "auditor" in self.roles

    def require(self, permission: str) -> None:
        if permission not in self.permissions:
            raise ForbiddenError(f"缺少权限：{permission}")

    def can_access_dept(self, dept_id: int | None, dept_path: str = "") -> bool:
        if self.is_platform_admin:
            return True
        if dept_id is None:
            return self.dept_id is None
        if "dept_admin" in self.roles and self.dept_path:
            return dept_path.startswith(self.dept_path) or dept_id == self.dept_id
        if self.is_auditor and self.dept_path:
            return dept_path.startswith(self.dept_path) or dept_id == self.dept_id
        return dept_id == self.dept_id

    def can_access_project(self, project_id: int | None) -> bool:
        if self.is_platform_admin:
            return True
        if project_id is None:
            return False
        if "dept_admin" in self.roles:
            return True
        return project_id in self.project_ids

    def can_access_user(self, user_id: int) -> bool:
        if self.is_platform_admin:
            return True
        return self.id == user_id


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt(rounds=10)).decode("ascii")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("ascii"))
    except (ValueError, TypeError):
        return False


def create_token(user_id: int, settings: Settings, token_type: TokenType) -> str:
    now = datetime.now(tz=timezone.utc)
    if token_type == "access":
        expire = now + timedelta(minutes=settings.access_token_expire_minutes)
    else:
        expire = now + timedelta(days=settings.refresh_token_expire_days)
    payload = {
        "sub": str(user_id),
        "typ": token_type,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "iss": "lm-gateway",
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str, settings: Settings, expected: TokenType) -> int:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            issuer="lm-gateway",
        )
    except jwt.PyJWTError as exc:
        raise AuthError("无效或过期的凭证") from exc
    if payload.get("typ") != expected or not str(payload.get("sub", "")).isdigit():
        raise AuthError("凭证类型错误")
    return int(payload["sub"])


def permissions_for_roles(roles: list[str]) -> frozenset[str]:
    result: set[str] = set()
    for role in roles:
        result.update(ROLE_PERMISSIONS.get(role, frozenset()))
    return frozenset(result)
