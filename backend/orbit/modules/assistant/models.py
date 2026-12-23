from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from orbit.core.db import Base, Entity


class Conversation(Entity, Base):
    __tablename__ = "conversations"

    title: Mapped[str] = mapped_column(String(200), default="")


class Message(Entity, Base):
    """Provider-neutral message. `content` is a list of blocks: text, tool_call, tool_result, raw."""

    __tablename__ = "messages"

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    seq: Mapped[int] = mapped_column(default=0)
    role: Mapped[str] = mapped_column(String(12))  # user|assistant|tool
    content: Mapped[list[dict[str, Any]]] = mapped_column(default=list)


class Action(Entity, Base):
    """A change proposed by the assistant. It runs only after approval and records how to undo it."""

    __tablename__ = "assistant_actions"

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"))
    call_id: Mapped[str] = mapped_column(String(100), default="")
    tool: Mapped[str] = mapped_column(String(60))
    args: Mapped[dict[str, Any]] = mapped_column(default=dict)
    # Human-readable preview: {"title": "...", "lines": ["..."], "danger": false}
    preview: Mapped[dict[str, Any]] = mapped_column(default=dict)
    status: Mapped[str] = mapped_column(String(12), default="pending")  # pending|applied|rejected|failed|undone
    result: Mapped[dict[str, Any]] = mapped_column(default=dict)
    undo: Mapped[list[dict[str, Any]]] = mapped_column(default=list)
    error: Mapped[str] = mapped_column(Text, default="")
    decided_at: Mapped[datetime | None]
