"""数据库配置层：建表与轻量迁移。"""

from __future__ import annotations

from sqlalchemy import text

from app.db.session import Database


def init_schema(database: Database) -> None:
    """创建全部表，并为旧库补充新增列（SQLite 轻量迁移）。"""
    database.create_all()
    if database.engine.url.get_backend_name() == "sqlite":
        with database.engine.begin() as connection:
            columns = [row[1] for row in connection.execute(text("PRAGMA table_info(audit_log)"))]
            for column in ("fallback_from", "fallback_to"):
                if column not in columns:
                    connection.execute(
                        text(f"ALTER TABLE audit_log ADD COLUMN {column} VARCHAR(128) DEFAULT '' NOT NULL")
                    )
