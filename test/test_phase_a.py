"""Tests for Phase A features:
1. OpenAlex server-side citation sorting & direct ACL/OpenReview/arXiv PDF derivation
2. Multi-version fulltext fallback + arXiv title search + Unpaywall / CORE OA discovery
3. Scholar prestige verification (OpenAlex + ORCID + Wikidata + Wikipedia)
4. Configurable representative-work role policy & citing-author corresponding policy
5. Optional focus/watchlist inputs, unique citing-paper deduplication, and HTML export
6. CLI disambiguate --resume argument support
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pytest

from src.__main__ import _build_parser
from src.config import AppConfig
from src.core.budget import BudgetTracker
from src.core.models import Budget, Phase, ScholarInput, SessionRequest
from src.core.orchestrator import PhaseContext
from src.core.phases import (
    EVIDENCE_CSV_COLUMNS,
    EnrichingImpactPhase,
    FinalizingPhase,
    RecordingEvidencePhase,
    SelectingWorksPhase,
    TriagingCitationsPhase,
    _evidence_row,
)
from src.core.report_html import markdown_to_html, render_report_html
from src.mcp_tools.http import HttpClient, HttpResponse
from src.mcp_tools.providers.arxiv import ArxivProvider
from src.mcp_tools.providers.bundle import DefaultProviderBundle
from src.mcp_tools.providers.openalex import OpenAlexProvider
from src.mcp_tools.providers.unpaywall import CoreProvider, UnpaywallProvider
from src.mcp_tools.runtime import Runtime, RuntimeConfig
from src.mcp_tools.schemas import GetFulltextInput, VerifyScholarPrestigeInput
from src.mcp_tools.search.fulltext import FulltextService
from src.mcp_tools.search.prestige import COAUTHOR_CAVEAT_ZH, ScholarPrestigeVerifier

from helpers import FakeMCP, prepare_session

pytestmark = pytest.mark.anyio

TINY_PDF = (Path(__file__).resolve().parent / "fixtures" / "tiny_paper.pdf").read_bytes()


class ScriptedTransport:
    """Minimal deterministic HTTP transport matching URL substrings."""

    def __init__(self, handler) -> None:
        self.handler = handler
        self.calls: list[dict[str, Any]] = []

    async def request(
        self,
        method: str,
        url: str,
        *,
        params=None,
        headers=None,
        timeout_s: float = 30.0,
        stream: bool = False,
        max_bytes: int | None = None,
    ) -> HttpResponse:
        self.calls.append(
            {
                "method": method,
                "url": url,
                "params": dict(params or {}),
                "headers": dict(headers or {}),
            }
        )
        return self.handler(url, dict(params or {}), dict(headers or {}))


def _json_resp(payload: Any, *, url: str = "https://mock.test", status: int = 200) -> HttpResponse:
    return HttpResponse(
        status_code=status,
        headers={"content-type": "application/json"},
        content=json.dumps(payload).encode("utf-8"),
        url=url,
    )


def _runtime(tmp_path: Path, handler, **cfg_kwargs: Any) -> tuple[Runtime, ScriptedTransport]:
    transport = ScriptedTransport(handler)
    cfg = RuntimeConfig(
        runs_dir=tmp_path / "runs",
        cache_dir=tmp_path / "cache",
        s2_enabled=False,
        **cfg_kwargs,
    )
    runtime = Runtime(cfg, http=HttpClient(transport))
    return runtime, transport


# ---------------------------------------------------------------------------
# 1. OpenAlex server-side sort & direct ACL/OpenReview/arXiv PDF derivation
# ---------------------------------------------------------------------------
async def test_openalex_list_citations_sends_year_filter_and_sort_without_text_search(
    tmp_path: Path,
) -> None:
    def handler(url: str, params: dict, headers: dict) -> HttpResponse:
        return _json_resp({"meta": {"count": 0, "next_cursor": None}, "results": []}, url=url)

    runtime, transport = _runtime(tmp_path, handler)
    try:
        provider = OpenAlexProvider(runtime)
        await provider.list_citations(
            "openalex:W123",
            year_from=2020,
            year_to=2025,
            sort="citation_count",
            order="desc",
            search="Knowledge Graph Augmented Network",
        )
        params = transport.calls[-1]["params"]
        assert params["filter"] == "cites:W123,publication_year:2020-2025"
        assert params["sort"] == "cited_by_count:desc"

        await provider.list_citations("openalex:W123", sort="year", order="asc")
        assert transport.calls[-1]["params"]["sort"] == "publication_year:asc"
    finally:
        runtime.close()


async def test_openalex_derives_acl_anthology_and_openreview_pdfs(tmp_path: Path) -> None:
    work_payload = {
        "id": "https://openalex.org/W900",
        "doi": "https://doi.org/10.18653/v1/2025.acl-long.313",
        "title": "F5-TTS: A Fairytaler that Fakes Fluent and Faithful Speech",
        "publication_year": 2025,
        "cited_by_count": 50,
        "ids": {
            "openalex": "https://openalex.org/W900",
            "doi": "https://doi.org/10.18653/v1/2025.acl-long.313",
        },
        "authorships": [],
        "primary_location": {
            "landing_page_url": "https://openreview.net/forum?id=AbCdEf123",
            "pdf_url": None,
            "version": "publishedVersion",
        },
        "locations": [
            {
                "landing_page_url": "https://openreview.net/forum?id=AbCdEf123",
                "pdf_url": None,
                "version": "publishedVersion",
            },
            {
                "landing_page_url": "https://arxiv.org/abs/2410.06885",
                "pdf_url": None,
                "version": "submittedVersion",
            },
        ],
    }

    runtime, _ = _runtime(tmp_path, lambda u, p, h: _json_resp(work_payload, url=u))
    try:
        provider = OpenAlexProvider(runtime)
        resp = await provider.fulltext_sources("doi:10.18653/v1/2025.acl-long.313")
        sources = resp.data["sources"]
        urls = {item["source"]: item["url"] for item in sources}
        assert urls["acl_anthology_pdf"] == "https://aclanthology.org/2025.acl-long.313.pdf"
        assert urls["openreview_pdf"] == "https://openreview.net/pdf?id=AbCdEf123"
        assert urls["arxiv_pdf"] == "https://arxiv.org/pdf/2410.06885.pdf"
    finally:
        runtime.close()


# ---------------------------------------------------------------------------
# 2. Multi-version fulltext fallback + arXiv title fallback + Unpaywall/CORE
# ---------------------------------------------------------------------------
async def test_fulltext_falls_back_from_blocked_publisher_to_arxiv_title_and_unpaywall(
    tmp_path: Path,
) -> None:
    arxiv_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
      <entry>
        <id>http://arxiv.org/abs/2501.09999v1</id>
        <published>2025-01-10T00:00:00Z</published>
        <updated>2025-01-10T00:00:00Z</updated>
        <title>Neural Speech Synthesis with Flow Matching Extensions</title>
        <summary>Abstract text here.</summary>
        <author><name>Jane Doe</name></author>
        <link title="pdf" href="https://arxiv.org/pdf/2501.09999v1.pdf" rel="related" type="application/pdf"/>
      </entry>
    </feed>"""

    def handler(url: str, params: dict, headers: dict) -> HttpResponse:
        if "api.openalex.org/works/" in url:
            return _json_resp(
                {
                    "id": "https://openalex.org/W555",
                    "doi": "https://doi.org/10.1000/blocked",
                    "title": "Neural Speech Synthesis with Flow Matching Extensions",
                    "publication_year": 2025,
                    "ids": {
                        "openalex": "https://openalex.org/W555",
                        "doi": "https://doi.org/10.1000/blocked",
                    },
                    "authorships": [],
                    "locations": [
                        {
                            "pdf_url": "https://publisher.invalid/paywalled.pdf",
                            "version": "publishedVersion",
                        }
                    ],
                },
                url=url,
            )
        if "publisher.invalid/paywalled.pdf" in url:
            return HttpResponse(
                status_code=200,
                headers={"content-type": "text/html"},
                content=b"<html><body>Access Denied - Preparing to download</body></html>",
                url=url,
            )
        if "export.arxiv.org/api/query" in url:
            return HttpResponse(
                status_code=200,
                headers={"content-type": "application/atom+xml"},
                content=arxiv_xml,
                url=url,
            )
        if "arxiv.org/pdf/2501.09999v1.pdf" in url:
            return HttpResponse(
                status_code=200,
                headers={"content-type": "application/pdf"},
                content=TINY_PDF,
                url=url,
            )
        return _json_resp({}, url=url, status=404)

    runtime, _ = _runtime(tmp_path, handler)
    try:
        providers = DefaultProviderBundle(runtime)
        service = FulltextService(runtime, providers)
        result = await service.get_fulltext(
            GetFulltextInput(paper_id="doi:10.1000/blocked")
        )
        assert result.data["source"] == "arxiv_pdf"
        assert result.data["text_sha256"].startswith("sha256:")
    finally:
        runtime.close()


