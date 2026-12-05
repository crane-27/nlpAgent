"""Semantic Scholar provider: authors, papers, citations and contexts."""

from __future__ import annotations

from typing import Any, Mapping

from ...core.errors import CiteAgentError, NotFound, UpstreamError
from ...utils import utc_now
from ..contracts import ProviderResponse, ProviderUsage
from ..ids import (
    canonical_author_id,
    canonical_paper_id,
    normalize_external_ids,
)
from .base import (
    ProviderBase,
    attach_usage,
    build_paper_record,
    clean_text,
    dedupe_dicts,
    strip_orcid,
)

S2_BASE = "https://api.semanticscholar.org/graph/v1"

_AUTHOR_FIELDS = (
    "authorId,name,aliases,affiliations,homepage,paperCount,citationCount,hIndex,externalIds"
)
_PAPER_FIELDS = (
    "paperId,externalIds,title,abstract,year,venue,publicationDate,citationCount,"
    "referenceCount,authors,openAccessPdf,tldr,publicationTypes,journal,publicationVenue"
)
_CITATION_PAPER_FIELDS = (
    "paperId,externalIds,title,year,venue,publicationDate,citationCount,"
    "referenceCount,authors,openAccessPdf,publicationTypes,journal"
)


def _as_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _looks_like_pdf_url(url: str) -> bool:
    """Recognise PDF URLs even when they omit the ``.pdf`` suffix.

    Semantic Scholar commonly returns arXiv open-access URLs as
    ``https://arxiv.org/pdf/1706.03762``; treating that as native text feeds
    PDF bytes to the UTF-8 decoder.
    """

    lowered = url.strip().lower().split("?", 1)[0].split("#", 1)[0]
    if lowered.endswith(".pdf"):
        return True
    return "/pdf/" in lowered or lowered.endswith("/pdf")


