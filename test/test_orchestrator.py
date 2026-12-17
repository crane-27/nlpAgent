from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from src.config import AppConfig
from src.core.budget import BudgetTracker
from src.core.models import (
    Budget,
    LifecycleState,
    Phase,
    ScholarCandidate,
    ScholarInput,
    SessionRequest,
)
from src.core.orchestrator import Orchestrator, PhaseContext
from src.core.phases import SelectingWorksPhase, _selection_section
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


PHASE1_REPORT = """# 目标学者引用影响力调研

## 1. 调研范围与方法

本次调研为 OpenAlex-only，s2_enabled=false [E0001]。

## 2. 学者消歧与代表作

目标学者代表作一篇。

## 3. 逐篇代表作的被引分析

### 3.1 A Study of Test Methods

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

OpenAlex-only，s2_enabled=false；覆盖 1 条被引记录 [E0001]。

## 6. 证据表

| evidence | status |
| --- | --- |
| [E0001] | verified |
"""


async def test_openalex_only_orchestrator_completes_and_records_provider_mode(
    tmp_path: Path,
) -> None:
    session_id = "ses_openalex1"
    session_dir = tmp_path / "runs" / session_id
    text_sha = "sha256:" + "a" * 64
    config = AppConfig(
        runs_dir=str(tmp_path / "runs"),
        providers={"s2": {"enabled": False}},
        impact={"author_h_index": 30, "paper_cited_by_count": 100},
    )
    llm = FakeLLM(
        [
            build_completion(
                tool_calls=[tool_call("call_1", "search_scholars", {"name": "Ada Lovelace"})]
            ),
            build_completion(content='{"action":"select","author_id":"openalex:A1"}'),
            build_completion(tool_calls=[tool_call("call_2", "record_evidence", {
                "target_paper_id": "doi:10.1000/target", "citing_paper_id": "doi:10.1000/citing",
                "verification": "fulltext", "source_sha256": text_sha,
            })]),
            build_completion(content="evidence recorded"),
            build_completion(
                tool_calls=[
                    tool_call(
                        "call_3",
                        "write_report",
                        {"session_id": session_id, "markdown": PHASE1_REPORT},
                    )
                ]
            ),
            build_completion(content="report written"),
        ]
    )

    def record_evidence(_args):
        evidence = {
            "session_id": session_id,
            "evidence": [
                {
                    "evidence_id": "E0001",
                    "status": "verified",
                    "target_paper_id": "doi:10.1000/target",
                    "target_title": "A Study of Test Methods",
                    "citing_paper_id": "doi:10.1000/citing",
                    "citing_title": "A Citing Paper",
                    "year": 2024,
                    "claim_zh": "该后续工作采用了目标方法。",
                    "relations": ["method_use"],
                    "quote": "We adopt the proposed method",
                    "verification": "fulltext",
                    "locator": {"page": 1, "section": "Introduction"},
                    "source": {
                        "provider": "openalex_pdf",
                        "text_sha256": text_sha,
                        "parser": "pymupdf",
                        "parser_version": "test",
                    },
                }
            ],
        }
        session_dir.mkdir(parents=True, exist_ok=True)
        (session_dir / "evidence.json").write_text(
            json.dumps(evidence, ensure_ascii=False),
            encoding="utf-8",
        )
        return {"ok": True, "data": {"evidence_id": "E0001", "status": "verified"}}

    def write_report(args):
        (session_dir / "report.md").write_text(args["markdown"], encoding="utf-8")
        return {"ok": True, "data": {"cited_evidence_ids": ["E0001"]}}

    mcp = FakeMCP(
        {
            "search_scholars": lambda args: {
                "ok": True,
                "data": {
                    "candidates": [
                        {
                            "author_id": "openalex:A1",
                            "name": "Ada Lovelace",
                            "sources": ["openalex"],
                            "match": {"confidence": "high", "reasons": ["ORCID"]},
                        }
                    ]
                },
                "meta": {"provider": "openalex", "api_usage": []},
            },
            "list_author_works": lambda args: {
                "ok": True,
                "data": {
                    "works": [
                        {
                            "paper_id": "doi:10.1000/target",
                            "title": "A Study of Test Methods",
                            "year": 2020,
                            "citation_count": 1,
                        }
                    ]
                },
                "meta": {"provider": "openalex", "api_usage": []},
            },
            "list_citations": lambda args: {
                "ok": True,
                "data": {
                    "citations": [
                        {
                            "target_paper_id": "doi:10.1000/target",
                            "citing_paper": {
                                "paper_id": "doi:10.1000/citing",
                                "title": "A Citing Paper",
                                "year": 2024,
                                "venue": "TestConf",
                                "source": "openalex",
                                "citation_count": 120,
                                "cited_by_percentile_year": 95,
                                "authors": [
                                    {
                                        "name": "Citing Author",
                                        "author_id": "openalex:A2",
                                        "author_position": "first",
                                        "is_corresponding": True,
                                        "institutions": ["Test Lab"],
                                    }
                                ],
                            },
                            "contexts": [],
                            "contexts_available": False,
                            "intents": [],
                            "is_influential": None,
                            "source": "openalex",
                        }
                    ],
                    "total": 1,
                    "scanned": 1,
                    "returned": 1,
                    "contexts_available": False,
                },
                "meta": {"provider": "openalex", "api_usage": [{"provider": "openalex", "count": 1, "cost_usd": 0.0001}]},
            },
            "get_authors": lambda args: {
                "ok": True,
                "data": {
                    "authors": [
                        {
                            "author_id": "openalex:A2",
                            "name": "Citing Author",
                            "h_index": 42,
                            "cited_by_count": 9000,
                            "works_count": 150,
                            "affiliations": ["Test Lab"],
                            "summary_stats": {"h_index": 42},
                            "sources": ["openalex"],
                        }
                    ],
                    "missing": [],
                },
                "meta": {"provider": "openalex", "api_usage": []},
            },
            "get_fulltext": lambda args: {
                "ok": True,
                "data": {
                    "paper_id": "doi:10.1000/citing",
                    "version": "published",
                    "source": "openalex_pdf",
                    "text_sha256": text_sha,
                    "pdf_sha256": "sha256:" + "b" * 64,
                    "parser": "pymupdf",
                    "parser_version": "test",
                },
                "meta": {"provider": "openalex", "api_usage": []},
            },
            "record_evidence": record_evidence,
            "write_report": write_report,
        }
    )

    orchestrator = Orchestrator(config, llm=llm, mcp=mcp)
    store = await orchestrator.create(
        _request(), session_id=session_id
    )
    llm.session_id = store.session_id
    mcp.session_id = store.session_id

    status = await orchestrator.run(store.session_id)

    assert status.state == LifecycleState.COMPLETED, status.last_error
    assert status.phase == Phase.COMPLETED
    assert status.provider_mode == "openalex_only"
    stored_status = store.read_status()
    assert stored_status.provider_mode == "openalex_only"

    citation_args = [args for name, args in mcp.calls if name == "list_citations"]
    assert citation_args and citation_args[0]["sort"] == "citation_count"
    citations = store.read_document("citations.json")
    assert citations["provider_mode"] == "openalex_only"
    assert citations["s2_enabled"] is False
    assert citations["works"][0]["contexts_available"] is False
    importance = citations["works"][0]["candidates"][0]["importance"]
    assert importance["authors"][0]["h_index"] == 42
    assert importance["paper"] == {
        "cited_by_count": 120,
        "cited_by_percentile_year": 95,
    }
    assert importance["signals"] == [
        "author_h_index>=30",
        "paper_cited_by_count>=100",
    ]
    assert importance["is_high_impact_proxy"] is True

    evidence = store.read_document("evidence.json")["evidence"][0]
    assert evidence["author_assessment"]["authors"][0]["h_index"] == 42
    csv_text = store.read_document("evidence.csv")
    row = next(csv.DictReader(csv_text.splitlines()))
    assert row["author_name"] == "Citing Author"
    assert row["author_h_index"] == "42"
    assert row["paper_cited_by_count"] == "120"

    manifest = store.read_document("manifest.json")
    assert manifest["provider_mode"] == "openalex_only"
    assert manifest["s2_enabled"] is False
    assert manifest["s2_contexts_available"] is False
    assert manifest["providers"]["s2"]["enabled"] is False

    sync_status_from_events(store)
    assert verify_session(store.root)["ok"] is True


