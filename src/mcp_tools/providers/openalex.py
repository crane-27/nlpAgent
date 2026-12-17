"""OpenAlex provider: authors, works, citations and OA locations."""

from __future__ import annotations

import re
from typing import Any, Mapping

from ...core.errors import BudgetExhausted, CiteAgentError, NotFound, UpstreamError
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
    reconstruct_abstract,
    strip_orcid,
)

OPENALEX_BASE = "https://api.openalex.org"

_AUTHOR_SELECT = (
    "id,orcid,display_name,display_name_alternatives,works_count,cited_by_count,"
    "summary_stats,affiliations,last_known_institutions,ids"
)
_WORK_SELECT = (
    "id,doi,title,display_name,publication_year,publication_date,cited_by_count,"
    "cited_by_percentile_year,referenced_works_count,authorships,"
    "abstract_inverted_index,ids,primary_location,best_oa_location,locations,type,"
    "is_authors_truncated"
)

COST_WORK_LIST = 0.0001
COST_SEARCH = 0.001
COST_SINGLE = 0.0


def _as_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_bool(value: Any) -> bool | None:
    """Parse OpenAlex boolean-ish fields without truthiness coercion.

    OpenAlex may emit booleans as real booleans, integers (``1``/``0``) or
    strings (``"true"``/``"false"``).  Anything else is unknown, not ``False``.
    """

    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        if value == 1:
            return True
        if value == 0:
            return False
        return None
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "1", "yes"}:
            return True
        if lowered in {"false", "0", "no"}:
            return False
    return None


def _percentile_max(value: Any) -> int | None:
    """OpenAlex returns ``{"min": x, "max": y}``; keep the upper bound."""

    if isinstance(value, Mapping):
        for key in ("max", "min"):
            parsed = _as_int(value.get(key))
            if parsed is not None:
                return parsed
        return None
    return _as_int(value)


