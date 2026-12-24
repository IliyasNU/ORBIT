"""Conversations and the life of an action: proposed, decided, undone."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from orbit.core import clock
from orbit.core.db import one_at_a_time
from orbit.core.errors import Conflict, NotFound, OrbitError
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs
from orbit.modules.notifications.language import lang
from orbit.modules.pages.blocks import clean_json

from . import history, undo
from .models import Action, Conversation, Message
from .providers import factory
from .providers.base import ProviderError
from .schemas import (
    ActionOut,
    ActionResult,
    BatchOut,
    ConversationDetail,
    ConversationOut,
    MessageOut,
    Part,
    PreviewOut,
    StatusOut,
    TestOut,
)
from .tools import REGISTRY, Ctx, Tool, ToolError
from .tools.base import Args

log = logging.getLogger("orbit.assistant")

OPEN = ("pending", "failed")  # a failed action can be tried again


# --- proposing and deciding ------------------------------------------------------------------------


def propose(
    ctx: Ctx, tool: Tool, args: Args, *, conversation_id: uuid.UUID, message_id: uuid.UUID, call_id: str, auto: bool = False
) -> Action:
    """Turn a call of a write tool into an action. Raises `ToolError` or `OrbitError` when it makes no sense.

    With `auto` it is applied at once, provided that it only adds something. The names in the arguments have been
    replaced by ids then, so what is applied later is exactly what the preview showed.
    """
    preview = tool.preview(ctx, args)  # type: ignore[misc]
    action = Action(
        id=uuid.uuid4(), user_id=ctx.user.id, conversation_id=conversation_id, message_id=message_id, call_id=call_id[:100],
        tool=tool.name, args=clean_json(args.model_dump(mode="json", exclude_none=True)), preview=clean_json(preview.out()), status="pending",
        result={}, undo=[], error="",
    )  # fmt: skip
    ctx.db.add(action)
    ctx.db.flush()
    if auto and preview.additive and not preview.danger:
        apply(ctx.db, ctx.user, action)
    return action


def apply(db: Session, user: User, action: Action) -> Action:
    """Carry out an action in one piece, or leave everything as it was and mark it as failed."""
    one_at_a_time(db, user.id)
    tool = REGISTRY.get(action.tool)
    action.decided_at = clock.now()
    recorder = undo.Recorder(db)
    try:
        if tool is None or tool.run is None:
            raise OrbitError("not_found")
        with db.begin_nested(), recorder:
            outcome = tool.run(Ctx(db, user), tool.args.model_validate(action.args))
    except (ToolError, OrbitError, ValidationError) as exc:
        action.status, action.error = "failed", "validation" if isinstance(exc, ValidationError) else exc.code
    else:
        action.status, action.error = "applied", ""
        action.result = clean_json(outcome.out())
        action.undo = clean_json(outcome.undo if outcome.undo is not None else recorder.steps())
    db.flush()
    return action


def _locked(db: Session, user: User, action_id: uuid.UUID) -> Action:
    """Decisions about one action are made one after the other, even when a button is pressed twice.

    The person's own lock comes first: taken after the row, two decisions at once could each hold what the other waits for.
    """
    one_at_a_time(db, user.id)
    action = db.scalar(select(Action).where(Action.id == action_id, Action.user_id == user.id).with_for_update())
    if action is None:
        raise NotFound("assistant_actions")
    return action


def approve(db: Session, user: User, action_id: uuid.UUID) -> Action:
    action = _locked(db, user, action_id)
    if action.status not in OPEN:
        raise Conflict("action_closed", status=409)
    return apply(db, user, action)


def approve_many(db: Session, user: User, ids: Sequence[uuid.UUID]) -> BatchOut:
    """In the given order. Later actions may build on earlier ones, so a failure ends the batch."""
    out = BatchOut(actions=[])
    for i, action_id in enumerate(ids):
        action = _locked(db, user, action_id)
        if action.status == "applied":
            continue
        if action.status not in OPEN:
            raise Conflict("action_closed", status=409)
        out.actions.append(action_out(apply(db, user, action)))
        if action.status == "failed":
            out.failed, out.remaining = action.id, list(ids[i + 1 :])
            break
    return out


def reject(db: Session, user: User, action_id: uuid.UUID) -> Action:
    action = _locked(db, user, action_id)
    if action.status not in OPEN:
        raise Conflict("action_closed", status=409)
    action.status, action.decided_at = "rejected", clock.now()
    db.flush()
    return action


def take_back(db: Session, user: User, action_id: uuid.UUID) -> Action:
    action = _locked(db, user, action_id)
    if action.status != "applied":
        raise Conflict("action_closed", status=409)
    undo.revert(db, user, action.undo)
    action.status, action.decided_at = "undone", clock.now()
    db.flush()
    return action


def action_out(a: Action) -> ActionOut:
    return ActionOut(
        id=a.id, conversation_id=a.conversation_id, message_id=a.message_id, tool=a.tool, preview=PreviewOut(**a.preview),
        status=a.status, result=ActionResult(**a.result), error=a.error, undoable=a.status == "applied",  # type: ignore[arg-type]
        created_at=a.created_at or clock.now(), decided_at=a.decided_at,
    )  # fmt: skip


# --- conversations ---------------------------------------------------------------------------------


def _pending(db: Session, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, int]:
    stmt = select(Action.conversation_id, func.count()).where(Action.conversation_id.in_(ids), Action.status == "pending")
    return {id_: n for id_, n in db.execute(stmt.group_by(Action.conversation_id))}


def conversations_out(db: Session, rows: Sequence[Conversation]) -> list[ConversationOut]:
    waiting = _pending(db, [c.id for c in rows])
    return [
        ConversationOut(id=c.id, title=c.title, pending=waiting.get(c.id, 0), created_at=c.created_at, updated_at=c.updated_at)
        for c in rows
    ]


def messages_of(db: Session, conversation_id: uuid.UUID) -> list[Message]:
    stmt = select(Message).where(Message.conversation_id == conversation_id).order_by(Message.seq, Message.created_at)
    return list(db.scalars(stmt))


def detail(db: Session, user: User, conversation: Conversation) -> ConversationDetail:
    actions = db.scalars(select(Action).where(Action.conversation_id == conversation.id).order_by(Action.created_at, Action.id)).all()
    by_call: dict[uuid.UUID | None, dict[str, uuid.UUID]] = {}
    for a in actions:
        by_call.setdefault(a.message_id, {})[a.call_id] = a.id  # ids of calls are only unique within an answer
    english = not lang(user_prefs(user).locale).ru
    messages = []
    for turn in history.turns(messages_of(db, conversation.id)):
        question = [row for row in turn if row.role == "user"]
        answer = [row for row in turn if row.role == "assistant"]
        for rows, role in ((question, "user"), (answer, "assistant")):
            if rows:
                messages.append(
                    MessageOut(
                        id=rows[0].id, role=role, parts=_parts(rows, by_call.get(rows[0].id, {}), english), created_at=rows[0].created_at,  # type: ignore[arg-type]
                        error=history.ending(rows),
                    )
                )  # fmt: skip
    [head] = conversations_out(db, [conversation])
    return ConversationDetail(**head.model_dump(), messages=messages, actions=[action_out(a) for a in actions])


def _parts(rows: Sequence[Message], by_call: dict[str, uuid.UUID], english: bool) -> list[Part]:
    parts: list[Part] = []
    for b in (b for row in rows for b in row.content):
        if b["type"] == "text" and not b.get("hidden"):
            parts.append(Part(type="text", text=b["text"]))
        elif b["type"] == "tool_call":
            if action_id := by_call.get(b["id"]):
                parts.append(Part(type="action", action_id=action_id))
            elif tool := REGISTRY.get(b["name"]):
                parts.append(Part(type="tool", name=tool.name, label=tool.label[english]))
    return parts


# --- provider --------------------------------------------------------------------------------------


def status(user: User) -> StatusOut:
    from orbit.core.config import settings

    configurable = settings().llm_user_providers
    if not user_prefs(user).assistant.enabled:
        return StatusOut(mode="off", configurable=configurable)
    choice = factory.choose(user)
    ready = bool(choice.kind) and not choice.problem
    return StatusOut(
        mode="ai" if ready else "builtin", provider=choice.kind or None, model=choice.model, configurable=configurable,  # type: ignore[arg-type]
        problem=choice.problem or None,
    )  # fmt: skip


def check_provider(user: User) -> TestOut:
    choice = factory.choose(user)
    out = TestOut(ok=False, provider=choice.kind or None, model=choice.model)  # type: ignore[arg-type]
    if not choice.kind or choice.problem:
        out.code = choice.problem or "ai_not_configured"
        return out
    try:
        provider = factory.build(choice)
        assert provider is not None
        with provider:
            out.models = provider.models()[:200] if choice.own else []
            provider.check()
            out.ok, out.tools = True, provider.supports_tools
    except ProviderError as exc:
        out.code, out.detail = exc.code, exc.detail[:300] if choice.own else ""
    except OrbitError as exc:
        out.code = exc.code
    return out


