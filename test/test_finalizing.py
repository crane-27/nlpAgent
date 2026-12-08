from __future__ import annotations

import csv
from pathlib import Path

import pytest

from src.core.budget import BudgetTracker
from src.config import AppConfig
from src.core.models import Budget, Phase, ScholarInput, SessionRequest
from src.core.orchestrator import PhaseContext
from src.core.phases import (
    FinalizingPhase,
    _backfill_evidence_links,
    _normalize_candidate,
    _refresh_work_fulltext,
)

from helpers import prepare_session

pytestmark = pytest.mark.anyio


def _evidence(session_id: str) -> dict:
    return {
        "session_id": session_id,
        "evidence": [
            {
                "evidence_id": "E0001",
                "status": "verified",
                "target_paper_id": "doi:10.1/x",
                "target_title": "X",
                "citing_paper_id": "doi:10.1/y",
                "citing_title": "Y",
                "year": 2024,
                "claim_zh": "使用了该方法",
                "relations": ["method_use"],
                "quote": "we adopt the method",
                "verification": "fulltext",
                "locator": {"page": 3, "section": "2"},
                "source": {
                    "provider": "openalex_pdf",
                    "url": "https://example.invalid/x",
                    "version": "published",
                    "text_sha256": "sha256:t",
                    "pdf_sha256": "sha256:p",
                    "parser": "pymupdf",
                    "parser_version": "1",
                    "retrieved_at": "2026-12-05T00:00:00Z",
                },
            },
            {
                "evidence_id": "E0002",
                "status": "needs_review",
                "relations": ["unknown"],
                "verification": "metadata_only",
                "claim_zh": "未核查",
            },
        ],
    }


def _report(missing: bool = False) -> str:
    ref = "[E9999]" if missing else "[E0001]"
    return f"""# 1 调研范围与方法

方法 [E0001]

## 2 学者消歧与代表作

Ada

## 3 逐篇被引分析

### 3.1 X

#### 3.1.1 检索覆盖

#### 3.1.2 实质性正向

使用了方法 [E0001]

#### 3.1.3 背景/局限

#### 3.1.4 未核查

## 5 覆盖统计与限制

未核查 [E0002]

## 6 证据表

{ref}

## 7 人工分析

[E9999]
"""


def _context(store) -> PhaseContext:
    request = SessionRequest(scholar=ScholarInput(name="Ada"), budget=Budget())
    status = store.read_status()
    citations = store.read_document("citations.json")
    return PhaseContext(
        store=store,
        request=request,
        status=status,
        budget=BudgetTracker(request.budget),
        llm=None,  # type: ignore[arg-type]
        mcp=None,  # type: ignore[arg-type]
        config=AppConfig(),
        citations=citations,
    )


async def test_finalizing_generates_csv_and_manifest(tmp_path: Path) -> None:
    store = prepare_session(tmp_path, "ses_final123", phase=Phase.WRITING_REPORT)
    store.write_document(
        "citations.json",
        {
            "schema_version": "1.0",
            "session_id": store.session_id,
            "works": [
                {
                    "target_paper_id": "doi:10.1/x",
                    "target_title": "X",
                    "total": 1,
                    "scanned": 1,
                    "returned": 1,
                    "deduped": 0,
                    "contexts_available": True,
                    "fulltext_checked": 0,
                    "unknown": 0,
                    "collected": True,
                    "candidates": [{"citing_paper": {"paper_id": "doi:10.1/y"}, "fulltext_checked": True}],
                }
            ],
            "coverage": {"fulltexts_total": 1, "fulltexts_done": 1},
        },
    )
    store.write_document("evidence.json", _evidence(store.session_id))
    store.write_document("report.md", _report(missing=False))

    outcome = await FinalizingPhase().run(_context(store))

    assert outcome.error is None
    assert outcome.next_phase == Phase.COMPLETED
    csv_text = store.read_document("evidence.csv")
    assert csv_text.startswith(
        "evidence_id,target_paper_id,target_title,citing_paper_id,citing_title,year,venue,"
    )
    assert "E0001,doi:10.1/x,X,doi:10.1/y,Y,2024" in csv_text
    row = next(csv.DictReader(csv_text.splitlines()))
    assert row["source_sha256"] == "sha256:t"
    assert row["text_sha256"] == "sha256:t"

    manifest = store.read_document("manifest.json")
    assert manifest["coverage"]["evidence_verified"] == 1
    assert manifest["coverage"]["evidence_needs_review"] == 1
    assert manifest["coverage"]["unknown"] == 1
    assert manifest["coverage"]["fulltexts_total"] == 1
    assert manifest["coverage"]["fulltexts_done"] == 1
    assert len(manifest["sources"]) == 1
    source = manifest["sources"][0]
    assert source["target_paper_id"] == "doi:10.1/x"
    assert source["provider"] == "openalex_pdf"
    assert source["url"] == "https://example.invalid/x"
    assert source["version"] == "published"
    assert source["text_sha256"] == "sha256:t"
    assert set(source) == {
        "target_paper_id",
        "provider",
        "url",
        "version",
        "pdf_sha256",
        "text_sha256",
        "parser",
        "parser_version",
        "retrieved_at",
    }


