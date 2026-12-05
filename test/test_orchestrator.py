from __future__ import annotations

from pathlib import Path

import pytest

from src.config import AppConfig
from src.core.models import Budget, LifecycleState, Phase, ScholarInput, SessionRequest
from src.core.orchestrator import Orchestrator
from src.verify import verify_session

from helpers import (
    FakeLLM,
    FakeMCP,
    build_completion,
    sync_status_from_events,
    tool_call,
)

pytestmark = pytest.mark.anyio

CANDIDATES = [
    {
        "author_id": "A1",
        "name": "Ada Lovelace",
        "affiliations": ["Analytical Engine Lab"],
        "sources": ["openalex"],
        "match": {"confidence": "high", "reasons": ["ORCID exact match"]},
    },
    {
        "author_id": "A2",
        "name": "Ada L.",
        "affiliations": ["Somewhere Else"],
        "sources": ["semantic_scholar"],
        "match": {"confidence": "low", "reasons": []},
    },
]


def _request() -> SessionRequest:
    return SessionRequest(
        scholar=ScholarInput(name="Ada Lovelace"),
        budget=Budget(max_llm_calls=10, max_tool_calls=10),
    )


def _mcp() -> FakeMCP:
    return FakeMCP(
        {
            "search_scholars": lambda args: {"ok": True, "data": {"candidates": CANDIDATES}},
            "get_scholar": lambda args: {"ok": True, "data": CANDIDATES[0]},
        }
    )


async def test_resolving_scholar_selects_candidate(tmp_path: Path) -> None:
    config = AppConfig(runs_dir=str(tmp_path / "runs"))
    llm = FakeLLM(
        [
            build_completion(
                tool_calls=[tool_call("call_1", "search_scholars", {"name": "Ada Lovelace"})],
                reasoning="search",
            ),
            build_completion(content='{"action":"select","author_id":"A1"}'),
        ]
    )
    mcp = _mcp()
    orchestrator = Orchestrator(config, llm=llm, mcp=mcp)
    store = await orchestrator.create(_request(), session_id="ses_orch123")
    llm.session_id = store.session_id
    mcp.session_id = store.session_id

    status = await orchestrator.run(store.session_id, stop_after=Phase.RESOLVING_SCHOLAR)

    assert status.state == LifecycleState.RUNNING
    assert status.phase == Phase.SELECTING_WORKS
    assert status.selected_scholar is not None
    assert status.selected_scholar.author_id == "A1"
    assert any(event.get("type") == "state" for event in store.read_events())

    sync_status_from_events(store)
    report = verify_session(store.root)
    assert report["ok"] is True, report


async def test_pause_and_disambiguate(tmp_path: Path) -> None:
    config = AppConfig(runs_dir=str(tmp_path / "runs"))
    llm = FakeLLM(
        [
            build_completion(
                tool_calls=[tool_call("call_1", "search_scholars", {"name": "Ada Lovelace"})],
            ),
            build_completion(
                content='{"action":"disambiguate","reason":"two plausible scholars"}'
            ),
        ]
    )
    mcp = _mcp()
    orchestrator = Orchestrator(config, llm=llm, mcp=mcp)
    store = await orchestrator.create(_request(), session_id="ses_pause123")
    llm.session_id = store.session_id
    mcp.session_id = store.session_id

    status = await orchestrator.run(store.session_id, stop_after=Phase.RESOLVING_SCHOLAR)
    assert status.state == LifecycleState.PAUSED
    assert status.phase == Phase.NEEDS_DISAMBIGUATION
    assert {candidate.author_id for candidate in status.candidates} == {"A1", "A2"}

    resumed = await orchestrator.disambiguate(store.session_id, "A2")
    assert resumed.state == LifecycleState.RUNNING
    assert resumed.phase == Phase.SELECTING_WORKS
    assert resumed.candidates == []
    assert resumed.selected_scholar is not None
    assert resumed.selected_scholar.author_id == "A2"

    sync_status_from_events(store)
    report = verify_session(store.root)
    assert report["ok"] is True, report
