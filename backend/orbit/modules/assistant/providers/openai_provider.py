"""Any server with the OpenAI chat-completions interface: hosted services, gateways and local models.

Implementations differ in details, so everything beyond the common core is optional here: fields may be missing, tool
calls may arrive in unusual pieces, and a server or model that turns tools down is asked again without them.
"""

from __future__ import annotations

import base64
import hashlib
import json
import time
import uuid
from collections.abc import Iterator, Sequence
from contextlib import closing
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from .base import (
    AUTH,
    BAD_RESPONSE,
    BILLING,
    CONNECT_TIMEOUT_S,
    MODEL_NOT_FOUND,
    RATE_LIMITED,
    READ_TIMEOUT_S,
    REFUSED,
    TOO_LONG,
    UNAVAILABLE,
    Alive,
    Block,
    Event,
    Failure,
    Message,
    Provider,
    ProviderError,
    Schema,
    Stop,
    TextDelta,
    ToolCall,
    ToolSpec,
    ToolStart,
    Usage,
    document,
    extraction_prompt,
    json_schema,
    parse_reply,
    text_of,
)

OFFICIAL_URL = "https://api.openai.com/v1"
RETRY_DELAYS_S = (1.0, 3.0)
MAX_DELAY_S = 10.0
_RETRIED = (408, 409, 429, 500, 502, 503, 504, 529)
# Answers to a request with an unsupported part: rejected input, unknown route, or a crash on the server's side.
_UNSUPPORTED = (400, 404, 422, 500, 501)
# Problems that sending less would not solve.
_FINAL = (AUTH, BILLING, RATE_LIMITED, REFUSED, TOO_LONG)
_BY_STATUS = {401: AUTH, 403: AUTH, 402: BILLING, 404: MODEL_NOT_FOUND, 413: TOO_LONG, 429: RATE_LIMITED}
_BY_CODE = {
    "invalid_api_key": AUTH,
    "insufficient_quota": BILLING,
    "billing_hard_limit_reached": BILLING,
    "model_not_found": MODEL_NOT_FOUND,
    "context_length_exceeded": TOO_LONG,
    "rate_limit_exceeded": RATE_LIMITED,
    "content_filter": REFUSED,
    "content_policy_violation": REFUSED,
}
# Reasoning that some servers want back with the results of the tool calls it led to.
_REASONING = ("reasoning_content", "reasoning_details")

# Models that turned down tools, with the moment to ask again: a server may have been updated or was just unwell.
_without_tools: dict[tuple[str, str], float] = {}
FORGET_AFTER_S = 3600

NO_TOOLS_NOTE = (
    "\n\nIn this session no tools are available: you cannot look anything up beyond the context given to you and cannot "
    "change anything. Say so briefly when it matters."
)


class _Refusal(Exception):
    """The server answered with an error status."""

    def __init__(self, status: int, code: str, detail: str):
        super().__init__(code)
        self.status, self.code, self.detail = status, code, detail


