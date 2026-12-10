"""管理员操作日志。"""

from __future__ import annotations

from sqlalchemy.orm import Session

from .models import AuditLog, User


def log_action(
    db: Session,
    user: User | None,
    action: str,
    *,
    target_type: str = "",
    target_id: object = "",
    detail: str = "",
) -> None:
    """记录一条操作，由调用方统一 commit。"""
    db.add(
        AuditLog(
            actor_id=user.id if user else None,
            actor_name=user.username if user else "system",
            action=action,
            target_type=target_type,
            target_id=str(target_id)[:64],
            detail=detail[:500],
        )
    )
