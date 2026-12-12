"""arXiv provider: exact metadata and PDF locations (no citation graph)."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any, Mapping

from ...core.errors import CiteAgentError, NotFound, UpstreamError
from ..contracts import ProviderResponse, ProviderUsage
from ..ids import canonical_paper_id, normalize_external_ids, normalize_title
from .base import (
    ProviderBase,
    attach_usage,
    build_paper_record,
    clean_text,
    dedupe_dicts,
)

ARXIV_API = "https://export.arxiv.org/api/query"
ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV_NS = "{http://arxiv.org/schemas/atom}"
_ABS_RE = re.compile(r"/abs/(?P<id>[^/]+)$", re.IGNORECASE)
_VERSION_RE = re.compile(r"v(?P<version>\d+)$", re.IGNORECASE)


class ArxivProvider(ProviderBase):
    name = "arxiv"

    def __init__(self, runtime: Any, **kwargs: Any) -> None:
        super().__init__(runtime, **kwargs)
        config = getattr(runtime, "config", None)
        self.api_url = str(
            getattr(config, "arxiv_api_url", ARXIV_API) or ARXIV_API
        )
        self.interval = getattr(runtime, "arxiv_interval", None)
        self.breaker = getattr(runtime, "arxiv_breaker", None)

    # ------------------------------------------------------------------
    # Parsing / normalization
    # ------------------------------------------------------------------
    @staticmethod
    def _entry_text(entry: ET.Element, tag: str) -> str | None:
        return clean_text(entry.findtext(tag))

    def _parse_entry(self, entry: ET.Element) -> dict[str, Any]:
        raw_id = self._entry_text(entry, ATOM + "id") or ""
        title = self._entry_text(entry, ATOM + "title")
        if title and title.strip().lower() == "error":
            raise UpstreamError("arXiv returned an error entry", details={"entry": raw_id})
        match = _ABS_RE.search(raw_id)
        if match:
            arxiv_with_version = match.group("id")
        else:
            arxiv_with_version = raw_id.rstrip("/").split("/")[-1]
        version_match = _VERSION_RE.search(arxiv_with_version)
        version = version_match.group("version") if version_match else None
        arxiv_base = _VERSION_RE.sub("", arxiv_with_version)

        published = self._entry_text(entry, ATOM + "published")
        updated = self._entry_text(entry, ATOM + "updated")
        summary = self._entry_text(entry, ATOM + "summary")
        authors = [
            {"name": clean_text(name.text) or "", "author_id": None}
            for name in entry.findall(ATOM + "author/" + ATOM + "name")
        ]
        pdf_url: str | None = None
        abs_url = f"https://arxiv.org/abs/{arxiv_with_version}"
        for link in entry.findall(ATOM + "link"):
            href = clean_text(link.get("href"))
            if not href:
                continue
            link_type = (link.get("type") or "").lower()
            link_title = (link.get("title") or "").lower()
            if link_title == "pdf" or "pdf" in link_type or "/pdf/" in href:
                pdf_url = href
            elif link.get("rel") == "alternate":
                abs_url = href
        doi = self._entry_text(entry, ARXIV_NS + "doi")
        journal_ref = self._entry_text(entry, ARXIV_NS + "journal_ref")
        primary = entry.find(ARXIV_NS + "primary_category")
        primary_category = clean_text(primary.get("term")) if primary is not None else None
        comment = self._entry_text(entry, ARXIV_NS + "comment")

        external_raw: dict[str, Any] = {"arxiv": arxiv_base, "doi": doi}
        external_ids = normalize_external_ids(external_raw)
        paper_id = canonical_paper_id("arxiv:" + arxiv_base)
        if external_ids.get("doi"):
            paper_id = canonical_paper_id("doi:" + str(external_ids["doi"]))
        arxiv_canonical = canonical_paper_id("arxiv:" + arxiv_base)
        year = None
        if published and len(published) >= 4 and published[:4].isdigit():
            year = int(published[:4])
        version_label = f"v{version}" if version else "arxiv"
        oa_locations = []
        versions = []
        if pdf_url or abs_url:
            oa_locations.append(
                {
                    "url": abs_url,
                    "version": version_label,
                    "pdf_url": pdf_url,
                    "source": "arxiv",
                }
            )
        versions.append(
            {
                "paper_id": arxiv_canonical,
                "version": version_label,
                "source": "arxiv",
                "url": abs_url,
            }
        )
        paper = build_paper_record(
            paper_id=paper_id,
            external_ids=external_ids,
            title=title,
            abstract=summary,
            authors=authors,
            year=year,
            venue=journal_ref or "arXiv",
            publication_date=published,
            citation_count=None,
            reference_count=None,
            oa_locations=dedupe_dicts(oa_locations, ("url", "version", "pdf_url")),
            versions=dedupe_dicts(versions, ("paper_id", "version", "source", "url")),
            source="arxiv",
            abstract_source="arxiv",
            extra={
                "primary_category": primary_category,
                "comment": comment,
                "updated_at": updated,
            },
        )
        return paper

    def _parse_feed(self, content: bytes) -> list[dict[str, Any]]:
        try:
            root = ET.fromstring(content)
        except ET.ParseError as exc:
            raise UpstreamError(f"arXiv returned invalid XML: {exc}") from exc
        papers = []
        for entry in root.findall(ATOM + "entry"):
            papers.append(self._parse_entry(entry))
        return papers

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
        # arXiv exposes no stable author identifiers; scholar disambiguation
        # is handled by OpenAlex and Semantic Scholar.
        return self._response({"candidates": [], "total": 0}, [])

    async def get_author(self, author_id: str) -> ProviderResponse:
        raise NotFound("arXiv has no author records", details={"author_id": author_id})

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
        raise NotFound("arXiv has no author work listing", details={"author_id": author_id})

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
            params = {
                "search_query": f'ti:"{title}"',
                "max_results": max(1, min(int(limit), 50)),
                "sortBy": "relevance",
                "sortOrder": "descending",
            }
            content = await self._get_bytes(
                self.api_url,
                params=params,
                usage=usage,
                endpoint="query",
                limiters=(self.interval,),
                breaker=self.breaker,
            )
            papers = self._parse_feed(content)
            for paper in papers:
                self._put_paper(paper)
            return self._response({"candidates": papers, "total": len(papers)}, usage)
        except CiteAgentError as exc:
            attach_usage(exc, usage)
            raise

    async def get_paper(self, paper_id: str) -> ProviderResponse:
        usage: list[ProviderUsage] = []
        try:
            canonical = canonical_paper_id(paper_id)
            if not canonical.startswith("arxiv:"):
                raise NotFound("paper id is not an arXiv id", details={"paper_id": canonical})
            cached = self._cached_paper(canonical)
            if cached is not None:
                return self._response(cached, usage, cached=True, provider="arxiv")
            arxiv_value = canonical.split(":", 1)[1]
            content = await self._get_bytes(
                self.api_url,
                params={"id_list": arxiv_value},
                usage=usage,
                endpoint="query",
                limiters=(self.interval,),
                breaker=self.breaker,
            )
            papers = self._parse_feed(content)
            if not papers:
                raise NotFound("arXiv id was not found", details={"paper_id": canonical})
            paper = papers[0]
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
        raise NotFound("arXiv has no citation graph", details={"paper_id": paper_id})

    @staticmethod
    def _title_matches(target_title: str, candidate_title: str) -> bool:
        left = normalize_title(target_title)
        right = normalize_title(candidate_title)
        if not left or not right:
            return False
        if left == right:
            return True
        left_tokens = set(left.split())
        right_tokens = set(right.split())
        if not left_tokens or not right_tokens:
            return False
        overlap = len(left_tokens & right_tokens) / len(left_tokens | right_tokens)
        return overlap >= 0.9

    @staticmethod
    def _sources_from_paper(paper: Mapping[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
        sources: list[dict[str, Any]] = []
        versions: list[str] = []
        for location in paper.get("oa_locations") or []:
            if not isinstance(location, Mapping):
                continue
            url = location.get("pdf_url") or location.get("url")
            if not url:
                continue
            raw_version = clean_text(location.get("version")) or "arxiv"
            version = raw_version if raw_version.startswith("arxiv:") else f"arxiv:{raw_version}"
            sources.append(
                {
                    "source": "arxiv_pdf",
                    "url": url,
                    "version": version,
                    "pdf": bool(location.get("pdf_url") or str(url).lower().endswith(".pdf")),
                }
            )
            if version not in versions:
                versions.append(version)
        return dedupe_dicts(sources, ("source", "url", "version")), versions

    async def fulltext_sources(
        self, paper_id: str, *, allow_title_search: bool = False
    ) -> ProviderResponse:
        usage: list[ProviderUsage] = []
        try:
            canonical = canonical_paper_id(paper_id)
            if canonical.startswith("arxiv:"):
                paper_resp = await self.get_paper(canonical)
                usage.extend(paper_resp.usage)
                paper = paper_resp.data if isinstance(paper_resp.data, Mapping) else {}
                sources, versions = self._sources_from_paper(paper)
                return self._response(
                    {"paper_id": canonical, "sources": sources, "available_versions": versions},
                    usage,
                )

            cached = self._cached_paper(canonical)
            if isinstance(cached, Mapping):
                external = cached.get("external_ids")
                arxiv_id = external.get("arxiv") if isinstance(external, Mapping) else None
                if arxiv_id:
                    paper_resp = await self.get_paper(canonical_paper_id(f"arxiv:{arxiv_id}"))
                    usage.extend(paper_resp.usage)
                    paper = paper_resp.data if isinstance(paper_resp.data, Mapping) else {}
                    sources, versions = self._sources_from_paper(paper)
                    return self._response(
                        {"paper_id": canonical, "sources": sources, "available_versions": versions},
                        usage,
                    )
                title = clean_text(cached.get("title"))
                if allow_title_search and title and len(title) >= 12:
                    search_resp = await self.search_papers(title=title, limit=5)
                    usage.extend(search_resp.usage)
                    candidates = (
                        search_resp.data.get("candidates")
                        if isinstance(search_resp.data, Mapping)
                        else []
                    )
                    target_year = cached.get("year")
                    for cand in candidates or []:
                        if not isinstance(cand, Mapping):
                            continue
                        if not self._title_matches(title, str(cand.get("title") or "")):
                            continue
                        cand_year = cand.get("year")
                        if (
                            isinstance(target_year, int)
                            and isinstance(cand_year, int)
                            and abs(target_year - cand_year) > 2
                        ):
                            continue
                        sources, versions = self._sources_from_paper(cand)
                        if sources:
                            return self._response(
                                {
                                    "paper_id": canonical,
                                    "sources": sources,
                                    "available_versions": versions,
                                },
                                usage,
                            )

            raise NotFound("paper id is not an arXiv id", details={"paper_id": canonical})
        except CiteAgentError as exc:
            attach_usage(exc, usage)
            raise