async def test_unpaywall_and_core_providers_discover_oa_pdfs(tmp_path: Path) -> None:
    def handler(url: str, params: dict, headers: dict) -> HttpResponse:
        if "api.unpaywall.org/v2/" in url:
            assert params.get("email") == "researcher@example.edu"
            return _json_resp(
                {
                    "best_oa_location": {
                        "url_for_pdf": "https://repo.example.edu/paper.pdf",
                        "version": "acceptedVersion",
                    },
                    "oa_locations": [],
                },
                url=url,
            )
        if "api.core.ac.uk/v3/search/works" in url:
            assert headers.get("Authorization") == "Bearer test-core-key"
            return _json_resp(
                {"results": [{"downloadUrl": "https://core.ac.uk/download/pdf/999.pdf"}]},
                url=url,
            )
        return _json_resp({}, url=url, status=404)

    runtime, _ = _runtime(
        tmp_path,
        handler,
        unpaywall_enabled=True,
        unpaywall_email="researcher@example.edu",
        core_enabled=True,
        core_api_key="test-core-key",
    )
    try:
        unpaywall = UnpaywallProvider(runtime)
        u_resp = await unpaywall.fulltext_sources("doi:10.1000/oa")
        assert u_resp.data["sources"] == [
            {
                "source": "unpaywall_pdf",
                "url": "https://repo.example.edu/paper.pdf",
                "version": "accepted",
                "pdf": True,
            }
        ]

        core = CoreProvider(runtime)
        c_resp = await core.fulltext_sources("doi:10.1000/oa")
        assert c_resp.data["sources"] == [
            {
                "source": "core_pdf",
                "url": "https://core.ac.uk/download/pdf/999.pdf",
                "version": "published",
                "pdf": True,
            }
        ]
    finally:
        runtime.close()


