"""Anthropic Messages API through the official SDK."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from typing import Any

import anthropic

from .base import (
    AUTH,
    BAD_RESPONSE,
    BILLING,
    CONNECT_TIMEOUT_S,
    MODEL_NOT_FOUND,
    OUTPUT_LIMIT,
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
)

DEFAULT_MODEL = "claude-opus-5-6"
OFFICIAL_URL = "https://api.anthropic.com"
EFFORT = "medium"
# After a false alarm of a safety filter (a course on security, a biology syllabus) the service lets another model
# answer the same request instead of refusing it.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_RESUMES = 3
PLAIN_OUTPUT_LIMIT = 8_000  # accepted by models that are too old for the rest of the request as well

_BY_TYPE = {
    "authentication_error": AUTH,
    "permission_error": AUTH,
    "billing_error": BILLING,
    "not_found_error": MODEL_NOT_FOUND,
    "request_too_large": TOO_LONG,
    "rate_limit_error": RATE_LIMITED,
    "overloaded_error": UNAVAILABLE,
    "api_error": UNAVAILABLE,
    "timeout_error": UNAVAILABLE,
}
_BY_STATUS = {401: AUTH, 403: AUTH, 402: BILLING, 404: MODEL_NOT_FOUND, 413: TOO_LONG, 429: RATE_LIMITED}


@dataclass(frozen=True, slots=True)
class _Features:
    """Optional parts of a request. Older models and compatible servers turn some of them down with a plain 400."""

    extras: bool  # known to the vendor's own endpoint only: refusal fallback and eager tool input
    replay: bool  # thinking from earlier responses
    reasoning: bool  # adaptive thinking with an explicit effort


# What an endpoint turned out to support, so that the next request is right at the first attempt.
_supported: dict[tuple[str, str], _Features] = {}


class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(self, api_key: str, model: str = "", base_url: str = ""):
        self.model = model or DEFAULT_MODEL
        self._url = base_url or OFFICIAL_URL
        self._official = self._url == OFFICIAL_URL
        # Compatible gateways often know only the classic header and version.
        compatible = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
        timeout = anthropic.Timeout(READ_TIMEOUT_S, connect=CONNECT_TIMEOUT_S)
        self._client = anthropic.Anthropic(
            api_key=api_key or "none",
            base_url=self._url,
            timeout=timeout,
            default_headers=None if self._official else compatible,
            # A redirect could lead from a checked address to an unchecked one.
            http_client=anthropic.DefaultHttpxClient(timeout=timeout, follow_redirects=False),
            open_telemetry=False,
        )

    def close(self) -> None:
        self._client.close()

    # --- streaming ---------------------------------------------------------------------------------

    def stream(self, system: str, messages: Sequence[Message], tools: Sequence[ToolSpec]) -> Iterator[Event]:
        failure = Failure(BAD_RESPONSE)
        garbled = False
        for features in self._attempts(messages):
            shown = False
            try:
                for event in self._respond(system, messages, tools, features):
                    shown = shown or isinstance(event, TextDelta)
                    yield event
                if not garbled:
                    self._remember(features, messages)
                return
            except anthropic.BadRequestError as exc:
                failure = Failure(BAD_RESPONSE, exc.api_message or "")
            except anthropic.APIError as exc:
                yield _failure(exc)
                return
            except ValueError:  # tool arguments that the SDK could not read at all
                garbled = True
            if shown:
                break  # a second attempt would repeat what is on the screen already
        yield failure

    def _attempts(self, messages: Sequence[Message]) -> Iterator[_Features]:
        first = _supported.get((self._url, self.model)) or _Features(self._official, True, True)
        yield first
        if first.extras or _has_raw(messages):
            yield replace(first, extras=False, replay=False)
        if first.reasoning:
            yield _Features(False, False, False)

    def _remember(self, worked: _Features, messages: Sequence[Message]) -> None:
        # Without earlier thinking in the request, `replay` was not what made the difference.
        if not worked.reasoning or not _has_raw(messages):
            _supported[self._url, self.model] = replace(worked, replay=True)

    def _respond(
        self, system: str, messages: Sequence[Message], tools: Sequence[ToolSpec], features: _Features
    ) -> Iterator[Event]:
        transcript = _Transcript(self.model, system, tools, features)
        for message in messages:
            transcript.add(message)
        content: list[Block] = []
        final = None
        for _ in range(1 + MAX_RESUMES):
            arguments: dict[int, str] = {}
            with self._open(system, transcript.cached(), tools, features) as stream:
                for event in stream:
                    if event.type == "content_block_delta" and event.delta.type == "input_json_delta":
                        arguments[event.index] = arguments.get(event.index, "") + event.delta.partial_json
                    yield _event(event)
                final = _final(stream)
            if final is None or final.stop_reason is None:
                # Not an event stream at all, or one that was cut off.
                yield Failure(BAD_RESPONSE if final is None else UNAVAILABLE)
                return
            yield _usage(final.usage)
            content += transcript.record(final.content, arguments, calls=final.stop_reason == "tool_use")
            if final.stop_reason != "pause_turn":
                break
        yield from _finish(final.stop_reason if final else "", content)

    def _open(self, system: str, messages: list[dict[str, Any]], tools: Sequence[ToolSpec], features: _Features):
        params: dict[str, Any] = {
            "model": self.model,
            "max_tokens": OUTPUT_LIMIT if features.reasoning else PLAIN_OUTPUT_LIMIT,
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "messages": messages,
        }
        if tools:
            params["tools"] = [_tool(t, eager=features.extras) for t in sorted(tools, key=lambda t: t.name)]
        if features.reasoning:
            params |= {"thinking": {"type": "adaptive"}, "output_config": {"effort": EFFORT}}
        if features.extras:
            return self._client.beta.messages.stream(**params, betas=[FALLBACK_BETA], fallbacks="default")
        return self._client.messages.stream(**params)

    # --- extraction --------------------------------------------------------------------------------

    def extract(self, system: str, text: str, schema: type[Schema]) -> Schema:
        known = _supported.get((self._url, self.model))
        if known is None or known.reasoning:
            try:
                for _ in range(2):  # output that misses the schema is discarded; asking again usually helps
                    if (result := self._structured(system, text, schema)) is not None:
                        return result
            except anthropic.BadRequestError:
                pass  # this model, server or schema has no structured outputs
            except anthropic.APIError as exc:
                failure = _failure(exc)
                raise ProviderError(failure.code, failure.detail) from exc
        return super().extract(system, text, schema)

    def _structured(self, system: str, text: str, schema: type[Schema]) -> Schema | None:
        shape = {"type": "json_schema", "schema": anthropic.transform_schema(schema)}
        with self._client.messages.stream(
            model=self.model,
            max_tokens=OUTPUT_LIMIT,
            system=extraction_prompt(system),
            messages=[{"role": "user", "content": document(text)}],
            thinking={"type": "adaptive"},
            output_config={"effort": EFFORT, "format": shape},  # type: ignore[typeddict-item]
        ) as stream:
            for _ in stream:
                pass
            final = _final(stream)
        if final is None:
            raise ProviderError(BAD_RESPONSE)
        if final.stop_reason == "refusal":
            raise ProviderError(REFUSED)
        if final.stop_reason in ("max_tokens", "model_context_window_exceeded"):
            raise ProviderError(TOO_LONG)
        answers = [b.text for b in final.content if b.type == "text"]
        if final.stop_reason != "end_turn" or not answers:
            return None
        try:
            return schema.model_validate_json(answers[-1])
        except ValueError:
            return None

    def models(self) -> list[str]:
        try:
            return [m.id for m in self._client.with_options(timeout=CONNECT_TIMEOUT_S, max_retries=0).models.list(limit=100)]
        except anthropic.APIError:
            return []


# --- translation -----------------------------------------------------------------------------------


class _Transcript:
    """The conversation in the API's shape, with a running fingerprint of everything before the next block.

    Thinking belongs to the conversation that produced it: once the instructions, the tools or an earlier message are
    different, the API rejects it. So each stored thinking block carries the fingerprint of what preceded it and is
    sent back only while that still matches. Trimmed histories and new versions of ORBIT need no special care then.
    """

    def __init__(self, model: str, system: str, tools: Sequence[ToolSpec], features: _Features):
        self._model = model
        self._features = features
        self._messages: list[dict[str, Any]] = []
        self._hash = hashlib.sha256(system.encode())
        for t in sorted(tools, key=lambda t: t.name):
            self._feed("tool", [t.name, t.description, t.schema])

    def _feed(self, role: str, value: Any) -> None:
        self._hash.update(f"\n{role}:{json.dumps(value, ensure_ascii=False, sort_keys=True)}".encode())

    def _fingerprint(self) -> str:
        return self._hash.hexdigest()[:20]

    def add(self, message: Message) -> None:
        role = "assistant" if message["role"] == "assistant" else "user"
        blocks: list[dict[str, Any]] = []
        for b in message["content"]:
            if b["type"] == "raw":
                if self._usable(b):
                    blocks.append(b["block"])
            elif b["type"] != "text" or b["text"].strip():
                block = _to_api(b)
                self._feed(role, block)
                blocks.append(block)
        if blocks:
            self._messages.append({"role": role, "content": blocks})

    def _usable(self, b: Block) -> bool:
        if not self._features.replay or (b.get("provider"), b.get("model")) != (AnthropicProvider.name, self._model):
            return False
        if b["block"]["type"] == "fallback":
            return self._features.extras
        return b.get("before") == self._fingerprint()

    def cached(self) -> list[dict[str, Any]]:
        """All messages, with the end marked as the point up to which the next request can reuse this one."""
        *earlier, last = self._messages
        *blocks, tail = last["content"]
        if tail["type"] not in ("text", "tool_result"):
            return self._messages
        return [*earlier, {**last, "content": [*blocks, {**tail, "cache_control": {"type": "ephemeral"}}]}]

    def record(self, content: Sequence[Any], arguments: dict[int, str], *, calls: bool) -> list[Block]:
        """Take over a response and return it as neutral blocks. `calls` is false when its tool calls must not run."""
        self._messages.append({"role": "assistant", "content": [b.to_dict() for b in content]})
        # What a declined model had begun, apart from its text, is not part of the conversation.
        handover = max((i for i, b in enumerate(content) if b.type == "fallback"), default=-1)
        origin = {"type": "raw", "provider": AnthropicProvider.name, "model": self._model}
        out: list[Block] = []
        for i, b in enumerate(content):
            if b.type == "fallback" or (b.type in ("thinking", "redacted_thinking") and i > handover):
                out.append({**origin, "before": self._fingerprint(), "block": b.to_dict()})
            elif b.type == "text":
                self._feed("assistant", {"type": "text", "text": b.text})
                if b.text.strip():
                    out.append({"type": "text", "text": b.text})
            elif b.type == "tool_use" and calls and i > handover:
                call = _tool_call(b, arguments.get(i, ""))
                self._feed("assistant", _to_api(call))
                out.append(call)
        return out


def _tool_call(b: Any, written: str) -> Block:
    """The SDK repairs broken JSON silently, which may cut a text short, so the original is checked here."""
    call = {"type": "tool_call", "id": b.id, "name": b.name, "args": written or "{}"}
    try:
        valid = isinstance(json.loads(call["args"]), dict)
    except ValueError:
        valid = False
    return call if valid else {**call, "args": "{}", "invalid": True}


def _to_api(b: Block) -> dict[str, Any]:
    match b["type"]:
        case "tool_call":
            return {"type": "tool_use", "id": b["id"], "name": b["name"], "input": json.loads(b["args"])}
        case "tool_result":
            result = {"type": "tool_result", "tool_use_id": b["id"], "content": b["content"]}
            return {**result, "is_error": True} if b.get("error") else result
        case _:
            return {"type": "text", "text": b["text"]}


def _tool(t: ToolSpec, *, eager: bool) -> dict[str, Any]:
    tool = {"name": t.name, "description": t.description, "input_schema": t.schema}
    # Long arguments (a whole roadmap) then arrive as they are written instead of after a silent pause.
    return {**tool, "eager_input_streaming": True} if eager else tool


def _has_raw(messages: Sequence[Message]) -> bool:
    return any(b["type"] == "raw" for m in messages for b in m["content"])


def _final(stream: Any) -> Any | None:
    """The complete message; None when the answer contained no message at all, e.g. a web page from a wrong address."""
    try:
        return stream.current_message_snapshot
    except AssertionError:
        return None


def _event(event: Any) -> Event:
    if event.type == "text":
        return TextDelta(event.text)
    if event.type == "content_block_start" and event.content_block.type == "tool_use":
        return ToolStart(event.content_block.id, event.content_block.name)
    return Alive()


def _usage(usage: Any) -> Usage:
    cached = usage.cache_read_input_tokens or 0
    sent = usage.input_tokens + cached + (usage.cache_creation_input_tokens or 0)
    return Usage(input=sent, cached=cached, output=usage.output_tokens)


def _finish(reason: str, content: list[Block]) -> Iterator[Event]:
    if reason == "tool_use":
        for b in content:
            if b["type"] == "tool_call":
                yield ToolCall(b["id"], b["name"], json.loads(b["args"]), "invalid_json" if b.get("invalid") else "")
        yield Stop("tools", content)
    elif reason in ("end_turn", "stop_sequence"):
        yield Stop("end", content)
    elif reason in ("max_tokens", "model_context_window_exceeded"):
        yield Stop("length", content)
    elif reason == "refusal":
        yield Stop("refused")
    else:
        yield Failure(BAD_RESPONSE)


def _failure(exc: anthropic.APIError) -> Failure:
    if isinstance(exc, anthropic.APIStatusError):
        detail = exc.api_message or ""
        if exc.error_code == "enforced_spend_limit_reached":
            return Failure(BILLING, detail)
        # Errors in the middle of a stream arrive with status 200, so the type comes first.
        code = _BY_TYPE.get(exc.type or "") or _BY_STATUS.get(exc.status_code)
        return Failure(code or (UNAVAILABLE if exc.status_code >= 500 or exc.status_code < 400 else BAD_RESPONSE), detail)
    if isinstance(exc, anthropic.APIConnectionError):
        return Failure(UNAVAILABLE)
    return Failure(BAD_RESPONSE)
