from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from src.config import LLMConfig
from src.core.llm import LLMClient

pytestmark = pytest.mark.anyio


class _Handler(BaseHTTPRequestHandler):
    captured: dict[str, str] = {}

    def do_POST(self) -> None:  # noqa: N802 - stdlib API
        length = int(self.headers.get("Content-Length", "0") or 0)
        self.rfile.read(length)
        _Handler.captured = {key.lower(): value for key, value in self.headers.items()}
        body: dict[str, Any] = {
            "id": "chatcmpl-local",
            "object": "chat.completion",
            "created": 1,
            "model": "test-model",
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": "hello",
                        "reasoning_content": "step by step",
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 2, "completion_tokens": 3, "total_tokens": 5},
        }
        encoded = json.dumps(body).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - stdlib API
        return


async def test_llm_headers_and_reasoning(monkeypatch: pytest.MonkeyPatch) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    monkeypatch.setenv("TEST_CITEAGENT_KEY", "sk-test-not-real")
    try:
        config = LLMConfig(
            base_url=f"http://127.0.0.1:{port}/v1",
            api_key_env="TEST_CITEAGENT_KEY",
            model="test-model",
            temperature=0.2,
        )
        client = LLMClient(config, session_id="ses_test")
        try:
            result = await client.chat([{"role": "user", "content": "hi"}])
        finally:
            await client.aclose()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert _Handler.captured.get("user-agent") == "citeAgent/0.1.0"
    assert _Handler.captured.get("x-opencode-session") == "ses_test"
    assert "authorization" not in result.headers
    assert result.headers.get("user-agent") == "citeAgent/0.1.0"

    message = result.response.choices[0].message
    reasoning = getattr(message, "reasoning_content", None)
    if reasoning is None:
        reasoning = (getattr(message, "model_extra", None) or {}).get("reasoning_content")
    assert reasoning == "step by step"