class OpenAIProvider(Provider):
    name = "openai"
    history_chars = 60_000

    def __init__(self, model: str, api_key: str = "", base_url: str = ""):
        self.model = model
        self._url = _with_version(base_url or OFFICIAL_URL)
        self._http = httpx.Client(
            timeout=httpx.Timeout(READ_TIMEOUT_S, connect=CONNECT_TIMEOUT_S),
            headers={"Authorization": f"Bearer {api_key}"} if api_key else {},
            # A redirect could lead from a checked address to an unchecked one.
            follow_redirects=False,
        )

    def close(self) -> None:
        self._http.close()

    @property
    def supports_tools(self) -> bool:
        return time.monotonic() >= _without_tools.get((self._url, self.model), 0)

    # --- streaming ---------------------------------------------------------------------------------

    def stream(self, system: str, messages: Sequence[Message], tools: Sequence[ToolSpec]) -> Iterator[Event]:
        first: _Refusal | None = None
        for with_tools in (True, False):
            if with_tools and not (tools and self.supports_tools):
                continue
            body = self._body(system, messages, tools if with_tools else (), limited=bool(tools) and not with_tools)
            try:
                yield from self._respond(body)
                if first is not None:
                    _without_tools[self._url, self.model] = time.monotonic() + FORGET_AFTER_S
                return
            except _Refusal as exc:
                first = first or exc
                if exc.status not in _UNSUPPORTED or exc.code in _FINAL:
                    break
            except httpx.HTTPError:
                yield Failure(UNAVAILABLE)
                return
        yield Failure(first.code, first.detail) if first else Failure(BAD_RESPONSE)

    def _body(
        self, system: str, messages: Sequence[Message], tools: Sequence[ToolSpec], *, limited: bool = False
    ) -> dict[str, Any]:
        rows = [{"role": "system", "content": system + (NO_TOOLS_NOTE if limited else "")}]
        latest = max((i for i, m in enumerate(messages) if m["role"] == "user"), default=0)
        for i, message in enumerate(messages):
            for row in self._rows(message, plain=not tools, current=i > latest):
                if row["role"] == rows[-1]["role"] == "user":  # many local models insist on alternating roles
                    row = {**row, "content": f"{rows.pop()['content']}\n\n{row['content']}"}
                rows.append(row)
        body: dict[str, Any] = {"model": self.model, "messages": rows, "stream": True}
        if tools:
            body["tools"] = [
                {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.schema}}
                for t in sorted(tools, key=lambda t: t.name)
            ]
        return body

    def _rows(self, message: Message, *, plain: bool, current: bool) -> list[dict[str, Any]]:
        content = message["content"]
        if message["role"] == "tool":
            if plain:
                return []
            return [
                {"role": "tool", "tool_call_id": _call_id(b["id"]), "content": b["content"]}
                for b in content
                if b["type"] == "tool_result"
            ]
        row: dict[str, Any] = {"role": message["role"], "content": text_of(content)}
        if message["role"] == "assistant" and not plain:
            mine = [b for b in content if b["type"] == "raw" and (b["provider"], b["model"]) == (self.name, self.model)]
            extras = {k: v for b in mine for k, v in b.get("calls", {}).items()}
            calls = [
                {
                    **extras.get(b["id"], {}),
                    "id": _call_id(b["id"]),
                    "type": "function",
                    "function": {"name": b["name"], "arguments": b["args"]},
                }
                for b in content
                if b["type"] == "tool_call"
            ]
            if calls:
                row["tool_calls"] = calls
                row["content"] = row["content"] or None
                if current:
                    row |= {k: v for b in mine for k, v in b.get("message", {}).items()}
        return [row] if row["content"] or row.get("tool_calls") else []

    def _respond(self, body: dict[str, Any]) -> Iterator[Event]:
        answer = _Answer()
        with closing(self._post(body)) as response:
            for chunk in _chunks(response):
                if error := chunk.get("error"):
                    code, detail = _explain(error, 0)
                    if not answer.seen:
                        raise _Refusal(400, code, detail)
                    yield Failure(code, detail)
                    return
                yield from answer.add(chunk)
        yield from answer.finish(self.name, self.model)

    def _post(self, body: dict[str, Any]) -> httpx.Response:
        """Open a response, waiting a little when the server is busy. Raises `_Refusal` for error statuses."""
        for delay in (*RETRY_DELAYS_S, None):
            request = self._http.build_request("POST", f"{self._url}/chat/completions", json=body)
            try:
                response = self._http.send(request, stream=True)
            except (httpx.RemoteProtocolError, httpx.ReadError, httpx.WriteError):
                if delay is None:
                    raise
                continue  # an idle connection that the server had closed meanwhile
            if response.is_success:
                return response
            refusal = _refusal(response)
            busy = response.status_code in _RETRIED and refusal.code in (RATE_LIMITED, UNAVAILABLE)
            if delay is None or not busy:
                raise refusal
            time.sleep(min(_retry_after(response) or delay, MAX_DELAY_S))
        raise AssertionError("unreachable")

    # --- extraction --------------------------------------------------------------------------------

    def extract(self, system: str, text: str, schema: type[Schema]) -> Schema:
        shape = {"name": schema.__name__[:60], "schema": json_schema(schema)}
        question: Message = {"role": "user", "content": [{"type": "text", "text": document(text)}]}
        body = self._body(extraction_prompt(system, schema), [question], ())
        for wanted in ({"type": "json_schema", "json_schema": shape}, {"type": "json_object"}):
            try:
                return parse_reply(self._text({**body, "response_format": wanted}), schema)
            except _Refusal as exc:
                if exc.status not in _UNSUPPORTED or exc.code in _FINAL:
                    raise ProviderError(exc.code, exc.detail) from exc
            except httpx.HTTPError as exc:
                raise ProviderError(UNAVAILABLE) from exc
            except (ValueError, ValidationError):
                break  # the server understood the format, the model did not manage: explain it in words
        return super().extract(system, text, schema)

    def _text(self, body: dict[str, Any]) -> str:
        reply = ""
        for event in self._respond(body):
            if isinstance(event, TextDelta):
                reply += event.text
            elif isinstance(event, Failure):
                raise ProviderError(event.code, event.detail)
            elif isinstance(event, Stop) and event.reason != "end":
                raise ProviderError(REFUSED if event.reason == "refused" else TOO_LONG)
        return reply

    def models(self) -> list[str]:
        try:
            response = self._http.get(f"{self._url}/models", timeout=CONNECT_TIMEOUT_S)
            rows = response.json().get("data") if response.is_success else []
            return sorted(str(m["id"]) for m in rows or [] if isinstance(m, dict) and m.get("id"))
        except (httpx.HTTPError, ValueError, AttributeError):
            return []