def _selection_context(
    store,
    config: AppConfig,
    mcp: FakeMCP,
    *,
    max_works: int = 5,
    author_id: str = "openalex:A1",
    role_policy: str = "plan_c",
) -> PhaseContext:
    request = SessionRequest(
        scholar=ScholarInput(name="Ada Lovelace"),
        scope={"max_works": max_works, "work_author_role_policy": role_policy},
        budget=Budget(max_llm_calls=10, max_tool_calls=10),
    )
    return PhaseContext(
        store=store,
        request=request,
        status=store.read_status(),
        budget=BudgetTracker(Budget(max_llm_calls=10, max_tool_calls=10)),
        llm=None,  # type: ignore[arg-type]
        mcp=mcp,
        config=config,
        selected_scholar=ScholarCandidate(author_id=author_id, name="Ada Lovelace"),
        citations=(
            store.read_document("citations.json")
            if (store.root / "citations.json").exists()
            else {}
        ),
    )


def _selection_work(
    paper_id: str,
    citation_count: int,
    *,
    position: str | None = None,
    corresponding: bool | None = None,
    year: int = 2020,
) -> dict:
    work = {
        "paper_id": paper_id,
        "title": paper_id,
        "year": year,
        "citation_count": citation_count,
    }
    if position is not None:
        work["author_position"] = position
    if corresponding is not None:
        work["is_corresponding"] = corresponding
    return work


