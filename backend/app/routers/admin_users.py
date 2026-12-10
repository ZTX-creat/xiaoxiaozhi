"""超管：账号管理。"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..audit import log_action
from ..database import get_db
from ..deps import require_super
from ..models import ActivityIntent, Enrollment, User
from ..schemas import AdminUserOut, ResetPasswordIn, UserUpdateIn
from ..security import hash_password

router = APIRouter(prefix="/api/admin", tags=["admin-users"], dependencies=[Depends(require_super)])


def _counts(db: Session, user_ids: list[int]) -> tuple[dict[int, int], dict[int, int]]:
    enrollments = dict(
        db.execute(
            select(Enrollment.user_id, func.count(Enrollment.id))
            .where(Enrollment.status.in_(("confirmed", "waitlist")), Enrollment.user_id.in_(user_ids))
            .group_by(Enrollment.user_id)
        ).all()
    )
    intents = dict(
        db.execute(
            select(ActivityIntent.user_id, func.count(ActivityIntent.id))
            .where(ActivityIntent.status == "going", ActivityIntent.user_id.in_(user_ids))
            .group_by(ActivityIntent.user_id)
        ).all()
    )
    return enrollments, intents


def _user_out(user: User, enrollments: dict[int, int], intents: dict[int, int]) -> AdminUserOut:
    return AdminUserOut(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=user.role,
        college=user.college,
        grade=user.grade,
        disabled=user.disabled,
        created_at=user.created_at,
        enrollment_count=enrollments.get(user.id, 0),
        intent_count=intents.get(user.id, 0),
    )


@router.get("/users", response_model=list[AdminUserOut])
def list_users(
    q: str = "",
    role: str = "",
    status: str = "",
    limit: int = 100,
    db: Session = Depends(get_db),
) -> list[AdminUserOut]:
    stmt = select(User).order_by(User.created_at.desc()).limit(min(max(limit, 1), 300))
    if q:
        stmt = stmt.where(or_(User.username.contains(q), User.display_name.contains(q)))
    if role in {"student", "operator", "admin"}:
        stmt = stmt.where(User.role == role)
    if status == "disabled":
        stmt = stmt.where(User.disabled.is_(True))
    elif status == "active":
        stmt = stmt.where(User.disabled.is_(False))
    users = list(db.scalars(stmt))
    enrollments, intents = _counts(db, [user.id for user in users] or [0])
    return [_user_out(user, enrollments, intents) for user in users]


@router.patch("/users/{user_id}", response_model=AdminUserOut)
def update_user(
    user_id: int,
    payload: UserUpdateIn,
    actor: User = Depends(require_super),
    db: Session = Depends(get_db),
) -> AdminUserOut:
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="用户不存在")

    if target.id == actor.id and (payload.disabled or (payload.role and payload.role != target.role)):
        raise HTTPException(status_code=400, detail="不能禁用自己或修改自己的角色")

    if payload.role and target.role == "admin" and payload.role != "admin":
        admins = db.scalar(select(func.count(User.id)).where(User.role == "admin", User.disabled.is_(False)))
        if (admins or 0) <= 1:
            raise HTTPException(status_code=400, detail="至少保留一个可用的超级管理员")

    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(target, key, value)
    log_action(db, actor, "user.update", target_type="user", target_id=target.id, detail=str(changes)[:400])
    db.commit()
    db.refresh(target)
    enrollments, intents = _counts(db, [target.id])
    return _user_out(target, enrollments, intents)


@router.post("/users/{user_id}/reset-password", status_code=204)
def reset_password(
    user_id: int,
    payload: ResetPasswordIn,
    actor: User = Depends(require_super),
    db: Session = Depends(get_db),
) -> None:
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    target.password_hash = hash_password(payload.password)
    log_action(db, actor, "user.reset_password", target_type="user", target_id=target.id, detail=target.username)
    db.commit()
