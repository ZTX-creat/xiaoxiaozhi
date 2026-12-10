"""可在线修改的系统设置（存 DB，覆盖 .env 默认值）。"""

from __future__ import annotations

from sqlalchemy.orm import Session

from .models import Setting

DEFAULTS: dict[str, str] = {
    "walking_speed_m_per_min": "75",
    "reminder_extra_minutes": "5",
    "crawl_interval_minutes": "360",
    "announcement": "",
}


def all_settings(db: Session) -> dict[str, str]:
    values = dict(DEFAULTS)
    for row in db.query(Setting).all():
        values[row.key] = row.value
    return values


def get_value(db: Session, key: str) -> str:
    row = db.get(Setting, key)
    if row is not None:
        return row.value
    return DEFAULTS.get(key, "")


def get_int(db: Session, key: str, fallback: int) -> int:
    try:
        return int(get_value(db, key))
    except (TypeError, ValueError):
        return fallback


def update_settings(db: Session, values: dict[str, str]) -> dict[str, str]:
    for key, value in values.items():
        if key not in DEFAULTS:
            continue
        row = db.get(Setting, key)
        if row is None:
            db.add(Setting(key=key, value=str(value)))
        else:
            row.value = str(value)
    db.commit()
    return all_settings(db)
