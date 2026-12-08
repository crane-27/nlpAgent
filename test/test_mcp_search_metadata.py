from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from src.core.errors import NotFound
from src.mcp_tools.contracts import ProviderResponse, ProviderUsage
from src.mcp_tools.schemas import (
    GetAuthorsInput,
    GetPaperInput,
    GetScholarInput,
    ListAuthorWorksInput,
    ResolvePaperInput,
    SearchScholarsInput,
)
from src.mcp_tools.search.scholars import ScholarServiceImpl
from src.mcp_tools.search.works import filter_and_sort_works, merge_works


class FakeProviderBundle:
    def __init__(self, **handlers: Any) -> None:
        self.handlers = handlers
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def _run(self, method: str, **kwargs: Any):
        self.calls.append((method, kwargs))
        value = self.handlers.get(method)
        if value is None:
            raise AssertionError(f"no handler for {method}")
        if callable(value):
            value = value(**kwargs)
        if isinstance(value, Exception):
            raise value
        return value

    async def search_authors(self, **kwargs: Any):
        return await self._run("search_authors", **kwargs)

    async def get_author(self, author_id: str):
        return await self._run("get_author", author_id=author_id)

    async def get_authors(self, author_ids: list[str]):
        return await self._run("get_authors", author_ids=author_ids)

    async def list_author_works(self, author_id: str, **kwargs: Any):
        return await self._run("list_author_works", author_id=author_id, **kwargs)

    async def search_papers(self, **kwargs: Any):
        return await self._run("search_papers", **kwargs)

    async def get_paper(self, paper_id: str):
        return await self._run("get_paper", paper_id=paper_id)


def _usage(provider: str = "openalex", cost: float = 0.0) -> list[ProviderUsage]:
    return [ProviderUsage(provider=provider, count=1, cost_usd=cost)]


def _paper(
    paper_id: str = "doi:10.1/a",
    *,
    title: str = "Attention Is All You Need",
    year: int = 2017,
    citation_count: int = 100,
) -> dict[str, Any]:
    return {
        "paper_id": paper_id,
        "external_ids": {"doi": paper_id.split(":", 1)[1] if ":" in paper_id else None},
        "title": title,
        "abstract": "An abstract.",
        "abstract_sha256": "sha256:" + "a" * 64,
        "record_sha256": "sha256:" + "b" * 64,
        "authors": [{"name": "Ada", "author_id": "openalex:A1"}],
        "year": year,
        "venue": "NeurIPS",
        "publication_date": f"{year}-01-01",
        "citation_count": citation_count,
        "reference_count": 10,
        "oa_locations": [],
        "versions": [],
        "source": "openalex",
        "fetched_at": "2026-12-05T00:00:00Z",
    }


@pytest.mark.anyio
async def test_search_scholars_merges_candidates_without_auto_selecting() -> None:
    candidates = [
        {
            "author_id": "openalex:A1",
            "name": "Ada Lovelace",
            "aliases": [],
            "orcid": "0000-0002-1825-0097",
            "affiliations": ["Analytical Engine Lab"],
            "homepage": "https://ada.example",
            "works_count": 120,
            "cited_by_count": 8000,
            "h_index": 45,
            "sources": ["openalex"],
            "match": {"confidence": "low", "reasons": []},
        },
        {
            "author_id": "s2:abc",
            "name": "Ada Lovelace",
            "aliases": ["A. Lovelace"],
            "orcid": "0000-0002-1825-0097",
            "affiliations": ["Analytical Engine Lab"],
            "homepage": "https://ada.example",
            "works_count": 130,
            "cited_by_count": 9000,
            "h_index": 46,
            "sources": ["semantic_scholar"],
            "match": {"confidence": "low", "reasons": []},
        },
        {
            "author_id": "openalex:A2",
            "name": "Ada Lovelace",
            "aliases": [],
            "orcid": None,
            "affiliations": ["Other Lab"],
            "homepage": None,
            "works_count": 3,
            "cited_by_count": 10,
            "h_index": 2,
            "sources": ["openalex"],
            "match": {"confidence": "low", "reasons": []},
        },
    ]
    response = ProviderResponse(
        data={"candidates": candidates},
        provider="openalex+semantic_scholar",
        usage=_usage("openalex", 0.001) + _usage("semantic_scholar"),
    )
    bundle = FakeProviderBundle(search_authors=response)
    service = ScholarServiceImpl(SimpleNamespace(), bundle)

    result = await service.search_scholars(
        SearchScholarsInput(
            name="Ada Lovelace",
            orcid="0000-0002-1825-0097",
            affiliation="Analytical Engine Lab",
            limit=10,
        )
    )
    merged = result.data["candidates"]
    assert len(merged) == 2  # ORCID duplicate merged, same-name/no-ORCID kept separate
    first = merged[0]
    assert first["orcid"] == "0000-0002-1825-0097"
    assert first["sources"] == ["openalex", "semantic_scholar"]
    assert first["aliases"] == ["A. Lovelace"]
    assert first["cited_by_count"] == 9000
    assert first["match"]["confidence"] == "high"
    assert first["match"]["reasons"] == ["ORCID 精确匹配"]
    second = merged[1]
    assert second["author_id"] == "openalex:A2"
    assert second["match"]["confidence"] == "low"
    assert result.provider == "openalex+semantic_scholar"
    assert result.cached is False


