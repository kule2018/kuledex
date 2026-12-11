"""路由层：认证。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AuthError
from app.core.response import ok
from app.core.security import CurrentUser, decode_token, verify_password
from app.core.security import create_token as create_jwt
from app.dependencies.deps import get_current_user, get_db
from app.repositories.auth_repo import AuthRepository
from app.schemas.auth import LoginPayload, RefreshPayload
from app.services.common import write_op

router = APIRouter(prefix="/api", tags=["auth"])
settings = get_settings()


@router.post("/auth/login")
async def login(
    request: Request,
    payload: LoginPayload,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """账号密码登录，返回 access/refresh 双令牌与权限集。

    请求体必须是 JSON；缺字段或格式非法时由统一异常处理返回 400。
    """
    repo = AuthRepository(db)
    user = repo.get_user_by_username(payload.username)
    if user is None or not verify_password(payload.password, user.password_hash):
        write_op(db, None, "login_failed", "user", payload.username, request=request)
        db.commit()
        raise AuthError("账号或密码错误")
    if user.status != "active":
        raise AuthError("账号已停用")
    current = repo.build_current_user(user)
    return ok(
        {
            "access_token": create_jwt(user.id, settings, "access"),
            "refresh_token": create_jwt(user.id, settings, "refresh"),
            "user": {
                "id": user.id,
                "username": user.username,
                "display_name": user.display_name,
                "role": current.roles[0] if current.roles else "",
                "roles": current.roles,
                "permissions": sorted(current.permissions),
                "dept_id": user.dept_id,
            },
        }
    )


@router.post("/auth/refresh")
def refresh(payload: RefreshPayload, db: Session = Depends(get_db)) -> dict[str, object]:
    """用 refresh token 换取新的双令牌。"""
    user_id = decode_token(payload.refresh_token, settings, "refresh")
    user = AuthRepository(db).get_user(user_id)
    if user is None or user.status != "active" or user.is_deleted:
        raise AuthError("账号已停用或不存在")
    return ok(
        {
            "access_token": create_jwt(user_id, settings, "access"),
            "refresh_token": create_jwt(user_id, settings, "refresh"),
        }
    )


@router.get("/admin/auth/me")
def me(user: CurrentUser = Depends(get_current_user)) -> dict[str, object]:
    """返回当前登录用户的角色与权限。"""
    return ok(
        {
            "id": user.id,
            "username": user.username,
            "display_name": user.display_name,
            "role": user.roles[0] if user.roles else "",
            "roles": user.roles,
            "permissions": sorted(user.permissions),
            "dept_id": user.dept_id,
        }
    )
