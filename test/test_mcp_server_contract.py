from __future__ import annotations

import sys
from pathlib import Path

import pytest

from src.config import MCPConfig
from src.core.session import SessionStore
from src.utils.mcp_client import MCPClient

pytestmark = pytest.mark.anyio

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_TOOLS = {
    "resolve_faculty",
    "search_scholars",
    "get_scholar",
    "get_authors",
    "verify_scholar_prestige",
    "analyze_open_source_impact",
    "list_author_works",
    "resolve_paper",
    "get_paper",
    "list_citations",
    "get_fulltext",
    "search_within_paper",
    "record_evidence",
    "list_evidence",
    "get_evidence",
    "write_report",
    "read_report",
    "edit_report",
}


async def _client(tmp_path: Path, *, session_id: str | None = None) -> MCPClient:
    config = MCPConfig(
        command=sys.executable,
        args=["-m", "src.mcp_server"],
        cwd=str(ROOT),
        call_timeout_s=30,
    )
    return MCPClient(
        config,
        env_overrides={
            "CITEAGENT_RUNS_DIR": str(tmp_path / "runs"),
            "CITEAGENT_CACHE_DIR": str(tmp_path / "cache"),
            "CITEAGENT_LOCAL_PDF_DIR": "",
            "CITEAGENT_SESSION_ID": session_id or "",
        },
    )


async def test_server_exposes_full_tool_surface(tmp_path: Path) -> None:
    client = await _client(tmp_path)
    await client.start()
    try:
        tools = await client.list_tools()
        assert {tool.name for tool in tools} == EXPECTED_TOOLS
        search_schema = next(
            tool.input_schema for tool in tools if tool.name == "search_scholars"
        )
        assert search_schema["additionalProperties"] is False
        assert search_schema["properties"]["limit"]["maximum"] == 20

        authors_schema = next(
            tool.input_schema for tool in tools if tool.name == "get_authors"
        )
        author_ids_schema = authors_schema["properties"]["author_ids"]
        assert author_ids_schema["type"] == "array"
        assert author_ids_schema["items"]["type"] == "string"
        assert authors_schema["required"] == ["author_ids"]

        openai_tools = await client.openai_tools({"record_evidence"})
        assert len(openai_tools) == 1
        parameters = openai_tools[0]["function"]["parameters"]
        properties = parameters["properties"]
        assert "needs_review" in properties
        assert "relations" in properties
        assert "source_sha256" in properties
        assert "ctx" not in properties

        # Evidence tools have no session in this bare server process; this
        # exercises the real service path without any upstream network call.
        no_session = await client.call_tool("get_evidence", {"evidence_id": "E0001"})
        assert no_session.is_error is False
        assert no_session.payload["ok"] is False
        assert no_session.payload["error"]["code"] == "INVALID_ARGUMENT"
        assert no_session.payload["error"]["details"]["reason"] == "session_id_required"
        assert no_session.payload["meta"]["request_id"].startswith("req_")

        unknown = await client.call_tool("search_scholars", {"name": "Ada", "bogus": 1})
        assert unknown.payload["ok"] is False
        assert unknown.payload["error"]["code"] == "INVALID_ARGUMENT"
        assert unknown.payload["error"]["details"]["unknown"] == ["bogus"]

        authors_unknown = await client.call_tool(
            "get_authors", {"author_ids": ["openalex:A1"], "bogus": 1}
        )
        assert authors_unknown.payload["ok"] is False
        assert authors_unknown.payload["error"]["code"] == "INVALID_ARGUMENT"
        assert authors_unknown.payload["error"]["details"]["unknown"] == ["bogus"]

        wrong_type = await client.call_tool(
            "search_scholars", {"name": "Ada", "limit": "abc"}
        )
        assert wrong_type.is_error is False
        assert wrong_type.payload["ok"] is False
        assert wrong_type.payload["error"]["code"] == "INVALID_ARGUMENT"
        assert wrong_type.payload["meta"]["request_id"].startswith("req_")

        bad_relation = await client.call_tool(
            "record_evidence",
            {
                "target_paper_id": "doi:10.1000/target",
                "citing_paper_id": "doi:10.1000/citing",
                "claim_zh": "测试",
                "relations": ["not_a_relation"],
                "source_sha256": "sha256:" + "a" * 64,
                "verification": "fulltext",
            },
        )
        assert bad_relation.payload["ok"] is False
        assert bad_relation.payload["error"]["code"] == "INVALID_ARGUMENT"
    finally:
        await client.close()


async def test_server_uses_session_env_for_evidence_and_report(tmp_path: Path) -> None:
    session_id = "ses_integration"
    SessionStore.create(tmp_path / "runs", session_id)
    client = await _client(tmp_path, session_id=session_id)
    await client.start()
    try:
        evidence = await client.call_tool("list_evidence", {})
        assert evidence.payload["ok"] is True
        assert evidence.payload["data"]["session_id"] == session_id
        assert evidence.payload["data"]["evidence"] == []

        report = await client.call_tool("read_report", {"session_id": session_id})
        assert report.payload["ok"] is False
        assert report.payload["error"]["code"] == "NOT_FOUND"
    finally:
        await client.close()