async def test_selecting_works_filters_author_roles(tmp_path: Path) -> None:
    store = prepare_session(tmp_path, "ses_select1", phase=Phase.SELECTING_WORKS)
    works = [
        _selection_work("doi:10.1000/first", 10, position="first", corresponding=True),
        _selection_work("doi:10.1000/middle", 100, position="middle", corresponding=False),
        _selection_work("doi:10.1000/last", 90, position="last", corresponding=False),
        _selection_work(
            "doi:10.1000/corresponding", 200, position="last", corresponding=True
        ),
    ]
    mcp = FakeMCP(
        {
            "list_author_works": lambda args: {
                "ok": True,
                "data": {"works": works, "next_cursor": None},
            }
        }
    )
    config = AppConfig(runs_dir=str(tmp_path / "runs"))

    outcome = await SelectingWorksPhase().run(
        _selection_context(store, config, mcp, max_works=10)
    )

    assert outcome.next_phase == Phase.COLLECTING_CITATIONS
    chosen = store.read_document("citations.json")["works"]
    assert [work["target_paper_id"] for work in chosen] == [
        "doi:10.1000/middle",
        "doi:10.1000/last",
        "doi:10.1000/first",
    ]
    first = next(work for work in chosen if work["target_paper_id"].endswith("/first"))
    assert first["author_position"] == "first"
    assert first["is_corresponding"] is True
    last = next(work for work in chosen if work["target_paper_id"].endswith("/last"))
    assert last["author_position"] == "last"
    assert last["is_corresponding"] is False


