from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from src.config import AppConfig, MCPConfig
from src.core.budget import BudgetTracker
from src.core.models import Budget, LifecycleState, Phase, SessionRequest, SessionStatus
from src.core.orchestrator import PhaseContext
from src.core.phases import FinalizingPhase
from src.core.session import SessionStore
from src.utils.mcp_client import MCPClient
from fixtures.academic_mock import MockAcademicServer

pytestmark = pytest.mark.anyio

ROOT = Path(__file__).resolve().parents[1]
SESSION_ID = "ses_fullflow"
TARGET = "doi:10.1000/target"
CITING = "doi:10.1000/citing"

REPORT = """# 目标学者引用影响力调研

## 1. 调研范围与方法

本次调研通过本地 mock 学术接口完成 [E0001]。

## 2. 学者消歧与代表作

Ada Lovelace 的代表作一篇。

## 3. 逐篇代表作的被引分析

### 3.1 A Study of Test Methods

#### 3.1.1 检索与覆盖

scanned=1 returned=1

#### 3.1.2 实质性正向

该后续工作在流程中采用了目标方法 [E0001]。

#### 3.1.3 背景/局限/仅数据复用

无。

#### 3.1.4 未能核查

无。

## 4. 高影响力引用者观察

未核查。

## 5. 覆盖统计与限制

覆盖 1 条被引记录 [E0001]。

## 6. 证据表

| evidence | status |
| --- | --- |
| [E0001] | verified |
"""