@pytest.mark.anyio
async def test_search_scholars_name_and_affiliation_is_medium() -> None:
    candidates = [
        {
            "author_id": "openalex:A1",
            "name": "Ada Lovelace",
            "aliases": [],
            "orcid": None,
            "affiliations": ["Analytical Engine Lab"],
            "homepage": None,
            "works_count": 10,
            "cited_by_count": 100,
            "h_index": 5,
            "sources": ["openalex"],
        }
    ]
    response = ProviderResponse(
        data={"candidates": candidates}, provider="openalex", usage=_usage()
    )
    service = ScholarServiceImpl(SimpleNamespace(), FakeProviderBundle(search_authors=response))
    result = await service.search_scholars(
        SearchScholarsInput(
            name="Ada Lovelace", affiliation="Analytical Engine Lab", limit=10
        )
    )
    candidate = result.data["candidates"][0]
    assert candidate["match"]["confidence"] == "medium"
    assert candidate["match"]["reasons"] == ["姓名与机构一致"]


@pytest.mark.anyio
async def test_search_scholars_empty_returns_not_found() -> None:
    response = ProviderResponse(
        data={"candidates": []}, provider="openalex+semantic_scholar"
    )
    service = ScholarServiceImpl(SimpleNamespace(), FakeProviderBundle(search_authors=response))
    with pytest.raises(NotFound):
        await service.search_scholars(SearchScholarsInput(name="Nobody", limit=5))


@pytest.mark.anyio
async def test_list_author_works_dedupes_and_merges_versions() -> None:
    works = [
        {
            "paper_id": "doi:10.1/a",
            "title": "A",
            "year": 2020,
            "citation_count": 100,
            "external_ids": {"doi": "10.1/a"},
            "versions": [
                {
                    "paper_id": "doi:10.1/a",
                    "version": "publishedVersion",
                    "source": "openalex",
                    "url": "https://example.org/a",
                }
            ],
            "oa_locations": [
                {"url": "https://example.org/a", "version": "publishedVersion", "pdf_url": None}
            ],
            "author_position": "first",
        },
        {
            "paper_id": "doi:10.1/a",
            "title": "A",
            "year": 2020,
            "citation_count": 120,
            "external_ids": {"doi": "10.1/a", "arxiv": "2001.00001"},
            "versions": [
                {
                    "paper_id": "arxiv:2001.00001",
                    "version": "v2",
                    "source": "arxiv",
                    "url": "https://arxiv.org/abs/2001.00001v2",
                }
            ],
            "oa_locations": [],
        },
        {
            "paper_id": "doi:10.1/b",
            "title": "B",
            "year": 2010,
            "citation_count": 50,
            "external_ids": {"doi": "10.1/b"},
            "versions": [],
            "oa_locations": [],
        },
    ]
    response = ProviderResponse(
        data={
            "author_id": "openalex:A1",
            "works": works,
            "total": 2,
            "next_cursor": "2",
        },
        provider="openalex",
        usage=_usage(),
    )
    service = ScholarServiceImpl(SimpleNamespace(), FakeProviderBundle(list_author_works=response))
    result = await service.list_author_works(
        ListAuthorWorksInput(
            author_id="openalex:A1",
            year_from=2015,
            sort="cited_by_count",
            order="desc",
            limit=10,
        )
    )
    assert result.data["author_id"] == "openalex:A1"
    assert result.data["total"] == 2
    assert result.data["next_cursor"] == "2"
    merged = result.data["works"]
    assert len(merged) == 1
    assert merged[0]["citation_count"] == 120
    assert {item["version"] for item in merged[0]["versions"]} == {
        "publishedVersion",
        "v2",
    }