# ---------------------------------------------------------------------------
# 3. Scholar prestige verification (OpenAlex + ORCID + Wikidata + Wikipedia)
# ---------------------------------------------------------------------------
async def test_verify_scholar_prestige_high_confidence_with_orcid_wikidata_wikipedia(
    tmp_path: Path,
) -> None:
    def handler(url: str, params: dict, headers: dict) -> HttpResponse:
        if "api.openalex.org/authors/A100" in url:
            return _json_resp(
                {
                    "id": "https://openalex.org/A100",
                    "orcid": "https://orcid.org/0000-0001-2345-6789",
                    "display_name": "Grace Hopper",
                    "works_count": 180,
                    "cited_by_count": 45000,
                    "summary_stats": {"h_index": 82},
                    "affiliations": [
                        {"institution": {"display_name": "Stanford University"}}
                    ],
                    "ids": {
                        "openalex": "https://openalex.org/A100",
                        "orcid": "https://orcid.org/0000-0001-2345-6789",
                    },
                },
                url=url,
            )
        if "pub.orcid.org/v3.0/0000-0001-2345-6789/record" in url:
            return _json_resp(
                {
                    "person": {
                        "researcher-urls": {
                            "researcher-url": [
                                {"url": {"value": "https://cs.stanford.edu/~ghopper"}}
                            ]
                        }
                    },
                    "activities-summary": {
                        "employments": {
                            "affiliation-group": [
                                {
                                    "summaries": [
                                        {
                                            "employment-summary": {
                                                "organization": {
                                                    "name": "Stanford University"
                                                }
                                            }
                                        }
                                    ]
                                }
                            ]
                        },
                        "distinctions": {
                            "affiliation-group": [
                                {
                                    "summaries": [
                                        {
                                            "distinction-summary": {
                                                "role-title": "ACL Fellow",
                                                "organization": {"name": "ACL"},
                                            }
                                        }
                                    ]
                                }
                            ]
                        },
                    },
                },
                url=url,
            )
        if "wikidata.org/w/api.php" in url:
            action = params.get("action")
            if action == "query":
                return _json_resp(
                    {"query": {"search": [{"title": "Q42"}]}}, url=url
                )
            if action == "wbgetentities":
                ids = str(params.get("ids") or "")
                if "Q42" in ids:
                    return _json_resp(
                        {
                            "entities": {
                                "Q42": {
                                    "labels": {"en": {"value": "Grace Hopper"}},
                                    "descriptions": {
                                        "en": {"value": "American computer scientist"}
                                    },
                                    "claims": {
                                        "P31": [
                                            {"mainsnak": {"datavalue": {"value": {"id": "Q5"}}}}
                                        ],
                                        "P496": [
                                            {
                                                "mainsnak": {
                                                    "datavalue": {
                                                        "value": "0000-0001-2345-6789"
                                                    }
                                                }
                                            }
                                        ],
                                        "P166": [
                                            {"mainsnak": {"datavalue": {"value": {"id": "Q185667"}}}}
                                        ],
                                        "P463": [
                                            {"mainsnak": {"datavalue": {"value": {"id": "Q1493021"}}}}
                                        ],
                                        "P108": [
                                            {"mainsnak": {"datavalue": {"value": {"id": "Q41506"}}}}
                                        ],
                                    },
                                    "sitelinks": {
                                        "enwiki": {"title": "Grace Hopper"}
                                    },
                                }
                            }
                        },
                        url=url,
                    )
                return _json_resp(
                    {
                        "entities": {
                            "Q185667": {"labels": {"en": {"value": "Turing Award"}}},
                            "Q1493021": {
                                "labels": {
                                    "en": {"value": "National Academy of Engineering"}
                                }
                            },
                            "Q41506": {"labels": {"en": {"value": "Stanford University"}}},
                        }
                    },
                    url=url,
                )
        if "en.wikipedia.org/api/rest_v1/page/summary/" in url:
            return _json_resp(
                {
                    "extract": "Grace Hopper was a pioneering computer scientist and IEEE Fellow.",
                    "content_urls": {
                        "desktop": {"page": "https://en.wikipedia.org/wiki/Grace_Hopper"}
                    },
                },
                url=url,
            )
        return _json_resp({}, url=url, status=404)

    runtime, _ = _runtime(tmp_path, handler)
    try:
        providers = DefaultProviderBundle(runtime)
        verifier = ScholarPrestigeVerifier(runtime, providers)
        result = await verifier.verify(
            VerifyScholarPrestigeInput(
                name="Grace Hopper", author_id="openalex:A100"
            )
        )
        data = result.data
        assert data["identity_match_confidence"] == "high"
        assert data["needs_disambiguation"] is False
        assert data["prestige_tier"] == "landmark_award"
        assert data["homepage"] == "https://cs.stanford.edu/~ghopper"
        honor_labels = {h["label"] for h in data["verified_honors"]}
        member_labels = {m["label"] for m in data["verified_memberships"]}
        assert "Turing Award" in honor_labels
        assert "ACL Fellow" in honor_labels
        assert "IEEE Fellow" in honor_labels
        assert "National Academy of Engineering" in member_labels
        assert data["coauthor_caveat"] == COAUTHOR_CAVEAT_ZH
        assert "https://www.wikidata.org/wiki/Q42" in data["evidence_urls"]
        assert "https://en.wikipedia.org/wiki/Grace_Hopper" in data["evidence_urls"]
    finally:
        runtime.close()


