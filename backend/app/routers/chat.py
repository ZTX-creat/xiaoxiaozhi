"""对话会话与智能体回合。"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from ..agent.runner import run_turn
from ..config import get_settings
from ..database import get_db
from ..deps import get_current_user
from ..models import ChatMessage, ChatSession, User
from ..schemas import (
    ChatTurnIn,
    ChatTurnOut,
    ChoiceOut,
    MessageOut,
    SessionDetailOut,
    SessionOut,
    StepOut,
)
from ..timeutil import now

router = APIRouter(prefix="/api/chat", tags=["chat"])


def _owned_session(db: DbSession, user: User, session_id: int) -> ChatSession:
    session = db.get(ChatSession, session_id)
    if session is None or session.user_id != user.id:
        raise HTTPException(status_code=404, detail="会话不存在")
    return session


@router.post("/sessions", response_model=SessionOut)
def create_session(user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> SessionOut:
    session = ChatSession(user_id=user.id, title="新对话")
    db.add(session)
    db.commit()
    db.refresh(session)
    return SessionOut.model_validate(session)


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> list[SessionOut]:
    stmt = (
        select(ChatSession)
        .where(ChatSession.user_id == user.id)
        .order_by(ChatSession.updated_at.desc())
        .limit(50)
    )
    return [SessionOut.model_validate(row) for row in db.scalars(stmt)]


@router.get("/sessions/{session_id}", response_model=SessionDetailOut)
def get_session(
    session_id: int,
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> SessionDetailOut:
    session = _owned_session(db, user, session_id)
    return SessionDetailOut(
        session=SessionOut.model_validate(session),
        messages=[MessageOut.model_validate(row) for row in session.messages],
    )


@router.delete("/sessions/{session_id}", status_code=204)
def delete_session(
    session_id: int,
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> None:
    session = _owned_session(db, user, session_id)
    db.delete(session)
    db.commit()


@router.post("/sessions/{session_id}/turns", response_model=ChatTurnOut)
def create_turn(
    session_id: int,
    payload: ChatTurnIn,
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> ChatTurnOut:
    session = _owned_session(db, user, session_id)
    user_text = payload.message.strip()
    if not user_text:
        raise HTTPException(status_code=400, detail="消息不能为空")

    history = [
        {"role": row.role, "content": row.content, "payload": row.payload or {}}
        for row in session.messages
    ]
    result = run_turn(db, get_settings(), history, user_text, user_id=user.id)

    db.add(ChatMessage(session_id=session.id, role="user", content=user_text))
    for row in result.trace:
        db.add(
            ChatMessage(
                session_id=session.id,
                role=row["role"],
                content=row.get("content", ""),
                payload=row.get("payload"),
            )
        )
    db.add(
        ChatMessage(
            session_id=session.id,
            role="assistant",
            content=result.answer,
            payload={
                "steps": result.steps,
                "choices": result.choices,
                "fallback": result.fallback,
                "error": result.error,
                "model": result.model,
            },
        )
    )

    session.updated_at = now()
    if session.title == "新对话":
        session.title = user_text[:20]
    db.commit()

    return ChatTurnOut(
        session_id=session.id,
        answer=result.answer,
        steps=[StepOut(**step) for step in result.steps],
        choices=[ChoiceOut(**item) for item in result.choices],
        model=result.model,
        elapsed_ms=result.elapsed_ms,
        fallback=result.fallback,
    )
