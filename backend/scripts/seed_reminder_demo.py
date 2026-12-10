"""给演示准备一条“已到点”的行程和通知（仅用于本地演示/截图）。"""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import delete, select  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.models import Activity, ActivityIntent, Notification, User  # noqa: E402
from app.timeutil import now  # noqa: E402


def main() -> None:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.username == "admin"))
        activity = db.scalar(select(Activity).where(Activity.title.contains("接力赛")))
        if user is None or activity is None:
            print("缺少用户或活动，跳过")
            return

        db.execute(
            delete(Notification).where(
                Notification.user_id == user.id, Notification.activity_id == activity.id
            )
        )

        intent = db.scalar(
            select(ActivityIntent).where(
                ActivityIntent.user_id == user.id,
                ActivityIntent.activity_id == activity.id,
                ActivityIntent.status == "going",
            )
        )
        if intent is None:
            intent = ActivityIntent(user_id=user.id, activity_id=activity.id)
            db.add(intent)
        intent.status = "going"
        intent.origin_place_id = "a3"
        intent.walk_minutes = 5
        intent.remind_minutes_before = 30
        intent.depart_at = activity.start_at - timedelta(minutes=5)
        intent.remind_at = activity.start_at - timedelta(minutes=30)
        intent.reminded_at = now()
        db.commit()

        db.add(
            Notification(
                user_id=user.id,
                kind="reminder",
                title=f"该出发了：{activity.title}"[:200],
                body=(
                    f"{activity.start_at.strftime('%H:%M')} 在 {activity.location_name} 开始，"
                    f"步行约 5 分钟，建议 {intent.depart_at.strftime('%H:%M')} 前出发。"
                ),
                activity_id=activity.id,
                intent_id=intent.id,
            )
        )
        db.commit()
        print(f"行程 {intent.id}：{intent.remind_at:%m-%d %H:%M} 提醒，通知已就绪")


if __name__ == "__main__":
    main()
