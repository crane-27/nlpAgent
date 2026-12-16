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

    assert outcome.next_phase == Phase.TRIAGING_CITATIONS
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
        "role": "first_and_corresponding",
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

    assert outcome.next_phase == Phase.TRIAGING_CITATIONS
    importance = store.read_document("citations.json")["works"][0]["candidates"][0][
        "importance"
    ]
    assert importance["authors"][0]["author_id"] == "openalex:A1"
    assert importance["authors"][0]["h_index"] is None
    assert importance["paper"]["cited_by_count"] == 120
    assert any(
        event.get("code") == "IMPACT_ENRICH_FAILED" for event in store.read_events()
    )


def _triage_candidate(paper_id: str, *, importance: dict | None = None) -> dict:
    candidate = {
        "paper_id": paper_id,
        "title": paper_id,
        "citing_paper": {
            "paper_id": paper_id,
            "title": paper_id,
            "year": 2020,
            "source": "openalex",
            "citation_count": 0,
            "abstract": "",
        },
    }
    if importance is not None:
        candidate["importance"] = importance
    return candidate


async def test_openalex_triage_uses_openalex_profile_and_impact_tiebreak(
    tmp_path: Path,
) -> None:
    from src.core.phases import TRIAGE_PROFILE_OPENALEX, TriagingCitationsPhase

    store = prepare_session(tmp_path, "ses_triage1", phase=Phase.TRIAGING_CITATIONS)
    store.write_document(
        "citations.json",
        {
            "schema_version": "1.0",
            "works": [
                {
                    "target_paper_id": "doi:10.1000/target",
                    "candidates": [
                        _triage_candidate("doi:10.1000/plain"),
                        _triage_candidate(
                            "doi:10.1000/high",
                            importance={
                                "authors": [{"h_index": 50}],
                                "paper": {"cited_by_count": 120},
                                "signals": ["author_h_index>=30"],
                                "is_high_impact_proxy": True,
                            },
                        ),
                    ],
                }
            ],
            "coverage": {},
        },
    )
    config = AppConfig(runs_dir=str(tmp_path / "runs"))
    request = SessionRequest(
        scholar={"name": "Ada Lovelace"},
        scope={"triage_top_k": 1},
    )
    mcp = FakeMCP({})
    context = _context(store, config, mcp)
    context.request = request

    outcome = await TriagingCitationsPhase().run(context)

    assert outcome.next_phase == Phase.FETCHING_FULLTEXT
    citations = store.read_document("citations.json")
    assert citations["triage_profile"] == TRIAGE_PROFILE_OPENALEX
    candidates = citations["works"][0]["candidates"]
    assert candidates[0]["paper_id"] == "doi:10.1000/high"
    assert candidates[0]["selected"] is True
    assert candidates[1]["selected"] is False
    assert candidates[0]["triage_score"] == candidates[1]["triage_score"]


def test_openalex_triage_score_ignores_s2_only_signals() -> None:
    from src.core.phases import _triage_score

    candidate = {
        "is_influential": True,
        "intents": ["methodology"],
        "contexts": ["we adopt the method"],
        "citing_paper": {
            "year": 2024,
            "abstract": "we adopt the method",
            "citation_count": 0,
        },
    }
    assert _triage_score(candidate, s2_enabled=True) > _triage_score(
        candidate, s2_enabled=False
    )
    assert _triage_score(candidate, s2_enabled=False) <= 1.5


def test_actual_s2_contexts_available_uses_collected_works() -> None:
    from types import SimpleNamespace

    from src.core.phases import _actual_s2_contexts_available

    context = SimpleNamespace(
        config=SimpleNamespace(s2_enabled=True),
        citations={
            "works": [
                {"collected": True, "contexts_available": False},
                {"collected": True, "contexts_available": True},
            ]
        },
    )
    assert _actual_s2_contexts_available(context) is False

    context.citations["works"][0]["contexts_available"] = True
    assert _actual_s2_contexts_available(context) is True

    context.config.s2_enabled = False
    assert _actual_s2_contexts_available(context) is False