@pytest.mark.anyio
async def test_resolve_paper_prefers_exact_doi() -> None:
    paper = _paper("doi:10.1/a")
    response = ProviderResponse(data=paper, provider="openalex", usage=_usage())
    bundle = FakeProviderBundle(get_paper=response)
    service = ScholarServiceImpl(SimpleNamespace(), bundle)

    result = await service.resolve_paper(ResolvePaperInput(doi="10.1/A"))
    assert result.data["resolved"] is True
    assert result.data["paper_id"] == "doi:10.1/a"
    assert result.data["match_confidence"] == "high"
    assert bundle.calls[0] == ("get_paper", {"paper_id": "doi:10.1/a"})


@pytest.mark.anyio
async def test_resolve_paper_keeps_usage_from_failed_doi_lookup() -> None:
    failed = NotFound(
        "missing doi",
        details={
            "usage": [
                {"provider": "semantic_scholar", "count": 1, "cost_usd": 0.0}
            ]
        },
    )
    exact = _paper("doi:10.1/a", title="Attention Is All You Need")
    response = ProviderResponse(
        data={"candidates": [exact]},
        provider="openalex",
        usage=_usage("openalex", 0.001),
    )
    bundle = FakeProviderBundle(get_paper=failed, search_papers=response)
    service = ScholarServiceImpl(SimpleNamespace(), bundle)

    result = await service.resolve_paper(
        ResolvePaperInput(doi="10.1/missing", title="Attention Is All You Need")
    )

    assert result.data["resolved"] is True
    usage = {item["provider"]: item["count"] for item in result.api_usage}
    assert usage == {"semantic_scholar": 1, "openalex": 1}
    assert result.cost_usd == 0.001


@pytest.mark.anyio
async def test_resolve_paper_title_uses_similarity_threshold() -> None:
    exact = _paper("doi:10.1/a", title="Attention Is All You Need")
    medium = _paper("doi:10.1/b", title="Attention Is All You Need Today")
    different = _paper("doi:10.1/c", title="A Completely Different Topic")
    response = ProviderResponse(
        data={"candidates": [exact, medium, different]},
        provider="semantic_scholar+openalex",
        usage=_usage("semantic_scholar"),
    )
    bundle = FakeProviderBundle(search_papers=response)
    service = ScholarServiceImpl(SimpleNamespace(), bundle)

    resolved = await service.resolve_paper(
        ResolvePaperInput(title="Attention Is All You Need")
    )
    assert resolved.data["resolved"] is True
    assert resolved.data["paper_id"] == "doi:10.1/a"
    assert resolved.data["match_confidence"] == "high"

    unresolved = await service.resolve_paper(
        ResolvePaperInput(title="A Completely Different Topic")
    )
    assert unresolved.data["resolved"] is True
    assert unresolved.data["paper_id"] == "doi:10.1/c"


@pytest.mark.anyio
async def test_resolve_paper_below_threshold_returns_candidates() -> None:
    exact = _paper("doi:10.1/a", title="Attention Is All You Need")
    different = _paper("doi:10.1/c", title="Unrelated Graph Theory")
    response = ProviderResponse(
        data={"candidates": [exact, different]},
        provider="semantic_scholar",
        usage=_usage("semantic_scholar"),
    )
    service = ScholarServiceImpl(SimpleNamespace(), FakeProviderBundle(search_papers=response))

    result = await service.resolve_paper(ResolvePaperInput(title="Quantum Cooking Recipes"))
    assert result.data["resolved"] is False
    assert len(result.data["candidates"]) == 2
    assert all(
        item["match_confidence"] in {"high", "medium", "low"}
        for item in result.data["candidates"]
    )