# --- requests --------------------------------------------------------------------------------------


def _with_version(url: str) -> str:
    """People enter `http://localhost:11434`; the interface lives under /v1 there."""
    return url if urlsplit(url).path.strip("/") else f"{url}/v1"


def _call_id(original: str) -> str:
    """Nine letters and digits: the strictest server accepts nothing else, and calls may come from another provider."""
    digest = base64.b32encode(hashlib.sha256(original.encode()).digest()).decode()
    return digest[:9].lower()


def _retry_after(response: httpx.Response) -> float | None:
    try:
        return max(0.0, float(response.headers.get("retry-after", "")))
    except ValueError:
        return None


def _refusal(response: httpx.Response) -> _Refusal:
    status = response.status_code
    try:
        response.read()
        body = response.json()
    except (httpx.HTTPError, ValueError):
        body = {}
    finally:
        response.close()
    if isinstance(body, list):
        body = body[0] if body else {}
    code, detail = _explain(body.get("error", body) if isinstance(body, dict) else {}, status)
    return _Refusal(status, code, detail)


def _explain(error: Any, status: int) -> tuple[str, str]:
    """Neutral code and the server's own words. `error` is an object in some implementations, a string in others."""
    if not isinstance(error, dict):
        error = {"message": str(error or "")}
    detail = str(error.get("message") or error.get("detail") or "")[:300]
    for key in ("code", "type"):
        value = error.get(key)
        if isinstance(value, str) and value in _BY_CODE:
            return _BY_CODE[value], detail
        if isinstance(value, int) and value >= 400:
            status = status or value
    if status in _BY_STATUS:
        return _BY_STATUS[status], detail
    return (BAD_RESPONSE if 400 <= status < 500 and status not in (408, 409) else UNAVAILABLE), detail


# --- responses -------------------------------------------------------------------------------------


def _chunks(response: httpx.Response) -> Iterator[dict[str, Any]]:
    """Parsed pieces of the answer. A server that ignores `stream` sends everything as one piece."""
    if "application/json" in response.headers.get("content-type", ""):
        response.read()
        try:
            body = response.json()
        except ValueError:
            return
        if isinstance(body, dict):
            yield body
        return
    for line in response.iter_lines():
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            return
        try:
            chunk = json.loads(data)
        except ValueError:
            continue
        if isinstance(chunk, dict):
            yield chunk


@dataclass(slots=True)
class _Call:
    # Some servers call every call "call_0", so within ORBIT each gets an id of its own.
    id: str = field(default_factory=lambda: f"call_{uuid.uuid4().hex}")
    theirs: str = ""
    name: str = ""
    args: str = ""
    extra: dict[str, Any] = field(default_factory=dict)
    announced: bool = False