async def test_plan_d_only_selects_first_byline_before_truncation(tmp_path: Path) -> None:
    store = prepare_session(tmp_path, "ses_firstonly", phase=Phase.SELECTING_WORKS)
    works = [
        _selection_work("doi:10.1000/other", 500, position="middle", corresponding=False),
        _selection_work("doi:10.1000/pi", 400, position="last", corresponding=True),
        _selection_work("doi:10.1000/unknown", 300),
        {**_selection_work("doi:10.1000/truncated", 200), "authors_truncated": True},
        _selection_work("doi:10.1000/both", 20, position="first", corresponding=True),
        _selection_work("doi:10.1000/first", 10, position="first", corresponding=False),
    ]
    mcp = FakeMCP({"list_author_works": lambda args: {"ok": True, "data": {"works": works}}})
    ctx = _selection_context(
        store, AppConfig(runs_dir=str(tmp_path / "runs")), mcp, max_works=2, role_policy="plan_d"
    )
    await SelectingWorksPhase().run(ctx)

    result = store.read_document("citations.json")
    assert result["work_author_role_policy"] == "plan_d"
    assert result["selection"]["eligible"] == 2
    assert [w["target_paper_id"] for w in result["works"]] == [
        "doi:10.1000/both", "doi:10.1000/first"
    ]
    assert any(event.get("code") == "WORK_AUTHOR_ROLE_UNKNOWN" for event in store.read_events())
    assert "共同一作仅计署名第一位" in _selection_section(ctx)


async def test_selecting_works_filters_before_max_works_truncation(
    tmp_path: Path,
) -> None:
    store = prepare_session(tmp_path, "ses_select2", phase=Phase.SELECTING_WORKS)
    works = [
        _selection_work("doi:10.1000/middle", 300, position="middle", corresponding=False),
        _selection_work(
            "doi:10.1000/corresponding", 250, position="last", corresponding=True
        ),
        _selection_work("doi:10.1000/first", 5, position="first", corresponding=False),
    ]
    mcp = FakeMCP(
        {
            "list_author_works": lambda args: {
                "ok": True,
                "data": {"works": works, "next_cursor": None},
            }
        }
    )
    config = AppConfig(runs_dir=str(tmp_path / "runs"))

    await SelectingWorksPhase().run(_selection_context(store, config, mcp, max_works=2))

    chosen = store.read_document("citations.json")["works"]
    assert [work["target_paper_id"] for work in chosen] == [
        "doi:10.1000/middle",
        "doi:10.1000/first",
    ]


async def test_selecting_works_pages_past_high_cited_middle_authors(
    tmp_path: Path,
) -> None:
    store = prepare_session(tmp_path, "ses_select3", phase=Phase.SELECTING_WORKS)
    first_page = [
        _selection_work(
            f"doi:10.1000/middle{i}",
            1000 - i,
            position="middle",
            corresponding=False,
        )
        for i in range(100)
    ]
    second_page = [
        _selection_work(
            f"doi:10.1000/first{i}", 2000 - i, position="first", corresponding=False
        )
        for i in range(3)
    ]

    def list_author_works(args):
        cursor = args.get("cursor")
        if cursor is None:
            return {"ok": True, "data": {"works": first_page, "next_cursor": "2"}}
        assert cursor == "2"
        return {"ok": True, "data": {"works": second_page, "next_cursor": None}}

    mcp = FakeMCP({"list_author_works": list_author_works})
    config = AppConfig(runs_dir=str(tmp_path / "runs"))

    await SelectingWorksPhase().run(_selection_context(store, config, mcp, max_works=5))

    chosen = store.read_document("citations.json")["works"]
    chosen_ids = [work["target_paper_id"] for work in chosen]
    assert chosen_ids[:3] == [
        "doi:10.1000/first0",
        "doi:10.1000/first1",
        "doi:10.1000/first2",
    ]
    assert chosen_ids[3:] == [
        "doi:10.1000/middle0",
        "doi:10.1000/middle1",
    ]
    assert [name for name, _args in mcp.calls].count("list_author_works") == 2