async def test_full_flow_through_real_mcp_server_and_mock_http(tmp_path: Path) -> None:
    mock = MockAcademicServer()
    try:
        SessionStore.create(tmp_path / "runs", SESSION_ID)
        client = MCPClient(
            MCPConfig(
                command=sys.executable,
                args=["-m", "src.mcp_server"],
                cwd=str(ROOT),
                call_timeout_s=60,
            ),
            env_overrides={
                "CITEAGENT_RUNS_DIR": str(tmp_path / "runs"),
                "CITEAGENT_CACHE_DIR": str(tmp_path / "cache"),
                "CITEAGENT_LOCAL_PDF_DIR": "",
                "CITEAGENT_SESSION_ID": SESSION_ID,
                "CITEAGENT_S2_ENABLED": "0",
                "CITEAGENT_S2_BASE_URL": mock.s2_base_url,
                "CITEAGENT_OPENALEX_BASE_URL": mock.openalex_base_url,
                "CITEAGENT_ARXIV_API_URL": mock.arxiv_api_url,
                "CITEAGENT_ALLOW_LOOPBACK": "1",
            },
        )
        await client.start()
        try:
            scholars = await client.call_tool(
                "search_scholars",
                {"name": "Ada Lovelace", "orcid": "0000-0002-1825-0097"},
            )
            assert scholars.payload["ok"] is True, scholars.payload
            candidates = scholars.payload["data"]["candidates"]
            assert len(candidates) == 1
            assert candidates[0]["author_id"] == "openalex:A1"
            assert candidates[0]["match"]["confidence"] == "high"
            assert scholars.payload["meta"]["provider"] == "openalex"
            assert all(
                item["provider"] != "semantic_scholar"
                for item in scholars.payload["meta"].get("api_usage") or []
            )
            assert not any(path.startswith("/s2/") for path in mock.requests)

            scholar = await client.call_tool("get_scholar", {"author_id": "openalex:A1"})
            assert scholar.payload["ok"] is True
            assert scholar.payload["data"]["name"] == "Ada Lovelace"

            authors = await client.call_tool(
                "get_authors",
                {"author_ids": ["openalex:A1", "openalex:A404"]},
            )
            assert authors.payload["ok"] is True, authors.payload
            assert authors.payload["data"]["authors"][0]["author_id"] == "openalex:A1"
            assert authors.payload["data"]["authors"][0]["h_index"] == 5
            assert authors.payload["data"]["missing"] == ["openalex:A404"]

            works = await client.call_tool(
                "list_author_works",
                {
                    "author_id": "openalex:A1",
                    "year_from": 2010,
                    "year_to": 2026,
                    "sort": "cited_by_count",
                    "limit": 10,
                },
            )
            assert works.payload["ok"] is True, works.payload
            work = works.payload["data"]["works"][0]
            assert work["paper_id"] == TARGET
            assert work["title"] == "A Study of Test Methods"

            resolved = await client.call_tool("resolve_paper", {"doi": "10.1000/target"})
            assert resolved.payload["ok"] is True
            assert resolved.payload["data"]["resolved"] is True
            assert resolved.payload["data"]["paper_id"] == TARGET

            citations = await client.call_tool(
                "list_citations",
                {
                    "paper_id": TARGET,
                    "limit": 10,
                    "scan_limit": 20,
                    "include_contexts": True,
                    "include_intents": True,
                    "include_abstract": True,
                    "include_tldr": True,
                },
            )
            assert citations.payload["ok"] is True, citations.payload
            data = citations.payload["data"]
            assert data["scanned"] == 1
            assert data["returned"] == 1
            assert data["contexts_available"] is False
            citing = data["citations"][0]["citing_paper"]
            assert citing["paper_id"] == CITING

            fulltext = await client.call_tool(
                "get_fulltext",
                {"paper_id": CITING, "query": "adopt", "max_chars": 4000},
            )
            assert fulltext.payload["ok"] is True, fulltext.payload
            full_data = fulltext.payload["data"]
            assert full_data["parser"] in {"pymupdf", "pdftotext"}
            assert "adopt" in full_data["excerpt"].lower()
            text_sha = full_data["text_sha256"]

            evidence = await client.call_tool(
                "record_evidence",
                {
                    "target_paper_id": TARGET,
                    "citing_paper_id": CITING,
                    "claim_zh": "该后续工作在流程中采用了目标方法。",
                    "relations": ["method_use"],
                    "source_sha256": text_sha,
                    "verification": "fulltext",
                    "quote": "We adopt the proposed method",
                    "locator": {"page": 1, "section": "Introduction", "paragraph": 1},
                },
            )
            assert evidence.payload["ok"] is True, evidence.payload
            assert evidence.payload["data"]["evidence_id"] == "E0001"
            assert evidence.payload["data"]["status"] == "verified"

            listed = await client.call_tool("list_evidence", {})
            assert listed.payload["ok"] is True
            assert listed.payload["data"]["total"] == 1

            written = await client.call_tool(
                "write_report",
                {"session_id": SESSION_ID, "markdown": REPORT},
            )
            assert written.payload["ok"] is True, written.payload
            assert written.payload["data"]["cited_evidence_ids"] == ["E0001"]

            read = await client.call_tool(
                "read_report",
                {"session_id": SESSION_ID, "offset": 0, "max_chars": 20000},
            )
            assert read.payload["ok"] is True
            assert read.payload["data"]["content"] == REPORT
        finally:
            await client.close()

        # Finalization runs in the orchestrator, not the MCP server.  Exercise
        # it against the real evidence.json/report.md produced above so the
        # evidence schema and report matrix cannot drift apart.
        store = SessionStore.open(tmp_path / "runs", SESSION_ID)
        store.write_document(
            "citations.json",
            {
                "schema_version": "1.0",
                "session_id": SESSION_ID,
                "works": [],
                "coverage": {},
            },
        )
        request = SessionRequest.model_validate({"scholar": {"name": "Ada Lovelace"}})
        status = SessionStatus(
            session_id=SESSION_ID,
            state=LifecycleState.RUNNING,
            phase=Phase.FINALIZING,
        )
        ctx = PhaseContext(
            store=store,
            request=request,
            status=status,
            budget=BudgetTracker(Budget()),
            llm=None,  # type: ignore[arg-type]
            mcp=None,  # type: ignore[arg-type]
            config=AppConfig(providers={"s2": {"enabled": False}}),
            citations={},
        )
        outcome = await FinalizingPhase().run(ctx)
        assert outcome.error is None, outcome.error
        assert outcome.next_phase == Phase.COMPLETED
        session_dir = tmp_path / "runs" / SESSION_ID
        csv_text = (session_dir / "evidence.csv").read_text(encoding="utf-8")
        assert "evidence_id,target_paper_id" in csv_text.splitlines()[0]
        assert "E0001" in csv_text
        manifest = (session_dir / "manifest.json").read_text(encoding="utf-8")
        assert "E0001" not in manifest
        assert '"evidence_verified": 1' in manifest
        manifest_data = json.loads(manifest)
        assert manifest_data["provider_mode"] == "openalex_only"
        assert manifest_data["s2_enabled"] is False
        assert manifest_data["s2_contexts_available"] is False
        assert manifest_data["providers"]["s2"]["enabled"] is False
        assert not any(path.startswith("/s2/") for path in mock.requests)
    finally:
        mock.close()
