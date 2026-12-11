"""通用查询与分页工具。"""

from __future__ import annotations

from typing import TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError

T = TypeVar("T")


def get_or_404(session: Session, model: type[T], ident: int) -> T:
    obj = session.get(model, ident)
    if obj is None or bool(getattr(obj, "is_deleted", False)):
        raise NotFoundError(f"资源不存在：{model.__name__}#{ident}")
    return obj


def paginate(session: Session, stmt: Select[tuple], page: int, page_size: int) -> tuple[list[object], int]:
    """先统计总数再取分页数据，stmt 必须只选择一列实体。"""
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = int(session.scalar(count_stmt) or 0)
    rows = list(session.scalars(stmt.limit(page_size).offset((page - 1) * page_size)))
    return list(rows), total
