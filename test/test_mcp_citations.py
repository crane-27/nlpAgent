from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any, Mapping

import pytest

from src.mcp_tools.cache import Cache
from src.mcp_tools.contracts import ProviderResponse, ProviderUsage
from src.mcp_tools.http import HttpClient, HttpResponse
from src.mcp_tools.providers.bundle import DefaultProviderBundle
from src.mcp_tools.ratelimit import CircuitBreaker
from src.mcp_tools.schemas import ListCitationsInput
from src.mcp_tools.search.citations import CitationServiceImpl


def _citation(
    paper_id: str,
    *,
    year: int,
    influential: bool = False,
    citation_count: int = 0,
    contexts: list[str] | None = None,
    source: str = "semantic_scholar",
) -> dict[str, Any]:
    return {
        "target_paper_id": "doi:10.1/target",
        "citing_paper": {
            "paper_id": paper_id,
            "title": f"Title {paper_id}",
            "year": year,
            "venue": "Venue",
            "authors": [{"name": "A", "author_id": None}],
            "abstract": "An abstract.",
            "abstract_sha256": "sha256:" + "a" * 64,
            "abstract_source": source,
            "citation_count": citation_count,
            "external_ids": {},
            "versions": [],
        },
        "contexts": contexts or [],
        "contexts_available": source == "semantic_scholar",
        "intents": [],
        "is_influential": influential,
        "source": source,
        "fetched_at": "2026-12-05T00:00:00Z",
    }


class PagedBundle:
    def __init__(self, pages: list[dict[str, Any]], *, provider: str = "semantic_scholar"):
        self.pages = pages
        self.provider = provider
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def list_citations(self, paper_id: str, **kwargs: Any) -> ProviderResponse:
        self.calls.append((paper_id, kwargs))
        cursor = kwargs.get("cursor")
        index = int(cursor or 0)
        if index >= len(self.pages):
            data = {"paper_id": paper_id, "citations": [], "total": 0, "next": None}
        else:
            data = {"paper_id": paper_id, **self.pages[index]}
        return ProviderResponse(
            data=data,
            provider=self.provider,
            usage=[ProviderUsage(provider=self.provider, count=1, cost_usd=0.0)],
        )


class CountingBundle:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def list_citations(self, paper_id: str, **kwargs: Any) -> ProviderResponse:
        self.calls.append((paper_id, kwargs))
        cursor = kwargs.get("cursor")
        index = int(cursor or 0)
        page_limit = int(kwargs.get("limit") or 0)
        citations = [
            _citation(f"doi:10.1/{index}-{item}", year=2024) for item in range(page_limit)
        ]
        return ProviderResponse(
            data={
                "paper_id": paper_id,
                "citations": citations,
                "total": 1000,
                "next": str(index + 1),
                "contexts_available": True,
            },
            provider="semantic_scholar",
            usage=[ProviderUsage(provider="semantic_scholar", count=1, cost_usd=0.0)],
        )


class FakeTransport:
    def __init__(self, handler) -> None:
        self.handler = handler
        self.calls: list[dict[str, Any]] = []

    async def request(
        self,
        method: str,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: float | None = None,
        max_bytes: int = 0,
    ) -> HttpResponse:
        call = {
            "method": method,
            "url": url,
            "params": dict(params or {}),
            "headers": dict(headers or {}),
        }
        self.calls.append(call)
        status, payload = self.handler(url, call["params"], call["headers"])
        content = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        return HttpResponse(
            url=url,
            status_code=status,
            headers={"content-type": "application/json"},
            content=content,
        )


class NoLimit:
    async def acquire(self) -> None:
        return None


class FakeRuntime:
    def __init__(self, transport: FakeTransport, cache: Cache) -> None:
        self.cache = cache
        self.http = HttpClient(transport)
        self.config = SimpleNamespace(s2_api_key="test-key", openalex_api_key=None, openalex_mailto=None)
        self.s2_bucket = NoLimit()
        self.s2_interval = NoLimit()
        self.openalex_bucket = NoLimit()
        self.arxiv_interval = NoLimit()
        self.s2_breaker = CircuitBreaker()
        self.openalex_breaker = CircuitBreaker()
        self.arxiv_breaker = CircuitBreaker()


