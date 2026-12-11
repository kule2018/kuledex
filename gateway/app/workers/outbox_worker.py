"""后台任务：Outbox 事件投递 Worker。"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta

from sqlalchemy import select

from app.db.session import Database
from app.models.entities import OutboxEvent


class OutboxWorker:
    """演示版 Outbox Worker：异步把 pending 事件标记为 sent，失败进入重试。

    生产环境可替换为 Kafka/RocketMQ 投递实现，接口保持不变。
    """

    def __init__(self, database: Database, interval_seconds: int = 2) -> None:
        self.database = database
        self.interval_seconds = interval_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _run_once(self) -> None:
        with self.database.session() as session:
            pending = session.scalars(
                select(OutboxEvent).where(OutboxEvent.status.in_(["pending", "failed"])).limit(50)
            ).all()
            for event in pending:
                if event.next_retry_at and event.next_retry_at > datetime.utcnow():
                    continue
                try:
                    event.status = "sent"
                    event.sent_at = datetime.utcnow()
                    event.retry_count += 1
                except Exception:
                    event.retry_count += 1
                    if event.retry_count >= 3:
                        event.status = "dead"
                    else:
                        event.status = "failed"
                        event.next_retry_at = datetime.utcnow() + timedelta(seconds=2 ** event.retry_count)
            if pending:
                session.commit()

    def _loop(self) -> None:
        while not self._stop.wait(self.interval_seconds):
            try:
                self._run_once()
            except Exception:
                continue

    def start(self) -> threading.Thread:
        """启动后台线程。"""
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="kodex-outbox-worker", daemon=True)
        self._thread.start()
        return self._thread

    def stop(self, timeout: float = 3) -> None:
        """停止后台线程并等待退出。"""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
