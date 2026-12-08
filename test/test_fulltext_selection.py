"""C group: fulltext fetching uses one global ranked, deduped pool.

These tests exercise ``FetchingFulltextPhase`` directly, without running the
whole orchestrator.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.config import AppConfig
from src.core.budget import BudgetTracker
from src.core.models import Budget, Phase, ScholarInput, SessionRequest
from src.core.orchestrator import PhaseContext
from src.core.phases import FetchingFulltextPhase

from helpers import FakeMCP, prepare_session

pytestmark = pytest.mark.anyio


def _candidate(
    paper_id: str | None,
    *,
    citation_count: int = 10,
    year: int = 2020,
) -> dict:
    citing = {
        "title": "Citing Paper",
        "year": year,
        "source": "openalex",
        "citation_count": citation_count,
    }
    candidate: dict = {"selected": True, "citing_paper": citing, "contexts": []}
    if paper_id is not None:
        citing["paper_id"] = paper_id
        candidate["paper_id"] = paper_id
        candidate["title"] = paper_id
    else:
        candidate["title"] = "No ID"
    return candidate


def _work(target_paper_id: str, candidates: list[dict]) -> dict:
    return {
        "target_paper_id": target_paper_id,
        "target_title": target_paper_id,
        "candidates": candidates,
    }


def _fulltext_ok(paper_id: str) -> dict:
    return {
        "ok": True,
        "data": {
            "paper_id": paper_id,
            "version": "published",
            "source": "openalex_pdf",
            "text_sha256": "sha256:" + "a" * 64,
            "pdf_sha256": "sha256:" + "b" * 64,
            "parser": "pymupdf",
            "parser_version": "test",
        },
    }


def _context(
    store,
    config: AppConfig,
    mcp: FakeMCP,
    *,
    max_fulltexts: int,
) -> PhaseContext:
    request = SessionRequest(
        scholar=ScholarInput(name="Ada Lovelace"),
        scope={"max_fulltexts": max_fulltexts},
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
        citations=store.read_document("citations.json"),
    )


async def _run(
    tmp_path: Path,
    session_id: str,
    citations: dict,
    handlers: dict,
    *,
    max_fulltexts: int,
):
    store = prepare_session(tmp_path, session_id, phase=Phase.FETCHING_FULLTEXT)
    store.write_document("citations.json", citations)
    config = AppConfig(runs_dir=str(tmp_path / "runs"))
    mcp = FakeMCP(handlers)
    ctx = _context(store, config, mcp, max_fulltexts=max_fulltexts)
    outcome = await FetchingFulltextPhase().run(ctx)
    return outcome, store, ctx


async def test_global_rank_prefers_high_score_from_later_work(tmp_path: Path) -> None:
    """C1/C2: work order must not consume the quota before global ranking."""

    low = [
        _candidate(f"doi:10.1000/low{i}", citation_count=1, year=2015)
        for i in range(3)
    ]
    high = _candidate("doi:10.1000/high", citation_count=500, year=2025)
    citations = {
        "schema_version": "1.0",
        "works": [
            _work("doi:10.1000/target1", low),
            _work("doi:10.1000/target2", [high]),
        ],
        "coverage": {},
    }
    calls: list[str] = []

    def handler(args: dict) -> dict:
        calls.append(args["paper_id"])
        return _fulltext_ok(args["paper_id"])

    outcome, store, _ = await _run(
        tmp_path, "ses_ftrank1", citations, {"get_fulltext": handler}, max_fulltexts=1
    )

    assert outcome.next_phase == Phase.RECORDING_EVIDENCE
    assert calls == ["doi:10.1000/high"]
    stored = store.read_document("citations.json")
    assert stored["works"][0]["fulltext_checked"] == 0
    assert stored["works"][1]["fulltext_checked"] == 1
    assert stored["coverage"]["fulltexts_total"] == 1
    assert stored["coverage"]["fulltexts_done"] == 1


async def test_same_citing_paper_fetched_once_and_updates_all_works(
    tmp_path: Path,
) -> None:
    """C3: dedupe by canonical citing paper id, no double counting."""

    shared_a = _candidate("doi:10.1000/shared", citation_count=200, year=2024)
    shared_b = _candidate("doi:10.1000/shared", citation_count=200, year=2024)
    citations = {
        "schema_version": "1.0",
        "works": [
            _work("doi:10.1000/target1", [shared_a]),
            _work("doi:10.1000/target2", [shared_b]),
        ],
        "coverage": {},
    }
    calls: list[str] = []

    def handler(args: dict) -> dict:
        calls.append(args["paper_id"])
        return _fulltext_ok(args["paper_id"])

    outcome, store, _ = await _run(
        tmp_path,
        "ses_ftdedupe1",
        citations,
        {"get_fulltext": handler},
        max_fulltexts=5,
    )

    assert outcome.next_phase == Phase.RECORDING_EVIDENCE
    assert calls == ["doi:10.1000/shared"]
    stored = store.read_document("citations.json")
    for work in stored["works"]:
        candidate = work["candidates"][0]
        assert candidate["fulltext_checked"] is True
        assert candidate["parser"] == "pymupdf"
        assert work["fulltext_checked"] == 1
    # One unique paper, so one slot used, not two.
    assert stored["coverage"]["fulltexts_total"] == 1
    assert stored["coverage"]["fulltexts_done"] == 1


async def test_candidate_without_paper_id_consumes_slot(tmp_path: Path) -> None:
    """C4: no paper_id -> no fetch, slot still spent, error recorded."""

    no_id = _candidate(None, citation_count=500, year=2025)
    has_id = _candidate("doi:10.1000/other", citation_count=1, year=2015)
    citations = {
        "schema_version": "1.0",
        "works": [_work("doi:10.1000/target", [no_id, has_id])],
        "coverage": {},
    }
    calls: list[str] = []

    def handler(args: dict) -> dict:
        calls.append(args["paper_id"])
        return _fulltext_ok(args["paper_id"])

    outcome, store, _ = await _run(
        tmp_path,
        "ses_ftnoid1",
        citations,
        {"get_fulltext": handler},
        max_fulltexts=1,
    )

    assert outcome.next_phase == Phase.RECORDING_EVIDENCE
    assert calls == []
    stored = store.read_document("citations.json")
    work = stored["works"][0]
    assert work["candidates"][0]["fulltext_checked"] is False
    assert work["candidates"][0]["fulltext_error"] == "citing paper has no paper_id"
    # The next candidate must not backfill the spent slot.
    assert "fulltext_error" not in work["candidates"][1]
    assert work["fulltext_checked"] == 0
    assert stored["coverage"]["fulltexts_total"] == 1
    assert stored["coverage"]["fulltexts_done"] == 1


async def test_payload_error_is_not_retried_or_backfilled(tmp_path: Path) -> None:
    """C4: a failed fetch consumes its slot; later candidates are not pulled."""

    failing = _candidate("doi:10.1000/failing", citation_count=500, year=2025)
    later = _candidate("doi:10.1000/later", citation_count=1, year=2015)
    citations = {
        "schema_version": "1.0",
        "works": [_work("doi:10.1000/target", [failing, later])],
        "coverage": {},
    }
    calls: list[str] = []

    def handler(args: dict) -> dict:
        calls.append(args["paper_id"])
        return {"ok": False, "error": {"message": "pdf unavailable"}}

    outcome, store, _ = await _run(
        tmp_path,
        "ses_ftfail1",
        citations,
        {"get_fulltext": handler},
        max_fulltexts=1,
    )

    assert outcome.next_phase == Phase.RECORDING_EVIDENCE
    # No retry: exactly one attempt, and no backfill of the failed slot.
    assert calls == ["doi:10.1000/failing"]
    stored = store.read_document("citations.json")
    work = stored["works"][0]
    first, second = work["candidates"]
    assert first["fulltext_checked"] is False
    assert first["fulltext_error"] == "pdf unavailable"
    assert "fulltext_error" not in second
    assert second.get("fulltext_checked") is not True
    assert work["fulltext_checked"] == 0
    assert stored["coverage"]["fulltexts_total"] == 1
    assert stored["coverage"]["fulltexts_done"] == 1

    warnings = [
        event
        for event in store.read_events()
        if event.get("type") == "warning" and event.get("code") == "FULLTEXT_FAILED"
    ]
    assert len(warnings) == 1


async def test_progress_coverage_and_work_counts_stay_consistent(
    tmp_path: Path,
) -> None:
    """C5: unique-attempt counts, work fulltext_checked from candidates."""

    shared_a = _candidate("doi:10.1000/shared", citation_count=300, year=2024)
    unique_a = _candidate("doi:10.1000/unique", citation_count=200, year=2023)
    shared_b = _candidate("doi:10.1000/shared", citation_count=300, year=2024)
    citations = {
        "schema_version": "1.0",
        "works": [
            _work("doi:10.1000/target1", [shared_a, unique_a]),
            _work("doi:10.1000/target2", [shared_b]),
        ],
        "coverage": {},
    }
    calls: list[str] = []

    def handler(args: dict) -> dict:
        paper_id = args["paper_id"]
        calls.append(paper_id)
        if paper_id == "doi:10.1000/unique":
            return {"ok": False, "error": {"message": "no pdf"}}
        return _fulltext_ok(paper_id)

    outcome, store, ctx = await _run(
        tmp_path,
        "ses_ftconsist1",
        citations,
        {"get_fulltext": handler},
        max_fulltexts=10,
    )

    assert outcome.next_phase == Phase.RECORDING_EVIDENCE
    # Two unique papers (shared is deduped across works), both attempted.
    assert sorted(calls) == ["doi:10.1000/shared", "doi:10.1000/unique"]

    stored = store.read_document("citations.json")
    coverage = stored["coverage"]
    assert coverage["fulltexts_total"] == 2
    assert coverage["fulltexts_done"] == 2
    assert stored["works"][0]["fulltext_checked"] == 1
    assert stored["works"][1]["fulltext_checked"] == 1

    # status.progress mirrors coverage and is persisted.
    persisted_status = store.read_status()
    assert persisted_status.progress.fulltexts_total == coverage["fulltexts_total"]
    assert persisted_status.progress.fulltexts_done == coverage["fulltexts_done"]
    assert ctx.status.progress.fulltexts_total == 2
    assert ctx.status.progress.fulltexts_done == 2


async def test_total_is_capped_by_max_fulltexts(tmp_path: Path) -> None:
    """C5: total == min(unique papers, max_fulltexts)."""

    candidates = [
        _candidate(f"doi:10.1000/p{i}", citation_count=100 + i, year=2024)
        for i in range(4)
    ]
    citations = {
        "schema_version": "1.0",
        "works": [_work("doi:10.1000/target", candidates)],
        "coverage": {},
    }
    calls: list[str] = []

    def handler(args: dict) -> dict:
        calls.append(args["paper_id"])
        return _fulltext_ok(args["paper_id"])

    outcome, store, ctx = await _run(
        tmp_path,
        "ses_ftcap1",
        citations,
        {"get_fulltext": handler},
        max_fulltexts=2,
    )

    assert outcome.next_phase == Phase.RECORDING_EVIDENCE
    assert len(calls) == 2
    stored = store.read_document("citations.json")
    assert stored["coverage"]["fulltexts_total"] == 2
    assert stored["coverage"]["fulltexts_done"] == 2
    assert store.read_status().progress.fulltexts_total == 2
    assert ctx.status.progress.fulltexts_done == 2
