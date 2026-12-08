from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any, Mapping

import pytest

from src.core.errors import BudgetExhausted, NotFound, RateLimited, UpstreamError
from src.mcp_tools.cache import Cache
from src.mcp_tools.http import HttpClient, HttpResponse
from src.mcp_tools.providers.arxiv import ArxivProvider
from src.mcp_tools.providers.bundle import DefaultProviderBundle
from src.mcp_tools.providers.openalex import OpenAlexProvider
from src.mcp_tools.providers.semantic_scholar import SemanticScholarProvider
from src.mcp_tools.ratelimit import CircuitBreaker
from src.mcp_tools.runtime import RuntimeConfig

S2_PAPER = {
    "paperId": "204e3073870fae3b05c8e86dc647c4fce74eb7e6",
    "externalIds": {
        "ArXiv": "1706.03762",
        "DOI": "10.48550/arXiv.1706.03762",
        "CorpusId": 13756489,
    },
    "title": "Attention Is All You Need",
    "abstract": "The dominant sequence transduction models are based on complex recurrent networks.",
    "year": 2017,
    "venue": "NeurIPS",
    "publicationDate": "2017-06-12",
    "citationCount": 207249,
    "referenceCount": 41,
    "authors": [
        {"authorId": "a1", "name": "Ashish Vaswani"},
        {"authorId": "a2", "name": "Noam Shazeer"},
    ],
    "openAccessPdf": {"url": "https://arxiv.org/pdf/1706.03762.pdf", "status": "GREEN"},
    "tldr": {"text": "A new simple network architecture, the Transformer."},
}

S2_AUTHOR_SEARCH = {
    "total": 1,
    "offset": 0,
    "data": [
        {
            "authorId": "123",
            "name": "Ada Lovelace",
            "aliases": ["A. Lovelace"],
            "affiliations": ["Analytical Engine Lab"],
            "homepage": "https://ada.example",
            "paperCount": 120,
            "citationCount": 8000,
            "hIndex": 45,
            "externalIds": {"ORCID": "https://orcid.org/0000-0002-1825-0097"},
        }
    ],
}

OPENALEX_WORK = {
    "id": "https://openalex.org/W2626778328",
    "doi": "https://doi.org/10.48550/arXiv.1706.03762",
    "title": "Attention Is All You Need",
    "display_name": "Attention Is All You Need",
    "publication_year": 2017,
    "publication_date": "2017-06-12",
    "cited_by_count": 129949,
    "cited_by_percentile_year": {"min": 99, "max": 100},
    "referenced_works_count": 94,
    "ids": {
        "openalex": "https://openalex.org/W2626778328",
        "doi": "https://doi.org/10.48550/arXiv.1706.03762",
        "pmid": None,
    },
    "authorships": [
        {
            "author_position": "first",
            "is_corresponding": True,
            "author": {"id": "https://openalex.org/A1", "display_name": "Ashish Vaswani"},
            "institutions": [{"display_name": "Google"}],
        }
    ],
    "abstract_inverted_index": {
        "The": [0],
        "dominant": [1],
        "sequence": [2],
        "model": [3],
    },
    "primary_location": {
        "landing_page_url": "https://example.org/paper",
        "pdf_url": "https://example.org/paper.pdf",
        "version": "publishedVersion",
        "source": {"display_name": "NeurIPS"},
    },
    "best_oa_location": {
        "landing_page_url": "https://example.org/paper",
        "pdf_url": "https://example.org/paper.pdf",
        "version": "publishedVersion",
        "source": {"display_name": "NeurIPS"},
    },
    "locations": [
        {
            "landing_page_url": "https://example.org/paper",
            "pdf_url": "https://example.org/paper.pdf",
            "version": "publishedVersion",
            "source": {"display_name": "NeurIPS"},
        }
    ],
}