def test_normalize_candidate_matches_citations_contract() -> None:
    candidate = _normalize_candidate(
        {
            "citing_paper": {
                "paper_id": "arxiv:2101.00001v2",
                "title": "Citing Paper",
                "year": 2024,
                "venue": "Test Venue",
                "abstract": "An abstract.",
            },
            "contexts": ["first", "second"],
            "intents": ["methodology"],
            "is_influential": True,
        }
    )

    assert candidate["paper_id"] == "arxiv:2101.00001"
    assert candidate["title"] == "Citing Paper"
    assert candidate["year"] == 2024
    assert candidate["venue"] == "Test Venue"
    assert candidate["is_influential"] is True
    assert candidate["is_influential_available"] is True
    assert candidate["intents"] == ["methodology"]
    assert candidate["has_abstract"] is True
    assert candidate["contexts_count"] == 2
    assert candidate["fulltext_checked"] is False
    assert candidate["evidence_ids"] == []


def test_refresh_work_fulltext_counts_checked_candidates() -> None:
    work = {
        "candidates": [
            {"fulltext_checked": True},
            {"fulltext_checked": False},
            {},
            "not-a-candidate",
        ]
    }

    _refresh_work_fulltext(work)

    assert work["fulltext_checked"] == 1


def test_backfill_evidence_links_updates_candidates_and_work(tmp_path: Path) -> None:
    store = prepare_session(tmp_path, "ses_links123")
    store.write_document(
        "citations.json",
        {
            "schema_version": "1.0",
            "session_id": store.session_id,
            "works": [
                {
                    "target_paper_id": "doi:10.1/x",
                    "candidates": [
                        {"paper_id": "doi:10.1/y", "evidence_ids": []},
                        {"paper_id": "doi:10.1/z", "evidence_ids": []},
                    ],
                }
            ],
            "coverage": {},
        },
    )
    store.write_document(
        "evidence.json",
        {
            "session_id": store.session_id,
            "evidence": [
                {
                    "evidence_id": "E0001",
                    "target_paper_id": "doi:10.1/x",
                    "citing_paper_id": "doi:10.1/y",
                    "relations": ["method_use"],
                },
                {
                    "evidence_id": "E0002",
                    "target_paper_id": "doi:10.1/x",
                    "citing_paper_id": "doi:10.1/z",
                    "relations": ["unknown"],
                },
                {
                    "evidence_id": "E0003",
                    "target_paper_id": "doi:10.1/x",
                    "citing_paper_id": "doi:10.1/y",
                    "relations": ["unknown"],
                },
            ],
        },
    )
    ctx = _context(store)

    _backfill_evidence_links(ctx)

    work = ctx.citations["works"][0]
    assert work["candidates"][0]["evidence_ids"] == ["E0001", "E0003"]
    assert work["candidates"][1]["evidence_ids"] == ["E0002"]
    assert work["unknown"] == 2


async def test_finalizing_rejects_missing_evidence_ref(tmp_path: Path) -> None:
    store = prepare_session(tmp_path, "ses_final456", phase=Phase.WRITING_REPORT)
    store.write_document(
        "citations.json",
        {"schema_version": "1.0", "session_id": store.session_id, "works": [], "coverage": {}},
    )
    store.write_document("evidence.json", _evidence(store.session_id))
    store.write_document("report.md", _report(missing=True))

    outcome = await FinalizingPhase().run(_context(store))

    assert outcome.error is not None
    assert outcome.error.code.value == "INVALID_ARGUMENT"
    assert not (store.root / "evidence.csv").exists()


def _nested_evidence(session_id: str) -> dict:
    return {
        "session_id": session_id,
        "evidence": [
            {
                "evidence_id": "E0001",
                "session_id": session_id,
                "target": {"paper_id": "doi:10.1/x", "title": "X nested"},
                "citing": {
                    "paper_id": "doi:10.1/y",
                    "title": "Y nested",
                    "year": 2023,
                    "venue": "Venue",
                },
                "status": "verified",
                "verification": "fulltext",
                "relations": ["method_use"],
                "quote": "we adopt the method",
                "claim_zh": "使用了该方法",
                "author_assessment": {
                    "authors": [
                        {
                            "name": "Ada Lovelace",
                            "author_id": "openalex:A1",
                            "h_index": 45,
                            "cited_by_count": 8000,
                            "works_count": 120,
                        },
                        {
                            "name": "Second Author",
                            "author_id": "openalex:A2",
                            "h_index": 10,
                            "cited_by_count": 200,
                            "works_count": 30,
                        },
                    ],
                    "paper": {
                        "cited_by_count": 120,
                        "cited_by_percentile_year": 95,
                    },
                    "signals": ["author_h_index>=30", "paper_cited_by_count>=100"],
                    "is_high_impact_proxy": True,
                    "rules_version": "impact-v1",
                    "source": "openalex",
                },
                "source": {
                    "provider": "openalex_pdf",
                    "url": "https://example.invalid/x",
                    "version": "published",
                    "text_sha256": "sha256:t",
                    "pdf_sha256": "sha256:p",
                    "parser": "pymupdf",
                    "parser_version": "1",
                    "retrieved_at": "2026-12-05T00:00:00Z",
                },
            },
            {
                "evidence_id": "E0002",
                "session_id": session_id,
                "target": {"paper_id": "doi:10.1/x", "title": "X nested"},
                "citing": {
                    "paper_id": "doi:10.1/z",
                    "title": "Z nested",
                    "year": 2025,
                },
                "status": "needs_review",
                "verification": "metadata_only",
                "relations": ["unknown"],
                "claim_zh": "未核查",
            },
        ],
    }


