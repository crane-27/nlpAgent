from __future__ import annotations

import sys
from pathlib import Path

import pytest

from src.config import MCPConfig
from src.core.session import SessionStore
from src.mcp_tools.cache import Cache
from src.utils import sha256_text
from src.utils.mcp_client import MCPClient

pytestmark = pytest.mark.anyio

ROOT = Path(__file__).resolve().parents[1]
SESSION_ID = "ses_mcpe2e"
TARGET = "doi:10.1000/target"
CITING = "doi:10.1000/citing"


def _seed(tmp_path: Path) -> tuple[Path, Path, str]:
    runs = tmp_path / "runs"
    cache_dir = tmp_path / "cache"
    SessionStore.create(runs, SESSION_ID)
    cache = Cache(cache_dir)
    abstract = "A citing paper that adopts the proposed method."
    citing = {
        "paper_id": CITING,
        "title": "A Citing Paper",
        "year": 2024,
        "venue": "TestConf",
        "source": "openalex",
        "abstract": abstract,
        "abstract_sha256": sha256_text(abstract),
        "record_sha256": sha256_text("stable-citing-record"),
        "external_ids": {"doi": "10.1000/citing"},
        "authors": [{"name": "Citing Author", "author_id": "openalex:A2"}],
        "versions": [],
    }
    target = {
        "paper_id": TARGET,
        "title": "Target Paper",
        "year": 2020,
        "venue": "TestConf",
        "source": "openalex",
        "abstract": None,
        "abstract_sha256": None,
        "record_sha256": sha256_text("stable-target-record"),
        "external_ids": {"doi": "10.1000/target"},
        "authors": [{"name": "Target Author", "author_id": "openalex:A1"}],
        "versions": [],
    }
    cache.put_paper(TARGET, target, source="openalex")
    cache.put_paper(CITING, citing, source="openalex")
    cache.put_citation_edge(
        TARGET,
        CITING,
        {
            "citing_paper": citing,
            "contexts": ["We adopt the proposed method."],
            "contexts_available": True,
            "intents": ["methodology"],
            "is_influential": True,
            "source": "semantic_scholar",
        },
    )
    row = cache.put_fulltext(
        paper_id=CITING,
        version="published",
        parser="pdftotext",
        parser_version="test",
        text="We adopt the proposed method and improve results.",
        pdf_sha256="sha256:" + "b" * 64,
        provider="openalex_pdf",
        url="https://example.test/paper.pdf",
        index={"pages": [{"page": 1, "start": 0, "end": 55}], "sections": []},
    )
    cache.close()
    return runs, cache_dir, row["text_sha256"]


REPORT = """# 目标学者引用影响力调研

## 1. 调研范围与方法

本次调研使用工具检索 [E0001]。

## 2. 学者消歧与代表作

目标学者代表作一篇。

## 3. 逐篇代表作的被引分析

### 3.1 Target Paper

#### 3.1.1 检索与覆盖

scanned=1 returned=1

#### 3.1.2 实质性正向

该后续工作采用了目标方法 [E0001]。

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


async def test_real_mcp_server_evidence_and_writer(tmp_path: Path) -> None:
    runs, cache_dir, text_sha = _seed(tmp_path)
    client = MCPClient(
        MCPConfig(
            command=sys.executable,
            args=["-m", "src.mcp_server"],
            cwd=str(ROOT),
            call_timeout_s=30,
        ),
        env_overrides={
            "CITEAGENT_RUNS_DIR": str(runs),
            "CITEAGENT_CACHE_DIR": str(cache_dir),
            "CITEAGENT_LOCAL_PDF_DIR": "",
            "CITEAGENT_SESSION_ID": SESSION_ID,
        },
    )
    await client.start()
    try:
        recorded = await client.call_tool(
            "record_evidence",
            {
                "target_paper_id": TARGET,
                "citing_paper_id": CITING,
                "claim_zh": "该后续工作采用了目标方法。",
                "relations": ["method_use"],
                "source_sha256": text_sha,
                "verification": "fulltext",
                "quote": "We adopt the proposed method",
                "locator": {"page": 1, "section": "Introduction", "paragraph": 1},
            },
        )
        assert recorded.payload["ok"] is True, recorded.payload
        assert recorded.payload["data"]["evidence_id"] == "E0001"
        assert recorded.payload["data"]["status"] == "verified"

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
        assert read.payload["data"]["truncated"] is False

        edited = await client.call_tool(
            "edit_report",
            {
                "session_id": SESSION_ID,
                "find": "该后续工作采用了目标方法",
                "replace": "该后续工作直接采用了目标方法",
                "expected_count": 1,
            },
        )
        assert edited.payload["ok"] is True
        assert edited.payload["data"]["replacements"] == 1

        fetched = await client.call_tool("get_evidence", {"evidence_id": "E0001"})
        assert fetched.payload["ok"] is True
        assert fetched.payload["data"]["quote"] == "We adopt the proposed method"
        assert fetched.payload["data"]["target_paper_id"] == TARGET
    finally:
        await client.close()