OPENALEX_AUTHORS = {
    "meta": {"count": 1},
    "results": [
        {
            "id": "https://openalex.org/A1",
            "orcid": "https://orcid.org/0000-0002-1825-0097",
            "display_name": "Ada Lovelace",
            "display_name_alternatives": ["A. Lovelace"],
            "works_count": 120,
            "cited_by_count": 8000,
            "summary_stats": {"h_index": 45},
            "affiliations": [{"institution": {"display_name": "Analytical Engine Lab"}}],
            "last_known_institutions": [{"display_name": "Analytical Engine Lab"}],
            "homepage_url": "https://ada.example",
        }
    ],
}

ARXIV_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/1706.03762v7</id>
    <updated>2023-01-01T00:00:00Z</updated>
    <published>2017-06-12T17:57:34Z</published>
    <title>Attention Is All
       You Need</title>
    <summary>  The dominant sequence transduction models.
    </summary>
    <author><name>Ashish Vaswani</name></author>
    <author><name>Noam Shazeer</name></author>
    <link href="http://arxiv.org/abs/1706.03762v7" rel="alternate" type="text/html"/>
    <link title="pdf" href="http://arxiv.org/pdf/1706.03762v7" rel="related" type="application/pdf"/>
    <arxiv:primary_category term="cs.CL"/>
    <arxiv:doi>10.48550/arXiv.1706.03762</arxiv:doi>
    <arxiv:journal_ref>NeurIPS 2017</arxiv:journal_ref>
  </entry>