@pytest.fixture
def cache(tmp_path):
    store = Cache(tmp_path / "cache")
    try:
        yield store
    finally:
        store.close()


@pytest.mark.anyio
async def test_list_citations_paginates_dedupes_sorts_and_truncates(cache: Cache) -> None:
    c1 = _citation("doi:10.1/one", year=2020, influential=True)
    c2 = _citation("doi:10.1/two", year=2024, influential=False)
    c2_duplicate = _citation("doi:10.1/two", year=2024, influential=False)
    c3 = _citation("doi:10.1/three", year=2021, influential=True)
    bundle = PagedBundle(
        [
            {
                "citations": [c1, c2, c2_duplicate],
                "total": 4,
                "next": "1",
                "contexts_available": True,
            },
            {
                "citations": [c3],
                "total": 4,
                "next": None,
                "contexts_available": True,
            },
        ]
    )
    service = CitationServiceImpl(SimpleNamespace(cache=cache), bundle)

    result = await service.list_citations(
        ListCitationsInput(
            paper_id="doi:10.1/target",
            limit=2,
            scan_limit=4,
            sort="is_influential",
            order="desc",
        )
    )

    assert result.data["scanned"] == 4
    assert result.data["deduped"] == 1
    assert result.data["returned"] == 2
    assert result.data["contexts_available"] is True
    assert [item["citing_paper"]["paper_id"] for item in result.data["citations"]] == [
        "doi:10.1/three",
        "doi:10.1/one",
    ]
    assert bundle.calls[0][1]["cursor"] is None
    assert bundle.calls[0][1]["limit"] == 4
    assert bundle.calls[1][1]["cursor"] == "1"
    assert bundle.calls[1][1]["limit"] == 1
    assert result.provider == "semantic_scholar"
    assert result.api_usage == [
        {"provider": "semantic_scholar", "count": 2, "cost_usd": 0.0}
    ]
    assert cache.get_citation_edge("doi:10.1/target", "doi:10.1/three") is not None
    assert cache.get_citation_edge("doi:10.1/target", "doi:10.1/one") is not None
    assert cache.get_citation_edge("doi:10.1/target", "doi:10.1/two") is None


@pytest.mark.anyio
async def test_list_citations_year_sort_uses_paper_id_tiebreaker(cache: Cache) -> None:
    bundle = PagedBundle(
        [
            {
                "citations": [
                    _citation("doi:10.1/b", year=2024),
                    _citation("doi:10.1/a", year=2024),
                    _citation("doi:10.1/c", year=2020),
                ],
                "total": 3,
                "next": None,
                "contexts_available": True,
            }
        ]
    )
    service = CitationServiceImpl(SimpleNamespace(cache=cache), bundle)
    result = await service.list_citations(
        ListCitationsInput(
            paper_id="doi:10.1/target", limit=3, sort="year", order="desc"
        )
    )
    assert [item["citing_paper"]["paper_id"] for item in result.data["citations"]] == [
        "doi:10.1/a",
        "doi:10.1/b",
        "doi:10.1/c",
    ]


@pytest.mark.anyio
async def test_list_citations_provider_sort_preserves_upstream_order(cache: Cache) -> None:
    bundle = PagedBundle(
        [
            {
                "citations": [
                    _citation("doi:10.1/two", year=2020),
                    _citation("doi:10.1/one", year=2024),
                    _citation("doi:10.1/three", year=2021),
                ],
                "total": 3,
                "next": None,
                "contexts_available": True,
            }
        ]
    )
    service = CitationServiceImpl(SimpleNamespace(cache=cache), bundle)
    result = await service.list_citations(
        ListCitationsInput(
            paper_id="doi:10.1/target", limit=3, sort="provider"
        )
    )
    assert [item["citing_paper"]["paper_id"] for item in result.data["citations"]] == [
        "doi:10.1/two",
        "doi:10.1/one",
        "doi:10.1/three",
    ]