@pytest.mark.anyio
async def test_get_scholar_and_get_paper_return_provider_data() -> None:
    author = {
        "author_id": "openalex:A1",
        "name": "Ada Lovelace",
        "aliases": [],
        "orcid": None,
        "affiliations": [],
        "homepage": None,
        "works_count": 1,
        "cited_by_count": 1,
        "h_index": 1,
        "sources": ["openalex"],
    }
    paper = _paper()
    bundle = FakeProviderBundle(
        get_author=ProviderResponse(data=author, provider="openalex", usage=_usage()),
        get_paper=ProviderResponse(data=paper, provider="openalex", usage=_usage()),
    )
    service = ScholarServiceImpl(SimpleNamespace(), bundle)

    scholar_result = await service.get_scholar(GetScholarInput(author_id="A1"))
    assert scholar_result.data["author_id"] == "openalex:A1"
    assert scholar_result.data["match"] == {"confidence": "low", "reasons": []}

    paper_result = await service.get_paper(GetPaperInput(paper_id="doi:10.1/a"))
    assert paper_result.data["paper_id"] == "doi:10.1/a"


@pytest.mark.anyio
async def test_openalex_only_ignores_homepage_and_reranks_by_affiliation() -> None:
    candidates = [
        {
            "author_id": "openalex:A1",
            "name": "Ada Lovelace",
            "aliases": [],
            "orcid": None,
            "affiliations": ["Other Lab"],
            "homepage": "https://ada.example",
            "works_count": 100,
            "cited_by_count": 9000,
            "h_index": 40,
            "sources": ["openalex"],
        },
        {
            "author_id": "openalex:A2",
            "name": "Ada Lovelace",
            "aliases": [],
            "orcid": None,
            "affiliations": ["Analytical Engine Lab"],
            "homepage": None,
            "works_count": 10,
            "cited_by_count": 10,
            "h_index": 5,
            "sources": ["openalex"],
        },
    ]
    response = ProviderResponse(
        data={"candidates": candidates}, provider="openalex", usage=_usage()
    )
    bundle = FakeProviderBundle(search_authors=response)
    bundle.s2_enabled = False  # type: ignore[attr-defined]
    service = ScholarServiceImpl(SimpleNamespace(), bundle)

    result = await service.search_scholars(
        SearchScholarsInput(
            name="Ada Lovelace",
            affiliation="Analytical Engine Lab",
            homepage="https://ada.example",
            limit=10,
        )
    )

    ranked = result.data["candidates"]
    assert [item["author_id"] for item in ranked] == ["openalex:A2", "openalex:A1"]
    assert ranked[0]["match"]["confidence"] == "medium"
    assert ranked[0]["match"]["reasons"] == ["姓名与机构一致"]
    # payload.homepage matching candidate homepage is not a match signal any more.
    assert ranked[1]["match"]["confidence"] == "low"
    assert ranked[1]["match"]["reasons"] == ["仅姓名匹配"]


@pytest.mark.anyio
async def test_shared_homepage_does_not_merge_or_raise_confidence() -> None:
    candidates = [
        {
            "author_id": "s2:ada",
            "name": "Ada Lovelace",
            "aliases": [],
            "orcid": None,
            "affiliations": ["Analytical Engine Lab"],
            "homepage": "https://ada.example",
            "works_count": 10,
            "cited_by_count": 100,
            "h_index": 5,
            "sources": ["semantic_scholar"],
        },
        {
            "author_id": "s2:grace",
            "name": "Grace Hopper",
            "aliases": [],
            "orcid": None,
            "affiliations": ["Compiler Lab"],
            "homepage": "https://ada.example",
            "works_count": 20,
            "cited_by_count": 200,
            "h_index": 7,
            "sources": ["semantic_scholar"],
        },
    ]
    response = ProviderResponse(
        data={"candidates": candidates}, provider="semantic_scholar", usage=_usage()
    )
    service = ScholarServiceImpl(
        SimpleNamespace(), FakeProviderBundle(search_authors=response)
    )

    result = await service.search_scholars(
        SearchScholarsInput(
            name="Ada Lovelace",
            homepage="https://ada.example",
            limit=10,
        )
    )

    merged = result.data["candidates"]
    # Same homepage is not enough to union two different authors.
    assert sorted(item["author_id"] for item in merged) == ["s2:ada", "s2:grace"]
    by_id = {item["author_id"]: item for item in merged}
    assert by_id["s2:ada"]["match"]["confidence"] == "low"
    assert by_id["s2:ada"]["match"]["reasons"] == ["仅姓名匹配"]
    assert by_id["s2:grace"]["match"]["confidence"] == "low"
    assert by_id["s2:grace"]["match"]["reasons"] == ["来源候选"]
    assert all("主页一致" not in item["match"]["reasons"] for item in merged)
    # Homepage is preserved as a display-only field.
    assert by_id["s2:ada"]["homepage"] == "https://ada.example"


