"""路由层：APIRouter 汇总入口。"""

from fastapi import APIRouter

from app.api.routes import (
    audit,
    auth,
    models_admin,
    org,
    overview,
    risk_alerts,
    settings,
    tokens,
    usage,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(overview.router)
api_router.include_router(tokens.router)
api_router.include_router(usage.router)
api_router.include_router(audit.router)
api_router.include_router(risk_alerts.router)
api_router.include_router(org.router)
api_router.include_router(settings.router)
api_router.include_router(models_admin.router)

__all__ = ["api_router"]