async def test_verify_scholar_prestige_low_confidence_does_not_claim_honors(
    tmp_path: Path,
) -> None:
    def handler(url: str, params: dict, headers: dict) -> HttpResponse:
        if "wikidata.org/w/api.php" in url:
            if params.get("action") == "wbsearchentities":
                return _json_resp({"search": [{"id": "Q999"}]}, url=url)
            if params.get("action") == "wbgetentities":
                if "Q999" in str(params.get("ids") or ""):
                    return _json_resp(
                        {
                            "entities": {
                                "Q999": {
                                    "labels": {"en": {"value": "John Smith"}},
                                    "descriptions": {"en": {"value": "computer scientist"}},
                                    "claims": {
                                        "P31": [
                                            {"mainsnak": {"datavalue": {"value": {"id": "Q5"}}}}
                                        ],
                                        "P166": [
                                            {"mainsnak": {"datavalue": {"value": {"id": "Q185667"}}}}
                                        ],
                                    },
                                }
                            }
                        },
                        url=url,
                    )
                return _json_resp(
                    {"entities": {"Q185667": {"labels": {"en": {"value": "Turing Award"}}}}},
                    url=url,
                )
        return _json_resp({}, url=url, status=404)

    runtime, _ = _runtime(tmp_path, handler)
    try:
        providers = DefaultProviderBundle(runtime)
        verifier = ScholarPrestigeVerifier(runtime, providers)
        result = await verifier.verify(
            VerifyScholarPrestigeInput(name="John Smith", affiliation="Unknown Lab")
        )
        assert result.data["identity_match_confidence"] == "low"
        assert result.data["needs_disambiguation"] is True
        assert result.data["verified_honors"] == []
    finally:
        runtime.close()