async def test_impact_phase_enriches_pretriage_pool_before_selection(
    tmp_path: Path,
) -> None:
    store = prepare_session(tmp_path, "ses_impact4", phase=Phase.ENRICHING_IMPACT)
    first = _triage_candidate("doi:10.1000/one")
    first["citing_paper"]["authors"] = [
        {"name": "One", "author_id": "openalex:A1"}
    ]
    second = _triage_candidate("doi:10.1000/two")
    second["citing_paper"]["authors"] = [
        {"name": "Two", "author_id": "openalex:A2"}
    ]
    store.write_document(
        "citations.json",
        {
            "schema_version": "1.0",
            "works": [
                {
                    "target_paper_id": "doi:10.1000/target",
                    "candidates": [first, second],
                }
            ],
            "coverage": {},
        },
    )
    config = AppConfig(runs_dir=str(tmp_path / "runs"))
    mcp = FakeMCP(
        {
            "get_authors": lambda args: {
                "ok": True,
                "data": {
                    "authors": [
                        {
                            "author_id": author_id,
                            "name": author_id,
                            "h_index": 40,
                            "cited_by_count": 5000,
                            "works_count": 100,
                            "sources": ["openalex"],
                        }
                        for author_id in args["author_ids"]
                    ],
                    "missing": [],
                },
                "meta": {"provider": "openalex", "api_usage": []},
            }
        }
    )

    context = _context(store, config, mcp)
    context.request = SessionRequest(
        scholar={"name": "Ada Lovelace"},
        scope={"triage_top_k": 1},
    )
    outcome = await EnrichingImpactPhase().run(context)

    assert outcome.next_phase == Phase.TRIAGING_CITATIONS
    citations = store.read_document("citations.json")
    candidates = citations["works"][0]["candidates"]
    assert all(candidate.get("impact_pool") is True for candidate in candidates)
    assert all(candidate.get("importance") for candidate in candidates)
    assert citations["coverage"]["impact_enriched"] == 2


def test_impact_signals_include_corresponding_author_with_role_signal() -> None:
    from types import SimpleNamespace

    from src.core.phases import _impact_signals

    authors = [
        {
            "name": "First Author",
            "author_position": "first",
            "is_corresponding": False,
            "h_index": 5,
            "cited_by_count": 100,
        },
        {
            "name": "Corresponding Author",
            "author_position": "last",
            "is_corresponding": True,
            "h_index": 80,
            "cited_by_count": 9000,
        },
    ]
    impact = SimpleNamespace(
        author_h_index=30,
        author_cited_by_count=5000,
        paper_cited_by_count=100,
    )

    signals, high_impact = _impact_signals(authors, 10, impact)

    assert "author_h_index>=30" in signals
    assert "author_cited_by_count>=5000" in signals
    assert "corresponding_author_high_impact" in signals
    assert high_impact is True


def test_missing_roles_preserve_plan_c_for_works_and_include_corresponding_for_citing() -> None:
    from types import SimpleNamespace

    from src.core.phases import (
        _impact_signals,
        _important_authors,
        _primary_author,
    )

    authors = [
        {
            "name": "Corresponding",
            "is_corresponding": True,
            "h_index": 80,
            "cited_by_count": 9000,
        },
        {
            "name": "Coauthor",
            "is_corresponding": None,
            "h_index": 5,
            "cited_by_count": 100,
        },
    ]
    impact = SimpleNamespace(
        author_h_index=30,
        author_cited_by_count=5000,
        paper_cited_by_count=100,
    )

    important = _important_authors(authors)
    assert [author["name"] for author in important] == ["Coauthor"]
    assert _primary_author(important)["name"] == "Coauthor"
    signals, high_impact = _impact_signals(authors, 0, impact)
    assert "author_h_index>=30" in signals
    assert "corresponding_author_high_impact" in signals
    assert high_impact is True

    all_corresponding = [
        {"name": "Only", "author_position": "last", "is_corresponding": True}
    ]
    assert _important_authors(all_corresponding) == []
    assert _primary_author([]) == {}


