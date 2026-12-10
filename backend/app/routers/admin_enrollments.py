"""管理员：活动报名名单、手动加人、移出与导出。"""

from __future__ import annotations

import csv
import io
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import log_action
from ..database import get_db
from ..deps import require_admin
from ..models import Activity, Enrollment, Notification, User
from ..schemas import ManualEnrollIn, RosterEntryOut, RosterOut
from ..timeutil import now

router = APIRouter(prefix="/api/admin", tags=["admin-enrollments"], dependencies=[Depends(require_admin)])


def _position(db: Session, activity_id: int, enrollment: Enrollment) -> int | None:
    if enrollment.status != "waitlist":
        return None
    count = db.scalar(
        select(func.count(Enrollment.id)).where(
            Enrollment.activity_id == activity_id,
            Enrollment.status == "waitlist",
            Enrollment.id <= enrollment.id,
        )
    )
    return int(count or 1)


def _roster(db: Session, activity: Activity) -> RosterOut:
    rows = db.execute(
        select(Enrollment, User)
        .join(User, User.id == Enrollment.user_id)
        .where(
            Enrollment.activity_id == activity.id,
            Enrollment.status.in_(("confirmed", "waitlist")),
        )
        .order_by(Enrollment.status, Enrollment.id)
    ).all()
    items = [
        RosterEntryOut(
            id=enrollment.id,
            user_id=user.id,
            username=user.username,
            display_name=user.display_name,
            college=user.college,
            grade=user.grade,
            status=enrollment.status,
            position=_position(db, activity.id, enrollment),
            created_at=enrollment.created_at,
        )
        for enrollment, user in rows
    ]
    items.sort(key=lambda item: (item.status != "confirmed", item.position or 0, item.created_at))
    return RosterOut(
        activity_id=activity.id,
        title=activity.title,
        capacity=activity.capacity,
        confirmed=sum(1 for item in items if item.status == "confirmed"),
        waitlist=sum(1 for item in items if item.status == "waitlist"),
        items=items,
    )


def _get_activity(db: Session, activity_id: int) -> Activity:
    activity = db.get(Activity, activity_id)
    if activity is None:
        raise HTTPException(status_code=404, detail="活动不存在")
    return activity


@router.get("/activities/{activity_id}/enrollments", response_model=RosterOut)
def get_roster(activity_id: int, db: Session = Depends(get_db)) -> RosterOut:
    return _roster(db, _get_activity(db, activity_id))


@router.post("/activities/{activity_id}/enrollments", response_model=RosterOut, status_code=201)
def add_enrollment(
    activity_id: int,
    payload: ManualEnrollIn,
    actor: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> RosterOut:
    activity = _get_activity(db, activity_id)
    user = db.scalar(select(User).where(User.username == payload.username.strip()))
    if user is None:
        raise HTTPException(status_code=404, detail="学生账号不存在")

    existing = db.scalar(
        select(Enrollment).where(
            Enrollment.user_id == user.id, Enrollment.activity_id == activity.id
        )
    )
    if existing is not None and existing.status in {"confirmed", "waitlist"}:
        raise HTTPException(status_code=400, detail="该学生已经报名了")

    confirmed = db.scalar(
        select(func.count(Enrollment.id)).where(
            Enrollment.activity_id == activity.id, Enrollment.status == "confirmed"
        )
    )
    status = "confirmed"
    if activity.capacity is not None and (confirmed or 0) >= activity.capacity:
        status = "waitlist"

    if existing is None:
        db.add(Enrollment(user_id=user.id, activity_id=activity.id, status=status))
    else:
        existing.status = status
        existing.updated_at = now()
    log_action(
        db, actor, "enrollment.add", target_type="activity", target_id=activity.id,
        detail=f"{user.username} -> {status}",
    )
    db.commit()
    return _roster(db, activity)


@router.delete("/activities/{activity_id}/enrollments/{enrollment_id}", response_model=RosterOut)
def remove_enrollment(
    activity_id: int,
    enrollment_id: int,
    actor: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> RosterOut:
    activity = _get_activity(db, activity_id)
    enrollment = db.get(Enrollment, enrollment_id)
    if enrollment is None or enrollment.activity_id != activity.id:
        raise HTTPException(status_code=404, detail="报名记录不存在")

    was_confirmed = enrollment.status == "confirmed"
    enrollment.status = "cancelled"
    db.commit()

    if was_confirmed:
        waiting = db.scalar(
            select(Enrollment)
            .where(Enrollment.activity_id == activity.id, Enrollment.status == "waitlist")
            .order_by(Enrollment.id)
        )
        if waiting is not None:
            waiting.status = "confirmed"
            db.add(
                Notification(
                    user_id=waiting.user_id,
                    kind="enrollment",
                    title=f"候补转正：{activity.title}"[:200],
                    body=f"{activity.start_at:%m-%d %H:%M} 在 {activity.location_name} 开始，你的候补名额已转为确认。",
                    activity_id=activity.id,
                )
            )
    log_action(
        db, actor, "enrollment.remove", target_type="activity", target_id=activity.id,
        detail=f"enrollment={enrollment_id}",
    )
    db.commit()
    return _roster(db, activity)


@router.get("/activities/{activity_id}/enrollments.csv")
def export_roster(activity_id: int, db: Session = Depends(get_db)) -> Response:
    activity = _get_activity(db, activity_id)
    roster = _roster(db, activity)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["序号", "用户名", "姓名", "学院", "年级", "状态", "候补位次", "报名时间"])
    for index, item in enumerate(roster.items, start=1):
        writer.writerow(
            [
                index,
                item.username,
                item.display_name,
                item.college,
                item.grade,
                "已确认" if item.status == "confirmed" else "候补",
                item.position or "",
                item.created_at.strftime("%Y-%m-%d %H:%M"),
            ]
        )
    content = "\ufeff" + buffer.getvalue()
    filename = f"roster-{activity.id}-{datetime.now():%Y%m%d%H%M}.csv"
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