@pytest.mark.anyio
async def test_get_authors_passes_batch_and_keeps_missing() -> None:
    response = ProviderResponse(
        data={
            "authors": [
                {
                    "author_id": "openalex:A1",
                    "name": "Ada Lovelace",
                    "h_index": 45,
                    "cited_by_count": 8000,
                    "works_count": 120,
                    "summary_stats": {"h_index": 45},
                }
            ],
            "missing": ["openalex:A404"],
            "requested": ["openalex:A1", "openalex:A404"],
        },
        provider="openalex",
        usage=_usage("openalex", 0.0001),
    )
    bundle = FakeProviderBundle(get_authors=response)
    service = ScholarServiceImpl(SimpleNamespace(), bundle)

    result = await service.get_authors(
        GetAuthorsInput(author_ids=["openalex:A1", "openalex:A404"])
    )

    assert result.data["authors"][0]["h_index"] == 45
    assert result.data["missing"] == ["openalex:A404"]
    assert bundle.calls == [("get_authors", {"author_ids": ["openalex:A1", "openalex:A404"]})]


def _role_work(
    paper_id: str,
    *,
    position: Any,
    corresponding: Any,
    year: int | None = 2020,
) -> dict[str, Any]:
    return {
        "paper_id": paper_id,
        "title": paper_id,
        "year": year,
        "external_ids": {},
        "versions": [],
        "oa_locations": [],
        "author_position": position,
        "is_corresponding": corresponding,
    }


@pytest.mark.parametrize(
    ("left", "right"),
    [
        (("middle", True), ("first", False)),
        (("first", False), ("middle", True)),
    ],
)
def test_merge_versions_prefers_first_position_as_pair(
    left: tuple[str, bool], right: tuple[str, bool]
) -> None:
    works = [
        _role_work("doi:10.1/x", position=left[0], corresponding=left[1]),
        _role_work("doi:10.1/x", position=right[0], corresponding=right[1]),
    ]
    merged = merge_works(works)
    assert len(merged) == 1
    # "first" always wins, and its own corresponding flag comes along.
    assert merged[0]["author_position"] == "first"
    assert merged[0]["is_corresponding"] is False


def test_merge_versions_does_not_mix_position_and_corresponding() -> None:
    merged = merge_works(
        [
            _role_work("doi:10.1/x", position="last", corresponding=True),
            _role_work("doi:10.1/x", position=None, corresponding=False),
        ]
    )[0]
    assert (merged["author_position"], merged["is_corresponding"]) == ("last", True)

    merged = merge_works(
        [
            _role_work("doi:10.1/x", position=None, corresponding=True),
            _role_work("doi:10.1/x", position="middle", corresponding=False),
        ]
    )[0]
    assert (merged["author_position"], merged["is_corresponding"]) == ("middle", False)

    # Two non-first copies: keep the first non-empty pair, never borrow a flag.
    merged = merge_works(
        [
            _role_work("doi:10.1/x", position="middle", corresponding=True),
            _role_work("doi:10.1/x", position="last", corresponding=False),
        ]
    )[0]
    assert (merged["author_position"], merged["is_corresponding"]) == ("middle", True)


def test_filter_and_sort_works_keeps_missing_year() -> None:
    works = [
        _role_work("doi:10.1/missing", position="first", corresponding=False, year=None),
        _role_work("doi:10.1/old", position="first", corresponding=False, year=1990),
        _role_work("doi:10.1/ok", position="first", corresponding=False, year=2015),
    ]
    filtered = filter_and_sort_works(works, year_from=2000, year_to=2020)
    assert {item["paper_id"] for item in filtered} == {
        "doi:10.1/missing",
        "doi:10.1/ok",
    }