class _Answer:
    """Puts one response together from its pieces."""

    def __init__(self) -> None:
        self._text: list[str] = []
        self._calls: list[_Call] = []
        self._by_index: dict[int, _Call] = {}
        self._reasoning: dict[str, Any] = {}
        self._finish: str | None = None
        self.seen = False
        self._filter = _ThinkFilter()

    def add(self, chunk: dict[str, Any]) -> Iterator[Event]:
        if isinstance(usage := chunk.get("usage"), dict):
            details = usage.get("prompt_tokens_details") or {}
            yield Usage(
                input=int(usage.get("prompt_tokens") or 0),
                cached=int(details.get("cached_tokens") or 0),
                output=int(usage.get("completion_tokens") or 0),
            )
        for choice in chunk.get("choices") or []:
            if not isinstance(choice, dict) or choice.get("index"):
                continue
            self.seen = True
            self._finish = choice.get("finish_reason") or self._finish
            delta = choice.get("delta") or choice.get("message") or {}
            self._collect_reasoning(delta)
            if text := self._filter.push(_plain_text(delta.get("content"))):
                self._text.append(text)
                yield TextDelta(text)
            for call in _listed_calls(delta):
                yield from self._merge(call)
            yield Alive()

    def _collect_reasoning(self, delta: dict[str, Any]) -> None:
        for key in _REASONING:
            if value := delta.get(key):
                known = self._reasoning.get(key)
                self._reasoning[key] = value if known is None else known + value

    def _merge(self, piece: dict[str, Any]) -> Iterator[Event]:
        index, id_ = piece.get("index"), str(piece.get("id") or "")
        function = piece.get("function") if isinstance(piece.get("function"), dict) else piece
        name, args = str(function.get("name") or ""), function.get("arguments")
        call = self._by_index.get(index) if isinstance(index, int) else (self._calls[-1] if self._calls else None)
        # Some servers number every call 0 or not at all; a new id, or a name after a complete call, starts another one.
        fresh = call is not None and ((id_ and call.theirs and id_ != call.theirs) or (not id_ and name and call.name and _complete(call.args)))
        if call is None or fresh:
            call = _Call()
            self._calls.append(call)
            if isinstance(index, int):
                self._by_index[index] = call
        call.theirs = call.theirs or id_
        call.name = call.name or name
        if isinstance(args, str):
            call.args += args
        elif isinstance(args, dict):
            call.args = json.dumps(args, ensure_ascii=False)
        call.extra |= {k: v for k, v in piece.items() if k not in ("index", "id", "type", "function", "name", "arguments")}
        if call.name and not call.announced:
            call.announced = True
            yield ToolStart(call.id, call.name)

    def finish(self, provider: str, model: str) -> Iterator[Event]:
        if (rest := self._filter.flush()).strip():
            self._text.append(rest)
            yield TextDelta(rest)
        text, calls = "".join(self._text), [c for c in self._calls if c.name]
        content: list[Block] = [{"type": "text", "text": text}] if text.strip() else []
        if self._finish == "content_filter":
            yield Stop("refused")
        elif self._finish == "length":
            yield Stop("length", content)
        elif calls:
            extras = {c.id: c.extra for c in calls if c.extra}
            if extras or self._reasoning:
                content.append({"type": "raw", "provider": provider, "model": model, "calls": extras, "message": self._reasoning})
            for c in calls:
                args = _arguments(c.args)
                content.append({"type": "tool_call", "id": c.id, "name": c.name, "args": c.args if args else "{}"})
                yield ToolCall(c.id, c.name, args or {}, "" if args is not None else "invalid_json")
            yield Stop("tools", content)
        elif content:
            yield Stop("end", content)
        else:
            # A stream that breaks off or an answer in some other format.
            yield Failure(BAD_RESPONSE if self.seen else UNAVAILABLE)


def _plain_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(str(p.get("text") or "") for p in content if isinstance(p, dict) and p.get("type") in (None, "text"))
    return ""


def _listed_calls(delta: dict[str, Any]) -> list[dict[str, Any]]:
    calls = [c for c in delta.get("tool_calls") or [] if isinstance(c, dict)]
    if not calls and isinstance(old := delta.get("function_call"), dict):
        return [{"index": 0, "function": old}]
    return calls


def _complete(args: str) -> bool:
    return _arguments(args) is not None and args.strip() != ""


def _arguments(args: str) -> dict[str, Any] | None:
    try:
        value = json.loads(args) if args.strip() else {}
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


class _ThinkFilter:
    """Local reasoning models write their thoughts into the answer, between <think> tags at its beginning."""

    _OPEN, _CLOSE = "<think>", "</think>"

    def __init__(self) -> None:
        self._state = "start"  # start|thinking|text
        self._held = ""

    def push(self, text: str) -> str:
        if self._state == "text" or not text:
            return text
        self._held += text
        if self._state == "start":
            head = self._held.lstrip()
            if head.startswith(self._OPEN):
                self._state = "thinking"
            elif not self._OPEN.startswith(head):
                self._state = "text"
                return self._take()
        if self._state == "thinking" and self._CLOSE in self._held:
            self._state, self._held = "text", self._held.split(self._CLOSE, 1)[1].lstrip()
            return self._take()
        return ""

    def _take(self) -> str:
        text, self._held = self._held, ""
        return text

    def flush(self) -> str:
        """Whatever was held back when the answer ends. Unfinished thoughts are not an answer."""
        return self._take() if self._state == "start" else ""
