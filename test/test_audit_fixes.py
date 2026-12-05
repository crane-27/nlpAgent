"""Regression tests for the nine audited issues (4.1-4.9)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from src.core.budget import BudgetTracker
from src.config import AppConfig, load_config
from src.core.conversation import Conversation, validate_messages
from src.core.errors import ErrorCode, InternalError, InvalidArgument
from src.core.models import (
    Budget,
    LifecycleState,
    Phase,
    ScholarInput,
    SessionRequest,
)
from src.core.orchestrator import Orchestrator
from src.core.session import SessionStore
from src.core.tool_loop import ToolLoop
from src.utils import REDACTED, is_secret_key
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


def _request() -> SessionRequest:
    return SessionRequest(
        scholar=ScholarInput(name="Ada Lovelace"),
        budget=Budget(max_llm_calls=20, max_tool_calls=20),
    )


async def _run_echo_loop(
    tmp_path: Path,
    session_id: str,
    arguments: dict[str, Any],
    payload: Any,
    *,
    max_steps: int = 4,
) -> tuple[SessionStore, Any, BudgetTracker]:
    store = prepare_session(tmp_path, session_id)
    llm = FakeLLM(
        [
            build_completion(tool_calls=[tool_call("call_1", "echo", arguments)]),
            build_completion(content="done"),
        ],
        session_id=session_id,
    )
    mcp = FakeMCP({"echo": payload}, session_id=session_id)
    budget = BudgetTracker(Budget())
    loop = ToolLoop(
        llm=llm,
        mcp=mcp,
        store=store,
        budget=budget,
        config=AppConfig(max_agent_steps=max_steps),
    )
    result = await loop.run(system_prompt="system", user_prompt="hello", allowed_tools={"echo"})
    return store, result, budget


# ---------------------------------------------------------------- 4.1 redact


def test_secret_key_rules() -> None:
    for key in (
        "authorization",
        "api_key",
        "apikey",
        "api-key",
        "openai_api_key",
        "refresh_token",
        "client_secret",
        "db_password",
        "user_cookie",
        "credential",
    ):
        assert is_secret_key(key) is True, key
    for key in (
        "max_tokens",
        "max_completion_tokens",
        "total_tokens",
        "prompt_tokens",
        "completion_tokens",
        "tokens",
        "input_tokens",
        "token_count",
        "tokenizer",
        "user_agent",
        "x_opencode_session",
    ):
        assert is_secret_key(key) is False, key


async def test_max_tokens_arguments_survive_redaction_and_verify(tmp_path: Path) -> None:
    store, _result, _budget = await _run_echo_loop(
        tmp_path,
        "ses_redact123",
        {"max_tokens": 5, "query": "x"},
        {"ok": True, "data": {}},
    )
    sync_status_from_events(store)

    event = next(e for e in store.read_events() if e["type"] == "tool_call")
    assert event["mcp_request"]["arguments"]["max_tokens"] == 5
    log = store.read_blob(event["response_ref"])
    assert log["request"]["arguments"]["max_tokens"] == 5
    assert log["request"] == event["mcp_request"]

    report = verify_session(store.root)
    assert report["ok"] is True, report


async def test_api_key_argument_is_redacted_consistently(tmp_path: Path) -> None:
    store, _result, _budget = await _run_echo_loop(
        tmp_path,
        "ses_redact456",
        {"api_key": "sk-secret"},
        {"ok": True, "data": {}},
    )
    sync_status_from_events(store)

    event = next(e for e in store.read_events() if e["type"] == "tool_call")
    assert event["mcp_request"]["arguments"]["api_key"] == REDACTED
    log = store.read_blob(event["response_ref"])
    assert log["request"]["arguments"]["api_key"] == REDACTED
    assert log["request"] == event["mcp_request"]
    assert "sk-secret" not in json.dumps(event)
    assert "sk-secret" not in json.dumps(log)

    report = verify_session(store.root)
    assert report["ok"] is True, report


# -------------------------------------------------------------- 4.2 reasoning


async def test_reasoning_ref_uses_actual_field_and_verifies(tmp_path: Path) -> None:
    store = prepare_session(tmp_path, "ses_reason123")
    llm = FakeLLM(
        [build_completion(content="done", reasoning="only reasoning", reasoning_field="reasoning")],
        session_id=store.session_id,
    )
    mcp = FakeMCP({"echo": {"ok": True, "data": {}}}, session_id=store.session_id)
    loop = ToolLoop(
        llm=llm,
        mcp=mcp,
        store=store,
        budget=BudgetTracker(Budget()),
        config=AppConfig(max_agent_steps=2),
    )
    await loop.run(system_prompt="system", user_prompt="hello", allowed_tools={"echo"})
    sync_status_from_events(store)

    event = next(e for e in store.read_events() if e["type"] == "llm_call")
    assert event["reasoning"]["ref"].endswith("#/response/choices/0/message/reasoning")
    report = verify_session(store.root)
    assert report["ok"] is True, report

    events = list(store.read_events())
    target = next(e for e in events if e["type"] == "llm_call")
    target["reasoning"]["ref"] = (
        target["reasoning"]["ref"].rsplit("/", 1)[0] + "/reasoning_content"
    )
    rewrite_events(store, events)

    report = verify_session(store.root)
    assert report["ok"] is False
    assert any(error["code"] == "REASONING_REF_INVALID" for error in report["errors"])


# ------------------------------------------------------- 4.3 scan full logs


async def test_verifier_scans_llm_log_body_for_secrets(tmp_path: Path) -> None:
    store = prepare_session(tmp_path, "ses_scanllm123")
    llm = FakeLLM([build_completion(content="done")], session_id=store.session_id)
    loop = ToolLoop(
        llm=llm,
        mcp=FakeMCP({"echo": {"ok": True, "data": {}}}, session_id=store.session_id),
        store=store,
        budget=BudgetTracker(Budget()),
        config=AppConfig(max_agent_steps=2),
    )
    await loop.run(system_prompt="system", user_prompt="hello", allowed_tools={"echo"})
    sync_status_from_events(store)

    event = next(e for e in store.read_events() if e["type"] == "llm_call")
    log = store.read_blob(event["response_ref"])
    log["response"]["choices"][0]["message"]["api_key"] = "sk-secret"
    store.write_blob("llm_logs", int(event["seq"]), log)

    report = verify_session(store.root)
    assert report["ok"] is False
    assert any(error["code"] == "SECRET_IN_LOG" for error in report["errors"])


async def test_verifier_scans_tool_log_body_for_secrets(tmp_path: Path) -> None:
    store, _result, _budget = await _run_echo_loop(
        tmp_path,
        "ses_scantool123",
        {"query": "x"},
        {"ok": True, "data": {}},
    )
    sync_status_from_events(store)

    event = next(e for e in store.read_events() if e["type"] == "tool_call")
    log = store.read_blob(event["response_ref"])
    log["payload"]["authorization"] = "Bearer x"
    store.write_blob("tool_logs", int(event["seq"]), log)

    report = verify_session(store.root)
    assert report["ok"] is False
    assert any(error["code"] == "SECRET_IN_LOG" for error in report["errors"])


# ------------------------------------------------------------- 4.4 confidence


def _candidate(author_id: str, confidence: str) -> dict[str, Any]:
    return {
        "author_id": author_id,
        "name": f"Scholar {author_id}",
        "match": {"confidence": confidence, "reasons": []},
    }


async def _resolve_with_candidates(
    tmp_path: Path,
    session_id: str,
    candidates: list[dict[str, Any]],
    final_action: dict[str, Any],
) -> Any:
    config = AppConfig(runs_dir=str(tmp_path / "runs"))
    llm = FakeLLM(
        [
            build_completion(tool_calls=[tool_call("call_1", "search_scholars", {"name": "Ada"})]),
            build_completion(content=json.dumps(final_action)),
        ]
    )
    mcp = FakeMCP(
        {"search_scholars": lambda args: {"ok": True, "data": {"candidates": candidates}}}
    )
    orchestrator = Orchestrator(config, llm=llm, mcp=mcp)
    store = await orchestrator.create(_request(), session_id=session_id)
    llm.session_id = store.session_id
    mcp.session_id = store.session_id
    return await orchestrator.run(store.session_id, stop_after=Phase.RESOLVING_SCHOLAR)


async def test_single_low_confidence_candidate_pauses(tmp_path: Path) -> None:
    status = await _resolve_with_candidates(
        tmp_path,
        "ses_low123",
        [_candidate("A1", "low")],
        {"action": "select", "author_id": "A1"},
    )
    assert status.state == LifecycleState.PAUSED
    assert status.phase == Phase.NEEDS_DISAMBIGUATION
    assert [c.author_id for c in status.candidates] == ["A1"]


async def test_single_high_confidence_candidate_selects(tmp_path: Path) -> None:
    status = await _resolve_with_candidates(
        tmp_path,
        "ses_high123",
        [_candidate("A1", "high")],
        {"action": "select", "author_id": "A1"},
    )
    assert status.state == LifecycleState.RUNNING
    assert status.phase == Phase.SELECTING_WORKS
    assert status.selected_scholar is not None
    assert status.selected_scholar.author_id == "A1"


async def test_explicit_select_of_medium_confidence_pauses(tmp_path: Path) -> None:
    status = await _resolve_with_candidates(
        tmp_path,
        "ses_medium123",
        [_candidate("A1", "medium")],
        {"action": "select", "author_id": "A1"},
    )
    assert status.state == LifecycleState.PAUSED
    assert status.phase == Phase.NEEDS_DISAMBIGUATION
    assert [c.author_id for c in status.candidates] == ["A1"]


async def test_explicit_select_of_one_of_two_high_candidates_pauses(
    tmp_path: Path,
) -> None:
    status = await _resolve_with_candidates(
        tmp_path,
        "ses_twohigh123",
        [_candidate("A1", "high"), _candidate("A2", "high")],
        {"action": "select", "author_id": "A1"},
    )
    assert status.state == LifecycleState.PAUSED
    assert status.phase == Phase.NEEDS_DISAMBIGUATION
    assert {c.author_id for c in status.candidates} == {"A1", "A2"}


# ------------------------------------------------------- 4.5 init failures


class _FailingMCP:
    def __init__(self) -> None:
        self._session = None
        self.closed = False

    async def start(self) -> None:
        raise RuntimeError("mcp start boom")

    async def close(self) -> None:
        self.closed = True


async def test_llm_init_failure_becomes_failed_status(tmp_path: Path) -> None:
    config = AppConfig(runs_dir=str(tmp_path / "runs"))  # empty base_url/model/key
    orchestrator = Orchestrator(config)
    store = await orchestrator.create(_request(), session_id="ses_initllm123")

    status = await orchestrator.run(store.session_id)

    assert status.state == LifecycleState.FAILED
    assert status.phase == Phase.FAILED
    assert status.last_error is not None
    assert status.last_error.code == ErrorCode.INTERNAL.value
    assert any(event.get("type") == "error" for event in store.read_events())
    assert verify_session(store.root)["ok"] is True


async def test_mcp_start_failure_becomes_failed_status_and_does_not_close_external(
    tmp_path: Path,
) -> None:
    config = AppConfig(runs_dir=str(tmp_path / "runs"))
    failing_mcp = _FailingMCP()
    orchestrator = Orchestrator(config, llm=FakeLLM([]), mcp=failing_mcp)  # type: ignore[arg-type]
    store = await orchestrator.create(_request(), session_id="ses_initmcp123")

    status = await orchestrator.run(store.session_id)

    assert status.state == LifecycleState.FAILED
    assert status.phase == Phase.FAILED
    assert status.last_error is not None
    assert status.last_error.code == ErrorCode.INTERNAL.value
    assert failing_mcp.closed is False
    assert verify_session(store.root)["ok"] is True


# ---------------------------------------------------------- 4.6 tool_call.type


def _assistant_without_type() -> dict[str, Any]:
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": "call_1",
                "function": {"name": "echo", "arguments": "{}"},
            }
        ],
    }


def test_missing_tool_call_type_is_rejected_by_sanitizer() -> None:
    conversation = Conversation("system")
    with pytest.raises(InvalidArgument):
        conversation.add_assistant(_assistant_without_type())


def test_missing_tool_call_type_is_rejected_by_validator() -> None:
    with pytest.raises(InvalidArgument):
        validate_messages(
            [
                {"role": "user", "content": "hi"},
                _assistant_without_type(),
                {"role": "tool", "tool_call_id": "call_1", "content": "{}"},
            ]
        )


def test_tool_call_type_function_is_accepted() -> None:
    validate_messages(
        [
            {"role": "user", "content": "hi"},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [tool_call("call_1", "echo", {})],
            },
            {"role": "tool", "tool_call_id": "call_1", "content": "{}"},
        ]
    )


# ----------------------------------------------------------- 4.7 config fallback


def test_load_config_falls_back_to_example(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("CITEAGENT_CONFIG", raising=False)
    (tmp_path / "config.example.json").write_text(
        json.dumps({"llm": {"model": "example-model"}, "runs_dir": "example-runs"}),
        encoding="utf-8",
    )

    config = load_config()

    assert config.llm.model == "example-model"
    assert config.runs_dir == "example-runs"
    assert config.base_dir == tmp_path.resolve()


def test_config_explicit_and_env_priority(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.local.json").write_text(
        json.dumps({"llm": {"model": "local-model"}}), encoding="utf-8"
    )
    example = tmp_path / "special.json"
    example.write_text(json.dumps({"llm": {"model": "example-model"}}), encoding="utf-8")

    monkeypatch.setenv("CITEAGENT_CONFIG", str(example))
    assert load_config().llm.model == "example-model"
    assert load_config(tmp_path / "config.local.json").llm.model == "local-model"


# ---------------------------------------------------------- 4.8 API accounting


async def test_meta_provider_without_api_usage_is_not_billed(tmp_path: Path) -> None:
    store, _result, budget = await _run_echo_loop(
        tmp_path,
        "ses_api123",
        {},
        {
            "ok": True,
            "data": {},
            "meta": {"provider": "semantic_scholar", "api_requests": 1, "cost_usd": 0},
        },
    )
    assert budget.s2_requests == 0
    event = next(e for e in store.read_events() if e["type"] == "tool_call")
    assert "api_usage" not in event
    sync_status_from_events(store)
    assert verify_session(store.root)["ok"] is True


async def test_failed_tool_usage_is_billed(tmp_path: Path) -> None:
    store, _result, budget = await _run_echo_loop(
        tmp_path,
        "ses_apifail123",
        {},
        {
            "ok": False,
            "error": {"code": "UPSTREAM_ERROR", "message": "boom", "details": {}},
            "meta": {
                "api_usage": [
                    {"provider": "semantic_scholar", "count": 1, "cost_usd": 0},
                    {"provider": "openalex", "count": 1, "cost_usd": 0.25},
                ]
            },
        },
    )
    assert budget.s2_requests == 1
    assert budget.openalex_usd == 0.25
    event = next(e for e in store.read_events() if e["type"] == "tool_call")
    assert event["ok"] is False
    assert {item["provider"] for item in event["api_usage"]} == {
        "semantic_scholar",
        "openalex",
    }
    sync_status_from_events(store)
    assert verify_session(store.root)["ok"] is True


async def test_legacy_error_details_usage_is_billed(tmp_path: Path) -> None:
    store, _result, budget = await _run_echo_loop(
        tmp_path,
        "ses_apilegacy123",
        {},
        {
            "ok": False,
            "error": {
                "code": "UPSTREAM_ERROR",
                "message": "boom",
                "details": {
                    "usage": [
                        {"provider": "semantic_scholar", "count": 1, "cost_usd": 0},
                        {"provider": "openalex", "api_requests": 2, "cost_usd": 0.5},
                    ]
                },
            },
            "meta": {},
        },
    )
    assert budget.s2_requests == 1
    assert budget.openalex_usd == 0.5
    event = next(e for e in store.read_events() if e["type"] == "tool_call")
    assert event["ok"] is False
    assert {item["provider"] for item in event["api_usage"]} == {
        "semantic_scholar",
        "openalex",
    }


async def test_meta_api_usage_aggregates_multiple_providers(tmp_path: Path) -> None:
    store, _result, budget = await _run_echo_loop(
        tmp_path,
        "ses_api456",
        {},
        {
            "ok": True,
            "data": {},
            "meta": {
                "api_usage": [
                    {"provider": "semantic_scholar", "count": 2, "cost_usd": 0},
                    {"provider": "arxiv", "count": 1, "cost_usd": 0},
                    {"provider": "openalex", "count": 1, "cost_usd": 0.25},
                ]
            },
        },
    )
    assert budget.s2_requests == 2
    assert budget.arxiv_requests == 1
    assert budget.openalex_usd == 0.25

    event = next(e for e in store.read_events() if e["type"] == "tool_call")
    assert event["api_usage"][0]["provider"] == "semantic_scholar"
    sync_status_from_events(store)
    assert verify_session(store.root)["ok"] is True


# ------------------------------------------------------------ 4.9 step limit


async def test_step_limit_raises_internal_error(tmp_path: Path) -> None:
    store = prepare_session(tmp_path, "ses_step123")
    llm = FakeLLM(
        [build_completion(tool_calls=[tool_call("call_1", "echo", {})])],
        session_id=store.session_id,
    )
    loop = ToolLoop(
        llm=llm,
        mcp=FakeMCP({"echo": {"ok": True, "data": {}}}, session_id=store.session_id),
        store=store,
        budget=BudgetTracker(Budget()),
        config=AppConfig(max_agent_steps=1),
    )
    with pytest.raises(InternalError) as excinfo:
        await loop.run(system_prompt="system", user_prompt="hello", allowed_tools={"echo"})

    assert excinfo.value.code == ErrorCode.INTERNAL
    assert excinfo.value.details["reason"] == "max_agent_steps"
    assert excinfo.value.details["limit"] == 1


async def test_step_limit_through_orchestrator_fails_not_budget_exhausted(
    tmp_path: Path,
) -> None:
    config = AppConfig(runs_dir=str(tmp_path / "runs"), max_agent_steps=1)
    llm = FakeLLM(
        [build_completion(tool_calls=[tool_call("call_1", "search_scholars", {"name": "Ada"})])]
    )
    mcp = FakeMCP(
        {
            "search_scholars": lambda args: {
                "ok": True,
                "data": {"candidates": [_candidate("A1", "high")]},
            }
        }
    )
    orchestrator = Orchestrator(config, llm=llm, mcp=mcp)
    store = await orchestrator.create(_request(), session_id="ses_steporch123")
    llm.session_id = store.session_id
    mcp.session_id = store.session_id

    status = await orchestrator.run(store.session_id)

    assert status.state == LifecycleState.FAILED
    assert status.phase == Phase.FAILED
    assert status.phase != Phase.BUDGET_EXHAUSTED
    assert status.last_error is not None
    assert status.last_error.code == ErrorCode.INTERNAL.value
    assert verify_session(store.root)["ok"] is True
