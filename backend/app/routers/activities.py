"""活动日历：学生只读已发布，管理员可增删改。"""

import csv
import io
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit import log_action
from ..database import get_db
from ..deps import get_current_user, require_admin
from ..models import Activity, User
from ..schemas import ActivityBatchIn, ActivityIn, ActivityOut

router = APIRouter(prefix="/api/activities", tags=["activities"])


def _parse_day(value: str) -> datetime:
    try:
        return datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="日期格式应为 YYYY-MM-DD") from None


@router.get("", response_model=list[ActivityOut])
def list_activities(
    date: str | None = Query(default=None, description="YYYY-MM-DD，按天筛选"),
    organizer: str = "",
    keyword: str = "",
    status: str = "",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ActivityOut]:
    stmt = select(Activity)
    if user.role != "admin":
        stmt = stmt.where(Activity.status == "published")
    elif status in {"published", "draft", "expired"}:
        stmt = stmt.where(Activity.status == status)

    if date:
        day = _parse_day(date)
        stmt = stmt.where(Activity.start_at >= day, Activity.start_at < day + timedelta(days=1))
    if organizer:
        stmt = stmt.where(Activity.organizer.contains(organizer))
    if keyword:
        stmt = stmt.where(Activity.title.contains(keyword))
    stmt = stmt.order_by(Activity.start_at).limit(200)
    return [ActivityOut.model_validate(row) for row in db.scalars(stmt)]


@router.post("", response_model=ActivityOut, status_code=201)
def create_activity(
    payload: ActivityIn,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ActivityOut:
    if payload.end_at and payload.end_at < payload.start_at:
        raise HTTPException(status_code=400, detail="结束时间不能早于开始时间")
    activity = Activity(**payload.model_dump(), created_by=admin.id)
    db.add(activity)
    log_action(db, admin, "activity.create", target_type="activity", target_id="", detail=activity.title[:200])
    db.commit()
    db.refresh(activity)
    return ActivityOut.model_validate(activity)


@router.put("/{activity_id}", response_model=ActivityOut)
def update_activity(
    activity_id: int,
    payload: ActivityIn,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ActivityOut:
    activity = db.get(Activity, activity_id)
    if activity is None:
        raise HTTPException(status_code=404, detail="活动不存在")
    if payload.end_at and payload.end_at < payload.start_at:
        raise HTTPException(status_code=400, detail="结束时间不能早于开始时间")
    for key, value in payload.model_dump().items():
        setattr(activity, key, value)
    log_action(db, admin, "activity.update", target_type="activity", target_id=activity.id, detail=activity.title[:200])
    db.commit()
    db.refresh(activity)
    return ActivityOut.model_validate(activity)


@router.post("/batch")
def batch_activities(
    payload: ActivityBatchIn,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    rows = list(db.scalars(select(Activity).where(Activity.id.in_(payload.ids))))
    if not rows:
        return {"affected": 0}
    if payload.action == "delete":
        for activity in rows:
            db.delete(activity)
    else:
        status = "published" if payload.action == "publish" else "expired"
        for activity in rows:
            activity.status = status
    log_action(
        db, admin, f"activity.batch_{payload.action}", target_type="activity",
        detail=f"{len(rows)} 条：{', '.join(str(row.id) for row in rows)[:300]}",
    )
    db.commit()
    return {"affected": len(rows)}


@router.get("/export.csv")
def export_activities(
    status: str = "",
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    stmt = select(Activity).order_by(Activity.start_at)
    if status in {"published", "draft", "expired"}:
        stmt = stmt.where(Activity.status == status)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["ID", "标题", "主办方", "开始", "结束", "地点", "状态", "来源类型", "来源链接"])
    for activity in db.scalars(stmt):
        writer.writerow(
            [
                activity.id,
                activity.title,
                activity.organizer,
                activity.start_at.strftime("%Y-%m-%d %H:%M"),
                activity.end_at.strftime("%Y-%m-%d %H:%M") if activity.end_at else "",
                activity.location_name,
                activity.status,
                activity.source_type,
                activity.source_url,
            ]
        )
    content = "\ufeff" + buffer.getvalue()
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="activities-{datetime.now():%Y%m%d%H%M}.csv"'
        },
    )


@router.delete("/{activity_id}", status_code=204)
def delete_activity(
    activity_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> None:
    activity = db.get(Activity, activity_id)
    if activity is None:
        raise HTTPException(status_code=404, detail="活动不存在")
    log_action(db, admin, "activity.delete", target_type="activity", target_id=activity.id, detail=activity.title[:200])
    db.delete(activity)
    db.commit()