async def test_selecting_works_without_role_information_keeps_works(
    tmp_path: Path,
) -> None:
    store = prepare_session(tmp_path, "ses_select4", phase=Phase.SELECTING_WORKS)
    works = [
        _selection_work("doi:10.1000/one", 10),
        _selection_work("doi:10.1000/two", 20),
    ]
    mcp = FakeMCP(
        {
            "list_author_works": lambda args: {
                "ok": True,
                "data": {"works": works, "next_cursor": None},
            }
        }
    )
    config = AppConfig(runs_dir=str(tmp_path / "runs"))

    outcome = await SelectingWorksPhase().run(_selection_context(store, config, mcp))

    assert outcome.next_phase == Phase.COLLECTING_CITATIONS
    chosen = store.read_document("citations.json")["works"]
    assert [work["target_paper_id"] for work in chosen] == [
        "doi:10.1000/two",
        "doi:10.1000/one",
    ]
    assert chosen[0]["author_position"] is None
    assert chosen[0]["is_corresponding"] is None


async def test_selecting_works_skips_truncated_unknown_role_with_warning(
    tmp_path: Path,
) -> None:
    store = prepare_session(tmp_path, "ses_select5", phase=Phase.SELECTING_WORKS)
    truncated = _selection_work("doi:10.1000/truncated", 100)
    truncated["authors_truncated"] = True
    unknown = _selection_work("doi:10.1000/unknown", 10)
    works = [truncated, unknown]
    mcp = FakeMCP(
        {
            "list_author_works": lambda args: {
                "ok": True,
                "data": {"works": works, "next_cursor": None},
            }
        }
    )
    config = AppConfig(runs_dir=str(tmp_path / "runs"))

    outcome = await SelectingWorksPhase().run(_selection_context(store, config, mcp))

    assert outcome.next_phase == Phase.COLLECTING_CITATIONS
    chosen = store.read_document("citations.json")["works"]
    assert [work["target_paper_id"] for work in chosen] == [
        "doi:10.1000/unknown"
    ]
    warnings = [
        event
        for event in store.read_events()
        if event.get("code") == "WORK_AUTHOR_ROLE_UNKNOWN"
    ]
    assert len(warnings) == 1
    assert warnings[0]["paper_id"] == "doi:10.1000/truncated"


async def test_selecting_works_continues_when_later_page_fails(
    tmp_path: Path,
) -> None:
    from src.core.errors import UpstreamError

    store = prepare_session(tmp_path, "ses_select6", phase=Phase.SELECTING_WORKS)
    first_page = [
        _selection_work("doi:10.1000/first0", 50, position="first", corresponding=False)
    ]

    def list_author_works(args):
        if args.get("cursor") is None:
            return {"ok": True, "data": {"works": first_page, "next_cursor": "2"}}
        raise UpstreamError("page 2 failed")

    mcp = FakeMCP({"list_author_works": list_author_works})
    config = AppConfig(runs_dir=str(tmp_path / "runs"))

    outcome = await SelectingWorksPhase().run(_selection_context(store, config, mcp))

    assert outcome.error is None
    assert outcome.next_phase == Phase.COLLECTING_CITATIONS
    chosen = store.read_document("citations.json")["works"]
    assert [work["target_paper_id"] for work in chosen] == [
        "doi:10.1000/first0"
    ]
    warnings = [
        event
        for event in store.read_events()
        if event.get("code") == "WORK_PAGE_FAILED"
    ]
    assert len(warnings) == 1
    assert warnings[0]["page"] == 2


async def test_selecting_works_fails_when_first_page_fails(tmp_path: Path) -> None:
    store = prepare_session(tmp_path, "ses_select7", phase=Phase.SELECTING_WORKS)
    mcp = FakeMCP(
        {
            "list_author_works": lambda args: {
                "ok": False,
                "error": {"message": "page 1 failed"},
            }
        }
    )
    config = AppConfig(runs_dir=str(tmp_path / "runs"))

    outcome = await SelectingWorksPhase().run(_selection_context(store, config, mcp))

    assert outcome.error is not None
    assert "page 1 failed" in outcome.error.message
