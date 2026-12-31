from __future__ import annotations

import uuid

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from orbit.core.changes import author
from orbit.core.db import owned
from orbit.core.deps import Db, Me
from orbit.core.errors import Conflict, OrbitError
from orbit.core.security import RateLimiter
from orbit.modules.accounts.service import prefs as user_prefs

from . import chat, service
from .models import Conversation
from .schemas import (
    ActionIds,
    ActionOut,
    BatchOut,
    ConversationDetail,
    ConversationIn,
    ConversationOut,
    MessageIn,
    StatusOut,
    StreamEvent,
    TestOut,
)

router = APIRouter(prefix="/api/assistant", tags=["assistant"])
_messages = RateLimiter(limit=40, window_s=300)
_tests = RateLimiter(limit=10, window_s=300)


class EventStream(StreamingResponse):
    media_type = "text/event-stream"


@router.get("/status")
def assistant_status(user: Me) -> StatusOut:
    return service.status(user)


@router.post("/test")
def test_provider(user: Me, db: Db) -> TestOut:
    """Send a minimal request with the saved settings. Problems are part of the answer, not an error response."""
    _tests.check(str(user.id))
    return service.check_provider(user)


# --- conversations ---------------------------------------------------------------------------------


@router.get("/conversations")
def list_conversations(user: Me, db: Db, limit: int = Query(50, ge=1, le=200)) -> list[ConversationOut]:
    stmt = select(Conversation).where(Conversation.user_id == user.id).order_by(Conversation.updated_at.desc())
    return service.conversations_out(db, db.scalars(stmt.limit(limit)).all())


@router.post("/conversations", status_code=201)
def create_conversation(user: Me, db: Db, body: ConversationIn | None = None) -> ConversationOut:
    row = Conversation(user_id=user.id, title=body.title if body else "")
    db.add(row)
    db.commit()
    return service.conversations_out(db, [row])[0]


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: uuid.UUID, user: Me, db: Db) -> ConversationDetail:
    return service.detail(db, user, owned(db, Conversation, conversation_id, user.id))


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: uuid.UUID, user: Me, db: Db) -> None:
    """What its actions have changed in the workspace stays."""
    db.delete(owned(db, Conversation, conversation_id, user.id))
    db.commit()


@router.post(
    "/conversations/{conversation_id}/messages",
    response_class=EventStream,
    responses={200: {"model": StreamEvent, "description": "Server-sent events; every `data:` line holds one `event` object"}},
)
def send_message(conversation_id: uuid.UUID, body: MessageIn, user: Me, db: Db) -> EventStream:
    owned(db, Conversation, conversation_id, user.id)
    if not user_prefs(user).assistant.enabled:
        raise OrbitError("assistant_off", status=403)
    user_id = user.id
    _messages.check(str(user_id))
    if chat.is_busy(db, conversation_id):
        raise Conflict("assistant_busy")
    headers = {"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"}
    return EventStream(chat.stream(user_id, conversation_id, body, author(db)[1]), headers=headers)


# --- actions ---------------------------------------------------------------------------------------


@router.post("/actions/approve")
def approve_actions(body: ActionIds, user: Me, db: Db) -> BatchOut:
    """Apply several actions in order. Stops at the first one that fails; the earlier ones stay applied."""
    out = service.approve_many(db, user, body.ids)
    db.commit()
    return out


@router.post("/actions/{action_id}/approve")
def approve_action(action_id: uuid.UUID, user: Me, db: Db) -> ActionOut:
    """Apply an action. When it cannot be applied any more its status becomes `failed` and nothing is changed."""
    action = service.approve(db, user, action_id)
    db.commit()
    return service.action_out(action)


@router.post("/actions/{action_id}/reject")
def reject_action(action_id: uuid.UUID, user: Me, db: Db) -> ActionOut:
    action = service.reject(db, user, action_id)
    db.commit()
    return service.action_out(action)


@router.post("/actions/{action_id}/undo")
def undo_action(action_id: uuid.UUID, user: Me, db: Db) -> ActionOut:
    action = service.take_back(db, user, action_id)
    db.commit()
    return service.action_out(action)
