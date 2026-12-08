"""Reusable fakes and session builders for the test suite."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from openai.types.chat import ChatCompletion

from src.core.llm import LLMResult
from src.utils.mcp_client import MCPCallResult
from src.core.models import (
    Budget,
    BudgetStatus,
    LifecycleState,
    Phase,
    ScholarInput,
    SessionRequest,
    SessionStatus,
)
from src.core.session import SessionStore
from src.utils import json_dumps, utc_now

DEFAULT_RUN_ID = "ses_test123"


def build_completion(
    *,
    content: str | None = None,
    tool_calls: list[dict[str, Any]] | None = None,
    reasoning: str | None = None,
    reasoning_field: str = "reasoning_content",
    model: str = "test-model",
) -> ChatCompletion:
    message: dict[str, Any] = {"role": "assistant", "content": content}
    if tool_calls:
        message["tool_calls"] = tool_calls
    if reasoning is not None:
        message[reasoning_field] = reasoning
    return ChatCompletion.model_validate(
        {
            "id": "chatcmpl-test",
            "object": "chat.completion",
            "created": 1,
            "model": model,
            "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        }
    )


def tool_call(call_id: str, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": json_dumps(arguments or {})},
    }


class FakeLLM:
    def __init__(
        self,
        responses: list[ChatCompletion],
        *,
        session_id: str = DEFAULT_RUN_ID,
        reasoning_mode: str = "tool_loop",
    ) -> None:
        self.responses = list(responses)
        self.session_id = session_id
        self.reasoning_mode = reasoning_mode
        self.calls: list[list[dict[str, Any]]] = []

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: Any = "auto",
        triage: bool = False,
        **_: Any,
    ) -> LLMResult:
        self.calls.append(messages)
        if not self.responses:
            raise AssertionError("FakeLLM ran out of responses")
        response = self.responses.pop(0)
        return LLMResult(
            response=response,
            duration_ms=1,
            request={
                "model": "test-model",
                "messages": messages,
                "tools": tools,
                "tool_choice": tool_choice,
            },
            headers={
                "user-agent": "citeAgent/0.1.0",
                "x-opencode-session": self.session_id,
            },
            reasoning_mode=self.reasoning_mode,
        )


TOOL_SCHEMAS: dict[str, dict[str, Any]] = {
    name: {
        "type": "function",
        "function": {
            "name": name,
            "description": f"fake {name}",
            "parameters": {"type": "object", "properties": {}},
        },
    }
    for name in (
        "echo",
        "search_scholars",
        "get_scholar",
        "get_authors",
        "list_author_works",
        "list_citations",
        "get_fulltext",
        "search_within_paper",
        "record_evidence",
        "list_evidence",
        "get_evidence",
        "write_report",
        "read_report",
        "edit_report",
    )
}


class FakeMCP:
    def __init__(
        self,
        handlers: dict[str, Any] | None = None,
        *,
        session_id: str = DEFAULT_RUN_ID,
        started: bool = True,
    ) -> None:
        self.handlers = handlers or {}
        self.session_id = session_id
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self._session = object() if started else None

    async def start(self) -> None:
        self._session = object()

    async def close(self) -> None:
        self._session = None

    async def openai_tools(
        self,
        allowed: Any = None,
        *,
        refresh: bool = False,
    ) -> list[dict[str, Any]]:
        allowed_set = set(allowed) if allowed is not None else None
        return [
            schema
            for name, schema in TOOL_SCHEMAS.items()
            if allowed_set is None or name in allowed_set
        ]

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> MCPCallResult:
        args = dict(arguments or {})
        self.calls.append((name, args))
        if name not in self.handlers:
            raise AssertionError(f"FakeMCP has no handler for {name!r}")
        payload = self.handlers[name]
        if callable(payload):
            payload = payload(args)
        if hasattr(payload, "__await__"):
            payload = await payload
        text = json_dumps(payload)
        return MCPCallResult(
            name=name,
            arguments=args,
            request={"name": name, "arguments": args},
            response={"content": [{"type": "text", "text": text}]},
            payload=payload,
            is_error=isinstance(payload, dict) and payload.get("ok") is False,
            duration_ms=0,
            text=text,
        )


def prepare_session(
    tmp_path: Path,
    session_id: str = DEFAULT_RUN_ID,
    *,
    phase: Phase = Phase.RESOLVING_SCHOLAR,
    state: LifecycleState = LifecycleState.RUNNING,
) -> SessionStore:
    runs = tmp_path / "runs"
    store = SessionStore.create(runs, session_id)
    request = SessionRequest(
        scholar=ScholarInput(name="Ada Lovelace"),
        budget=Budget(max_llm_calls=20, max_tool_calls=20),
    )
    store.write_request(
        {"schema_version": "1.0", "received_at": utc_now(), **request.model_dump(mode="json")}
    )
    status = SessionStatus(session_id=session_id, state=state, phase=phase)
    store.write_status(status)
    return store


def _usage_tokens(usage: Any) -> int:
    if not isinstance(usage, dict):
        return 0
    if usage.get("total_tokens") is not None:
        return int(usage["total_tokens"])
    return int(usage.get("prompt_tokens") or 0) + int(usage.get("completion_tokens") or 0)


def sync_status_from_events(store: SessionStore) -> SessionStatus:
    # Re-open so that the store's in-memory event sequence matches the file
    # written by the orchestrator (which uses its own SessionStore instance).
    current = SessionStore.open(store.runs_dir, store.session_id)
    events = list(current.read_events())
    llm_calls = sum(1 for event in events if event.get("type") == "llm_call")
    tool_calls = sum(1 for event in events if event.get("type") == "tool_call")
    llm_tokens = sum(
        _usage_tokens(event.get("usage")) for event in events if event.get("type") == "llm_call"
    )
    s2_requests = 0
    arxiv_requests = 0
    openalex_usd = 0.0
    for event in events:
        if event.get("type") != "tool_call":
            continue
        for entry in event.get("api_usage") or []:
            if not isinstance(entry, dict):
                continue
            provider = str(entry.get("provider") or "").lower()
            count = int(entry.get("count") or 0)
            cost_usd = float(entry.get("cost_usd") or 0.0)
            if provider in {"semantic_scholar", "s2"}:
                s2_requests += count
            elif provider == "arxiv":
                arxiv_requests += count
            elif provider == "openalex":
                openalex_usd += cost_usd
    status = current.read_status()
    status.budget = BudgetStatus(
        llm_calls=llm_calls,
        tool_calls=tool_calls,
        llm_tokens=llm_tokens,
        s2_requests=s2_requests,
        arxiv_requests=arxiv_requests,
        openalex_usd=round(openalex_usd, 6),
    )
    current.write_status(status)
    return status


def rewrite_events(store: SessionStore, events: list[dict[str, Any]]) -> None:
    text = "\n".join(json_dumps(event) for event in events) + "\n"
    store.events_path.write_text(text, encoding="utf-8")