def test_impact_tiebreak_and_sort_key_include_corresponding_h_index() -> None:
    from src.core.phases import _candidate_sort_key, _impact_tiebreak

    candidate = {
        "citing_paper": {"paper_id": "doi:10.1000/a", "year": 2020},
        "importance": {
            "authors": [
                {
                    "name": "First Author",
                    "author_position": "first",
                    "is_corresponding": False,
                    "h_index": 5,
                },
                {
                    "name": "Corresponding Author",
                    "author_position": "last",
                    "is_corresponding": True,
                    "h_index": 80,
                },
            ],
            "paper": {"cited_by_count": 10},
            "signals": [],
        },
    }
    lower_first = {
        "citing_paper": {"paper_id": "doi:10.1000/b", "year": 2020},
        "importance": {
            "authors": [
                {
                    "name": "Another First",
                    "author_position": "first",
                    "is_corresponding": False,
                    "h_index": 10,
                }
            ],
            "paper": {"cited_by_count": 10},
            "signals": [],
        },
    }

    assert _impact_tiebreak(candidate) == (0, 0, 80, 10)
    assert _candidate_sort_key(candidate, s2_enabled=False) < _candidate_sort_key(
        lower_first, s2_enabled=False
    )


def test_evidence_row_primary_author_is_first_and_notable_captures_corresponding() -> None:
    from src.core.phases import EVIDENCE_CSV_COLUMNS, _evidence_row

    evidence = {
        "evidence_id": "E0001",
        "author_assessment": {
            "authors": [
                {
                    "name": "First Author",
                    "author_position": "first",
                    "is_corresponding": False,
                    "h_index": 5,
                    "cited_by_count": 100,
                },
                {
                    "name": "Corresponding Author",
                    "author_position": "last",
                    "is_corresponding": True,
                    "h_index": 80,
                    "cited_by_count": 9000,
                },
            ]
        },
    }

    row = dict(zip(EVIDENCE_CSV_COLUMNS, _evidence_row(evidence)))

    assert row["author_name"] == "First Author"
    assert row["author_role"] == "first"
    assert row["author_h_index"] == 5
    assert row["author_cited_by_count"] == 100
    assert row["notable_author"] == "Corresponding Author"
    assert row["notable_author_role"] == "corresponding"


def test_evidence_row_selects_corresponding_when_no_first_author_exists() -> None:
    from src.core.phases import EVIDENCE_CSV_COLUMNS, _evidence_row

    evidence = {
        "evidence_id": "E0001",
        "author_name": "Legacy Name",
        "author_h_index": 80,
        "author_assessment": {
            "authors": [
                {
                    "name": "Corresponding Author",
                    "author_position": "last",
                    "is_corresponding": True,
                    "h_index": 80,
                }
            ]
        },
    }

    row = dict(zip(EVIDENCE_CSV_COLUMNS, _evidence_row(evidence)))

    assert row["author_name"] == "Corresponding Author"
    assert row["author_role"] == "corresponding"
    assert row["author_h_index"] == 80