class OpenAlexProvider(ProviderBase):
    name = "openalex"

    def __init__(self, runtime: Any, **kwargs: Any) -> None:
        super().__init__(runtime, **kwargs)
        config = getattr(runtime, "config", None)
        self.api_key = getattr(config, "openalex_api_key", None) or None
        self.mailto = getattr(config, "openalex_mailto", None) or None
        self.base_url = str(
            getattr(config, "openalex_base_url", OPENALEX_BASE) or OPENALEX_BASE
        ).rstrip("/")
        self.bucket = getattr(runtime, "openalex_bucket", None)
        self.breaker = getattr(runtime, "openalex_breaker", None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _auth_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if self.api_key:
            params["api_key"] = self.api_key
        if self.mailto:
            params["mailto"] = self.mailto
        return params

    def _normalize_author(self, raw: Mapping[str, Any]) -> dict[str, Any]:
        raw_ids = raw.get("ids") if isinstance(raw.get("ids"), Mapping) else {}
        author_id = canonical_author_id(str(raw.get("id") or raw_ids.get("openalex")))
        affiliations: list[str] = []
        for item in raw.get("affiliations") or []:
            if isinstance(item, Mapping):
                institution = item.get("institution") or {}
                name = clean_text(institution.get("display_name") or item.get("display_name"))
            else:
                name = clean_text(item)
            if name and name not in affiliations:
                affiliations.append(name)
        for item in raw.get("last_known_institutions") or []:
            name = clean_text(item.get("display_name") if isinstance(item, Mapping) else item)
            if name and name not in affiliations:
                affiliations.append(name)
        aliases = [
            clean_text(alias)
            for alias in (raw.get("display_name_alternatives") or [])
            if clean_text(alias)
        ]
        summary = raw.get("summary_stats") if isinstance(raw.get("summary_stats"), Mapping) else {}
        return {
            "author_id": author_id,
            "name": clean_text(raw.get("display_name")) or author_id,
            "aliases": sorted(set(aliases)),
            "orcid": strip_orcid(raw.get("orcid") or raw_ids.get("orcid")),
            "affiliations": affiliations,
            # OpenAlex does not expose an author homepage field; only S2 can
            # supply this signal.  Keep the key for shape compatibility.
            "homepage": None,
            "works_count": _as_int(raw.get("works_count")),
            "cited_by_count": _as_int(raw.get("cited_by_count")),
            "h_index": _as_int(summary.get("h_index")),
            "summary_stats": dict(summary),
            "sources": ["openalex"],
            "match": {"confidence": "low", "reasons": []},
        }

    @staticmethod
    def _extract_arxiv(raw: Mapping[str, Any]) -> str | None:
        ids = raw.get("ids") if isinstance(raw.get("ids"), Mapping) else {}
        # Prefer the explicit ``arxiv`` key.  OpenAlex also stores the DOI
        # ``10.48550/arXiv.*``; matching the substring "arxiv" in every value
        # would mistake the DOI URL for an arXiv identifier.
        for key, value in ids.items():
            if str(key).lower() == "arxiv" and isinstance(value, str) and value.strip():
                return value
        for value in ids.values():
            if isinstance(value, str) and "arxiv.org/" in value.lower():
                return value
        for location in raw.get("locations") or []:
            if not isinstance(location, Mapping):
                continue
            for key in ("landing_page_url", "pdf_url"):
                value = location.get(key)
                if isinstance(value, str) and "arxiv.org/" in value.lower():
                    return value
        return None

    def _normalize_work(
        self, raw: Mapping[str, Any], *, author_id: str | None = None, abstract_source: str = "openalex"
    ) -> dict[str, Any]:
        raw_ids = raw.get("ids") if isinstance(raw.get("ids"), Mapping) else {}
        work_id = raw.get("id") or raw_ids.get("openalex")
        if not work_id:
            raise UpstreamError("OpenAlex work is missing an id")
        external_raw: dict[str, Any] = {
            "doi": raw_ids.get("doi") or raw.get("doi"),
            "openalex": work_id,
            "pmid": raw_ids.get("pmid"),
        }
        arxiv = self._extract_arxiv(raw)
        if arxiv:
            external_raw["arxiv"] = arxiv
        external_ids = normalize_external_ids(external_raw)
        if not external_ids.get("openalex"):
            raise UpstreamError("OpenAlex work has no usable work id", details={"id": work_id})
        paper_id = canonical_paper_id("openalex:" + str(external_ids["openalex"]))
        # Prefer DOI/arXiv canonical ids when present.
        if external_ids.get("doi"):
            paper_id = canonical_paper_id("doi:" + str(external_ids["doi"]))
        elif external_ids.get("arxiv"):
            paper_id = canonical_paper_id("arxiv:" + str(external_ids["arxiv"]))

        authors: list[dict[str, Any]] = []
        author_position: str | None = None
        author_corresponding: bool | None = None
        for authorship in raw.get("authorships") or []:
            if not isinstance(authorship, Mapping):
                continue
            author = authorship.get("author") or {}
            name = clean_text(author.get("display_name") or authorship.get("raw_author_name"))
            aid_raw = author.get("id")
            aid: str | None = None
            if aid_raw:
                try:
                    aid = canonical_author_id(str(aid_raw))
                except CiteAgentError:
                    aid = None
            institutions: list[str] = []
            for institution in authorship.get("institutions") or []:
                if isinstance(institution, Mapping):
                    institution_name = clean_text(institution.get("display_name"))
                else:
                    institution_name = clean_text(institution)
                if institution_name and institution_name not in institutions:
                    institutions.append(institution_name)
            position = clean_text(authorship.get("author_position"))
            corresponding = _as_bool(authorship.get("is_corresponding"))
            if name or aid:
                authors.append(
                    {
                        "name": name or "",
                        "author_id": aid,
                        "author_position": position,
                        "is_corresponding": corresponding,
                        "institutions": institutions,
                    }
                )
            if author_id and aid == author_id and position is not None:
                # Duplicate authorships must not let a null position erase a
                # real role; position and flag always come from one record.
                author_position = position
                author_corresponding = corresponding
        if author_position is None and author_id:
            for authorship in raw.get("authorships") or []:
                if not isinstance(authorship, Mapping):
                    continue
                author = authorship.get("author") or {}
                try:
                    aid = canonical_author_id(str(author.get("id")))
                except CiteAgentError:
                    continue
                if aid != author_id:
                    continue
                position = clean_text(authorship.get("author_position"))
                if position is None:
                    continue
                author_position = position
                author_corresponding = _as_bool(authorship.get("is_corresponding"))
                break

        venue = None
        for key in ("primary_location", "best_oa_location", "host_venue"):
            location = raw.get(key)
            if isinstance(location, Mapping):
                source = location.get("source")
                if isinstance(source, Mapping):
                    venue = clean_text(source.get("display_name"))
                if not venue:
                    venue = clean_text(location.get("display_name"))
                if venue:
                    break

        oa_locations: list[dict[str, Any]] = []
        versions: list[dict[str, Any]] = []
        seen_locations: set[tuple[str | None, str | None]] = set()
        for location in raw.get("locations") or []:
            if not isinstance(location, Mapping):
                continue
            landing = clean_text(location.get("landing_page_url"))
            pdf = clean_text(location.get("pdf_url"))
            if not landing and not pdf:
                continue
            key = (landing, pdf)
            if key in seen_locations:
                continue
            seen_locations.add(key)
            version = clean_text(location.get("version"))
            oa_locations.append(
                {
                    "url": landing or pdf,
                    "version": version,
                    "pdf_url": pdf,
                    "source": "openalex",
                }
            )
            if version:
                versions.append(
                    {
                        "paper_id": paper_id,
                        "version": version,
                        "source": "openalex",
                        "url": landing or pdf,
                    }
                )
        if not oa_locations:
            for key in ("best_oa_location", "primary_location"):
                location = raw.get(key)
                if not isinstance(location, Mapping):
                    continue
                landing = clean_text(location.get("landing_page_url"))
                pdf = clean_text(location.get("pdf_url"))
                if not landing and not pdf:
                    continue
                version = clean_text(location.get("version"))
                oa_locations.append(
                    {"url": landing or pdf, "version": version, "pdf_url": pdf, "source": "openalex"}
                )
                if version:
                    versions.append(
                        {
                            "paper_id": paper_id,
                            "version": version,
                            "source": "openalex",
                            "url": landing or pdf,
                        }
                    )
        if arxiv:
            try:
                arxiv_canonical = canonical_paper_id("arxiv:" + str(arxiv))
                versions.append(
                    {
                        "paper_id": arxiv_canonical,
                        "version": "arxiv",
                        "source": "arxiv",
                        "url": "https://arxiv.org/abs/" + str(external_ids.get("arxiv")),
                    }
                )
            except CiteAgentError:
                pass

        paper = build_paper_record(
            paper_id=paper_id,
            external_ids=external_ids,
            title=clean_text(raw.get("title") or raw.get("display_name")),
            abstract=reconstruct_abstract(raw.get("abstract_inverted_index")),
            authors=authors,
            year=_as_int(raw.get("publication_year")),
            venue=venue,
            publication_date=clean_text(raw.get("publication_date")),
            citation_count=_as_int(raw.get("cited_by_count")),
            reference_count=_as_int(raw.get("referenced_works_count")),
            oa_locations=dedupe_dicts(oa_locations, ("url", "version", "pdf_url")),
            versions=dedupe_dicts(versions, ("paper_id", "version", "source", "url")),
            source="openalex",
            abstract_source=abstract_source,
        )
        paper["author_position"] = author_position
        paper["is_corresponding"] = author_corresponding
        paper["authors_truncated"] = _as_bool(raw.get("is_authors_truncated"))
        paper["cited_by_percentile_year"] = _percentile_max(
            raw.get("cited_by_percentile_year")
        )
        paper["type"] = raw.get("type")
        return paper

    async def _expand_truncated_work(
        self,
        raw: Mapping[str, Any],
        work: dict[str, Any],
        canonical_author: str,
        usage: list[ProviderUsage],
    ) -> dict[str, Any]:
        """Fetch a single work when list authorships are truncated.

        OpenAlex's list endpoint truncates ``authorships`` for very large
        author lists.  Only works whose target author role is still unknown
        need the extra request.  A failed fetch keeps the partial record so a
        single bad work cannot fail the whole page.
        """

        external = (
            work.get("external_ids")
            if isinstance(work.get("external_ids"), Mapping)
            else {}
        )
        openalex_work_id = external.get("openalex")
        if not openalex_work_id:
            raw_id = raw.get("id")
            if isinstance(raw_id, str) and raw_id.strip():
                try:
                    openalex_work_id = normalize_external_ids(
                        {"openalex": raw_id}
                    ).get("openalex")
                except CiteAgentError:
                    openalex_work_id = None
        if not openalex_work_id:
            return work
        try:
            payload = await self._get_json(
                f"{self.base_url}/works/{openalex_work_id}",
                params=self._auth_params() or None,
                usage=usage,
                endpoint="work",
                cost_usd=COST_SINGLE,
                limiters=(self.bucket,),
                breaker=self.breaker,
            )
        except BudgetExhausted:
            raise
        except CiteAgentError:
            return work
        if not isinstance(payload, Mapping):
            return work
        try:
            expanded = self._normalize_work(payload, author_id=canonical_author)
        except CiteAgentError:
            return work
        if expanded.get("author_position") is None:
            # Still unknown after the full fetch: flag it so the phase skips
            # this work rather than guessing a role.
            expanded["authors_truncated"] = True
        return expanded

    def _normalize_citation(self, raw: Mapping[str, Any], target_id: str) -> dict[str, Any]:
        citing = self._normalize_work(raw)
        citing["abstract_source"] = "openalex"
        return {
            "target_paper_id": target_id,
            "citing_paper": citing,
            "contexts": [],
            "contexts_available": False,
            "intents": [],
            "is_influential": None,
            "source": "openalex",
            "fetched_at": utc_now(),
        }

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
            params: dict[str, Any] = {
                "per-page": max(1, min(int(limit), 50)),
                "select": _AUTHOR_SELECT,
                **self._auth_params(),
            }
            cost = COST_SEARCH
            clean_orcid = strip_orcid(orcid)
            if clean_orcid:
                params["filter"] = "orcid:" + str(clean_orcid)
                cost = COST_WORK_LIST
            elif name:
                params["search"] = name
            else:
                return self._response({"candidates": [], "total": 0}, usage)
            payload = await self._get_json(
                self.base_url + "/authors",
                params=params,
                usage=usage,
                endpoint="authors_search",
                cost_usd=cost,
                limiters=(self.bucket,),
                breaker=self.breaker,
            )
            results = payload.get("results") or []
            candidates = []
            for raw in results:
                if not isinstance(raw, Mapping):
                    continue
                author = self._normalize_author(raw)
                self._put_author(author)
                candidates.append(author)
            total = (payload.get("meta") or {}).get("count")
            return self._response({"candidates": candidates, "total": total}, usage)
        except CiteAgentError as exc:
            attach_usage(exc, usage)
            raise

    async def get_author(self, author_id: str) -> ProviderResponse:
        usage: list[ProviderUsage] = []
        try:
            canonical = canonical_author_id(author_id)
            if not canonical.startswith("openalex:"):
                raise NotFound("author id is not an OpenAlex id", details={"author_id": canonical})
            cached = self._cached_author(canonical)
            if cached is not None:
                return self._response(cached, usage, cached=True, provider="openalex")
            work_id = canonical.split(":", 1)[1]
            payload = await self._get_json(
                f"{self.base_url}/authors/{work_id}",
                params={"select": _AUTHOR_SELECT, **self._auth_params()},
                usage=usage,
                endpoint="author",
                cost_usd=COST_SINGLE,
                limiters=(self.bucket,),
                breaker=self.breaker,
            )
            if not isinstance(payload, Mapping):
                raise UpstreamError("OpenAlex author response is not an object")
            author = self._normalize_author(payload)
            self._put_author(author)
            return self._response(author, usage)
        except CiteAgentError as exc:
            attach_usage(exc, usage)
            raise

    async def get_authors(self, author_ids: list[str]) -> ProviderResponse:
        """Batch-fetch OpenAlex authors (up to 50 per request).

        Missing IDs are reported instead of failing the whole batch; callers
        can fall back to individual requests when the batch request itself
        fails.  Cached authors never reach the network.
        """

        usage: list[ProviderUsage] = []
        try:
            canonical: list[str] = []
            for raw in author_ids:
                try:
                    author_id = canonical_author_id(raw)
                except CiteAgentError:
                    continue
                if author_id.startswith("openalex:") and author_id not in canonical:
                    canonical.append(author_id)

            authors: dict[str, dict[str, Any]] = {}
            for author_id in canonical:
                cached = self._cached_author(author_id)
                if cached is not None:
                    authors[author_id] = cached

            uncached = [author_id for author_id in canonical if author_id not in authors]
            for start in range(0, len(uncached), 50):
                chunk = uncached[start : start + 50]
                values = [author_id.split(":", 1)[1] for author_id in chunk]
                payload = await self._get_json(
                    self.base_url + "/authors",
                    params={
                        "filter": "ids.openalex:" + "|".join(values),
                        "per-page": max(1, min(len(values), 50)),
                        "select": _AUTHOR_SELECT,
                        **self._auth_params(),
                    },
                    usage=usage,
                    endpoint="authors_batch",
                    cost_usd=COST_WORK_LIST,
                    limiters=(self.bucket,),
                    breaker=self.breaker,
                )
                for raw in payload.get("results") or []:
                    if not isinstance(raw, Mapping):
                        continue
                    author = self._normalize_author(raw)
                    self._put_author(author)
                    authors[author["author_id"]] = author

            missing = [author_id for author_id in canonical if author_id not in authors]
            return self._response(
                {
                    "authors": [
                        authors[author_id]
                        for author_id in canonical
                        if author_id in authors
                    ],
                    "missing": missing,
                    "requested": canonical,
                },
                usage,
                cached=bool(canonical) and not usage,
            )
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
            if not canonical.startswith("openalex:"):
                raise NotFound("author id is not an OpenAlex id", details={"author_id": canonical})
            work_author = canonical.split(":", 1)[1]
            page = 1
            if cursor:
                try:
                    page = max(1, int(cursor))
                except (TypeError, ValueError):
                    page = 1
            per_page = max(1, min(int(limit), 100))
            filters = [f"authorships.author.id:{work_author}"]
            if year_from is not None and year_to is not None:
                filters.append(f"publication_year:{int(year_from)}-{int(year_to)}")
            elif year_from is not None:
                filters.append(f"publication_year:>{int(year_from) - 1}")
            elif year_to is not None:
                filters.append(f"publication_year:<{int(year_to) + 1}")
            sort_field = {
                "cited_by_count": "cited_by_count",
                "year": "publication_year",
                "title": "display_name",
            }.get(sort, "cited_by_count")
            params: dict[str, Any] = {
                "filter": ",".join(filters),
                "sort": f"{sort_field}:{'desc' if order == 'desc' else 'asc'}",
                "per-page": per_page,
                "page": page,
                "select": _WORK_SELECT,
                **self._auth_params(),
            }
            payload = await self._get_json(
                self.base_url + "/works",
                params=params,
                usage=usage,
                endpoint="author_works",
                cost_usd=COST_WORK_LIST,
                limiters=(self.bucket,),
                breaker=self.breaker,
            )
            results = payload.get("results") or []
            works = []
            for raw in results:
                if not isinstance(raw, Mapping):
                    continue
                work = self._normalize_work(raw, author_id=canonical)
                if (
                    work.get("authors_truncated") is True
                    and work.get("author_position") is None
                ):
                    work = await self._expand_truncated_work(
                        raw, work, canonical, usage
                    )
                self._put_paper(work)
                works.append(work)
            meta = payload.get("meta") or {}
            total = _as_int(meta.get("count"))
            meta_per_page = _as_int(meta.get("per_page"))
            meta_page = _as_int(meta.get("page"))
            effective_per_page = meta_per_page if meta_per_page and meta_per_page > 0 else per_page
            current_page = meta_page if meta_page and meta_page > 0 else page
            result_count = len(results)
            if total is not None:
                fetched = (current_page - 1) * effective_per_page + result_count
                has_more = result_count > 0 and fetched < total
            else:
                # No count: a short (or empty) page means the last page.
                has_more = result_count > 0 and result_count >= effective_per_page
            next_cursor = str(current_page + 1) if has_more else None
            return self._response(
                {
                    "author_id": canonical,
                    "works": works,
                    "total": total,
                    "next_cursor": next_cursor,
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
                "search": title,
                "per-page": max(1, min(int(limit), 50)),
                "select": _WORK_SELECT,
                **self._auth_params(),
            }
            if year is not None:
                params["filter"] = f"publication_year:{int(year)}"
            payload = await self._get_json(
                self.base_url + "/works",
                params=params,
                usage=usage,
                endpoint="works_search",
                cost_usd=COST_SEARCH,
                limiters=(self.bucket,),
                breaker=self.breaker,
            )
            results = payload.get("results") or []
            candidates = []
            for raw in results:
                if not isinstance(raw, Mapping):
                    continue
                paper = self._normalize_work(raw)
                self._put_paper(paper)
                candidates.append(paper)
            total = (payload.get("meta") or {}).get("count")
            return self._response({"candidates": candidates, "total": total}, usage)
        except CiteAgentError as exc:
            attach_usage(exc, usage)
            raise

    async def get_paper(self, paper_id: str) -> ProviderResponse:
        usage: list[ProviderUsage] = []
        try:
            canonical = canonical_paper_id(paper_id)
            cached = self._cached_paper(canonical)
            if cached is not None:
                return self._response(cached, usage, cached=True, provider="openalex")
            prefix, _, value = canonical.partition(":")
            if prefix == "openalex":
                url = f"{self.base_url}/works/{value}"
            elif prefix == "doi":
                url = f"{self.base_url}/works/https://doi.org/{value}"
            elif prefix == "pmid":
                url = f"{self.base_url}/works/pmid:{value}"
            else:
                raise NotFound(
                    "OpenAlex cannot resolve this paper id directly",
                    details={"paper_id": canonical},
                )
            payload = await self._get_json(
                url,
                params={"select": _WORK_SELECT, **self._auth_params()},
                usage=usage,
                endpoint="work",
                cost_usd=COST_SINGLE,
                limiters=(self.bucket,),
                breaker=self.breaker,
            )
            if not isinstance(payload, Mapping):
                raise UpstreamError("OpenAlex work response is not an object")
            paper = self._normalize_work(payload)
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
        sort: str | None = None,
        order: str = "desc",
        search: str | None = None,
        include_contexts: bool = True,
        include_intents: bool = True,
        include_abstract: bool = True,
        include_tldr: bool = True,
    ) -> ProviderResponse:
        usage: list[ProviderUsage] = []
        try:
            canonical = canonical_paper_id(paper_id)
            if canonical.startswith("openalex:"):
                work_id = canonical.split(":", 1)[1]
                target_paper: dict[str, Any] = {"external_ids": {"openalex": work_id}}
            else:
                paper_resp = await self.get_paper(canonical)
                usage.extend(paper_resp.usage)
                target_paper = paper_resp.data if isinstance(paper_resp.data, Mapping) else {}
                work_id = (target_paper.get("external_ids") or {}).get("openalex")
                if not work_id:
                    raise NotFound(
                        "OpenAlex work id could not be resolved",
                        details={"paper_id": canonical},
                    )
            filters = [f"cites:{work_id}"]
            if year_from is not None and year_to is not None:
                filters.append(f"publication_year:{int(year_from)}-{int(year_to)}")
            elif year_from is not None:
                filters.append(f"publication_year:>{int(year_from) - 1}")
            elif year_to is not None:
                filters.append(f"publication_year:<{int(year_to) + 1}")
            if search and str(search).strip():
                cleaned_search = re.sub(r"[,:|]+", " ", str(search)).strip()
                if cleaned_search:
                    filters.append(f"title_and_abstract.search:{cleaned_search}")
            params: dict[str, Any] = {
                "filter": ",".join(filters),
                "per-page": max(1, min(int(limit), 100)),
                "cursor": cursor or "*",
                "select": _WORK_SELECT,
                **self._auth_params(),
            }
            direction = "asc" if str(order or "").lower() == "asc" else "desc"
            if sort == "citation_count":
                params["sort"] = f"cited_by_count:{direction}"
            elif sort == "year":
                params["sort"] = f"publication_year:{direction}"
            payload = await self._get_json(
                self.base_url + "/works",
                params=params,
                usage=usage,
                endpoint="works_cites",
                cost_usd=COST_WORK_LIST,
                limiters=(self.bucket,),
                breaker=self.breaker,
            )
            results = payload.get("results") or []
            citations = []
            for raw in results:
                if not isinstance(raw, Mapping):
                    continue
                citation = self._normalize_citation(raw, canonical)
                if not include_abstract:
                    citation["citing_paper"]["abstract"] = None
                    citation["citing_paper"]["abstract_sha256"] = None
                    citation["citing_paper"]["abstract_source"] = None
                if not include_tldr:
                    citation["citing_paper"]["tldr"] = None
                citations.append(citation)
            meta = payload.get("meta") or {}
            return self._response(
                {
                    "paper_id": canonical,
                    "citations": citations,
                    "total": _as_int(meta.get("count")),
                    "next": clean_text(meta.get("next_cursor")),
                    "contexts_available": False,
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
            if canonical.startswith("openalex:"):
                work_id = canonical.split(":", 1)[1]
                paper_resp = await self.get_paper("openalex:" + work_id)
            else:
                paper_resp = await self.get_paper(canonical)
            usage.extend(paper_resp.usage)
            paper = paper_resp.data if isinstance(paper_resp.data, Mapping) else {}
            sources: list[dict[str, Any]] = []
            versions: list[str] = []
            for location in paper.get("oa_locations") or []:
                if not isinstance(location, Mapping):
                    continue
                version = clean_text(location.get("version")) or "unknown"
                pdf_url = clean_text(location.get("pdf_url"))
                if pdf_url:
                    sources.append(
                        {
                            "source": "openalex_pdf",
                            "url": pdf_url,
                            "version": version,
                            "pdf": True,
                        }
                    )
                    if version not in versions:
                        versions.append(version)
                landing = clean_text(location.get("url")) or clean_text(
                    location.get("landing_page_url")
                )
                if landing:
                    derived = self._derive_direct_pdf(landing, version)
                    if derived is not None:
                        sources.append(derived)
                        if derived["version"] not in versions:
                            versions.append(derived["version"])
            # ACL Anthology DOI derivation (e.g. 10.18653/v1/2025.acl-long.313)
            doi = clean_text((paper.get("external_ids") or {}).get("doi"))
            if not doi and canonical.startswith("doi:"):
                doi = canonical.split(":", 1)[1]
            if doi and doi.lower().startswith("10.18653/v1/"):
                acl_id = doi.split("10.18653/v1/", 1)[1].strip("/")
                if acl_id:
                    sources.append(
                        {
                            "source": "acl_anthology_pdf",
                            "url": f"https://aclanthology.org/{acl_id}.pdf",
                            "version": "published",
                            "pdf": True,
                        }
                    )
                    if "published" not in versions:
                        versions.append("published")
            sources = dedupe_dicts(sources, ("source", "url", "version"))
            return self._response(
                {
                    "paper_id": canonical,
                    "sources": sources,
                    "available_versions": versions,
                },
                usage,
            )
        except CiteAgentError as exc:
            attach_usage(exc, usage)
            raise

    @staticmethod
    def _derive_direct_pdf(landing_url: str, version: str) -> dict[str, Any] | None:
        lowered = landing_url.lower()
        if "openreview.net/forum" in lowered and "id=" in landing_url:
            forum_id = landing_url.split("id=", 1)[1].split("&", 1)[0].strip()
            if forum_id:
                return {
                    "source": "openreview_pdf",
                    "url": f"https://openreview.net/pdf?id={forum_id}",
                    "version": version if version != "unknown" else "published",
                    "pdf": True,
                }
        if "aclanthology.org/" in lowered and not lowered.endswith(".pdf"):
            trimmed = landing_url.rstrip("/")
            if trimmed.count("/") >= 3:
                return {
                    "source": "acl_anthology_pdf",
                    "url": f"{trimmed}.pdf",
                    "version": version if version != "unknown" else "published",
                    "pdf": True,
                }
        if "arxiv.org/abs/" in lowered:
            arxiv_id = landing_url.split("arxiv.org/abs/", 1)[1].split("?", 1)[0].strip("/")
            if arxiv_id:
                return {
                    "source": "arxiv_pdf",
                    "url": f"https://arxiv.org/pdf/{arxiv_id}.pdf",
                    "version": "arxiv",
                    "pdf": True,
                }
        return None
