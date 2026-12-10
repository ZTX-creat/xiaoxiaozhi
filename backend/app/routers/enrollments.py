"""系统内报名：我的报名列表与取消。"""

from types import SimpleNamespace

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..agent.tools import ToolContext, cancel_enrollment as cancel_enrollment_tool
from ..config import get_settings
from ..database import get_db
from ..deps import get_current_user
from ..models import Activity, Enrollment, User
from ..schemas import EnrollmentOut

router = APIRouter(prefix="/api/enrollments", tags=["enrollments"])


def _position(db: Session, enrollment: Enrollment) -> int | None:
    if enrollment.status != "waitlist":
        return None
    count = db.scalar(
        select(func.count(Enrollment.id)).where(
            Enrollment.activity_id == enrollment.activity_id,
            Enrollment.status == "waitlist",
            Enrollment.id <= enrollment.id,
        )
    )
    return int(count or 1)


@router.get("", response_model=list[EnrollmentOut])
def list_enrollments(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[EnrollmentOut]:
    stmt = (
        select(Enrollment, Activity)
        .join(Activity, Activity.id == Enrollment.activity_id)
        .where(
            Enrollment.user_id == user.id,
            Enrollment.status.in_(("confirmed", "waitlist")),
        )
        .order_by(Activity.start_at)
    )
    items = []
    for enrollment, activity in db.execute(stmt).all():
        items.append(
            EnrollmentOut(
                id=enrollment.id,
                activity_id=activity.id,
                title=activity.title,
                organizer=activity.organizer,
                start_at=activity.start_at,
                end_at=activity.end_at,
                location_name=activity.location_name,
                status=enrollment.status,
                position=_position(db, enrollment),
                created_at=enrollment.created_at,
            )
        )
    return items


@router.delete("/{activity_id}", status_code=204)
def cancel(
    activity_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    ctx = ToolContext(db=db, settings=get_settings(), state=SimpleNamespace(), user_id=user.id)
    result = cancel_enrollment_tool(ctx, {"activity_id": activity_id})
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
