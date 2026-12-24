"""Small local servers that speak the streaming protocols of language model services, for the assistant's tests."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from orbit.core.config import settings
from orbit.modules.assistant.providers import anthropic_provider, openai_provider

Reply = Any  # list of frames, (status, body), or a function of the request that returns one of them


class FakeServer:
    """Answers requests with a script and remembers what was asked."""

    def __init__(self) -> None:
        self.script: list[Reply] = []
        self.requests: list[dict[str, Any]] = []
        self.headers: list[dict[str, str]] = []
        self.paths: list[str] = []
        self.pause: float = 0
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                fake.paths.append(self.path)
                self._json(200, {"data": [{"id": "model-b", "type": "model"}, {"id": "model-a", "type": "model"}], "has_more": False})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.requests.append(body)
                fake.headers.append({k.lower(): v for k, v in self.headers.items()})
                fake.paths.append(self.path)
                reply = fake.script.pop(0) if fake.script else (500, {"error": {"message": "nothing left in the script"}})
                if callable(reply):
                    reply = reply(body)
                if isinstance(reply, tuple):
                    self._json(*reply)
                else:
                    self._stream(reply)

            def _json(self, status: int, body: Any, headers: dict[str, str] | None = None) -> None:
                raw = body.encode() if isinstance(body, str) else json.dumps(body).encode()
                self.send_response(status)
                kind = "text/html" if isinstance(body, str) else "application/json"
                for name, value in {"Content-Type": kind, "Content-Length": str(len(raw)), **(headers or {})}.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(raw)

            def _stream(self, frames: list[str]) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                try:
                    for frame in frames:
                        self.wfile.write(frame.encode())
                        self.wfile.flush()
                        time.sleep(fake.pause)
                except OSError:
                    fake.paths.append("disconnected")

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def reply(self, *replies: Reply) -> None:
        self.script += replies

    def last_user_text(self) -> str:
        """Text of the newest user message, whichever protocol it was sent in."""
        content = [m for m in self.requests[-1]["messages"] if m["role"] == "user"][-1]["content"]
        return content if isinstance(content, str) else "\n".join(b.get("text", "") for b in content)


# --- Anthropic Messages API ------------------------------------------------------------------------


def frame(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps({'type': event, **data}, ensure_ascii=False)}\n\n"


def text(value: str) -> dict[str, Any]:
    return {"type": "text", "text": value}


def thinking(signature: str = "sig") -> dict[str, Any]:
    return {"type": "thinking", "thinking": "", "signature": signature}


def tool_use(name: str, args: dict[str, Any] | str, id_: str = "toolu_1") -> dict[str, Any]:
    return {"type": "tool_use", "id": id_, "name": name, "input": args}


def _pieces(value: str, size: int = 7) -> Iterator[str]:
    for i in range(0, len(value), size):
        yield value[i : i + size]


def claude(*blocks: dict[str, Any], stop: str | None = None, usage: dict[str, int] | None = None, **delta: Any) -> list[str]:
    """A complete streamed response made of the given content blocks."""
    usage = {"input_tokens": 20, "output_tokens": 1, "cache_read_input_tokens": 100, **(usage or {})}
    message = {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "test-model", "content": [], "stop_reason": None,
        "stop_sequence": None, "usage": usage,
    }  # fmt: skip
    frames = [frame("message_start", {"message": message}), "event: ping\ndata: {\"type\": \"ping\"}\n\n"]
    for i, b in enumerate(blocks):
        deltas: list[dict[str, Any]] = []
        start = b
        if b["type"] == "text":
            start = {"type": "text", "text": ""}
            deltas = [{"type": "text_delta", "text": p} for p in _pieces(b["text"])]
        elif b["type"] == "tool_use":
            start = {**b, "input": {}}
            written = b["input"] if isinstance(b["input"], str) else json.dumps(b["input"], ensure_ascii=False)
            deltas = [{"type": "input_json_delta", "partial_json": p} for p in ("", *_pieces(written))]
        elif b["type"] == "thinking":
            start = {"type": "thinking", "thinking": "", "signature": ""}
            deltas = [{"type": "thinking_delta", "thinking": ""}, {"type": "signature_delta", "signature": b["signature"]}]
        frames.append(frame("content_block_start", {"index": i, "content_block": start}))
        frames += [frame("content_block_delta", {"index": i, "delta": d}) for d in deltas]
        frames.append(frame("content_block_stop", {"index": i}))
    if stop is None:
        stop = "tool_use" if any(b["type"] == "tool_use" for b in blocks) else "end_turn"
    ending = {"delta": {"stop_reason": stop, "stop_sequence": None, **delta}, "usage": {"output_tokens": 30}}
    return [*frames, frame("message_delta", ending), frame("message_stop", {})]


def claude_error(status: int, kind: str, message: str = "nope") -> tuple[int, dict[str, Any], dict[str, str]]:
    # The SDK obeys this header, which keeps its polite retries from slowing the tests down.
    return status, {"type": "error", "error": {"type": kind, "message": message}}, {"x-should-retry": "false"}


# --- OpenAI chat completions -----------------------------------------------------------------------


def chunk(delta: dict[str, Any] | None = None, finish: str | None = None, **rest: Any) -> str:
    choices = [] if delta is None and finish is None else [{"index": 0, "delta": delta or {}, "finish_reason": finish}]
    return f"data: {json.dumps({'id': 'c', 'object': 'chat.completion.chunk', 'choices': choices, **rest}, ensure_ascii=False)}\n\n"


DONE = "data: [DONE]\n\n"


def gpt(value: str) -> list[str]:
    return [chunk({"role": "assistant", "content": ""}), *(chunk({"content": p}) for p in _pieces(value)), chunk({}, "stop"), DONE]


def gpt_call(name: str, args: dict[str, Any], id_: str = "call_1") -> list[str]:
    first = {"index": 0, "id": id_, "type": "function", "function": {"name": name, "arguments": ""}}
    rest = [{"index": 0, "function": {"arguments": p}} for p in _pieces(json.dumps(args, ensure_ascii=False))]
    return [*(chunk({"tool_calls": [c]}) for c in (first, *rest)), chunk({}, "tool_calls"), DONE]


# --- fixtures --------------------------------------------------------------------------------------


@pytest.fixture
def server():
    fake = FakeServer()
    yield fake
    fake.server.shutdown()


@pytest.fixture
def forget(monkeypatch):
    """Providers remember what an endpoint supports; tests start without that memory and without waiting."""
    anthropic_provider._supported.clear()
    openai_provider._without_tools.clear()
    monkeypatch.setattr(openai_provider, "RETRY_DELAYS_S", (0.0, 0.0))


@pytest.fixture
def ai(server, forget, monkeypatch) -> FakeServer:
    """The whole server uses a fake model with the Anthropic protocol."""
    use(monkeypatch, "anthropic", server)
    return server


def use(monkeypatch, kind: str, server: FakeServer, model: str = "test-model") -> None:
    for name, value in {"provider": kind, "base_url": server.url, "api_key": "server-key", "model": model}.items():
        monkeypatch.setattr(settings(), f"llm_{name}", value)


Scripted = Callable[[dict[str, Any]], Reply]