def test_backfill_author_assessment_overrides_wrong_structure(tmp_path: Path) -> None:
    from src.core.phases import RecordingEvidencePhase

    store = prepare_session(
        tmp_path, "ses_backfill1", phase=Phase.RECORDING_EVIDENCE
    )
    importance = {
        "authors": [
            {
                "name": "First Author",
                "author_id": "openalex:A1",
                "author_position": "first",
                "is_corresponding": False,
                "h_index": 5,
            }
        ],
        "paper": {"cited_by_count": 10},
        "signals": [],
        "source": "openalex",
    }
    store.write_document(
        "citations.json",
        {
            "schema_version": "1.0",
            "works": [
                {
                    "target_paper_id": "doi:10.1000/target",
                    "candidates": [
                        {
                            "paper_id": "doi:10.1000/citing",
                            "importance": importance,
                        }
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
                    "status": "verified",
                    "target_paper_id": "doi:10.1000/target",
                    "citing_paper_id": "doi:10.1000/citing",
                    "author_assessment": {"authors": [{"name": "Wrong", "h_index": 80}]},
                },
                {
                    "evidence_id": "E0002",
                    "status": "verified",
                    "target_paper_id": "doi:10.1000/target",
                    "citing_paper_id": "doi:10.1000/other",
                    "author_assessment": {"authors": [{"name": "Keep"}]},
                },
                {
                    "evidence_id": "E0003",
                    "status": "verified",
                    "target_paper_id": "doi:10.1000/target",
                    "citing_paper_id": "doi:10.1000/citing",
                },
            ],
        },
    )
    config = AppConfig(runs_dir=str(tmp_path / "runs"))
    context = _context(store, config, FakeMCP({}))

    RecordingEvidencePhase()._backfill_author_assessment(context)

    evidence = store.read_document("evidence.json")["evidence"]
    assert evidence[0]["author_assessment"] == importance
    assert evidence[1]["author_assessment"] == {}  # no matching candidate, no trusted metrics
    assert evidence[2]["author_assessment"] == importance


def test_importance_source_uses_only_current_candidate_citing_authors() -> None:
    from types import SimpleNamespace

    from src.core.phases import _build_importance

    context = SimpleNamespace(config=SimpleNamespace(impact=None))
    candidate = {
        "paper_id": "doi:10.1000/citing",
        "citing_paper": {
            "paper_id": "doi:10.1000/citing",
            "citation_count": 10,
            "source": "openalex",
            "authors": [
                {
                    "name": "First Author",
                    "author_id": "openalex:A1",
                    "author_position": "first",
                    "is_corresponding": False,
                },
                {
                    "name": "Corresponding Author",
                    "author_id": "openalex:A2",
                    "author_position": "last",
                    "is_corresponding": True,
                },
            ],
        },
    }
    metrics_by_id = {
        # Another candidate's metrics must not leak into this candidate.
        "openalex:A9": {"sources": ["openalex"], "h_index": 80},
    }

    importance = _build_importance(context, candidate, metrics_by_id)

    assert importance["source"] == "unknown"
    assert "is_high_impact_proxy" not in importance
    assert importance["signals"] == []

    # Corresponding author metrics ARE counted for citing-paper impact.
    metrics_by_id["openalex:A2"] = {"sources": ["openalex"], "h_index": 80}
    enriched = _build_importance(context, candidate, metrics_by_id)
    assert enriched["source"] == "openalex"


async def test_impact_coverage_counts_only_successful_enrichment(
    tmp_path: Path,
) -> None:
    store = prepare_session(tmp_path, "ses_impact5", phase=Phase.ENRICHING_IMPACT)
    first = _triage_candidate("doi:10.1000/one")
    first["selected"] = True
    first["citing_paper"]["authors"] = [
        {"name": "One", "author_id": "openalex:A1", "author_position": "first"}
    ]
    second = _triage_candidate("doi:10.1000/two")
    second["selected"] = True
    second["citing_paper"]["authors"] = [
        {"name": "Two", "author_id": "openalex:A404", "author_position": "first"}
    ]
    store.write_document(
        "citations.json",
        {
            "schema_version": "1.0",
            "works": [
                {
                    "target_paper_id": "doi:10.1000/target",
                    "candidates": [first, second],
                }
            ],
            "coverage": {},
        },
    )
    config = AppConfig(runs_dir=str(tmp_path / "runs"))
    mcp = FakeMCP(
        {
            "get_authors": lambda args: {
                "ok": True,
                "data": {
                    "authors": [
                        {
                            "author_id": "openalex:A1",
                            "name": "One",
                            "h_index": 42,
                            "cited_by_count": 9000,
                            "works_count": 100,
                            "sources": ["openalex"],
                        }
                    ],
                    "missing": ["openalex:A404"],
                },
                "meta": {"provider": "openalex", "api_usage": []},
            }
        }
    )

    await EnrichingImpactPhase().run(_context(store, config, mcp))

    coverage = store.read_document("citations.json")["coverage"]
    assert coverage["impact_pool"] == 2
    assert coverage["impact_enriched"] == 1


def test_finalizing_coverage_does_not_inflate_impact_enriched() -> None:
    from src.core.phases import FinalizingPhase

    citations = {
        "coverage": {"impact_pool": 2, "impact_enriched": 2},
        "works": [
            {
                "candidates": [
                    {
                        "impact_pool": True,
                        "importance": {"authors": [{"h_index": 5}]},
                    },
                    {
                        "impact_pool": True,
                        "importance": {"authors": [{"h_index": None}]},
                    },
                ]
            }
        ],
    }

    coverage = FinalizingPhase()._coverage(None, citations, [])

    assert coverage["impact_pool"] == 2
    assert coverage["impact_enriched"] == 1


def test_loose_bool_corresponding_flags_are_normalized() -> None:
    from src.core.phases import _important_authors

    authors = [
        {
            "name": "First Corresponding",
            "author_position": "first",
            "is_corresponding": " yes ",
        },
        {
            "name": "String Corresponding",
            "author_position": "last",
            "is_corresponding": " TRUE ",
        },
        {
            "name": "Int Corresponding",
            "author_position": "middle",
            "is_corresponding": 1,
        },
        {"name": "Unknown None", "is_corresponding": None},
        {"name": "Unknown False", "is_corresponding": "false"},
    ]

    important = _important_authors(authors)

    assert [author["name"] for author in important] == [
        "First Corresponding",
        "Unknown None",
        "Unknown False",
    ]


def test_mixed_roles_keep_first_and_unknown_non_corresponding() -> None:
    from src.core.phases import _important_authors, _primary_author

    important = _important_authors(
        [
            {
                "name": "First",
                "author_position": "first",
                "is_corresponding": False,
            },
            {
                "name": "Unknown",
                "author_position": None,
                "is_corresponding": 0,
            },
            {
                "name": "Pure Corresponding",
                "author_position": "last",
                "is_corresponding": "true",
            },
        ]
    )

    assert [author["name"] for author in important] == ["First", "Unknown"]
    assert _primary_author(important)["name"] == "First"


def test_evidence_row_does_not_use_top_level_fields_with_assessment() -> None:
    from src.core.phases import EVIDENCE_CSV_COLUMNS, _evidence_row

    evidence = {
        "evidence_id": "E0001",
        "author_name": "Legacy Name",
        "author_h_index": 80,
        "author_is_high_impact": True,
        "author_signals": "legacy-signal",
        "paper_cited_by_count": 999,
        "author_assessment": {
            "authors": [
                {
                    "name": "First Author",
                    "author_position": "first",
                    "is_corresponding": False,
                    "h_index": 5,
                    "cited_by_count": 100,
                }
            ],
            "paper": {"cited_by_count": 7},
            "signals": ["author_h_index>=30"],
            "is_high_impact_proxy": False,
        },
    }

    row = dict(zip(EVIDENCE_CSV_COLUMNS, _evidence_row(evidence)))

    assert row["author_name"] == "First Author"
    assert row["author_h_index"] == 5
    assert row["author_cited_by_count"] == 100
    assert row["author_is_high_impact"] is False
    assert row["author_signals"] == "author_h_index>=30"
    assert row["paper_cited_by_count"] == 7

    empty_authors = {
        "evidence_id": "E0002",
        "author_is_high_impact": True,
        "author_signals": "legacy-signal",
        "paper_cited_by_count": 999,
        "author_assessment": {
            "authors": []
        },
    }
    empty_row = dict(
        zip(EVIDENCE_CSV_COLUMNS, _evidence_row(empty_authors))
    )
    assert empty_row["author_name"] == ""
    assert empty_row["author_is_high_impact"] == ""
    assert empty_row["author_signals"] == ""
    assert empty_row["paper_cited_by_count"] == ""


def test_importance_author_metric_includes_corresponding_for_citing_impact() -> None:
    from src.core.phases import _importance_has_author_metric

    pure_corresponding = {
        "authors": [
            {
                "name": "Corresponding",
                "author_position": "last",
                "is_corresponding": True,
                "h_index": 80,
                "cited_by_count": 9000,
                "works_count": 200,
            }
        ]
    }
    coauthor = {
        "authors": [
            {
                "name": "Coauthor",
                "author_position": "last",
                "is_corresponding": False,
                "h_index": 5,
            }
        ]
    }
    no_metrics = {
        "authors": [
            {
                "name": "Unknown",
                "author_position": "first",
                "h_index": None,
            }
        ]
    }

    assert _importance_has_author_metric(pure_corresponding) is True
    assert _importance_has_author_metric(coauthor) is True
    assert _importance_has_author_metric(no_metrics) is False


async def test_impact_coverage_counts_corresponding_author_metrics(
    tmp_path: Path,
) -> None:
    store = prepare_session(
        tmp_path, "ses_impactcorr", phase=Phase.ENRICHING_IMPACT
    )
    candidate = _triage_candidate("doi:10.1000/corresponding")
    candidate["selected"] = True
    candidate["citing_paper"]["authors"] = [
        {
            "name": "Corresponding",
            "author_id": "openalex:A2",
            "author_position": "last",
            "is_corresponding": True,
        }
    ]
    store.write_document(
        "citations.json",
        {
            "schema_version": "1.0",
            "works": [
                {
                    "target_paper_id": "doi:10.1000/target",
                    "candidates": [candidate],
                }
            ],
            "coverage": {},
        },
    )
    config = AppConfig(runs_dir=str(tmp_path / "runs"))
    mcp = FakeMCP(
        {
            "get_authors": lambda args: {
                "ok": True,
                "data": {
                    "authors": [
                        {
                            "author_id": "openalex:A2",
                            "name": "Corresponding",
                            "h_index": 80,
                            "cited_by_count": 9000,
                            "works_count": 200,
                            "sources": ["openalex"],
                        }
                    ]
                },
            }
        }
    )

    await EnrichingImpactPhase().run(_context(store, config, mcp))

    coverage = store.read_document("citations.json")["coverage"]
    assert coverage["impact_pool"] == 1
    assert coverage["impact_enriched"] == 1


async def test_impact_phase_canonicalizes_author_ids_for_metrics(
    tmp_path: Path,
) -> None:
    store = prepare_session(
        tmp_path, "ses_impactcanon", phase=Phase.ENRICHING_IMPACT
    )
    candidate = _triage_candidate("doi:10.1000/canonical")
    candidate["selected"] = True
    candidate["citing_paper"]["authors"] = [
        {"name": "Ada", "author_id": "a123", "author_position": "first"},
        {"name": "Bob", "author_id": "A456", "author_position": "middle"},
    ]
    store.write_document(
        "citations.json",
        {
            "schema_version": "1.0",
            "works": [
                {
                    "target_paper_id": "doi:10.1000/target",
                    "candidates": [candidate],
                }
            ],
            "coverage": {},
        },
    )
    seen: dict = {}

    def get_authors(args):
        seen["author_ids"] = args.get("author_ids")
        return {
            "ok": True,
            "data": {
                "authors": [
                    {
                        "author_id": "openalex:A123",
                        "name": "Ada",
                        "h_index": 42,
                        "cited_by_count": 9000,
                        "works_count": 100,
                        "sources": ["openalex"],
                    },
                    {
                        "author_id": "openalex:A456",
                        "name": "Bob",
                        "h_index": 7,
                        "cited_by_count": 300,
                        "works_count": 20,
                        "sources": ["openalex"],
                    },
                ]
            },
        }

    config = AppConfig(runs_dir=str(tmp_path / "runs"))
    mcp = FakeMCP({"get_authors": get_authors})

    await EnrichingImpactPhase().run(_context(store, config, mcp))

    assert seen["author_ids"] == ["openalex:A123", "openalex:A456"]
    importance = store.read_document("citations.json")["works"][0]["candidates"][0][
        "importance"
    ]
    assert [author["author_id"] for author in importance["authors"]] == [
        "openalex:A123",
        "openalex:A456",
    ]
    assert importance["authors"][0]["h_index"] == 42
    assert importance["authors"][1]["h_index"] == 7


def test_backfill_matches_paper_id_only_work_and_nested_evidence(
    tmp_path: Path,
) -> None:
    from src.core.phases import RecordingEvidencePhase

    store = prepare_session(
        tmp_path, "ses_backfillnested", phase=Phase.RECORDING_EVIDENCE
    )
    importance = {
        "authors": [
            {
                "name": "First Author",
                "author_id": "openalex:A1",
                "author_position": "first",
                "is_corresponding": False,
                "h_index": 5,
            }
        ],
        "paper": {"cited_by_count": 10},
        "signals": [],
        "source": "openalex",
    }
    store.write_document(
        "citations.json",
        {
            "schema_version": "1.0",
            "works": [
                {
                    # Old work: no target_paper_id, only paper_id (versioned).
                    "paper_id": "arxiv:2401.00001v2",
                    "candidates": [
                        {"paper_id": "doi:10.1000/citing", "importance": importance}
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
                    "status": "verified",
                    "target": {"paper_id": "arxiv:2401.00001"},
                    "citing": {"paper_id": "doi:10.1000/citing"},
                    "author_assessment": {},
                }
            ],
        },
    )
    config = AppConfig(runs_dir=str(tmp_path / "runs"))
    context = _context(store, config, FakeMCP({}))

    RecordingEvidencePhase()._backfill_author_assessment(context)

    evidence = store.read_document("evidence.json")["evidence"]
    assert evidence[0]["author_assessment"] == importance
