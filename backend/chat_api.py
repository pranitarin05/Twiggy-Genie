from __future__ import annotations

import json
import uuid

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from agent.loop import run_turn
from backend.auth import get_current_user
from backend.db import SessionLocal
from backend.models import ChatEvent, User

router = APIRouter()


def get_llm_factory() -> Callable[[], Any] | None:
    return None


class ChatStreamRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str | None = Field(default=None, max_length=64)


def _bearer_token(request: Request) -> str:
    return request.headers.get("authorization", "").split(" ", 1)[1].strip()


def _sse_line(event_id: int, event: str, data: dict) -> str:
    return f"id: {event_id}\nevent: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _store_event(user_id: str, session_id: str, seq: int, event: str, data: dict) -> int:
    with SessionLocal.begin() as db:
        row = ChatEvent(user_id=user_id, session_id=session_id, seq=seq, event=event, data=data)
        db.add(row)
        db.flush()
        return row.id


@router.post("/api/chat/stream")
async def chat_stream(
    payload: ChatStreamRequest,
    request: Request,
    user: User = Depends(get_current_user),
    llm_factory: Callable[[], Any] | None = Depends(get_llm_factory),
) -> StreamingResponse:
    session_id = payload.session_id or uuid.uuid4().hex[:16]
    token = _bearer_token(request)

    async def generate():
        with SessionLocal() as db:
            seq = db.scalar(
                select(func.coalesce(func.max(ChatEvent.seq), 0)).where(
                    ChatEvent.user_id == user.id, ChatEvent.session_id == session_id
                )
            ) or 0
        async for event, data in run_turn(
            user.id, token, payload.message, session_id, llm_factory=llm_factory
        ):
            seq += 1
            event_id = _store_event(user.id, session_id, seq, event, data)
            yield _sse_line(event_id, event, data)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/api/chat/stream")
async def chat_reconnect(
    session_id: str,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    user: User = Depends(get_current_user),
) -> StreamingResponse:
    last = int(last_event_id) if last_event_id and last_event_id.isdigit() else 0
    with SessionLocal() as db:
        rows = db.scalars(
            select(ChatEvent)
            .where(
                ChatEvent.user_id == user.id,
                ChatEvent.session_id == session_id,
                ChatEvent.id > last,
            )
            .order_by(ChatEvent.id)
        ).all()
        snapshot = [(row.id, row.event, row.data) for row in rows]

    async def replay():
        for event_id, event, data in snapshot:
            yield _sse_line(event_id, event, data)

    return StreamingResponse(
        replay(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/api/chat/history")
def chat_history(
    session_id: str,
    user: User = Depends(get_current_user),
) -> dict:
    with SessionLocal() as db:
        rows = db.scalars(
            select(ChatEvent)
            .where(ChatEvent.user_id == user.id, ChatEvent.session_id == session_id)
            .order_by(ChatEvent.id)
        ).all()
    return {
        "session_id": session_id,
        "events": [{"id": r.id, "event": r.event, "data": r.data} for r in rows],
    }