async def test_finalizing_accepts_nested_target_citing_shape(tmp_path: Path) -> None:
    store = prepare_session(tmp_path, "ses_final789", phase=Phase.WRITING_REPORT)
    store.write_document(
        "citations.json",
        {"schema_version": "1.0", "session_id": store.session_id, "works": [], "coverage": {}},
    )
    store.write_document("evidence.json", _nested_evidence(store.session_id))
    store.write_document("report.md", _report(missing=False))

    outcome = await FinalizingPhase().run(_context(store))

    assert outcome.error is None
    assert outcome.next_phase == Phase.COMPLETED
    csv_text = store.read_document("evidence.csv")
    assert "E0001,doi:10.1/x,X nested,doi:10.1/y,Y nested,2023,Venue" in csv_text
    assert "E0002,doi:10.1/x,X nested,doi:10.1/z,Z nested,2025" in csv_text
    rows = list(csv.DictReader(csv_text.splitlines()))
    first_row = rows[0]
    assert first_row["author_name"] == "Ada Lovelace"
    assert first_row["author_is_high_impact"] == "True"
    assert first_row["author_signals"] == "author_h_index>=30;paper_cited_by_count>=100"
    assert first_row["author_h_index"] == "45"
    assert first_row["author_cited_by_count"] == "8000"
    assert first_row["paper_cited_by_count"] == "120"
    manifest = store.read_document("manifest.json")
    assert len(manifest["sources"]) == 1
    assert manifest["sources"][0]["text_sha256"] == "sha256:t"


async def test_finalizing_rejects_matrix_violation(tmp_path: Path) -> None:
    store = prepare_session(tmp_path, "ses_final999", phase=Phase.WRITING_REPORT)
    store.write_document(
        "citations.json",
        {"schema_version": "1.0", "session_id": store.session_id, "works": [], "coverage": {}},
    )
    store.write_document("evidence.json", _evidence(store.session_id))
    report = _report(missing=False).replace("使用了方法 [E0001]", "使用了方法 [E0002]")
    store.write_document("report.md", report)

    outcome = await FinalizingPhase().run(_context(store))

    assert outcome.error is not None
    assert outcome.error.code.value == "INVALID_ARGUMENT"
    reasons = {item["reason"] for item in outcome.error.details["issues"]}
    assert "needs_review_forbidden" in reasons
    assert not (store.root / "evidence.csv").exists()


async def test_finalizing_coverage_counts_instances_not_unique_papers(
    tmp_path: Path,
) -> None:
    """Same paper selected under two works: checked=2, unique attempts=1."""

    store = prepare_session(tmp_path, "ses_ftfinal1", phase=Phase.WRITING_REPORT)
    store.write_document(
        "citations.json",
        {
            "schema_version": "1.0",
            "session_id": store.session_id,
            "works": [
                {
                    "target_paper_id": "doi:10.1/x",
                    "target_title": "X",
                    "collected": True,
                    "candidates": [
                        {
                            "paper_id": "doi:10.1/y",
                            "citing_paper": {"paper_id": "doi:10.1/y"},
                            "fulltext_checked": True,
                        }
                    ],
                },
                {
                    "target_paper_id": "doi:10.1/z",
                    "target_title": "Z",
                    "collected": True,
                    "candidates": [
                        {
                            "paper_id": "doi:10.1/y",
                            "citing_paper": {"paper_id": "doi:10.1/y"},
                            "fulltext_checked": True,
                        }
                    ],
                },
            ],
            "coverage": {"fulltexts_total": 1, "fulltexts_done": 1},
        },
    )
    store.write_document("evidence.json", _evidence(store.session_id))
    store.write_document("report.md", _report(missing=False))

    outcome = await FinalizingPhase().run(_context(store))

    assert outcome.error is None
    assert outcome.next_phase == Phase.COMPLETED
    coverage = store.read_document("manifest.json")["coverage"]
    # Two candidate instances (same citing paper across two works) succeeded...
    assert coverage["fulltext_checked"] == 2
    # ...but only one unique paper was attempted.
    assert coverage["fulltexts_total"] == 1
    assert coverage["fulltexts_done"] == 1


def test_normalize_candidate_preserves_unknown_influential() -> None:
    candidate = _normalize_candidate(
        {
            "citing_paper": {"paper_id": "doi:10.1/x", "title": "X"},
            "is_influential": None,
        }
    )

    assert candidate["is_influential"] is None
    assert candidate["is_influential_available"] is False
