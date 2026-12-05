from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from src.core.budget import BudgetTracker
from src.config import AppConfig
from src.core.models import Budget
from src.core.tool_loop import ToolLoop
from src.verify import verify_session

from helpers import (
    FakeLLM,
    FakeMCP,
    build_completion,
    prepare_session,
    sync_status_from_events,
    tool_call,
)

pytestmark = pytest.mark.anyio


async def test_tool_loop_persists_trajectory(tmp_path: Path) -> None:
    store = prepare_session(tmp_path)
    llm = FakeLLM(
        [
            build_completion(
                tool_calls=[tool_call("call_1", "echo", {"x": 1})],
                reasoning="I should call echo",
            ),
            build_completion(content="done"),
        ],
        session_id=store.session_id,
    )
    mcp = FakeMCP(
        {"echo": lambda args: {"ok": True, "data": {"echoed": args}}},
        session_id=store.session_id,
    )
    loop = ToolLoop(
        llm=llm,
        mcp=mcp,
        store=store,
        budget=BudgetTracker(Budget()),
        config=AppConfig(max_agent_steps=4),
    )
    result = await loop.run(system_prompt="system", user_prompt="hello", allowed_tools={"echo"})

    assert result.final_text == "done"
    assert result.steps == 2
    assert result.tool_results[0]["tool"] == "echo"
    assert result.tool_results[0]["payload"]["data"]["echoed"] == {"x": 1}

    status = sync_status_from_events(store)
    assert status.budget.llm_calls == 2
    assert status.budget.tool_calls == 1

    events = list(store.read_events())
    types = [event["type"] for event in events]
    assert types.count("llm_call") == 2
    assert types.count("tool_call") == 1
    assert len(list((store.root / "llm_logs").glob("*.json"))) == 2
    assert len(list((store.root / "tool_logs").glob("*.json"))) == 1

    report = verify_session(store.root)
    assert report["ok"] is True, report


def test_truncated_error_payload_stays_an_error() -> None:
    loop = object.__new__(ToolLoop)
    loop.config = AppConfig(max_tool_result_chars=500)
    payload = {
        "ok": False,
        "error": {
            "code": "UPSTREAM_ERROR",
            "message": "x" * 2000,
            "retryable": False,
            "details": {"reason": "boom"},
        },
        "meta": {},
    }

    model_payload = loop._payload_for_model(
        payload, SimpleNamespace(ref="tool_logs/1.json")
    )

    assert model_payload["ok"] is False
    assert model_payload["truncated"] is True
    assert model_payload["error"]["code"] == "UPSTREAM_ERROR"
    assert model_payload["error"]["retryable"] is False
