from __future__ import annotations

from types import SimpleNamespace

import pytest

from src.core.errors import InternalError, InvalidArgument, RateLimited
from src.mcp_tools.envelope import (
    ToolResult,
    execute_tool,
    fail,
    ok,
    raw_arguments,
    validate_input,
)
from src.mcp_tools.schemas import SearchScholarsInput


def _ctx(arguments: dict) -> SimpleNamespace:
    return SimpleNamespace(
        request_context=SimpleNamespace(params={"name": "search_scholars", "arguments": arguments})
    )


def test_ok_envelope_shape() -> None:
    payload = ok(
        {"candidates": []},
        request_id="req_test",
        provider="openalex",
        cached=True,
        cost_usd=0.001,
        api_usage=[{"provider": "openalex", "count": 1, "cost_usd": 0.001}],
    )
    assert payload["ok"] is True
    assert payload["data"] == {"candidates": []}
    assert payload["meta"]["request_id"] == "req_test"
    assert payload["meta"]["provider"] == "openalex"
    assert payload["meta"]["cached"] is True
    assert payload["meta"]["api_usage"] == [
        {"provider": "openalex", "count": 1, "cost_usd": 0.001}
    ]


def test_fail_envelope_keeps_frozen_code() -> None:
    payload = fail(RateLimited("slow down", retry_after_s=3), request_id="req_test")
    assert payload["ok"] is False
    assert payload["error"]["code"] == "RATE_LIMITED"
    assert payload["error"]["retryable"] is True
    assert payload["error"]["retry_after_s"] == 3
    assert payload["meta"]["request_id"] == "req_test"


def test_fail_envelope_preserves_upstream_usage() -> None:
    from src.core.errors import UpstreamError

    payload = fail(
        UpstreamError(
            "boom",
            details={
                "usage": [
                    {"provider": "semantic_scholar", "count": 1, "cost_usd": 0.0},
                    {"provider": "openalex", "count": 2, "cost_usd": 0.02},
                ]
            },
        ),
        request_id="req_test",
    )
    assert payload["ok"] is False
    assert payload["meta"]["api_usage"] == [
        {"provider": "semantic_scholar", "count": 1, "cost_usd": 0.0},
        {"provider": "openalex", "count": 2, "cost_usd": 0.02},
    ]


@pytest.mark.anyio
async def test_execute_tool_returns_error_envelope_instead_of_raising() -> None:
    async def crash() -> dict:
        raise InternalError("boom", details={"reason": "test"})

    payload = await execute_tool("boom_tool", "req_test", crash)
    assert payload["ok"] is False
    assert payload["error"]["code"] == "INTERNAL"
    assert payload["error"]["details"]["reason"] == "test"


@pytest.mark.anyio
async def test_execute_tool_wraps_tool_result_metadata() -> None:
    async def result() -> ToolResult:
        return ToolResult(
            data={"works": []},
            provider="openalex",
            cached=False,
            cost_usd=0.0001,
            api_usage=[{"provider": "openalex", "count": 1, "cost_usd": 0.0001}],
        )

    payload = await execute_tool("list_author_works", "req_test", result)
    assert payload["ok"] is True
    assert payload["meta"]["provider"] == "openalex"
    assert payload["meta"]["api_usage"][0]["count"] == 1


def test_raw_arguments_extracts_jsonrpc_arguments() -> None:
    assert raw_arguments(_ctx({"name": "Ada"})) == {"name": "Ada"}


def test_validate_input_rejects_unknown_fields() -> None:
    with pytest.raises(InvalidArgument) as exc:
        validate_input(SearchScholarsInput, _ctx({"name": "Ada", "bogus": 1}), {"name": "Ada"})
    assert exc.value.details["unknown"] == ["bogus"]


def test_validate_input_accepts_valid_values() -> None:
    parsed = validate_input(
        SearchScholarsInput,
        _ctx({"name": "Ada", "limit": 5}),
        {"name": "Ada", "limit": 5},
    )
    assert parsed.name == "Ada"
    assert parsed.limit == 5
