"""出发提醒：把到点的“我要去”意向变成站内通知。

服务里的守护线程每 30 秒扫一次；服务停过再启动时，过期的提醒会补发。
"""

from __future__ import annotations

import logging
import threading

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import Settings
from .database import SessionLocal
from .lifecycle import expire_overdue
from .models import Activity, ActivityIntent, Notification
from .timeutil import now

logger = logging.getLogger("xiaoxiaozhi.reminder")


def dispatch_due(db: Session) -> list[Notification]:
    current = now()
    stmt = select(ActivityIntent).where(
        ActivityIntent.status == "going",
        ActivityIntent.reminded_at.is_(None),
        ActivityIntent.remind_at.is_not(None),
        ActivityIntent.remind_at <= current,
    )
    created: list[Notification] = []
    for intent in db.scalars(stmt):
        activity = db.get(Activity, intent.activity_id)
        if activity is None:
            intent.reminded_at = current
            continue
        if activity.end_at and activity.end_at < current:
            # 活动已经结束，不再打扰
            intent.reminded_at = current
            continue

        start_text = activity.start_at.strftime("%H:%M")
        depart_text = intent.depart_at.strftime("%H:%M") if intent.depart_at else "现在"
        late = intent.remind_at is not None and (current - intent.remind_at).total_seconds() > 600
        prefix = "补发提醒：" if late else "该出发了："
        body = (
            f"{start_text} 在 {activity.location_name or '活动地点'} 开始，"
            f"步行约 {intent.walk_minutes} 分钟，建议 {depart_text} 前出发。"
        )
        db.add(
            Notification(
                user_id=intent.user_id,
                kind="reminder",
                title=f"{prefix}{activity.title}"[:200],
                body=body,
                activity_id=activity.id,
                intent_id=intent.id,
            )
        )
        intent.reminded_at = current
        created.append(intent)
    db.commit()
    return created


class ReminderScheduler:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if not self.settings.reminder_enabled:
            return
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, name="reminder-scheduler", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        interval = max(int(self.settings.reminder_interval_seconds), 5)
        while True:
            try:
                with SessionLocal() as db:
                    created = dispatch_due(db)
                    expire_overdue(db)
                for intent in created:
                    logger.info("发出提醒：intent=%s", intent.id)
            except Exception:  # noqa: BLE001
                logger.exception("提醒调度失败")
            if self._stop.wait(interval):
                return

    def stop(self) -> None:
        self._stop.set()