</feed>
"""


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
        result = self.handler(url, call["params"], call["headers"])
        if isinstance(result, HttpResponse):
            return result
        status, payload = result
        if isinstance(payload, bytes):
            content = payload
        else:
            content = json.dumps(payload).encode("utf-8")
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
    def __init__(
        self,
        transport: FakeTransport,
        cache: Cache,
        *,
        s2_key: str | None = "test-key",
        s2_enabled: bool | None = None,
        openalex_key: str | None = None,
        mailto: str | None = None,
    ) -> None:
        self.cache = cache
        self.http = HttpClient(transport)
        self.config = SimpleNamespace(
            s2_enabled=s2_enabled,
            s2_api_key=s2_key,
            openalex_api_key=openalex_key,
            openalex_mailto=mailto,
        )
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


def _api_calls(cache: Cache) -> list[dict[str, Any]]:
    conn = cache.connect()
    rows = conn.execute(
        "SELECT provider, endpoint, status, cost_usd FROM api_calls ORDER BY id"
    ).fetchall()
    return [dict(row) for row in rows]


@pytest.mark.anyio
async def test_semantic_scholar_marks_arxiv_pdf_url_without_suffix(cache: Cache) -> None:
    paper = dict(S2_PAPER)
    paper["paperId"] = "nosuffix"
    paper["openAccessPdf"] = {"url": "https://arxiv.org/pdf/1706.03762", "status": "GREEN"}
    transport = FakeTransport(lambda url, params, headers: (200, paper))
    runtime = FakeRuntime(transport, cache)
    provider = SemanticScholarProvider(runtime, retry_attempts=1)

    response = await provider.fulltext_sources("s2:nosuffix")

    assert response.data["sources"] == [
        {
            "source": "s2_full_document",
            "url": "https://arxiv.org/pdf/1706.03762",
            "version": "s2",
            "pdf": True,
        }
    ]


@pytest.mark.anyio
async def test_semantic_scholar_normalizes_and_caches(cache: Cache) -> None:
    transport = FakeTransport(lambda url, params, headers: (200, S2_PAPER))
    runtime = FakeRuntime(transport, cache)
    provider = SemanticScholarProvider(runtime, retry_attempts=1)

    response = await provider.get_paper("arxiv:1706.03762")
    paper = response.data
    assert paper["paper_id"] == "doi:10.48550/arxiv.1706.03762"
    assert paper["external_ids"]["doi"] == "10.48550/arxiv.1706.03762"
    assert paper["external_ids"]["arxiv"] == "1706.03762"
    assert paper["external_ids"]["s2"] == S2_PAPER["paperId"]
    assert paper["abstract_sha256"].startswith("sha256:")
    assert paper["record_sha256"].startswith("sha256:")
    assert paper["source"] == "semantic_scholar"
    assert paper["versions"]
    assert paper["oa_locations"][0]["pdf_url"] == "https://arxiv.org/pdf/1706.03762.pdf"
    assert response.cached is False
    assert response.api_usage() == [
        {"provider": "semantic_scholar", "count": 1, "cost_usd": 0.0}
    ]
    assert transport.calls[0]["headers"]["x-api-key"] == "test-key"
    assert cache.get_paper("arxiv:1706.03762") is not None

    calls_before = len(transport.calls)
    cached = await provider.get_paper("arxiv:1706.03762")
    assert cached.cached is True
    assert cached.usage == []
    assert cached.api_usage() == []
    assert len(transport.calls) == calls_before


@pytest.mark.anyio
async def test_openalex_normalizes_work_and_sends_credentials(cache: Cache) -> None:
    transport = FakeTransport(lambda url, params, headers: (200, OPENALEX_WORK))
    runtime = FakeRuntime(
        transport, cache, openalex_key="oa-key", mailto="research@example.com"
    )
    provider = OpenAlexProvider(runtime, retry_attempts=1)

    response = await provider.get_paper("openalex:W2626778328")
    paper = response.data
    assert paper["paper_id"] == "doi:10.48550/arxiv.1706.03762"
    assert paper["abstract"] == "The dominant sequence model"
    assert paper["external_ids"]["openalex"] == "W2626778328"
    assert paper["external_ids"]["doi"] == "10.48550/arxiv.1706.03762"
    assert paper["oa_locations"][0]["pdf_url"] == "https://example.org/paper.pdf"
    assert paper["source"] == "openalex"
    assert paper["cited_by_percentile_year"] == 100
    assert paper["authors"][0] == {
        "name": "Ashish Vaswani",
        "author_id": "openalex:A1",
        "author_position": "first",
        "is_corresponding": True,
        "institutions": ["Google"],
    }
    assert response.api_usage() == [{"provider": "openalex", "count": 1, "cost_usd": 0.0}]
    assert transport.calls[0]["params"]["api_key"] == "oa-key"
    assert transport.calls[0]["params"]["mailto"] == "research@example.com"
    rows = _api_calls(cache)
    assert rows[0]["provider"] == "openalex"
    assert rows[0]["status"] == "ok"


@pytest.mark.anyio
async def test_openalex_list_author_works_keeps_target_author_role(cache: Cache) -> None:
    work = dict(OPENALEX_WORK)
    work["authorships"] = [
        {
            "author_position": "middle",
            "is_corresponding": False,
            "author": {"id": "https://openalex.org/A1", "display_name": "Ashish Vaswani"},
            "institutions": [],
        },
        {
            "author_position": "last",
            "is_corresponding": True,
            "author": {"id": "https://openalex.org/A2", "display_name": "Corresponding Author"},
            "institutions": [],
        },
    ]
    transport = FakeTransport(
        lambda url, params, headers: (
            200,
            {"meta": {"count": 1}, "results": [work]},
        )
    )
    provider = OpenAlexProvider(FakeRuntime(transport, cache), retry_attempts=1)

    response = await provider.list_author_works("openalex:A1", limit=100)

    paper = response.data["works"][0]
    assert paper["author_position"] == "middle"
    assert paper["is_corresponding"] is False


@pytest.mark.anyio
async def test_openalex_author_search_normalizes(cache: Cache) -> None:
    transport = FakeTransport(lambda url, params, headers: (200, OPENALEX_AUTHORS))
    runtime = FakeRuntime(transport, cache)
    provider = OpenAlexProvider(runtime, retry_attempts=1)

    response = await provider.search_authors(name="Ada Lovelace", limit=5)
    candidate = response.data["candidates"][0]
    assert candidate["author_id"] == "openalex:A1"
    assert candidate["orcid"] == "0000-0002-1825-0097"
    assert candidate["affiliations"] == ["Analytical Engine Lab"]
    assert candidate["homepage"] is None
    assert candidate["works_count"] == 120
    assert candidate["cited_by_count"] == 8000
    assert candidate["h_index"] == 45
    assert candidate["summary_stats"] == {"h_index": 45}
    assert candidate["sources"] == ["openalex"]
    assert response.api_usage() == [{"provider": "openalex", "count": 1, "cost_usd": 0.001}]
    assert cache.get_author("openalex:A1") is not None


@pytest.mark.anyio
async def test_arxiv_normalizes_and_lists_fulltext_sources(cache: Cache) -> None:
    transport = FakeTransport(lambda url, params, headers: (200, ARXIV_XML))
    runtime = FakeRuntime(transport, cache)
    provider = ArxivProvider(runtime, retry_attempts=1)

    response = await provider.get_paper("arxiv:1706.03762")
    paper = response.data
    assert paper["title"] == "Attention Is All You Need"
    assert paper["abstract"] == "The dominant sequence transduction models."
    assert paper["external_ids"]["arxiv"] == "1706.03762"
    assert paper["versions"][0]["version"] == "v7"
    assert paper["oa_locations"][0]["pdf_url"] == "http://arxiv.org/pdf/1706.03762v7"
    assert paper["source"] == "arxiv"
    assert response.api_usage() == [{"provider": "arxiv", "count": 1, "cost_usd": 0.0}]

    sources_response = await provider.fulltext_sources("arxiv:1706.03762")
    sources = sources_response.data["sources"]
    assert sources[0]["source"] == "arxiv_pdf"
    assert sources[0]["version"] == "arxiv:v7"
    assert sources[0]["pdf"] is True
    assert sources_response.usage == []


@pytest.mark.anyio
async def test_provider_error_mapping_and_failed_usage(cache: Cache) -> None:
    s2_transport = FakeTransport(lambda url, params, headers: (429, {}))
    s2 = SemanticScholarProvider(FakeRuntime(s2_transport, cache), retry_attempts=1)
    with pytest.raises(RateLimited) as exc_info:
        await s2.get_paper("doi:10.1/missing")
    assert exc_info.value.details["usage"] == [
        {"provider": "semantic_scholar", "count": 1, "cost_usd": 0.0}
    ]

    openalex_transport = FakeTransport(lambda url, params, headers: (500, {}))
    openalex = OpenAlexProvider(
        FakeRuntime(openalex_transport, cache), retry_attempts=1
    )
    with pytest.raises(UpstreamError):
        await openalex.get_paper("openalex:W404")

    arxiv_transport = FakeTransport(lambda url, params, headers: (404, {}))
    arxiv = ArxivProvider(FakeRuntime(arxiv_transport, cache), retry_attempts=1)
    with pytest.raises(NotFound):
        await arxiv.get_paper("arxiv:9999.99999")

    providers = {row["provider"] for row in _api_calls(cache)}
    assert {"semantic_scholar", "openalex", "arxiv"} <= providers


@pytest.mark.anyio
async def test_bundle_all_failures_keep_every_provider_usage(cache: Cache) -> None:
    transport = FakeTransport(lambda url, params, headers: (429, {}))
    bundle = DefaultProviderBundle(FakeRuntime(transport, cache), retry_attempts=1)

    with pytest.raises(RateLimited) as exc_info:
        await bundle.search_authors(name="Ada Lovelace", limit=5)

    usage = {
        item["provider"]: item["count"]
        for item in exc_info.value.details["usage"]
    }
    assert usage == {"openalex": 1, "semantic_scholar": 1}


@pytest.mark.anyio
async def test_bundle_search_authors_falls_back_and_reports_failed_usage(
    cache: Cache,
) -> None:
    def handler(url: str, params: Mapping[str, Any], headers: Mapping[str, str]):
        if "api.openalex.org/authors" in url:
            return 200, OPENALEX_AUTHORS
        if "semanticscholar.org" in url:
            return 429, {}
        raise AssertionError(f"unexpected url: {url}")

    transport = FakeTransport(handler)
    bundle = DefaultProviderBundle(FakeRuntime(transport, cache), retry_attempts=1)
    response = await bundle.search_authors(name="Ada Lovelace", limit=5)

    candidates = response.data["candidates"]
    assert [item["author_id"] for item in candidates] == ["openalex:A1"]
    assert response.provider == "openalex"
    usage = {item["provider"]: item for item in response.api_usage()}
    assert usage["openalex"]["count"] == 1
    assert usage["semantic_scholar"]["count"] == 1
    assert response.cached is False


def _openalex_citing_work() -> dict[str, Any]:
    return {
        "id": "https://openalex.org/W2",
        "doi": "https://doi.org/10.1000/citing",
        "title": "A Citing Paper",
        "display_name": "A Citing Paper",
        "publication_year": 2024,
        "publication_date": "2024-01-01",
        "cited_by_count": 5,
        "referenced_works_count": 2,
        "ids": {
            "openalex": "https://openalex.org/W2",
            "doi": "https://doi.org/10.1000/citing",
        },
        "authorships": [],
        "abstract_inverted_index": {"Citing": [0], "abstract": [1]},
        "locations": [
            {
                "landing_page_url": "https://example.org/citing",
                "pdf_url": "https://example.org/citing.pdf",
                "version": "publishedVersion",
            }
        ],
        "primary_location": None,
        "best_oa_location": None,
    }


@pytest.mark.anyio
async def test_bundle_s2_disabled_never_calls_semantic_scholar(cache: Cache) -> None:
    def handler(url: str, params: Mapping[str, Any], headers: Mapping[str, str]):
        if url == "https://api.openalex.org/authors":
            return 200, OPENALEX_AUTHORS
        if url == "https://api.openalex.org/works":
            if str(params.get("filter") or "").startswith("cites:"):
                return 200, {"meta": {"count": 1}, "results": [_openalex_citing_work()]}
            return 200, {"meta": {"count": 1}, "results": [OPENALEX_WORK]}
        if url.startswith("https://api.openalex.org/works/"):
            return 200, OPENALEX_WORK
        raise AssertionError(f"unexpected url: {url}")

    transport = FakeTransport(handler)
    bundle = DefaultProviderBundle(
        FakeRuntime(transport, cache, s2_key=None), retry_attempts=1
    )
    assert bundle.s2_enabled is False

    authors = await bundle.search_authors(name="Ada Lovelace", limit=5)
    assert authors.provider == "openalex"
    assert authors.data["candidates"][0]["author_id"] == "openalex:A1"

    papers = await bundle.search_papers(title="Attention Is All You Need")
    assert papers.provider == "openalex"
    assert papers.data["candidates"][0]["paper_id"] == "doi:10.48550/arxiv.1706.03762"

    target = "doi:10.48550/arxiv.1706.03762"
    paper = await bundle.get_paper(target)
    assert paper.provider == "openalex"

    citations = await bundle.list_citations(target, limit=5)
    assert citations.provider == "openalex"
    assert citations.data["contexts_available"] is False
    assert citations.data["citations"][0]["source"] == "openalex"

    sources = await bundle.fulltext_sources(target)
    assert sources.provider == "openalex"

    assert transport.calls
    assert all("semanticscholar.org" not in call["url"] for call in transport.calls)
    for response in (authors, papers, paper, citations, sources):
        assert all(
            item.provider != "semantic_scholar" for item in response.usage
        )


@pytest.mark.anyio
async def test_bundle_explicit_s2_disable_wins_over_key(cache: Cache) -> None:
    transport = FakeTransport(lambda url, params, headers: (200, OPENALEX_AUTHORS))
    bundle = DefaultProviderBundle(
        FakeRuntime(transport, cache, s2_key="test-key", s2_enabled=False),
        retry_attempts=1,
    )
    assert bundle.s2_enabled is False
    with pytest.raises(NotFound):
        await bundle.get_author("s2:123")
    assert transport.calls == []

    authors = await bundle.search_authors(name="Ada Lovelace", limit=5)
    assert authors.provider == "openalex"
    assert all("semanticscholar.org" not in call["url"] for call in transport.calls)


def test_runtime_config_requires_key_before_enabling_s2(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("S2_API_KEY", raising=False)
    monkeypatch.delenv("CITEAGENT_S2_ENABLED", raising=False)
    assert RuntimeConfig.from_env().s2_enabled is False
    assert RuntimeConfig.from_env().provider_mode == "openalex_only"

    monkeypatch.setenv("CITEAGENT_S2_ENABLED", "1")
    assert RuntimeConfig.from_env().s2_enabled is False

    monkeypatch.setenv("S2_API_KEY", "test-key")
    assert RuntimeConfig.from_env().s2_enabled is True
    assert RuntimeConfig.from_env().provider_mode == "s2_enabled"

    monkeypatch.setenv("CITEAGENT_S2_ENABLED", "0")
    assert RuntimeConfig.from_env().s2_enabled is False


def test_app_config_requires_key_and_allows_explicit_s2_disable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from src.config import AppConfig

    monkeypatch.delenv("S2_API_KEY", raising=False)
    assert AppConfig().s2_enabled is False
    assert AppConfig().provider_mode == "openalex_only"

    monkeypatch.setenv("S2_API_KEY", "test-key")
    assert AppConfig().s2_enabled is True
    assert AppConfig().provider_mode == "s2_enabled"
    assert AppConfig().grobid_url == ""

    explicit = AppConfig(providers={"s2": {"enabled": False}})
    assert explicit.s2_enabled is False
    assert explicit.provider_mode == "openalex_only"

    with_grobid = AppConfig(
        providers={"grobid": {"url": "http://127.0.0.1:8070"}}
    )
    assert with_grobid.grobid_url == "http://127.0.0.1:8070"


@pytest.mark.anyio
async def test_openalex_batch_authors_reports_missing_and_uses_cache(cache: Cache) -> None:
    def handler(url: str, params: Mapping[str, Any], headers: Mapping[str, str]):
        assert url == "https://api.openalex.org/authors"
        assert params["filter"] == "ids.openalex:A1|A2"
        return 200, {"meta": {"count": 1}, "results": [OPENALEX_AUTHORS["results"][0]]}

    transport = FakeTransport(handler)
    provider = OpenAlexProvider(FakeRuntime(transport, cache), retry_attempts=1)

    response = await provider.get_authors(["openalex:A1", "openalex:A2"])

    assert [item["author_id"] for item in response.data["authors"]] == ["openalex:A1"]
    assert response.data["missing"] == ["openalex:A2"]
    assert response.data["requested"] == ["openalex:A1", "openalex:A2"]
    assert response.api_usage() == [
        {"provider": "openalex", "count": 1, "cost_usd": 0.0001}
    ]
    assert cache.get_author("openalex:A1") is not None

    calls_before = len(transport.calls)
    cached = await provider.get_authors(["openalex:A1"])
    assert cached.data["missing"] == []
    assert cached.usage == []
    assert len(transport.calls) == calls_before


@pytest.mark.anyio
async def test_bundle_get_authors_falls_back_to_single_requests(cache: Cache) -> None:
    def handler(url: str, params: Mapping[str, Any], headers: Mapping[str, str]):
        if url == "https://api.openalex.org/authors" and "filter" in params:
            return 429, {}
        if url.endswith("/authors/A1"):
            return 200, OPENALEX_AUTHORS["results"][0]
        if url.endswith("/authors/A2"):
            return 404, {}
        raise AssertionError(f"unexpected url: {url}")

    transport = FakeTransport(handler)
    bundle = DefaultProviderBundle(
        FakeRuntime(transport, cache, s2_key=None), retry_attempts=1
    )

    response = await bundle.get_authors(["openalex:A1", "openalex:A2"])

    assert [item["author_id"] for item in response.data["authors"]] == ["openalex:A1"]
    assert response.data["missing"] == ["openalex:A2"]
    assert response.provider == "openalex"
    usage = {item["provider"]: item for item in response.api_usage()}
    assert usage["openalex"]["count"] == 3


def _openalex_authorship(
    author_id: str,
    name: str,
    position: Any,
    corresponding: Any,
) -> dict[str, Any]:
    return {
        "author_position": position,
        "is_corresponding": corresponding,
        "author": {"id": f"https://openalex.org/{author_id}", "display_name": name},
        "institutions": [],
    }


def _raw_openalex_work(
    index: int,
    *,
    authorships: list[dict[str, Any]] | None = None,
    truncated: bool | None = None,
) -> dict[str, Any]:
    work: dict[str, Any] = {
        "id": f"https://openalex.org/W{index}",
        "ids": {"openalex": f"https://openalex.org/W{index}", "doi": None},
        "title": f"Work {index}",
        "publication_year": 2020,
        "authorships": authorships
        if authorships is not None
        else [_openalex_authorship("A1", "Ada", "first", False)],
        "locations": [],
    }
    if truncated is not None:
        work["is_authors_truncated"] = truncated
    return work


@pytest.mark.anyio
async def test_openalex_list_author_works_cursor_uses_meta(cache: Cache) -> None:
    pages = {
        1: [_raw_openalex_work(index) for index in range(10)],
        2: [_raw_openalex_work(index) for index in range(10, 15)],
    }

    def handler(url: str, params: Mapping[str, Any], headers: Mapping[str, str]):
        assert url == "https://api.openalex.org/works"
        page = int(params["page"])
        return 200, {
            "meta": {"count": 15, "per_page": 10, "page": page},
            "results": pages[page],
        }

    provider = OpenAlexProvider(
        FakeRuntime(FakeTransport(handler), cache), retry_attempts=1
    )

    first = await provider.list_author_works("openalex:A1", limit=10)
    assert first.data["total"] == 15
    assert len(first.data["works"]) == 10
    assert first.data["next_cursor"] == "2"

    second = await provider.list_author_works("openalex:A1", limit=10, cursor="2")
    assert len(second.data["works"]) == 5
    assert second.data["next_cursor"] is None


@pytest.mark.anyio
async def test_openalex_list_author_works_cursor_without_count(cache: Cache) -> None:
    pages = {
        1: [_raw_openalex_work(index) for index in range(10)],
        2: [_raw_openalex_work(index) for index in range(10, 13)],
    }

    def handler(url: str, params: Mapping[str, Any], headers: Mapping[str, str]):
        page = int(params["page"])
        return 200, {"meta": {}, "results": pages[page]}

    provider = OpenAlexProvider(
        FakeRuntime(FakeTransport(handler), cache), retry_attempts=1
    )

    first = await provider.list_author_works("openalex:A1", limit=10)
    assert first.data["total"] is None
    assert first.data["next_cursor"] == "2"  # full page: assume more

    second = await provider.list_author_works("openalex:A1", limit=10, cursor="2")
    assert second.data["next_cursor"] is None  # short page: stop


@pytest.mark.anyio
async def test_openalex_expands_truncated_authorships(cache: Cache) -> None:
    truncated = [
        _openalex_authorship(f"A{index}", f"Author {index}", "middle", False)
        for index in range(1, 101)
    ]
    full = truncated + [_openalex_authorship("A999", "Target Author", "first", True)]
    list_work = _raw_openalex_work(999, authorships=truncated, truncated=True)
    full_work = _raw_openalex_work(999, authorships=full, truncated=False)

    def handler(url: str, params: Mapping[str, Any], headers: Mapping[str, str]):
        if url == "https://api.openalex.org/works/W999":
            assert "select" not in params
            return 200, full_work
        return 200, {
            "meta": {"count": 1, "per_page": 100, "page": 1},
            "results": [list_work],
        }

    provider = OpenAlexProvider(
        FakeRuntime(FakeTransport(handler), cache), retry_attempts=1
    )

    response = await provider.list_author_works("openalex:A999", limit=100)

    assert len(response.data["works"]) == 1
    paper = response.data["works"][0]
    assert paper["author_position"] == "first"
    assert paper["is_corresponding"] is True
    assert paper["authors_truncated"] is False
    assert response.api_usage() == [
        {"provider": "openalex", "count": 1, "cost_usd": 0.0001},
        {"provider": "openalex", "count": 1, "cost_usd": 0.0},
    ]


@pytest.mark.anyio
async def test_openalex_truncated_full_fetch_failure_keeps_partial_work(
    cache: Cache,
) -> None:
    list_work = _raw_openalex_work(
        999,
        authorships=[_openalex_authorship("A1", "Ada", "middle", False)],
        truncated=True,
    )

    def handler(url: str, params: Mapping[str, Any], headers: Mapping[str, str]):
        if url == "https://api.openalex.org/works/W999":
            return 500, {}
        return 200, {"meta": {"count": 1}, "results": [list_work]}

    provider = OpenAlexProvider(
        FakeRuntime(FakeTransport(handler), cache), retry_attempts=1
    )

    response = await provider.list_author_works("openalex:A999", limit=100)

    paper = response.data["works"][0]
    assert paper["authors_truncated"] is True
    assert paper["author_position"] is None
    assert paper["is_corresponding"] is None
    assert response.api_usage() == [
        {"provider": "openalex", "count": 1, "cost_usd": 0.0001},
        {"provider": "openalex", "count": 1, "cost_usd": 0.0},
    ]


@pytest.mark.anyio
async def test_openalex_truncated_full_fetch_budget_exhausted_propagates(
    cache: Cache,
) -> None:
    list_work = _raw_openalex_work(
        999,
        authorships=[_openalex_authorship("A1", "Ada", "middle", False)],
        truncated=True,
    )

    def handler(url: str, params: Mapping[str, Any], headers: Mapping[str, str]):
        if url == "https://api.openalex.org/works/W999":
            raise BudgetExhausted("budget exhausted")
        return 200, {"meta": {"count": 1}, "results": [list_work]}

    provider = OpenAlexProvider(
        FakeRuntime(FakeTransport(handler), cache), retry_attempts=1
    )

    with pytest.raises(BudgetExhausted):
        await provider.list_author_works("openalex:A999", limit=100)


@pytest.mark.anyio
async def test_openalex_parses_corresponding_flags_explicitly(cache: Cache) -> None:
    authorships = [
        _openalex_authorship("A1", "First", "first", "true"),
        _openalex_authorship("A2", "Second", "middle", "false"),
        _openalex_authorship("A3", "Third", "last", None),
        _openalex_authorship("A4", "Fourth", "middle", 1),
        _openalex_authorship("A5", "Fifth", "middle", 0),
    ]
    work = _raw_openalex_work(1, authorships=authorships)
    transport = FakeTransport(
        lambda url, params, headers: (
            200,
            {"meta": {"count": 1}, "results": [work]},
        )
    )
    provider = OpenAlexProvider(FakeRuntime(transport, cache), retry_attempts=1)

    response = await provider.list_author_works("openalex:A1", limit=10)

    paper = response.data["works"][0]
    assert paper["author_position"] == "first"
    assert paper["is_corresponding"] is True
    flags = {author["author_id"]: author["is_corresponding"] for author in paper["authors"]}
    assert flags == {
        "openalex:A1": True,
        "openalex:A2": False,
        "openalex:A3": None,
        "openalex:A4": True,
        "openalex:A5": False,
    }


@pytest.mark.anyio
async def test_openalex_duplicate_authorship_null_does_not_override_role(
    cache: Cache,
) -> None:
    authorships = [
        _openalex_authorship("A1", "Ada", "first", True),
        _openalex_authorship("A1", "Ada", None, False),
    ]
    work = _raw_openalex_work(1, authorships=authorships)
    transport = FakeTransport(
        lambda url, params, headers: (
            200,
            {"meta": {"count": 1}, "results": [work]},
        )
    )
    provider = OpenAlexProvider(FakeRuntime(transport, cache), retry_attempts=1)

    response = await provider.list_author_works("openalex:A1", limit=10)

    paper = response.data["works"][0]
    assert paper["author_position"] == "first"
    assert paper["is_corresponding"] is True
