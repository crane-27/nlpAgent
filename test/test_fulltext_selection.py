"""Fulltext scheduling, deduplication and separate read/download budgets.

These tests exercise ``FetchingFulltextPhase`` directly, without running the
whole orchestrator.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from src.config import AppConfig
from src.core.budget import BudgetTracker
from src.core.errors import BudgetExhausted
from src.core.models import Budget, Phase, ScholarInput, SessionRequest, Scope
from src.core.orchestrator import PhaseContext
from src.core.phases import FetchingFulltextPhase, RecordingEvidencePhase, TriagingCitationsPhase, _fetch_table
from src.mcp_tools.cache import Cache
from src.web.query_parser import parse_prompt_heuristic

from helpers import FakeMCP, FakeLLM, build_completion, prepare_session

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
    budget: Budget | None = None,
) -> PhaseContext:
    budget = budget or Budget(max_llm_calls=10, max_tool_calls=10)
    request = SessionRequest(
        scholar=ScholarInput(name="Ada Lovelace"),
        scope={"max_fulltexts": max_fulltexts},
        budget=budget,
    )
    return PhaseContext(
        store=store,
        request=request,
        status=store.read_status(),
        budget=BudgetTracker(budget),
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
    budget: Budget | None = None,
):
    store = prepare_session(tmp_path, session_id, phase=Phase.FETCHING_FULLTEXT)
    store.write_document("citations.json", citations)
    config = AppConfig(runs_dir=str(tmp_path / "runs"))
    mcp = FakeMCP(handlers)
    ctx = _context(store, config, mcp, max_fulltexts=max_fulltexts, budget=budget)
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


async def test_candidate_without_paper_id_does_not_consume_slot(tmp_path: Path) -> None:
    """A missing ID cannot trigger a download or block the next paper."""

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
    assert calls == ["doi:10.1000/other"]
    stored = store.read_document("citations.json")
    work = stored["works"][0]
    assert work["candidates"][0]["fulltext_checked"] is False
    assert work["candidates"][0]["fulltext_error"] == "citing paper has no paper_id"
    assert work["candidates"][1]["fulltext_checked"]
    assert "fulltext_error" not in work["candidates"][1]
    assert work["fulltext_checked"] == 1
    assert stored["coverage"]["fulltexts_total"] == 1
    assert stored["coverage"]["fulltexts_done"] == 1


async def test_payload_error_is_backfilled_without_repeating_failed_paper(tmp_path: Path) -> None:
    """Backfill an unavailable paper from the same work."""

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
        if args["paper_id"].endswith("later"):
            return _fulltext_ok(args["paper_id"])
        return {"ok": False, "error": {"message": "pdf unavailable"}}

    outcome, store, _ = await _run(
        tmp_path,
        "ses_ftfail1",
        citations,
        {"get_fulltext": handler},
        max_fulltexts=1,
    )

    assert outcome.next_phase == Phase.RECORDING_EVIDENCE
    assert calls == ["doi:10.1000/failing", "doi:10.1000/later"]
    stored = store.read_document("citations.json")
    work = stored["works"][0]
    first, second = work["candidates"]
    assert first["fulltext_checked"] is False
    assert first["fulltext_error"] == "pdf unavailable"
    assert "fulltext_error" not in second
    assert second.get("fulltext_checked") is True
    assert work["fulltext_checked"] == 1
    assert stored["coverage"]["fulltext_download_attempts"] == 2
    assert stored["fulltext_ids"] == ["doi:10.1000/later"]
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
    """Unique successful reads are separate from attempts and work counts."""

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
    assert coverage["fulltexts_done"] == 1
    assert coverage["fulltext_download_attempts"] == 2
    assert coverage["fulltext_failures"] == 1
    assert stored["works"][0]["fulltext_checked"] == 1
    assert stored["works"][1]["fulltext_checked"] == 1

    # status.progress mirrors coverage and is persisted.
    persisted_status = store.read_status()
    assert persisted_status.progress.fulltexts_total == coverage["fulltexts_total"]
    assert persisted_status.progress.fulltexts_done == coverage["fulltexts_done"]
    assert ctx.status.progress.fulltexts_total == 2
    assert ctx.status.progress.fulltexts_done == 1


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


async def test_doi_case_variants_dedupe_to_one_fetch_and_update_both(
    tmp_path: Path,
) -> None:
    """Canonical paper id: DOI case must not defeat cross-work dedupe."""

    upper = _candidate("doi:10.1000/ABC", citation_count=200, year=2024)
    lower = _candidate("doi:10.1000/abc", citation_count=200, year=2024)
    citations = {
        "schema_version": "1.0",
        "works": [
            _work("doi:10.1000/target1", [upper]),
            _work("doi:10.1000/target2", [lower]),
        ],
        "coverage": {},
    }
    calls: list[str] = []

    def handler(args: dict) -> dict:
        calls.append(args["paper_id"])
        return _fulltext_ok(args["paper_id"])

    outcome, store, _ = await _run(
        tmp_path,
        "ses_ftcase1",
        citations,
        {"get_fulltext": handler},
        max_fulltexts=5,
    )

    assert outcome.next_phase == Phase.RECORDING_EVIDENCE
    # One canonical paper -> exactly one fetch.
    assert calls == ["doi:10.1000/abc"]
    stored = store.read_document("citations.json")
    for work in stored["works"]:
        candidate = work["candidates"][0]
        assert candidate["fulltext_checked"] is True
        assert work["fulltext_checked"] == 1
    assert stored["coverage"]["fulltexts_total"] == 1
    assert stored["coverage"]["fulltexts_done"] == 1


async def test_failure_clears_stale_success_fields(tmp_path: Path) -> None:
    """A failed re-fetch must not keep the previous fetch's success fields."""

    stale = _candidate("doi:10.1000/stale", citation_count=500, year=2025)
    stale.update(
        {
            "fulltext_checked": True,
            "text_sha256": "sha256:old-text",
            "pdf_sha256": "sha256:old-pdf",
            "parser": "grobid",
            "parser_version": "0.8",
            "fulltext_version": "preprint",
            "source": "arxiv_pdf",
        }
    )
    citations = {
        "schema_version": "1.0",
        "works": [_work("doi:10.1000/target", [stale])],
        "coverage": {},
    }

    def handler(args: dict) -> dict:
        return {"ok": False, "error": {"message": "pdf unavailable"}}

    outcome, store, _ = await _run(
        tmp_path,
        "ses_ftstale1",
        citations,
        {"get_fulltext": handler},
        max_fulltexts=1,
    )

    assert outcome.next_phase == Phase.RECORDING_EVIDENCE
    stored = store.read_document("citations.json")
    candidate = stored["works"][0]["candidates"][0]
    assert candidate["fulltext_checked"] is False
    assert candidate["fulltext_error"] == "pdf unavailable"
    for key in (
        "text_sha256",
        "pdf_sha256",
        "parser",
        "parser_version",
        "fulltext_version",
        "source",
    ):
        assert key not in candidate