@pytest.mark.anyio
async def test_default_scan_limit_is_capped_at_200(cache: Cache) -> None:
    bundle = CountingBundle()
    service = CitationServiceImpl(SimpleNamespace(cache=cache), bundle)
    result = await service.list_citations(
        ListCitationsInput(paper_id="doi:10.1/target", limit=50)
    )
    assert len(bundle.calls) == 2
    assert [call[1]["limit"] for call in bundle.calls] == [100, 100]
    assert result.data["scanned"] == 200
    assert result.data["returned"] == 50
    assert result.data["deduped"] == 0
    assert result.data["next_cursor"] == "2"


OPENALEX_TARGET_WORK = {
    "id": "https://openalex.org/W1",
    "doi": "https://doi.org/10.1/target",
    "title": "Target Paper",
    "display_name": "Target Paper",
    "publication_year": 2017,
    "publication_date": "2017-01-01",
    "cited_by_count": 10,
    "referenced_works_count": 5,
    "ids": {
        "openalex": "https://openalex.org/W1",
        "doi": "https://doi.org/10.1/target",
    },
    "authorships": [],
    "abstract_inverted_index": {"Target": [0]},
    "locations": [],
    "primary_location": None,
    "best_oa_location": None,
}

OPENALEX_CITES = {
    "meta": {"count": 1, "next_cursor": None},
    "results": [
        {
            "id": "https://openalex.org/W2",
            "doi": "https://doi.org/10.1/citing",
            "title": "Citing Paper",
            "display_name": "Citing Paper",
            "publication_year": 2024,
            "publication_date": "2024-01-01",
            "cited_by_count": 5,
            "referenced_works_count": 2,
            "ids": {
                "openalex": "https://openalex.org/W2",
                "doi": "https://doi.org/10.1/citing",
            },
            "authorships": [],
            "abstract_inverted_index": {"Citing": [0], "abstract": [1]},
            "locations": [],
            "primary_location": None,
            "best_oa_location": None,
        }
    ],
}


@pytest.mark.anyio
async def test_openalex_fallback_marks_contexts_unavailable(cache: Cache) -> None:
    def handler(url: str, params: Mapping[str, Any], headers: Mapping[str, str]):
        if "semanticscholar.org" in url and url.endswith("/citations"):
            return 429, {}
        if "api.openalex.org/works" in url:
            if "filter" in params and str(params["filter"]).startswith("cites:"):
                return 200, OPENALEX_CITES
            return 200, OPENALEX_TARGET_WORK
        raise AssertionError(f"unexpected url: {url}")

    transport = FakeTransport(handler)
    bundle = DefaultProviderBundle(FakeRuntime(transport, cache), retry_attempts=1)
    service = CitationServiceImpl(SimpleNamespace(cache=cache), bundle)
    result = await service.list_citations(
        ListCitationsInput(paper_id="doi:10.1/target", limit=5, scan_limit=5)
    )

    assert result.data["contexts_available"] is False
    assert result.data["returned"] == 1
    citation = result.data["citations"][0]
    assert citation["source"] == "openalex"
    assert citation["contexts"] == []
    assert citation["is_influential"] is None
    assert citation["is_influential_available"] is False
    assert citation["citing_paper"]["abstract_source"] == "openalex"
    assert citation["citing_paper"]["abstract"] == "Citing abstract"
    assert "semantic_scholar" in (result.provider or "")
    assert "openalex" in (result.provider or "")
    usage = {item["provider"]: item for item in result.api_usage}
    assert usage["semantic_scholar"]["count"] == 1
    assert usage["openalex"]["count"] == 2
    assert usage["openalex"]["cost_usd"] == 0.0001
    assert cache.get_citation_edge("doi:10.1/target", "doi:10.1/citing") is not None
