"""依赖注入层：数据库会话、管理面当前用户、网关虚拟 Key。"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import hash_virtual_key, safe_equal
from app.core.errors import AuthError
from app.core.security import CurrentUser, decode_token
from app.models.entities import User, VirtualKey
from app.repositories.auth_repo import AuthRepository
from app.services import policy_service

settings = get_settings()


def get_db(request: Request) -> Iterator[Session]:
    """按请求创建并回收数据库会话。"""
    session = request.app.state.database.session()
    try:
        yield session
    finally:
        session.close()


def get_current_user(request: Request, db: Session = Depends(get_db)) -> CurrentUser:
    """解析管理面 Bearer Token，返回带角色、权限与数据范围的当前用户。"""
    header = request.headers.get("Authorization", "")
    if not header.lower().startswith("bearer "):
        raise AuthError("请先登录")
    token = header[7:].strip()
    user_id = decode_token(token, settings, "access")
    repo = AuthRepository(db)
    user = repo.get_user(user_id)
    if user is None or user.status != "active" or user.is_deleted:
        raise AuthError("账号不可用")
    return repo.build_current_user(user)


def get_gateway_key(request: Request, db: Session = Depends(get_db)) -> tuple[VirtualKey, User]:
    """校验业务方传入的虚拟 Key，返回 (Key, 归属用户)。"""
    header = request.headers.get("Authorization", "")
    if not header.lower().startswith("bearer "):
        raise AuthError("缺少 Bearer Token")
    plain = header[7:].strip()
    prefix = plain[:14]
    vk = db.scalar(select(VirtualKey).where(VirtualKey.key_prefix == prefix, VirtualKey.is_deleted.is_(False)))
    if vk is None or not safe_equal(vk.key_hash, hash_virtual_key(plain, settings)):
        raise AuthError("无效的虚拟 Key")
    if vk.status != "active" or (vk.expires_at and vk.expires_at < datetime.utcnow()):
        raise AuthError("虚拟 Key 已暂停或过期")
    if vk.ip_whitelist:
        ip = request.client.host if request.client else ""
        if ip not in vk.ip_whitelist:
            raise AuthError("来源 IP 不在白名单中")
    # 全局安全策略：公司出口 IP 段白名单
    policy_service.assert_egress_allowed(request.client.host if request.client else "")
    owner = db.get(User, vk.owner_user_id)
    if owner is None:
        raise AuthError("Key 归属用户不存在")
    vk.last_used_at = datetime.utcnow()
    return vk, owner
