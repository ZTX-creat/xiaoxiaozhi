"""多渠道去重：同一场活动被多个栏目发布时，识别并合并来源。"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Activity

_PREFIX = re.compile(r"^(关于(举办|召开|开展|举行)?|【[^】]*】)")
_SUFFIX = re.compile(r"(的通知|通知|的邀请|邀请函|公告|公示)$")
_NOISE = re.compile(r"[\s，。、“”‘’：:；;（）()《》\-—_·!！?？]")

THRESHOLD = 0.7


def normalize_title(title: str) -> str:
    text = _NOISE.sub("", str(title or ""))
    text = _PREFIX.sub("", text)
    return _SUFFIX.sub("", text)


def title_similarity(a: str, b: str) -> float:
    left, right = normalize_title(a), normalize_title(b)
    if not left or not right:
        return 0.0
    return SequenceMatcher(None, left, right).ratio()


def time_similarity(a: datetime, b: datetime) -> float:
    minutes = abs((a - b).total_seconds()) / 60
    if minutes <= 60:
        return 1.0
    if minutes <= 180:
        return 0.7
    if minutes <= 720:
        return 0.3
    return 0.0


def location_similarity(a: str, b: str) -> float:
    if a and b:
        return 1.0 if a == b else 0.0
    return 0.5


def score(activity: Activity, *, title: str, start_at: datetime, location_id: str) -> float:
    title_score = title_similarity(activity.title, title)
    if title_score < 0.55:
        return 0.0
    return (
        0.6 * title_score
        + 0.3 * time_similarity(activity.start_at, start_at)
        + 0.1 * location_similarity(activity.location_id, location_id)
    )


def find_similar(
    db: Session,
    *,
    title: str,
    start_at: datetime,
    location_id: str = "",
    limit: int = 3,
) -> list[tuple[Activity, float]]:
    """在同一时间窗内找可能重复的活动，按相似度倒序。"""
    window_start = datetime.combine(start_at.date(), datetime.min.time()) - timedelta(hours=12)
    window_end = window_start + timedelta(days=3)
    stmt = select(Activity).where(
        Activity.status.in_(("published", "draft", "expired")),
        Activity.start_at >= window_start,
        Activity.start_at < window_end,
    )
    results: list[tuple[Activity, float]] = []
    for activity in db.scalars(stmt):
        value = score(activity, title=title, start_at=start_at, location_id=location_id)
        if value >= THRESHOLD:
            results.append((activity, round(value, 3)))
    results.sort(key=lambda item: item[1], reverse=True)
    return results[:limit]