def _external_map(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in (raw or {}).items():
        if value in (None, ""):
            continue
        lowered = str(key).lower()
        if lowered in {"doi", "arxiv", "pubmed", "pmid", "corpusid", "mag", "orcid", "openalex"}:
            result[lowered] = value
    return result


class SemanticScholarProvider(ProviderBase):
    name = "semantic_scholar"

    def __init__(self, runtime: Any, **kwargs: Any) -> None:
        super().__init__(runtime, **kwargs)
        config = getattr(runtime, "config", None)
        self.api_key = getattr(config, "s2_api_key", None) or None
        self.base_url = str(
            getattr(config, "s2_base_url", S2_BASE) or S2_BASE
        ).rstrip("/")
        self.bucket = getattr(runtime, "s2_bucket", None)
        self.interval = getattr(runtime, "s2_interval", None)
        self.breaker = getattr(runtime, "s2_breaker", None)
        # Interface list for the bundle/tests: HTTP client only needs headers.
        self._limiters = tuple(item for item in (self.bucket, self.interval) if item is not None)

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.api_key:
            headers["x-api-key"] = self.api_key
        return headers

    # ------------------------------------------------------------------
    # Normalization
    # ------------------------------------------------------------------
    def _normalize_author(self, raw: Mapping[str, Any]) -> dict[str, Any]:
        author_id = canonical_author_id("s2:" + str(raw.get("authorId") or raw.get("author_id")))
        external = _external_map(raw.get("externalIds") if isinstance(raw.get("externalIds"), Mapping) else {})
        return {
            "author_id": author_id,
            "name": clean_text(raw.get("name")) or author_id,
            "aliases": sorted(
                {
                    clean_text(alias)
                    for alias in (raw.get("aliases") or [])
                    if clean_text(alias)
                }
            ),
            "orcid": strip_orcid(external.get("orcid")),
            "affiliations": [
                clean_text(item)
                for item in (raw.get("affiliations") or [])
                if clean_text(item)
            ],
            "homepage": clean_text(raw.get("homepage")),
            "works_count": _as_int(raw.get("paperCount")),
            "cited_by_count": _as_int(raw.get("citationCount")),
            "h_index": _as_int(raw.get("hIndex")),
            "sources": ["semantic_scholar"],
            "match": {"confidence": "low", "reasons": []},
        }

    def _normalize_paper(self, raw: Mapping[str, Any]) -> dict[str, Any]:
        external_map = _external_map(raw.get("externalIds") if isinstance(raw.get("externalIds"), Mapping) else {})
        external_raw: dict[str, Any] = {
            "doi": external_map.get("doi"),
            "arxiv": external_map.get("arxiv"),
            "s2": raw.get("paperId") or raw.get("paper_id"),
            "pmid": external_map.get("pubmed") or external_map.get("pmid"),
        }
        external_ids = normalize_external_ids(external_raw)
        if not external_ids.get("s2") and not external_ids.get("doi") and not external_ids.get("arxiv"):
            raise UpstreamError("Semantic Scholar paper has no usable id")
        paper_id = canonical_paper_id("s2:" + str(external_ids.get("s2") or "unknown"))
        if external_ids.get("doi"):
            paper_id = canonical_paper_id("doi:" + str(external_ids["doi"]))
        elif external_ids.get("arxiv"):
            paper_id = canonical_paper_id("arxiv:" + str(external_ids["arxiv"]))

        authors: list[dict[str, Any]] = []
        for author in raw.get("authors") or []:
            if not isinstance(author, Mapping):
                continue
            name = clean_text(author.get("name"))
            aid_raw = author.get("authorId")
            aid: str | None = None
            if aid_raw:
                try:
                    aid = canonical_author_id("s2:" + str(aid_raw))
                except CiteAgentError:
                    aid = None
            if name or aid:
                authors.append({"name": name or "", "author_id": aid})

        journal = raw.get("journal") if isinstance(raw.get("journal"), Mapping) else {}
        publication_venue = (
            raw.get("publicationVenue") if isinstance(raw.get("publicationVenue"), Mapping) else {}
        )
        venue = (
            clean_text(raw.get("venue"))
            or clean_text(journal.get("name"))
            or clean_text(publication_venue.get("name"))
        )

        oa_locations: list[dict[str, Any]] = []
        versions: list[dict[str, Any]] = []
        open_access_pdf = raw.get("openAccessPdf")
        if isinstance(open_access_pdf, Mapping):
            url = clean_text(open_access_pdf.get("url"))
            if url:
                oa_locations.append(
                    {
                        "url": url,
                        "version": "publishedVersion",
                        "pdf_url": url,
                        "source": "semantic_scholar",
                    }
                )
                versions.append(
                    {
                        "paper_id": paper_id,
                        "version": "publishedVersion",
                        "source": "semantic_scholar",
                        "url": url,
                    }
                )
        if external_ids.get("arxiv"):
            try:
                arxiv_id = canonical_paper_id("arxiv:" + str(external_ids["arxiv"]))
                versions.append(
                    {
                        "paper_id": arxiv_id,
                        "version": "arxiv",
                        "source": "arxiv",
                        "url": "https://arxiv.org/abs/" + str(external_ids["arxiv"]),
                    }
                )
            except CiteAgentError:
                pass

        tldr = raw.get("tldr") if isinstance(raw.get("tldr"), Mapping) else {}
        paper = build_paper_record(
            paper_id=paper_id,
            external_ids=external_ids,
            title=clean_text(raw.get("title")),
            abstract=clean_text(raw.get("abstract")),
            authors=authors,
            year=_as_int(raw.get("year")),
            venue=venue,
            publication_date=clean_text(raw.get("publicationDate")),
            citation_count=_as_int(raw.get("citationCount")),
            reference_count=_as_int(raw.get("referenceCount")),
            oa_locations=dedupe_dicts(oa_locations, ("url", "version", "pdf_url")),
            versions=dedupe_dicts(versions, ("paper_id", "version", "source", "url")),
            source="semantic_scholar",
            abstract_source="semantic_scholar",
            extra={
                "tldr": clean_text(tldr.get("text")),
                "open_access_pdf": (
                    clean_text(open_access_pdf.get("url"))
                    if isinstance(open_access_pdf, Mapping)
                    else None
                ),
                "publication_types": list(raw.get("publicationTypes") or []),
            },
        )
        return paper

    def _normalize_citation(
        self,
        raw: Mapping[str, Any],
        target_id: str,
        *,
        include_contexts: bool,
        include_intents: bool,
        include_abstract: bool,
        include_tldr: bool,
    ) -> dict[str, Any]:
        citing_raw = raw.get("citingPaper") if isinstance(raw.get("citingPaper"), Mapping) else {}
        citing = self._normalize_paper(citing_raw)
        if not include_abstract:
            citing["abstract"] = None
            citing["abstract_sha256"] = None
            citing["abstract_source"] = None
        if not include_tldr:
            citing["tldr"] = None
        contexts = list(raw.get("contexts") or []) if include_contexts else []
        intents = list(raw.get("intents") or []) if include_intents else []
        return {
            "target_paper_id": target_id,
            "citing_paper": citing,
            "contexts": [str(item) for item in contexts],
            "contexts_available": bool(include_contexts and contexts),
            "intents": [str(item) for item in intents],
            "is_influential": bool(raw.get("isInfluential")) if raw.get("isInfluential") is not None else None,
            "source": "semantic_scholar",
            "fetched_at": utc_now(),
        }

    @staticmethod
    def _paper_path_id(canonical: str) -> str:
        prefix, _, value = canonical.partition(":")
        if prefix == "s2":
            return value
        if prefix == "doi":
            return "DOI:" + value
        if prefix == "arxiv":
            return "ARXIV:" + value
        if prefix == "pmid":
            return "PMID:" + value
        raise NotFound(
            "Semantic Scholar cannot resolve this paper id directly",
            details={"paper_id": canonical},
        )

    # ------------------------------------------------------------------
    # Provider API
    # ------------------------------------------------------------------
    async def search_authors(
        self,
        *,
        name: str | None = None,
        orcid: str | None = None,
        affiliation: str | None = None,
        homepage: str | None = None,
        limit: int = 10,
    ) -> ProviderResponse:
        usage: list[ProviderUsage] = []
        try:
            if not name:
                # S2 author search has no ORCID filter; do not invent matches.
                return self._response({"candidates": [], "total": 0}, usage)
            params: dict[str, Any] = {
                "query": name,
                "fields": _AUTHOR_FIELDS,
                "limit": max(1, min(int(limit), 50)),
            }
            payload = await self._get_json(
                self.base_url + "/author/search",
                params=params,
                usage=usage,
                endpoint="author_search",
                limiters=self._limiters,
                breaker=self.breaker,
            )
            data = payload.get("data") or []
            candidates = []
            for raw in data:
                if not isinstance(raw, Mapping):
                    continue
                author = self._normalize_author(raw)
                self._put_author(author)
                candidates.append(author)
            return self._response(
                {"candidates": candidates, "total": _as_int(payload.get("total"))},
                usage,
            )
        except CiteAgentError as exc:
            attach_usage(exc, usage)
            raise

    async def get_author(self, author_id: str) -> ProviderResponse:
        usage: list[ProviderUsage] = []
        try:
            canonical = canonical_author_id(author_id)
            if not canonical.startswith("s2:"):
                raise NotFound("author id is not a Semantic Scholar id", details={"author_id": canonical})
            cached = self._cached_author(canonical)
            if cached is not None:
                return self._response(cached, usage, cached=True, provider="semantic_scholar")
            payload = await self._get_json(
                f"{self.base_url}/author/{canonical.split(':', 1)[1]}",
                params={"fields": _AUTHOR_FIELDS},
                usage=usage,
                endpoint="author",
                limiters=self._limiters,
                breaker=self.breaker,
            )
            if not isinstance(payload, Mapping):
                raise UpstreamError("Semantic Scholar author response is not an object")
            author = self._normalize_author(payload)
            self._put_author(author)
            return self._response(author, usage)
        except CiteAgentError as exc:
            attach_usage(exc, usage)
            raise

    async def list_author_works(
        self,
        author_id: str,
        *,
        year_from: int | None = None,
        year_to: int | None = None,
        sort: str = "cited_by_count",
        order: str = "desc",
        limit: int = 50,
        cursor: str | None = None,
    ) -> ProviderResponse:
        usage: list[ProviderUsage] = []
        try:
            canonical = canonical_author_id(author_id)
            if not canonical.startswith("s2:"):
                raise NotFound("author id is not a Semantic Scholar id", details={"author_id": canonical})
            offset = 0
            if cursor:
                try:
                    offset = max(0, int(cursor))
                except (TypeError, ValueError):
                    offset = 0
            page_limit = max(1, min(int(limit), 100))
            payload = await self._get_json(
                f"{self.base_url}/author/{canonical.split(':', 1)[1]}/papers",
                params={"fields": _PAPER_FIELDS, "limit": page_limit, "offset": offset},
                usage=usage,
                endpoint="author_papers",
                limiters=self._limiters,
                breaker=self.breaker,
            )
            data = payload.get("data") or []
            works = []
            for raw in data:
                if not isinstance(raw, Mapping):
                    continue
                paper = self._normalize_paper(raw)
                if year_from is not None and (paper.get("year") or 0) < year_from:
                    continue
                if year_to is not None and (paper.get("year") or 0) > year_to:
                    continue
                self._put_paper(paper)
                works.append(paper)
            reverse = order == "desc"

            def _sort_key(item: Mapping[str, Any]) -> Any:
                if sort == "year":
                    return item.get("year") or 0
                if sort == "title":
                    return (item.get("title") or "").casefold()
                return item.get("citation_count") or 0

            works.sort(key=_sort_key, reverse=reverse)
            next_value = payload.get("next")
            if next_value is None and len(data) >= page_limit:
                next_value = offset + page_limit
            return self._response(
                {
                    "author_id": canonical,
                    "works": works,
                    "total": _as_int(payload.get("total")),
                    "next_cursor": str(next_value) if next_value is not None else None,
                },
                usage,
            )
        except CiteAgentError as exc:
            attach_usage(exc, usage)
            raise

    async def search_papers(
        self,
        *,
        title: str | None = None,
        year: int | None = None,
        authors: list[str] | None = None,
        limit: int = 10,
    ) -> ProviderResponse:
        usage: list[ProviderUsage] = []
        try:
            if not title:
                return self._response({"candidates": [], "total": 0}, usage)
            params: dict[str, Any] = {
                "query": title,
                "fields": _PAPER_FIELDS,
                "limit": max(1, min(int(limit), 50)),
            }
            if year is not None:
                params["year"] = str(int(year))
            payload = await self._get_json(
                self.base_url + "/paper/search",
                params=params,
                usage=usage,
                endpoint="paper_search",
                limiters=self._limiters,
                breaker=self.breaker,
            )
            data = payload.get("data") or []
            candidates = []
            for raw in data:
                if not isinstance(raw, Mapping):
                    continue
                paper = self._normalize_paper(raw)
                self._put_paper(paper)
                candidates.append(paper)
            return self._response(
                {"candidates": candidates, "total": _as_int(payload.get("total"))},
                usage,
            )
        except CiteAgentError as exc:
            attach_usage(exc, usage)
            raise

    async def get_paper(self, paper_id: str) -> ProviderResponse:
        usage: list[ProviderUsage] = []
        try:
            canonical = canonical_paper_id(paper_id)
            cached = self._cached_paper(canonical)
            if cached is not None:
                return self._response(cached, usage, cached=True, provider="semantic_scholar")
            path_id = self._paper_path_id(canonical)
            payload = await self._get_json(
                f"{self.base_url}/paper/{path_id}",
                params={"fields": _PAPER_FIELDS},
                usage=usage,
                endpoint="paper",
                limiters=self._limiters,
                breaker=self.breaker,
            )
            if not isinstance(payload, Mapping):
                raise UpstreamError("Semantic Scholar paper response is not an object")
            paper = self._normalize_paper(payload)
            self._put_paper(paper)
            return self._response(paper, usage)
        except CiteAgentError as exc:
            attach_usage(exc, usage)
            raise

    async def list_citations(
        self,
        paper_id: str,
        *,
        year_from: int | None = None,
        year_to: int | None = None,
        limit: int = 200,
        cursor: str | None = None,
        include_contexts: bool = True,
        include_intents: bool = True,
        include_abstract: bool = True,
        include_tldr: bool = True,
    ) -> ProviderResponse:
        usage: list[ProviderUsage] = []
        try:
            canonical = canonical_paper_id(paper_id)
            path_id = self._paper_path_id(canonical)
            offset = 0
            if cursor:
                try:
                    offset = max(0, int(cursor))
                except (TypeError, ValueError):
                    offset = 0
            fields = ["contexts", "intents", "isInfluential"]
            fields.append("citingPaper." + _CITATION_PAPER_FIELDS.replace(",", ",citingPaper."))
            if include_abstract:
                fields.append("citingPaper.abstract")
            # S2's citations endpoint rejects ``citingPaper.tldr`` as an
            # unsupported field; leave the normalized tldr as null instead of
            # failing the whole citations call.
            params: dict[str, Any] = {
                "fields": ",".join(fields),
                "limit": max(1, min(int(limit), 1000)),
                "offset": offset,
            }
            payload = await self._get_json(
                f"{self.base_url}/paper/{path_id}/citations",
                params=params,
                usage=usage,
                endpoint="paper_citations",
                limiters=self._limiters,
                breaker=self.breaker,
            )
            data = payload.get("data") or []
            citations = []
            for raw in data:
                if not isinstance(raw, Mapping):
                    continue
                citation = self._normalize_citation(
                    raw,
                    canonical,
                    include_contexts=include_contexts,
                    include_intents=include_intents,
                    include_abstract=include_abstract,
                    include_tldr=include_tldr,
                )
                citing_year = citation.get("citing_paper", {}).get("year")
                if year_from is not None and (citing_year or 0) < year_from:
                    continue
                if year_to is not None and (citing_year or 0) > year_to:
                    continue
                citations.append(citation)
            total = payload.get("total")
            next_value = payload.get("next")
            if next_value is None and len(data) >= int(params["limit"]):
                next_value = offset + len(data)
            contexts_available = bool(
                include_contexts
                and any(citation.get("contexts") for citation in citations)
            )
            return self._response(
                {
                    "paper_id": canonical,
                    "citations": citations,
                    "total": _as_int(total) if total is not None else len(data),
                    "next": str(next_value) if next_value is not None else None,
                    "contexts_available": contexts_available,
                },
                usage,
            )
        except CiteAgentError as exc:
            attach_usage(exc, usage)
            raise

    async def fulltext_sources(self, paper_id: str) -> ProviderResponse:
        usage: list[ProviderUsage] = []
        try:
            canonical = canonical_paper_id(paper_id)
            paper_resp = await self.get_paper(canonical)
            usage.extend(paper_resp.usage)
            paper = paper_resp.data if isinstance(paper_resp.data, Mapping) else {}
            url = clean_text(paper.get("open_access_pdf"))
            sources: list[dict[str, Any]] = []
            versions: list[str] = []
            if url:
                sources.append(
                    {
                        "source": "s2_full_document",
                        "url": url,
                        "version": "s2",
                        "pdf": _looks_like_pdf_url(url),
                    }
                )
                versions.append("s2")
            return self._response(
                {"paper_id": canonical, "sources": sources, "available_versions": versions},
                usage,
            )
        except CiteAgentError as exc:
            attach_usage(exc, usage)
            raise
