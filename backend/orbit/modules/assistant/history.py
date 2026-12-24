"""Turns stored messages into what is sent to a model: valid, limited in size, and growing only at the end.

The cut is a function of the stored messages alone. It moves in big steps, and only when the limit is reached, so that
between two cuts every request begins with the previous one and prompt caches keep working.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from .models import Message as Row
from .providers.base import REFUSED, Message

RECENT = 2  # turns whose tool results survive a cut
OMITTED = '{"note": "Result left out to save space. Look it up again if it is needed."}'
INTERRUPTED = '{"error": "interrupted", "message": "This did not run."}'

Turn = list[Message]


def turns(rows: Sequence[Row]) -> list[list[Row]]:
    """A turn is a user message with everything that answered it."""
    out: list[list[Row]] = []
    for row in rows:
        if row.role == "user" or not out:
            out.append([])
        out[-1].append(row)
    return out


def ending(turn: Sequence[Row]) -> str | None:
    """Why an answer is incomplete, if it is."""
    codes = [b["code"] for row in turn for b in row.content if b["type"] == "status"]
    return codes[-1] if codes else None


def build(rows: Sequence[Row], limit: int) -> tuple[list[Message], bool]:
    """The messages to send, and whether they contain text of documents."""
    # A refused request would be refused again as part of the history.
    whole = [_valid(t) for t in turns(rows) if ending(t) != REFUSED]
    lean = [[_without_results(m) for m in t] for t in whole]
    sizes = [(_size(a), _size(b)) for a, b in zip(lean, whole, strict=True)]
    start = lean_until = 0

    def window(end: int) -> int:
        return sum(sizes[i][i >= lean_until] for i in range(start, end))

    for i in range(len(whole)):
        if window(i + 1) > limit:
            lean_until = max(lean_until, i + 1 - RECENT)
            while start < i and window(i + 1) > limit // 2:
                start += 1
    messages = [m for i in range(start, len(whole)) for m in (lean[i] if i < lean_until else whole[i])]
    documents = any(b.get("documents") and b["content"] != OMITTED for m in messages for b in m["content"])
    return messages, documents


def _valid(turn: Sequence[Row]) -> Turn:
    """Every call is followed by its result, whatever interrupted the turn; bookkeeping is left out."""
    out: Turn = []
    waiting: list[dict[str, Any]] = []
    for row in turn:
        content = [b for b in row.content if b["type"] != "status"]
        if waiting:
            results = {b["id"]: b for b in content} if row.role == "tool" else {}
            out.append({"role": "tool", "content": [results.get(c["id"]) or _interrupted(c) for c in waiting]})
            waiting = []
        if row.role != "tool" and content:
            out.append({"role": row.role, "content": content})  # type: ignore[typeddict-item]
            waiting = [b for b in content if b["type"] == "tool_call"]
    if waiting:
        out.append({"role": "tool", "content": [_interrupted(c) for c in waiting]})
    return out


def _interrupted(call: dict[str, Any]) -> dict[str, Any]:
    return {"type": "tool_result", "id": call["id"], "name": call["name"], "content": INTERRUPTED, "error": True}


def _without_results(message: Message) -> Message:
    if message["role"] != "tool":
        return message
    return {**message, "content": [{**b, "content": OMITTED} if len(b["content"]) > 400 else b for b in message["content"]]}


def _size(turn: Turn) -> int:
    return sum(len(json.dumps(m["content"], ensure_ascii=False)) for m in turn)
