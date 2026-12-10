"""校园地点与路线查询。"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .. import campus, settings_store
from ..config import get_settings
from ..database import get_db
from ..deps import get_current_user

router = APIRouter(prefix="/api/campus", tags=["campus"])


@router.get("/places")
def places(user=Depends(get_current_user)) -> list[dict]:
    return campus.all_places()


@router.get("/route")
def route(
    origin: str = Query(..., description="起点，例如 A3"),
    destination: str = Query(..., description="终点，例如 图书馆"),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    start = campus.resolve_place(origin)
    end = campus.resolve_place(destination)
    if not start:
        raise HTTPException(status_code=404, detail=f"没认出起点：{origin}")
    if not end:
        raise HTTPException(status_code=404, detail=f"没认出终点：{destination}")
    speed = settings_store.get_int(db, "walking_speed_m_per_min", get_settings().walking_speed_m_per_min)
    data = campus.route(start, end, speed)
    data["summary"] = f"步行约 {data['minutes']} 分钟，约 {data['distance_m']} 米"
    return data
