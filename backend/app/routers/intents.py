"""学生侧：我要去的活动与出发时间。"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import campus
from ..database import get_db
from ..deps import get_current_user
from ..models import Activity, ActivityIntent, User
from ..schemas import IntentOut

router = APIRouter(prefix="/api/intents", tags=["intents"])


def _intent_out(intent: ActivityIntent, activity: Activity) -> IntentOut:
    return IntentOut(
        id=intent.id,
        activity_id=activity.id,
        title=activity.title,
        organizer=activity.organizer,
        start_at=activity.start_at,
        end_at=activity.end_at,
        location_name=activity.location_name,
        origin_name=campus.PLACES.get(intent.origin_place_id, {}).get("name", ""),
        walk_minutes=intent.walk_minutes,
        depart_at=intent.depart_at,
        remind_at=intent.remind_at,
        status=intent.status,
    )


@router.get("", response_model=list[IntentOut])
def list_intents(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[IntentOut]:
    stmt = (
        select(ActivityIntent, Activity)
        .join(Activity, Activity.id == ActivityIntent.activity_id)
        .where(ActivityIntent.user_id == user.id, ActivityIntent.status == "going")
        .order_by(Activity.start_at)
    )
    return [_intent_out(intent, activity) for intent, activity in db.execute(stmt).all()]


@router.delete("/{intent_id}", status_code=204)
def cancel_intent(
    intent_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    intent = db.get(ActivityIntent, intent_id)
    if intent is None or intent.user_id != user.id:
        raise HTTPException(status_code=404, detail="行程不存在")
    intent.status = "cancelled"
    db.commit()