@pytest.mark.parametrize("payload", [{"ok": True}, {"ok": True, "data": {}}])
async def test_ok_without_text_is_treated_as_failure(
    tmp_path: Path, payload: dict
) -> None:
    """``ok`` with no text hash fails and triggers backfill."""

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
        return payload

    outcome, store, _ = await _run(
        tmp_path,
        "ses_ftempty1",
        citations,
        {"get_fulltext": handler},
        max_fulltexts=1,
    )

    assert outcome.next_phase == Phase.RECORDING_EVIDENCE
    assert calls == ["doi:10.1000/failing", "doi:10.1000/later"]
    stored = store.read_document("citations.json")
    work = stored["works"][0]
    first, second = work["candidates"]
    assert first["fulltext_checked"] is False
    assert first["fulltext_error"] == "empty fulltext payload"
    assert second["fulltext_error"] == "empty fulltext payload"
    assert work["fulltext_checked"] == 0
    assert stored["coverage"]["fulltexts_total"] == 1
    assert stored["coverage"]["fulltexts_done"] == 0

    warnings = [
        event
        for event in store.read_events()
        if event.get("type") == "warning" and event.get("code") == "FULLTEXT_FAILED"
    ]
    assert len(warnings) == 2
    assert warnings[0]["message"] == "empty fulltext payload"


async def test_zero_max_fulltexts_makes_no_calls(tmp_path: Path) -> None:
    """A zero budget reports 0/0 without calling ``get_fulltext``."""

    candidate = _candidate("doi:10.1000/zero", citation_count=100, year=2024)
    citations = {
        "schema_version": "1.0",
        "works": [_work("doi:10.1000/target", [candidate])],
        "coverage": {},
    }
    calls: list[str] = []

    def handler(args: dict) -> dict:
        calls.append(args["paper_id"])
        return _fulltext_ok(args["paper_id"])

    outcome, store, ctx = await _run(
        tmp_path,
        "ses_ftzero1",
        citations,
        {"get_fulltext": handler},
        max_fulltexts=0,
    )

    assert outcome.next_phase == Phase.RECORDING_EVIDENCE
    assert calls == []
    stored = store.read_document("citations.json")
    assert stored["coverage"]["fulltexts_total"] == 0
    assert stored["coverage"]["fulltexts_done"] == 0
    assert store.read_status().progress.fulltexts_total == 0
    assert store.read_status().progress.fulltexts_done == 0
    assert ctx.status.progress.fulltexts_done == 0