# ---------------------------------------------------------------------------
# 4. Configurable work role policy & focus/watchlist & prestige preservation
# ---------------------------------------------------------------------------
async def test_selecting_works_supports_configurable_role_policy(tmp_path: Path) -> None:
    works_page = {
        "ok": True,
        "data": {
            "works": [
                {
                    "paper_id": "doi:10.1000/corr",
                    "title": "Corresponding Work",
                    "year": 2024,
                    "citation_count": 300,
                    "author_position": "last",
                    "is_corresponding": True,
                },
                {
                    "paper_id": "doi:10.1000/first",
                    "title": "First Work",
                    "year": 2024,
                    "citation_count": 100,
                    "author_position": "first",
                    "is_corresponding": False,
                },
            ],
            "next_cursor": None,
        },
    }

    # Default plan_c excludes pure corresponding
    store1 = prepare_session(tmp_path, "ses_pol1", phase=Phase.SELECTING_WORKS)
    status1 = store1.read_status()
    from src.core.models import ScholarCandidate

    scholar = ScholarCandidate(author_id="openalex:A1", name="Prof. X")
    ctx1 = PhaseContext(
        store=store1,
        request=SessionRequest(scholar=ScholarInput(name="Prof. X"), scope={"max_works": 5}),
        status=status1,
        budget=BudgetTracker(Budget()),
        llm=None,  # type: ignore[arg-type]
        mcp=FakeMCP({"list_author_works": lambda a: works_page}),
        config=AppConfig(runs_dir=str(tmp_path / "runs")),
        selected_scholar=scholar,
    )
    await SelectingWorksPhase().run(ctx1)
    assert [w["target_paper_id"] for w in ctx1.citations["works"]] == ["doi:10.1000/first"]

    # Configurable include_corresponding includes both
    store2 = prepare_session(tmp_path, "ses_pol2", phase=Phase.SELECTING_WORKS)
    ctx2 = PhaseContext(
        store=store2,
        request=SessionRequest(
            scholar=ScholarInput(name="Prof. X"),
            scope={"max_works": 5, "work_author_role_policy": "include_corresponding"},
        ),
        status=store2.read_status(),
        budget=BudgetTracker(Budget()),
        llm=None,  # type: ignore[arg-type]
        mcp=FakeMCP({"list_author_works": lambda a: works_page}),
        config=AppConfig(runs_dir=str(tmp_path / "runs")),
        selected_scholar=scholar,
    )
    await SelectingWorksPhase().run(ctx2)
    assert [w["target_paper_id"] for w in ctx2.citations["works"]] == [
        "doi:10.1000/corr",
        "doi:10.1000/first",
    ]


