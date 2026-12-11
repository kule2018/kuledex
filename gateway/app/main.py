"""Kodex AI Gateway 应用装配入口。

分层结构：
- app/api          路由层
- app/dependencies 依赖注入层
- app/schemas      请求/响应模型层
- app/services     业务逻辑层
- app/repositories 数据访问层（DAO）
- app/models       ORM 模型层
- app/db           数据库配置层
- app/middleware   中间件层
- app/core         通用基础设施（配置/加密/安全/响应/日志）
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import api_router
from app.api.routes import gateway as gateway_routes
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.init_db import init_schema
from app.db.session import create_database
from app.middleware import install_exception_handlers, install_tracing_middleware
from app.seed import seed_database
from app.workers.outbox_worker import OutboxWorker

configure_logging()

settings = get_settings()
database = create_database(settings)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：建表迁移 → 种子数据 → 启动后台 Worker。"""
    init_schema(database)
    with database.session() as session:
        seed_database(session, settings)
    outbox = OutboxWorker(database)
    outbox.start()
    try:
        yield
    finally:
        outbox.stop()


app = FastAPI(title="Kodex AI Governance", version="1.0.0", lifespan=lifespan)
app.state.database = database

install_tracing_middleware(app)
install_exception_handlers(app)
app.include_router(api_router)
app.include_router(gateway_routes.router)
