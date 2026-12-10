"""活动生命周期：结束后自动归档（expired），避免过期活动继续出现在日历和对话里。"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Activity
from .timeutil import now

# 没有结束时间的活动，按开始后 2 小时算结束
DEFAULT_DURATION = timedelta(hours=2)


def activity_end(activity: Activity):
    return activity.end_at or (activity.start_at + DEFAULT_DURATION)


def expire_overdue(db: Session) -> int:
    """把已结束但仍是 published 的活动改成 expired，返回改动条数。

    演示数据（is_demo=True）不归档：它们是固定日期的演示素材，
    归档后演示就没内容了，界面上本来就带"演示"标记。
    """
    current = now()
    expired = 0
    stmt = select(Activity).where(Activity.status == "published", Activity.is_demo.is_(False))
    for activity in db.scalars(stmt):
        if activity_end(activity) < current:
            activity.status = "expired"
            expired += 1
    if expired:
        db.commit()
    return expired
