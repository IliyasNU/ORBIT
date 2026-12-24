from __future__ import annotations

import datetime as dt
import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

ActionStatus = Literal["pending", "applied", "rejected", "failed", "undone"]


class StatusOut(BaseModel):
    mode: Literal["ai", "builtin", "off"]
    provider: Literal["anthropic", "openai"] | None = None
    model: str = ""
    configurable: bool = Field(description="Whether users may set up a provider of their own")
    problem: str | None = Field(None, description="Why a chosen provider cannot be used: ai_key_missing, ai_model_missing")


class TestOut(BaseModel):
    ok: bool
    code: str | None = Field(None, description="Error code when the check failed")
    detail: str = Field("", description="The provider's own words; only for a provider set up by the user")
    provider: Literal["anthropic", "openai"] | None = None
    model: str = ""
    tools: bool = Field(True, description="False when the model can only talk, not look things up or propose changes")
    models: list[str] = Field(default_factory=list, description="Models offered by the provider, when it tells")


class ViewIn(BaseModel):
    """What the user is looking at. Ids that do not exist any more are ignored."""

    route: str = Field("", max_length=300)
    date: dt.date | None = None
    task_id: uuid.UUID | None = None
    course_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    page_id: uuid.UUID | None = None


class MessageIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]
    context: ViewIn = Field(default_factory=ViewIn)


class PreviewOut(BaseModel):
    title: str
    lines: list[str] = Field(default_factory=list)
    danger: bool = Field(False, description="Removes something")


class ActionItem(BaseModel):
    type: str = Field(description="task, event, project, roadmap, page, habit, goal, course, block, reminder")
    id: uuid.UUID
    title: str


class ActionResult(BaseModel):
    model_config = ConfigDict(extra="allow")
    items: list[ActionItem] = Field(default_factory=list, description="What was created or changed")
    proposal_id: uuid.UUID | None = Field(None, description="For plans: the applied proposal")


class ActionOut(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    message_id: uuid.UUID | None
    tool: str
    preview: PreviewOut
    status: ActionStatus
    result: ActionResult
    error: str = Field("", description="Error code when the status is failed")
    undoable: bool
    created_at: dt.datetime
    decided_at: dt.datetime | None


class Part(BaseModel):
    """A piece of a message in the order in which it appeared."""

    type: Literal["text", "tool", "action"]
    text: str = ""
    name: str = ""
    label: str = Field("", description="For tools: what was done, in the user's language")
    action_id: uuid.UUID | None = None


class MessageOut(BaseModel):
    id: uuid.UUID
    role: Literal["user", "assistant"]
    parts: list[Part]
    error: str | None = Field(None, description="Error code when the answer is incomplete; `stopped` when it was interrupted")
    created_at: dt.datetime


class ConversationOut(BaseModel):
    id: uuid.UUID
    title: str
    pending: int = Field(0, description="Actions waiting for a decision")
    created_at: dt.datetime
    updated_at: dt.datetime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]
    actions: list[ActionOut]


class ConversationIn(BaseModel):
    title: str = Field("", max_length=200)


class ActionIds(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=100)


class BatchOut(BaseModel):
    actions: list[ActionOut] = Field(description="Decided actions in order; the last one is the failed one, if any")
    failed: uuid.UUID | None = None
    remaining: list[uuid.UUID] = Field(default_factory=list, description="Not attempted because an earlier one failed")


# --- events of the answer stream -------------------------------------------------------------------


class TextEvent(BaseModel):
    type: Literal["text"] = "text"
    delta: str


class ToolEvent(BaseModel):
    type: Literal["tool"] = "tool"
    id: str = Field(description="Pairs `running` with `done`")
    name: str
    label: str
    state: Literal["running", "done"]


class ActionEvent(BaseModel):
    type: Literal["action"] = "action"
    action: ActionOut


class ErrorEvent(BaseModel):
    type: Literal["error"] = "error"
    code: str


class DoneEvent(BaseModel):
    type: Literal["done"] = "done"
    message_id: uuid.UUID


class StreamEvent(BaseModel):
    """One `data:` line of the answer stream."""

    event: Annotated[TextEvent | ToolEvent | ActionEvent | ErrorEvent | DoneEvent, Field(discriminator="type")]