async def test_budget_exhausted_persists_totals_before_first_attempt(
    tmp_path: Path,
) -> None:
    """Exhausting the tool budget on attempt 1 still leaves total/done on disk."""

    candidate = _candidate("doi:10.1000/expensive", citation_count=500, year=2025)
    citations = {
        "schema_version": "1.0",
        "works": [_work("doi:10.1000/target", [candidate])],
        "coverage": {"fulltexts_total": 99, "fulltexts_done": 99},
    }
    store = prepare_session(tmp_path, "ses_ftbudget1", phase=Phase.FETCHING_FULLTEXT)
    store.write_document("citations.json", citations)
    config = AppConfig(runs_dir=str(tmp_path / "runs"))
    mcp = FakeMCP({"get_fulltext": lambda args: _fulltext_ok(args["paper_id"])})
    ctx = _context(
        store,
        config,
        mcp,
        max_fulltexts=5,
        budget=Budget(max_llm_calls=10, max_tool_calls=0),
    )

    with pytest.raises(BudgetExhausted):
        await FetchingFulltextPhase().run(ctx)

    stored = store.read_document("citations.json")
    assert stored["coverage"]["fulltexts_total"] == 1
    assert stored["coverage"]["fulltexts_done"] == 0
    status = store.read_status()
    assert status.progress.fulltexts_total == 1
    assert status.progress.fulltexts_done == 0
    # The budget check fires before the handler; nothing was fetched.
    assert mcp.calls == []


def _schedule(tmp_path, works, handler, **options):
    store = prepare_session(tmp_path, phase=Phase.FETCHING_FULLTEXT)
    store.write_document("citations.json", {"works": works, "coverage": {}})
    config = AppConfig(runs_dir=str(tmp_path / "runs"), cache_dir=str(tmp_path / "cache"))
    ctx = _context(store, config, FakeMCP({"get_fulltext": handler}),
                   max_fulltexts=options.pop("max_fulltexts", 30),
                   budget=Budget(max_tool_calls=100))
    ctx.request.scope = Scope(max_fulltexts=ctx.request.scope.max_fulltexts, **options)
    return ctx


def _pool(n, width):
    return [_work(f"doi:10.1000/t{i}", [
        _candidate(f"doi:10.1000/c{i}-{j}", citation_count=(500 if i == 0 else 1))
        for j in range(width)]) for i in range(n)]


async def test_distribution_and_concurrency(tmp_path):
    running = peak = 0

    async def download(args):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(.01)
        running -= 1
        return _fulltext_ok(args["paper_id"])

    ctx = _schedule(tmp_path, _pool(5, 10), download, max_fulltexts=10, fulltext_concurrency=3)
    await FetchingFulltextPhase().run(ctx)
    assert [w["fulltext_checked"] for w in ctx.citations["works"]] == [2] * 5
    assert peak == 3 and len(ctx.mcp.calls) == 10
    assert ctx.citations["coverage"]["fulltext_not_attempted"] == 40
    assert "| 全局去重 | 0 | 10 | 10 | 0 | 40 | 0 | 10 | 0 |" in _fetch_table(ctx, [])


async def test_cache_is_free_for_downloads_and_verified(tmp_path):
    works = _pool(1, 3)
    cache = Cache(tmp_path / "cache")
    cache.connect()
    for i in range(1, 3):
        stored = cache.put_fulltext(paper_id=f"doi:10.1000/c0-{i}", version="submitted",
                                   parser="pymupdf", parser_version="1", text="document " * 40 + str(i),
                                   pdf_sha256=None, provider="arxiv_pdf", url=None)
        if i == 1:
            digest = stored["text_sha256"]
        else:
            (cache.root / stored["text_path"]).write_text("corrupt", encoding="utf8")
    cache.close()

    def read(args):
        assert args["source_sha256"] == digest
        payload = _fulltext_ok(args["paper_id"])
        payload["data"]["text_sha256"] = digest
        return payload

    ctx = _schedule(tmp_path, works, read, max_fulltexts=2, max_fulltext_downloads=0)
    await FetchingFulltextPhase().run(ctx)
    assert ctx.citations["fulltext_ids"] == ["doi:10.1000/c0-1"]
    assert len(ctx.mcp.calls) == 1
    assert ctx.status.progress.fulltext_cache_hits == 1
    assert ctx.status.progress.fulltext_download_attempts == 0