async def test_focus_and_watchlist_boost_triage_and_preserve_prestige(
    tmp_path: Path,
) -> None:
    store = prepare_session(tmp_path, "ses_fw1", phase=Phase.ENRICHING_IMPACT)
    request = SessionRequest(
        scholar=ScholarInput(name="Target"),
        scope={"triage_top_k": 1},
        focus="multilingual zero-shot speech",
        watchlist=["Stanford University"],
    )
    citations = {
        "schema_version": "1.0",
        "works": [
            {
                "target_paper_id": "doi:10.1000/target",
                "candidates": [
                    {
                        "paper_id": "doi:10.1000/plain",
                        "citing_paper": {
                            "paper_id": "doi:10.1000/plain",
                            "title": "Unrelated Topic",
                            "abstract": "Nothing relevant.",
                            "year": 2024,
                            "citation_count": 20,
                            "authors": [{"name": "Bob", "author_id": "openalex:A1"}],
                        },
                    },
                    {
                        "paper_id": "doi:10.1000/watched",
                        "citing_paper": {
                            "paper_id": "doi:10.1000/watched",
                            "title": "Multilingual zero-shot speech synthesis",
                            "abstract": "Builds on the prior method.",
                            "year": 2024,
                            "citation_count": 1,
                            "authors": [
                                {
                                    "name": "Alice PI",
                                    "author_id": "openalex:A2",
                                    "author_position": "last",
                                    "is_corresponding": True,
                                    "institutions": ["Stanford University"],
                                }
                            ],
                        },
                    },
                ],
            }
        ],
        "coverage": {},
    }
    store.write_document("citations.json", citations)
    mcp = FakeMCP(
        {
            "get_authors": lambda args: {
                "ok": True,
                "data": {
                    "authors": [
                        {
                            "author_id": "openalex:A2",
                            "name": "Alice PI",
                            "h_index": 60,
                            "cited_by_count": 20000,
                            "affiliations": ["Stanford University"],
                            "sources": ["openalex"],
                        }
                    ]
                },
            }
        }
    )
    ctx = PhaseContext(
        store=store,
        request=request,
        status=store.read_status(),
        budget=BudgetTracker(Budget()),
        llm=None,  # type: ignore[arg-type]
        mcp=mcp,
        config=AppConfig(runs_dir=str(tmp_path / "runs")),
        citations=citations,
    )
    await EnrichingImpactPhase().run(ctx)
    await TriagingCitationsPhase().run(ctx)

    ordered = store.read_document("citations.json")["works"][0]["candidates"]
    assert ordered[0]["paper_id"] == "doi:10.1000/watched"
    assert ordered[0]["selected"] is True
    assert ordered[0]["focus_matched"] is True
    assert ordered[0]["watchlist_matched"] is True
    assert ordered[0]["importance"]["watchlist_matches"] == ["Stanford University"]

    # A model-supplied honor is ignored until a matching tool event exists.
    prestige_entry = {
        "name": "Alice PI",
        "identity_match_confidence": "high",
        "prestige_tier": "society_fellow",
        "verified_honors": [{"label": "ACL Fellow", "category": "society_fellow"}],
        "evidence_urls": ["https://www.wikidata.org/wiki/Q100"],
    }
    store.write_document(
        "evidence.json",
        {
            "session_id": store.session_id,
            "evidence": [
                {
                    "evidence_id": "E0001",
                    "status": "verified",
                    "target_paper_id": "doi:10.1000/target",
                    "citing_paper_id": "doi:10.1000/watched",
                    "author_assessment": {
                        "authors": [{"name": "Wrong"}],
                        "prestige_verifications": [prestige_entry],
                    },
                }
            ],
        },
    )
    RecordingEvidencePhase()._backfill_author_assessment(ctx)
    updated = store.read_document("evidence.json")["evidence"][0]
    assert updated["author_assessment"]["authors"][0]["name"] == "Alice PI"
    assert "prestige_verifications" not in updated["author_assessment"]
    prestige_entry["author_id"] = "openalex:A2"
    prestige_entry["verified_honors"][0]["evidence_url"] = prestige_entry["evidence_urls"][0]
    ref = f"tool_logs/{store.seq + 1}.json"
    store.append_event_with_blob(
        {"type": "tool_call", "tool": "verify_scholar_prestige", "ok": True, "response_ref": ref,
         "mcp_request": {"arguments": {"author_id": "openalex:A2"}}},
        kind="tool_logs", payload={"payload": {"ok": True, "data": prestige_entry}})
    RecordingEvidencePhase()._backfill_author_assessment(ctx)
    updated = store.read_document("evidence.json")["evidence"][0]
    assert updated["author_assessment"]["prestige_verifications"][0]["tool_ref"] == ref

    row = dict(zip(EVIDENCE_CSV_COLUMNS, _evidence_row(updated)))
    assert row["author_honors"] == "ACL Fellow"
    assert row["prestige_sources"] == "https://www.wikidata.org/wiki/Q100"


