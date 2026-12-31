"""One turn of a conversation: the user's message, the model with its tools, and the answer as a stream of events.

The work happens in a thread of its own with its own database connection. A browser that goes away stops the model at the
next opportunity, and what has been said until then is stored either way.
"""

from __future__ import annotations

import asyncio
import contextvars
import json
import logging
import threading
import uuid
from collections.abc import AsyncIterator, Callable
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from orbit.core.changes import made_by
from orbit.core.db import engine
from orbit.core.errors import OrbitError
from orbit.core.security import Slots
from orbit.modules.accounts.models import User
from orbit.modules.notifications.language import Lang
from orbit.modules.pages.blocks import clean_json
from orbit.nlp.text import clip, squash

from . import builtin, context, history, service
from .models import Action, Conversation
from .models import Message as Row
from .prompt import SYSTEM
from .providers import base, factory
from .providers.base import Block, Provider
from .schemas import ActionEvent, DoneEvent, ErrorEvent, MessageIn, TextEvent, ToolEvent
from .tools import REGISTRY, Ctx, ToolError

log = logging.getLogger("orbit.assistant")

MAX_STEPS = 8
MAX_ACTIONS = 15
RESULT_LIMIT = 16_000
PING_S = 15
LAST_STEP_NOTE = "\n(No more tools can be used for this message. Answer with what is known.)"

Emit = Callable[[BaseModel], None]
_answers = Slots(3)


def lock_key(conversation_id: uuid.UUID):
    return func.hashtextextended(f"assistant:{conversation_id}", 0)


def is_busy(db: Session, conversation_id: uuid.UUID) -> bool:
    free = db.scalar(select(func.pg_try_advisory_xact_lock(lock_key(conversation_id))))
    db.rollback()  # gives the lock back at once
    return not free