async def test_attempt_limit_is_independent(tmp_path):
    ctx = _schedule(tmp_path, _pool(3, 4), {"ok": False, "error": {"message": "offline"}},
                    max_fulltexts=6, max_fulltext_downloads=4, fulltext_concurrency=8)
    await FetchingFulltextPhase().run(ctx)
    assert ctx.status.progress.fulltexts_done == 0
    assert ctx.status.progress.fulltext_failures == 4
    assert ctx.citations["coverage"]["fulltext_not_attempted"] == 8
    assert ctx.citations["fulltext_ids"] == []
    assert len(ctx.mcp.calls) == 4


async def test_timeout_and_replacement(tmp_path):
    async def handle(args):
        if args["paper_id"].endswith("-0"):
            await asyncio.sleep(5)
        return _fulltext_ok(args["paper_id"])

    ctx = _schedule(tmp_path, _pool(1, 2), handle, max_fulltexts=1, fulltext_timeout_s=1)
    await FetchingFulltextPhase().run(ctx)
    assert len(ctx.mcp.calls) == 2
    assert ctx.citations["fulltext_ids"] == ["doi:10.1000/c0-1"]
    failed = next(e for e in ctx.store.read_events() if e.get("tool") == "get_fulltext")
    assert failed["error"]["code"] == "TIMEOUT" and failed["duration_ms"] >= 900


async def test_backfill_can_be_disabled(tmp_path):
    ctx = _schedule(tmp_path, _pool(1, 5), {"ok": False, "error": {"message": "offline"}},
                    max_fulltexts=2, fulltext_backfill=False, reuse_fulltext_cache=False)
    await FetchingFulltextPhase().run(ctx)
    assert len(ctx.mcp.calls) == 2
    assert all(args["refresh"] for _, args in ctx.mcp.calls)


async def test_supplement_uses_only_eligible_targets_and_balances(tmp_path):
    ctx = _schedule(tmp_path, _pool(2, 4), lambda args: _fulltext_ok(args["paper_id"]),
                    fulltexts_per_work=1, max_fulltexts=3)
    await FetchingFulltextPhase().run(ctx)
    assert ctx.status.progress.fulltexts_done == 2
    ctx.store.write_document("evidence.json", {"evidence": [
        {"evidence_id": "E0001", "status": "verified", "relations": ["extension"],
         "verification": "fulltext", "target_paper_id": "doi:10.1000/t0",
         "citing_paper_id": "doi:10.1000/c0-0"}]})
    ctx.llm = FakeLLM([build_completion(content="首轮完成"),
                       build_completion(content='{"indices":[1,0],"reason":"核实扩展线索"}'),
                       build_completion(content="补读完成")])
    await RecordingEvidencePhase().run(ctx)
    assert ctx.citations["fulltext_supplement"]["paper_ids"] == ["doi:10.1000/c1-2", "doi:10.1000/c1-1"]
    assert len(ctx.mcp.calls) == 3
    assert ctx.mcp.calls[-1][1]["paper_id"] == "doi:10.1000/c1-2"
    assert ctx.status.progress.fulltexts_done == 3
    assert ctx.status.progress.fulltext_download_attempts == 3
    assert ctx.budget.triage_llm_calls == 1


async def test_prefer_explicit_usage_over_survey(tmp_path):
    works = _pool(1, 2)
    works[0]["target_title"] = "F5-TTS: A Speech System"
    survey, method = works[0]["candidates"]
    survey["citing_paper"].update(title="A Survey of Speech Models", citation_count=1500)
    method["citing_paper"].update(title="Emotion Generation", abstract="We extend F5-TTS", citation_count=0)
    ctx = _schedule(tmp_path, works, lambda args: _fulltext_ok(args["paper_id"]), triage_top_k=1)
    await TriagingCitationsPhase().run(ctx)
    await FetchingFulltextPhase().run(ctx)
    assert ctx.citations["fulltext_ids"] == [method["paper_id"]]


def test_fulltext_settings_defaults_and_overrides():
    result = parse_prompt_heuristic("俞凯", defaults={"max_fulltexts": 8, "fulltext_concurrency": 2},
                                    overrides={"scope": {"max_fulltext_downloads": 0, "fulltext_backfill": False}})
    scope = Scope.model_validate(result["scope"])
    assert scope.max_fulltexts == 8 and scope.fulltext_concurrency == 2
    assert not scope.fulltext_backfill and scope.max_fulltext_downloads == 0
    assert scope.fulltext_timeout_s == 45 and scope.fulltexts_per_work == 5
