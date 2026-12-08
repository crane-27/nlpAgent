from __future__ import annotations

from pathlib import Path

import pytest

from src.config import AppConfig
from src.core.budget import BudgetTracker
from src.core.models import Budget, Phase, SessionRequest
from src.core.orchestrator import PhaseContext
from src.core.phases import EnrichingImpactPhase

from helpers import FakeMCP, prepare_session

pytestmark = pytest.mark.anyio


def _citations(candidate: dict) -> dict:
    return {
        "schema_version": "1.0",
        "works": [
            {
                "target_paper_id": "doi:10.1000/target",
                "target_title": "Target",
                "candidates": [candidate],
            }
        ],
        "coverage": {},
    }


def _candidate() -> dict:
    return {
        "paper_id": "doi:10.1000/citing",
        "title": "Citing Paper",
        "selected": True,
        "citing_paper": {
            "paper_id": "doi:10.1000/citing",
            "title": "Citing Paper",
            "year": 2024,
            "source": "openalex",
            "citation_count": 120,
            "cited_by_percentile_year": {"min": 95, "max": 96},
            "authors": [
                {
                    "name": "Ada Lovelace",
                    "author_id": "openalex:A1",
                    "author_position": "first",
                    "is_corresponding": True,
                    "institutions": ["Analytical Engine Lab"],
                },
                {
                    "name": "Bob Missing",
                    "author_id": "openalex:A404",
                },
            ],
        },
    }


def _context(store, config: AppConfig, mcp: FakeMCP) -> PhaseContext:
    raw_request = store.read_request()
    request = SessionRequest.model_validate(
        {key: value for key, value in raw_request.items() if key in SessionRequest.model_fields}
    )
    return PhaseContext(
        store=store,
        request=request,
        status=store.read_status(),
        budget=BudgetTracker(Budget()),
        llm=None,  # type: ignore[arg-type]
        mcp=mcp,
        config=config,
        citations=store.read_document("citations.json"),
    )


AUTHOR_RESPONSE = {
    "ok": True,
    "data": {
        "authors": [
            {
                "author_id": "openalex:A1",
                "name": "Ada Lovelace",
                "h_index": 45,
                "cited_by_count": 8000,
                "works_count": 120,
                "affiliations": ["Analytical Engine Lab"],
                "summary_stats": {"h_index": 45},
                "sources": ["openalex"],
            }
        ],
        "missing": ["openalex:A404"],
    },
    "meta": {
        "provider": "openalex",
        "api_usage": [{"provider": "openalex", "count": 1, "cost_usd": 0.0001}],
    },
}


async def test_impact_phase_records_metrics_signals_and_missing_authors(
    tmp_path: Path,
) -> None:
    store = prepare_session(tmp_path, "ses_impact1", phase=Phase.ENRICHING_IMPACT)
    store.write_document("citations.json", _citations(_candidate()))
    config = AppConfig(
        runs_dir=str(tmp_path / "runs"),
        impact={
            "author_h_index": 30,
            "author_cited_by_count": 5000,
            "paper_cited_by_count": 100,
        },
    )
    mcp = FakeMCP({"get_authors": lambda args: AUTHOR_RESPONSE})

    outcome = await EnrichingImpactPhase().run(_context(store, config, mcp))

    assert outcome.next_phase == Phase.FETCHING_FULLTEXT
    candidate = store.read_document("citations.json")["works"][0]["candidates"][0]
    importance = candidate["importance"]
    assert importance["source"] == "openalex"
    assert importance["rules_version"] == "impact-v1"
    assert importance["paper"] == {
        "cited_by_count": 120,
        "cited_by_percentile_year": 96,
    }
    first, second = importance["authors"]
    assert first == {
        "name": "Ada Lovelace",
        "author_id": "openalex:A1",
        "h_index": 45,
        "cited_by_count": 8000,
        "works_count": 120,
        "affiliations": ["Analytical Engine Lab"],
        "author_position": "first",
        "is_corresponding": True,
    }
    assert second["author_id"] == "openalex:A404"
    assert second["h_index"] is None
    assert importance["signals"] == [
        "author_h_index>=30",
        "author_cited_by_count>=5000",
        "paper_cited_by_count>=100",
    ]
    assert importance["is_high_impact_proxy"] is True
    assert store.read_document("citations.json")["coverage"]["impact_enriched"] == 1


async def test_impact_phase_without_thresholds_keeps_raw_metrics_only(
    tmp_path: Path,
) -> None:
    store = prepare_session(tmp_path, "ses_impact2", phase=Phase.ENRICHING_IMPACT)
    store.write_document("citations.json", _citations(_candidate()))
    config = AppConfig(runs_dir=str(tmp_path / "runs"))
    mcp = FakeMCP({"get_authors": lambda args: AUTHOR_RESPONSE})

    await EnrichingImpactPhase().run(_context(store, config, mcp))

    importance = store.read_document("citations.json")["works"][0]["candidates"][0][
        "importance"
    ]
    assert importance["authors"][0]["h_index"] == 45
    assert importance["signals"] == []
    assert "is_high_impact_proxy" not in importance


async def test_impact_phase_survives_get_authors_failure(tmp_path: Path) -> None:
    store = prepare_session(tmp_path, "ses_impact3", phase=Phase.ENRICHING_IMPACT)
    store.write_document("citations.json", _citations(_candidate()))
    config = AppConfig(runs_dir=str(tmp_path / "runs"))
    mcp = FakeMCP(
        {
            "get_authors": {
                "ok": False,
                "error": {"code": "UPSTREAM_ERROR", "message": "openalex down"},
            }
        }
    )

    outcome = await EnrichingImpactPhase().run(_context(store, config, mcp))

    assert outcome.next_phase == Phase.FETCHING_FULLTEXT
    importance = store.read_document("citations.json")["works"][0]["candidates"][0][
        "importance"
    ]
    assert importance["authors"][0]["author_id"] == "openalex:A1"
    assert importance["authors"][0]["h_index"] is None
    assert importance["paper"]["cited_by_count"] == 120
    assert any(
        event.get("code") == "IMPACT_ENRICH_FAILED" for event in store.read_events()
    )