# ---------------------------------------------------------------------------
# 5. Unique citing-paper dedup & HTML report export in FinalizingPhase
# ---------------------------------------------------------------------------
async def test_finalizing_dedups_unique_citing_papers_and_writes_report_html(
    tmp_path: Path,
) -> None:
    store = prepare_session(tmp_path, "ses_html1", phase=Phase.WRITING_REPORT)
    store.write_document(
        "citations.json",
        {
            "schema_version": "1.0",
            "session_id": store.session_id,
            "works": [
                {
                    "target_paper_id": "doi:10.1/t",
                    "target_title": "Target",
                    "total": 2,
                    "scanned": 2,
                    "returned": 2,
                    "deduped": 0,
                    "collected": True,
                    "candidates": [
                        {"citing_paper": {"paper_id": "doi:10.1/c1"}, "fulltext_checked": True}
                    ],
                }
            ],
            "coverage": {"fulltexts_total": 1, "fulltexts_done": 1},
        },
    )
    # Two evidence items from the SAME citing paper -> unique positive count must be 1!
    store.write_document(
        "evidence.json",
        {
            "session_id": store.session_id,
            "evidence": [
                {
                    "evidence_id": "E0001",
                    "status": "verified",
                    "target_paper_id": "doi:10.1/t",
                    "citing_paper_id": "doi:10.1/c1",
                    "citing_title": "Citing One",
                    "year": 2025,
                    "claim_zh": "采用原方法",
                    "relations": ["method_use"],
                    "quote": "we adopt the method",
                    "verification": "fulltext",
                    "locator": {"page": 2, "section": "Method"},
                    "source": {"url": "https://arxiv.org/pdf/2501.00001.pdf", "text_sha256": "sha256:aaa"},
                },
                {
                    "evidence_id": "E0002",
                    "status": "verified",
                    "target_paper_id": "doi:10.1/t",
                    "citing_paper_id": "DOI:10.1/C1",
                    "citing_title": "Citing One",
                    "year": 2025,
                    "claim_zh": "明确正面评价",
                    "relations": ["positive_evaluation"],
                    "quote": "the method is remarkably clean and effective",
                    "verification": "fulltext",
                    "locator": {"page": 5, "section": "Experiments"},
                    "source": {"url": "https://arxiv.org/pdf/2501.00001.pdf", "text_sha256": "sha256:aaa"},
                },
            ],
        },
    )
    store.write_document(
        "report.md",
        """# 1 调研范围与方法

范围说明 [E0001]

## 2 学者消歧与代表作

陈谐

## 3 逐篇被引分析

### 3.1 Target

#### 3.1.1 检索覆盖

#### 3.1.2 实质性正向

采用方法并获正面评价 [E0001] [E0002]

#### 3.1.3 背景/局限

#### 3.1.4 未核查

## 5 覆盖统计与限制

去重后 1 篇独立正向支持论文。

## 6 证据表

| 编号 | 主张 |
| --- | --- |
| [E0001] | 采用原方法 |
| [E0002] | 正面评价 |
""",
    )
    request = SessionRequest(
        scholar=ScholarInput(name="陈谐"),
        focus=["语音合成"],
        watchlist=["ACL Fellow"],
    )
    ctx = PhaseContext(
        store=store,
        request=request,
        status=store.read_status(),
        budget=BudgetTracker(Budget()),
        llm=None,  # type: ignore[arg-type]
        mcp=None,  # type: ignore[arg-type]
        config=AppConfig(runs_dir=str(tmp_path / "runs")),
        citations=store.read_document("citations.json"),
    )

    outcome = await FinalizingPhase().run(ctx)
    assert outcome.error is None
    assert outcome.next_phase == Phase.COMPLETED

    manifest = store.read_document("manifest.json")
    assert manifest["coverage"]["evidence_verified"] == 2
    assert manifest["coverage"]["unique_citing_papers_total"] == 1
    assert manifest["coverage"]["unique_citing_papers_verified"] == 1
    assert manifest["coverage"]["unique_citing_papers_positive"] == 1
    assert manifest["report_html_path"] == "report.html"
    assert manifest["report_html_sha256"].startswith("sha256:")

    html_doc = store.read_document("report.html")
    assert "<!DOCTYPE html>" in html_doc
    assert 'data-eid="E0001"' in html_doc
    assert "openEvidence('E0002')" in html_doc
    assert "@media print" in html_doc
    assert "陈谐" in html_doc

    # CSV includes new columns cleanly
    csv_rows = list(csv.DictReader(store.read_document("evidence.csv").splitlines()))
    assert len(csv_rows) == 2
    assert "author_role" in csv_rows[0]
    assert "notable_author" in csv_rows[0]
    assert "author_honors" in csv_rows[0]


def test_html_renderer_escapes_script_injection() -> None:
    body, _ = markdown_to_html("Safe <script>alert(1)</script> [E0001]")
    assert "<script>" not in body
    assert "&lt;script&gt;" in body
    doc = render_report_html(
        markdown="# 1 Test",
        session_id="ses_xss",
        scholar_name="<b>Dr. X</b>",
        manifest={"coverage": {}},
        evidence=[{"evidence_id": "E0001", "quote": "</script><img src=x>"}],
    )
    assert "<b>Dr. X</b>" not in doc
    assert "</script><img" not in doc


# ---------------------------------------------------------------------------
# 6. CLI disambiguate --resume
# ---------------------------------------------------------------------------
def test_cli_disambiguate_supports_resume_flag() -> None:
    parser = _build_parser()
    args = parser.parse_args(
        ["disambiguate", "--session", "ses_1", "--author-id", "openalex:A1", "--resume"]
    )
    assert args.command == "disambiguate"
    assert args.resume is True