async def stream(user_id: uuid.UUID, conversation_id: uuid.UUID, body: MessageIn, client: str = "") -> AsyncIterator[str]:
    """The answer as server-sent events; runs in the event loop and only waits, so many streams cost no threads."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[BaseModel | None] = asyncio.Queue()
    gone = threading.Event()

    def emit(event: BaseModel | None) -> None:
        if not loop.is_closed():
            loop.call_soon_threadsafe(queue.put_nowait, event)

    def work() -> None:
        try:
            _Turn(user_id, conversation_id, body, emit, gone, client).run()
        except Exception as exc:
            log.error("assistant turn failed: %s", type(exc).__name__)
            emit(ErrorEvent(code="unknown"))
        finally:
            emit(None)

    # The copied context carries the movable clock of tests.
    threading.Thread(target=contextvars.copy_context().run, args=(work,), name="orbit-assistant", daemon=True).start()
    try:
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), PING_S)
            except TimeoutError:
                yield ": still working\n\n"  # keeps proxies from closing a quiet connection
                continue
            if event is None:
                return
            yield f"data: {event.model_dump_json()}\n\n"
    finally:
        gone.set()


class _Turn:
    def __init__(self, user_id: uuid.UUID, conversation_id: uuid.UUID, body: MessageIn, emit: Emit, gone: threading.Event, client: str = ""):
        self.client = client
        self.user_id, self.conversation_id, self.body, self.emit, self.gone = user_id, conversation_id, body, emit, gone
        self.answer_id = uuid.uuid4()
        self.answered = False  # a row with `answer_id` exists
        self.proposed: dict[str, Action] = {}

    def run(self) -> None:
        with _answers.take(str(self.user_id)) as free:
            if free:
                self._run()
            else:
                self.emit(ErrorEvent(code="assistant_busy"))

    def _run(self) -> None:
        with engine.connect() as conn:
            taken = conn.scalar(select(func.pg_try_advisory_lock(lock_key(self.conversation_id))))
            conn.commit()
            if not taken:
                self.emit(ErrorEvent(code="assistant_busy"))
                return
            try:
                with Session(bind=conn, expire_on_commit=False) as db:
                    made_by(db, self.user_id, self.client)
                    self._answer(db)
            finally:
                conn.rollback()
                conn.scalar(select(func.pg_advisory_unlock(lock_key(self.conversation_id))))
                conn.commit()

    def _answer(self, db: Session) -> None:
        self.db = db
        self.user = db.get_one(User, self.user_id)
        ctx = Ctx(db, self.user)
        self.text: Lang = ctx.text
        rows = service.messages_of(db, self.conversation_id)
        self.seq = max((r.seq for r in rows), default=0)
        hidden = context.block(ctx, self.body.context, rows, self.conversation_id)
        rows.append(self._save("user", [hidden, {"type": "text", "text": self.body.text}]))
        conversation = db.get_one(Conversation, self.conversation_id)
        conversation.title = conversation.title or clip(squash(self.body.text), 60)
        conversation.updated_at = func.now()  # type: ignore[assignment]
        db.commit()
        try:
            provider = factory.provider_for(self.user)
            if provider is None:
                self._without_model()
            else:
                with provider:
                    # A model that cannot use tools leaves commands to the part of ORBIT that can.
                    if provider.supports_tools or not self._without_model(only_known=True):
                        self._with_model(provider, rows, auto=ctx.prefs.assistant.approvals == "auto_safe")
        except OrbitError as exc:  # an address that must not be contacted
            self._fail(exc.code)
            self._without_model(only_known=True)
        self.emit(DoneEvent(message_id=self.answer_id))

    # --- storing -----------------------------------------------------------------------------------

    def _save(self, role: str, content: list[Block]) -> Row:
        self.seq += 1
        first = role == "assistant" and not self.answered
        row = Row(
            id=self.answer_id if first else uuid.uuid4(), user_id=self.user_id, conversation_id=self.conversation_id, seq=self.seq,
            role=role, content=clean_json(content),
        )  # fmt: skip
        self.answered = self.answered or first
        self.db.add(row)
        self.db.commit()
        return row

    def _fail(self, code: str, said: str = "") -> None:
        """Store an answer that ends early together with the reason."""
        self._save("assistant", [*([{"type": "text", "text": said}] if said.strip() else []), {"type": "status", "code": code}])
        if code != "stopped":
            self.emit(ErrorEvent(code=code))

    # --- with a model ------------------------------------------------------------------------------

    def _with_model(self, provider: Provider, rows: list[Row], *, auto: bool) -> None:
        specs = [t.spec() for t in REGISTRY.values()]
        messages, documents = history.build(rows, provider.history_chars)
        for step in range(MAX_STEPS):
            said, calls = "", []
            end: base.Stop | base.Failure = base.Failure(base.BAD_RESPONSE)
            for event in provider.stream(SYSTEM, messages, specs):
                if self.gone.is_set():
                    self._fail("stopped", said)
                    return
                match event:
                    case base.TextDelta(text):
                        said += text
                        self.emit(TextEvent(delta=text))
                    case base.ToolStart(id_, name) if name in REGISTRY:
                        self._announce(id_, name, "running")
                    case base.ToolCall():
                        calls.append(event)
                    case base.Usage(sent, cached, output):
                        log.info("model %s/%s: %d tokens in (%d cached), %d out", provider.name, provider.model, sent, cached, output)
                    case base.Stop() | base.Failure():
                        end = event
            if isinstance(end, base.Failure):
                if end.code == base.TOO_LONG and not said and len(messages) > 1 and step == 0:
                    messages = messages[-1:]  # better an answer without the past than none
                    continue
                self._fail(end.code, said)
                if not said and step == 0:
                    self._without_model(only_known=True)
                return
            if end.reason in ("refused", "length"):
                kept = "" if end.reason == "refused" else base.text_of(end.content)
                self._fail(base.REFUSED if end.reason == "refused" else base.TOO_LONG, kept)
                return
            self._save("assistant", end.content or [{"type": "text", "text": said}])
            if end.reason == "end":
                return
            results = []
            for call in calls:
                block = self._run_tool(call, auto=auto and not documents)
                documents = documents or bool(block.get("documents"))
                results.append(block)
            if step == MAX_STEPS - 2:
                results[-1]["content"] += LAST_STEP_NOTE
            self._save("tool", results)
            messages += [{"role": "assistant", "content": end.content}, {"role": "tool", "content": results}]
        self._fail("ai_step_limit")

    def _announce(self, id_: str, name: str, state: str) -> None:
        self.emit(ToolEvent(id=id_, name=name, label=self.text.pick(*REGISTRY[name].label), state=state))  # type: ignore[arg-type]

    def _run_tool(self, call: base.ToolCall, *, auto: bool) -> Block:
        """Execute one call. Whatever goes wrong is reported back to the model, which can correct itself."""
        documents = False
        try:
            data = self._call(call, auto=auto)
            documents = bool(data.pop("documents", False))
        except ToolError as exc:
            data = exc.as_dict()
        except OrbitError as exc:
            data = {"error": exc.code, **{k: str(v) for k, v in exc.params.items()}}
        except ValidationError as exc:
            data = {"error": "invalid_arguments", "message": base.explain_errors(exc)}
        except Exception as exc:
            log.error("tool %s failed: %s", call.name, type(exc).__name__)
            data = {"error": "internal", "message": "The tool failed. Do not try the same call again."}
        if call.name in REGISTRY:
            self._announce(call.id, call.name, "done")
        content = json.dumps(data, ensure_ascii=False)
        if len(content) > RESULT_LIMIT:
            content = content[:RESULT_LIMIT] + "… (cut off; ask for less at a time)"
        block = {"type": "tool_result", "id": call.id, "name": call.name, "content": content, "error": "error" in data}
        return {**block, "documents": True} if documents else block

    def _call(self, call: base.ToolCall, *, auto: bool) -> dict[str, Any]:
        tool = REGISTRY.get(call.name)
        if tool is None:
            raise ToolError("unknown_tool", f"There is no tool called '{call.name}'.")
        if call.error:
            raise ToolError("invalid_json", "The arguments were not valid JSON. Write the call again.")
        args = tool.args.model_validate(call.args)
        if tool.read:
            with self.db.begin_nested():
                return tool.read(Ctx(self.db, self.user), args)
        same = f"{tool.name}:{json.dumps(call.args, sort_keys=True)}"
        action = self.proposed.get(same)
        if action is None:
            if len(self.proposed) >= MAX_ACTIONS:
                raise ToolError("too_many_changes", "Too many separate changes for one message. Combine them, or stop here.")
            action = self.proposed[same] = self._propose(tool.name, args, call.id, auto=auto)
        if action.status == "pending":
            return {"status": "awaiting_approval", "card": action.preview["title"]}
        return {"status": action.status, "result": action.result} if action.status == "applied" else {"error": action.error}

    def _propose(self, name: str, args: Any, call_id: str, *, auto: bool) -> Action:
        with self.db.begin_nested():
            action = service.propose(
                Ctx(self.db, self.user), REGISTRY[name], args,
                conversation_id=self.conversation_id, message_id=self.answer_id, call_id=call_id, auto=auto,
            )  # fmt: skip
        self.db.commit()
        self.emit(ActionEvent(action=service.action_out(action)))
        return action

    # --- without a model ---------------------------------------------------------------------------

    def _without_model(self, *, only_known: bool = False) -> bool:
        """Answer with the built-in commands. With `only_known` stay silent unless the request is understood."""
        ctx = Ctx(self.db, self.user)
        reply = builtin.respond(ctx, self.body.text, self.body.context, self.conversation_id)
        self.db.commit()
        if only_known and not reply.understood:
            return False
        calls = [(f"builtin_{uuid.uuid4().hex}", name, args) for name, args in reply.calls]
        content: list[Block] = [{"type": "text", "text": reply.text}] if reply.text else []
        written = [
            {"type": "tool_call", "id": id_, "name": name, "args": args.model_dump_json(exclude_none=True)} for id_, name, args in calls
        ]
        self._save("assistant", [*content, *written])
        if reply.text:
            self.emit(TextEvent(delta=reply.text))
        auto = ctx.prefs.assistant.approvals == "auto_safe" and reply.certain
        results = []
        for id_, name, args in calls:
            action = self._propose(name, args, id_, auto=auto)
            results.append({"type": "tool_result", "id": id_, "name": name, "content": json.dumps({"status": action.status})})
        if results:
            self._save("tool", results)
        return True


