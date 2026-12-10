"""管理员：概览、操作日志、系统设置。"""

from datetime import datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import log_action
from ..database import get_db
from ..deps import require_admin, require_super
from ..models import AuditLog, CrawlItem, CrawlSource, Enrollment, User
from ..models import Activity
from ..schemas import AuditOut
from ..settings_store import all_settings, update_settings
from ..timeutil import today

router = APIRouter(prefix="/api/admin", tags=["admin-misc"])


@router.get("/overview")
def overview(user: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    day_start = datetime.combine(today(), time.min)
    day_end = day_start + timedelta(days=1)
    week_end = day_start + timedelta(days=7)

    pending_drafts = db.scalar(select(func.count(CrawlItem.id)).where(CrawlItem.status == "pending")) or 0
    today_activities = (
        db.scalar(
            select(func.count(Activity.id)).where(
                Activity.status == "published",
                Activity.start_at >= day_start,
                Activity.start_at < day_end,
            )
        )
        or 0
    )
    week_activities = (
        db.scalar(
            select(func.count(Activity.id)).where(
                Activity.status == "published",
                Activity.start_at >= day_start,
                Activity.start_at < week_end,
            )
        )
        or 0
    )
    week_enrollments = (
        db.scalar(
            select(func.count(Enrollment.id))
            .join(Activity, Activity.id == Enrollment.activity_id)
            .where(
                Enrollment.status.in_(("confirmed", "waitlist")),
                Activity.start_at >= day_start,
                Activity.start_at < week_end,
            )
        )
        or 0
    )
    students = (
        db.scalar(select(func.count(User.id)).where(User.role == "student", User.disabled.is_(False))) or 0
    )
    source_errors = (
        db.scalar(select(func.count(CrawlSource.id)).where(CrawlSource.last_status == "error")) or 0
    )
    recent = list(
        db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(8))
    )
    return {
        "pending_drafts": pending_drafts,
        "today_activities": today_activities,
        "week_activities": week_activities,
        "week_enrollments": week_enrollments,
        "students": students,
        "source_errors": source_errors,
        "recent_audits": [AuditOut.model_validate(item).model_dump(mode="json") for item in recent],
    }


@router.get("/audit-logs", response_model=list[AuditOut])
def audit_logs(
    actor: str = "",
    action: str = "",
    limit: int = 100,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[AuditOut]:
    stmt = select(AuditLog).order_by(AuditLog.id.desc()).limit(min(max(limit, 1), 300))
    if actor:
        stmt = stmt.where(AuditLog.actor_name.contains(actor))
    if action:
        stmt = stmt.where(AuditLog.action.contains(action))
    return [AuditOut.model_validate(row) for row in db.scalars(stmt)]


@router.get("/settings")
def read_settings(user: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    return all_settings(db)


@router.put("/settings")
def write_settings(
    payload: dict[str, str],
    actor: User = Depends(require_super),
    db: Session = Depends(get_db),
) -> dict:
    unknown = [key for key in payload if key not in all_settings(db)]
    if unknown:
        raise HTTPException(status_code=400, detail=f"未知设置项：{', '.join(unknown)}")
    values = update_settings(db, payload)
    log_action(db, actor, "settings.update", target_type="settings", detail=str(payload)[:400])
    db.commit()
    return values
