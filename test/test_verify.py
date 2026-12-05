from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from src.core.budget import BudgetTracker
from src.config import AppConfig
from src.core.models import Budget
from src.core.session import SessionStore
from src.core.tool_loop import ToolLoop
from src.verify import verify_session

from helpers import (
    FakeLLM,
    FakeMCP,
    build_completion,
    prepare_session,
    rewrite_events,
    sync_status_from_events,
    tool_call,
)

pytestmark = pytest.mark.anyio


async def _build_trajectory(tmp_path: Path, session_id: str) -> SessionStore:
    store = prepare_session(tmp_path, session_id)
    llm = FakeLLM(
        [
            build_completion(
                tool_calls=[tool_call("call_1", "echo", {"x": 1})],
                reasoning="reasoning text",
            ),
            build_completion(content="done"),
        ],
        session_id=session_id,
    )
    mcp = FakeMCP(
        {"echo": lambda args: {"ok": True, "data": {"echoed": args}}},
        session_id=session_id,
    )
    loop = ToolLoop(
        llm=llm,
        mcp=mcp,
        store=store,
        budget=BudgetTracker(Budget()),
        config=AppConfig(max_agent_steps=4),
    )
    await loop.run(system_prompt="system", user_prompt="hello", allowed_tools={"echo"})
    sync_status_from_events(store)
    return store


async def test_valid_trajectory(tmp_path: Path) -> None:
    store = await _build_trajectory(tmp_path, "ses_valid123")
    result = verify_session(store.root)
    assert result["ok"] is True, result
    assert result["stats"]["llm_calls"] == 2
    assert result["stats"]["tool_calls"] == 1


async def test_tampered_sequence_is_detected(tmp_path: Path) -> None:
    store = await _build_trajectory(tmp_path, "ses_badseq123")
    events = list(store.read_events())
    events[1]["seq"] = 99
    rewrite_events(store, events)

    result = verify_session(store.root)
    assert result["ok"] is False
    assert any(error["code"] == "EVENT_SEQ_GAP" for error in result["errors"])


async def test_dangling_reference_is_detected(tmp_path: Path) -> None:
    store = await _build_trajectory(tmp_path, "ses_badref123")
    events = list(store.read_events())
    events[0]["request_ref"] = "llm_logs/999.json"
    events[0]["response_ref"] = "llm_logs/999.json"
    rewrite_events(store, events)

    result = verify_session(store.root)
    assert result["ok"] is False
    assert any(error["code"] in {"MISSING_BLOB", "BLOB_ERROR", "INVALID_REF"} for error in result["errors"])


async def test_llm_ref_must_match_event_seq(tmp_path: Path) -> None:
    store = await _build_trajectory(tmp_path, "ses_badllmref123")
    events = list(store.read_events())
    event = next(item for item in events if item["type"] == "llm_call")
    seq = event["seq"]
    wrong_ref = f"llm_logs/{seq + 1}.json"
    shutil.copyfile(
        store.root / "llm_logs" / f"{seq}.json", store.root / wrong_ref
    )
    event["request_ref"] = wrong_ref
    event["response_ref"] = wrong_ref
    rewrite_events(store, events)

    result = verify_session(store.root)

    assert result["ok"] is False
    assert any(error["code"] == "REF_SEQ_MISMATCH" for error in result["errors"])


async def test_tool_ref_must_match_event_seq(tmp_path: Path) -> None:
    store = await _build_trajectory(tmp_path, "ses_badtoolref123")
    events = list(store.read_events())
    event = next(item for item in events if item["type"] == "tool_call")
    seq = event["seq"]
    wrong_ref = f"tool_logs/{seq + 1}.json"
    shutil.copyfile(
        store.root / "tool_logs" / f"{seq}.json", store.root / wrong_ref
    )
    event["response_ref"] = wrong_ref
    rewrite_events(store, events)

    result = verify_session(store.root)

    assert result["ok"] is False
    assert any(error["code"] == "REF_SEQ_MISMATCH" for error in result["errors"])


def test_missing_session_directory(tmp_path: Path) -> None:
    result = verify_session(tmp_path / "does-not-exist")
    assert result["ok"] is False
    assert result["errors"][0]["code"] == "SESSION_NOT_FOUND"
