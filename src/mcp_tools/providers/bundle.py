"""Default provider facade combining Semantic Scholar, OpenAlex and arXiv."""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from ...core.errors import CiteAgentError, NotFound
from ..contracts import ProviderResponse, ProviderUsage
from ..ids import canonical_author_id, canonical_paper_id
from .arxiv import ArxivProvider
from .base import (
    FALLBACK_ERRORS,
    extract_usage,
    merge_usage,
    usage_to_dicts,
)
from .openalex import OpenAlexProvider
from .semantic_scholar import SemanticScholarProvider
from .unpaywall import CoreProvider, UnpaywallProvider


def _provider_label(payload: dict[str, Any]) -> str | None:
    sources = payload.get("sources")
    if isinstance(sources, list) and sources:
        return "+".join(str(item) for item in sources if item)
    source = payload.get("source")
    return str(source) if source else None


def _combine_provider_names(responses: Iterable[ProviderResponse]) -> str:
    parts: list[str] = []
    for response in responses:
        for part in str(response.provider or "").split("+"):
            if part and part not in parts:
                parts.append(part)
    return "+".join(parts) or "unknown"


def _combine_usage(responses: Iterable[ProviderResponse]) -> list[ProviderUsage]:
    items: list[ProviderUsage] = []
    for response in responses:
        items.extend(response.usage)
    return merge_usage(items)


def _s2_enabled(runtime: Any) -> bool:
    config = getattr(runtime, "config", None)
    explicit = getattr(config, "s2_enabled", None)
    if explicit is not None:
        return bool(explicit)
    # Test doubles and older runtimes may only expose the key.
    return bool(getattr(config, "s2_api_key", None))


class DefaultProviderBundle:
    """Facade over the academic APIs.

    Provider methods only handle HTTP, normalization, cache reads/writes and
    usage accounting.  Source selection/fallback that belongs to the facade
    (S2 citations -> OpenAlex) is handled here so services stay source-agnostic.
    When S2 is disabled the facade never constructs an S2 request, not even as
    a probe before falling back to OpenAlex.
    """

    def __init__(
        self,
        runtime: Any,
        *,
        retry_attempts: int = 3,
        retry_base_delay_s: float = 1.0,
        retry_max_delay_s: float = 8.0,
    ) -> None:
        self.runtime = runtime
        self.cache = runtime.cache
        self.s2_enabled = _s2_enabled(runtime)
        provider_kwargs = {
            "retry_attempts": retry_attempts,
            "retry_base_delay_s": retry_base_delay_s,
            "retry_max_delay_s": retry_max_delay_s,
        }
        self.openalex = OpenAlexProvider(runtime, **provider_kwargs)
        self.semantic_scholar = SemanticScholarProvider(runtime, **provider_kwargs)
        self.arxiv = ArxivProvider(runtime, **provider_kwargs)
        self.unpaywall = UnpaywallProvider(runtime, **provider_kwargs)
        self.core = CoreProvider(runtime, **provider_kwargs)

    # ------------------------------------------------------------------
    # Authors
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
        responses: list[ProviderResponse] = []
        errors: list[CiteAgentError] = []
        providers = [self.openalex]
        if self.s2_enabled:
            providers.append(self.semantic_scholar)
        for provider in providers:
            try:
                response = await provider.search_authors(
                    name=name,
                    orcid=orcid,
                    affiliation=affiliation,
                    homepage=homepage,
                    limit=limit,
                )
            except CiteAgentError as exc:
                usage.extend(extract_usage(exc))
                errors.append(exc)
            else:
                usage.extend(response.usage)
                responses.append(response)
        if not responses:
            if errors:
                errors[-1].details["usage"] = usage_to_dicts(merge_usage(usage))
                raise errors[-1]
            return ProviderResponse(
                data={"candidates": [], "total": 0},
                provider="openalex+semantic_scholar" if self.s2_enabled else "openalex",
            )
        candidates: list[dict[str, Any]] = []
        for response in responses:
            data = response.data if isinstance(response.data, dict) else {}
            candidates.extend(data.get("candidates") or [])
        cached = all(response.cached for response in responses) and not usage
        return ProviderResponse(
            data={"candidates": candidates},
            provider=_combine_provider_names(responses),
            usage=[] if cached else usage,
            cached=cached,
        )

    async def get_author(self, author_id: str) -> ProviderResponse:
        canonical = canonical_author_id(author_id)
        if canonical.startswith("openalex:"):
            provider = self.openalex
        elif canonical.startswith("s2:"):
            if not self.s2_enabled:
                raise NotFound(
                    "Semantic Scholar is disabled",
                    details={"author_id": canonical, "s2_enabled": False},
                )
            provider = self.semantic_scholar
        else:  # pragma: no cover - canonical_author_id only emits these
            raise NotFound("unsupported author id", details={"author_id": canonical})
        return await provider.get_author(canonical)

    async def get_authors(self, author_ids: list[str]) -> ProviderResponse:
        """Batch author lookup with per-ID fallback.

        OpenAlex IDs are sent through the batch endpoint.  If that request
        fails, every ID is retried individually so one bad author cannot drop
        the whole enrichment pass.  S2 IDs are only resolved when S2 is on.
        """

        requested: list[str] = []
        canonical: list[str] = []
        invalid: list[str] = []
        for raw in author_ids:
            try:
                author_id = canonical_author_id(raw)
            except CiteAgentError:
                invalid.append(str(raw))
                continue
            if author_id not in canonical:
                canonical.append(author_id)
            if str(raw) not in requested:
                requested.append(str(raw))

        authors: dict[str, dict[str, Any]] = {}
        responses: list[ProviderResponse] = []
        usage: list[ProviderUsage] = []
        errors: list[CiteAgentError] = []

        openalex_ids = [item for item in canonical if item.startswith("openalex:")]
        if openalex_ids:
            try:
                response = await self.openalex.get_authors(openalex_ids)
            except CiteAgentError as exc:
                usage.extend(extract_usage(exc))
                errors.append(exc)
                for author_id in openalex_ids:
                    try:
                        single = await self.openalex.get_author(author_id)
                    except CiteAgentError as single_exc:
                        usage.extend(extract_usage(single_exc))
                        errors.append(single_exc)
                        continue
                    usage.extend(single.usage)
                    responses.append(single)
                    data = single.data if isinstance(single.data, Mapping) else {}
                    if data.get("author_id"):
                        authors[str(data["author_id"])] = dict(data)
            else:
                usage.extend(response.usage)
                responses.append(response)
                data = response.data if isinstance(response.data, Mapping) else {}
                for item in data.get("authors") or []:
                    if isinstance(item, Mapping) and item.get("author_id"):
                        authors[str(item["author_id"])] = dict(item)

        s2_ids = [item for item in canonical if item.startswith("s2:")]
        for author_id in s2_ids:
            if not self.s2_enabled:
                continue
            try:
                response = await self.semantic_scholar.get_author(author_id)
            except CiteAgentError as exc:
                usage.extend(extract_usage(exc))
                errors.append(exc)
                continue
            usage.extend(response.usage)
            responses.append(response)
            data = response.data if isinstance(response.data, Mapping) else {}
            if data.get("author_id"):
                authors[str(data["author_id"])] = dict(data)

        if not authors and errors and canonical:
            merged_usage = merge_usage(usage)
            errors[-1].details["usage"] = usage_to_dicts(merged_usage)
            raise errors[-1]

        missing = [item for item in canonical if item not in authors]
        missing.extend(item for item in invalid if item not in missing)
        cached = bool(responses) and all(response.cached for response in responses) and not usage
        return ProviderResponse(
            data={
                "authors": [authors[item] for item in canonical if item in authors],
                "missing": missing,
                "requested": requested,
            },
            provider=_combine_provider_names(responses)
            if responses
            else ("openalex" if openalex_ids else "unknown"),
            usage=[] if cached else merge_usage(usage),
            cached=cached,
        )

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
        canonical = canonical_author_id(author_id)
        if canonical.startswith("openalex:"):
            provider = self.openalex
        elif canonical.startswith("s2:"):
            if not self.s2_enabled:
                raise NotFound(
                    "Semantic Scholar is disabled",
                    details={"author_id": canonical, "s2_enabled": False},
                )
            provider = self.semantic_scholar
        else:  # pragma: no cover
            raise NotFound("unsupported author id", details={"author_id": canonical})
        return await provider.list_author_works(
            canonical,
            year_from=year_from,
            year_to=year_to,
            sort=sort,
            order=order,
            limit=limit,
            cursor=cursor,
        )

    # ------------------------------------------------------------------
    # Papers
    # ------------------------------------------------------------------
    async def search_papers(
        self,
        *,
        title: str | None = None,
        year: int | None = None,
        authors: list[str] | None = None,
        limit: int = 10,
    ) -> ProviderResponse:
        usage: list[ProviderUsage] = []
        responses: list[ProviderResponse] = []
        errors: list[CiteAgentError] = []
        providers = [self.semantic_scholar] if self.s2_enabled else []
        providers.append(self.openalex)
        for provider in providers:
            try:
                response = await provider.search_papers(
                    title=title, year=year, authors=authors, limit=limit
                )
            except CiteAgentError as exc:
                usage.extend(extract_usage(exc))
                errors.append(exc)
            else:
                usage.extend(response.usage)
                responses.append(response)
        if not responses:
            if errors:
                errors[-1].details["usage"] = usage_to_dicts(merge_usage(usage))
                raise errors[-1]
            return ProviderResponse(
                data={"candidates": [], "total": 0},
                provider="semantic_scholar+openalex" if self.s2_enabled else "openalex",
            )
        candidates: list[dict[str, Any]] = []
        for response in responses:
            data = response.data if isinstance(response.data, dict) else {}
            candidates.extend(data.get("candidates") or [])
        cached = all(response.cached for response in responses) and not usage
        return ProviderResponse(
            data={"candidates": candidates},
            provider=_combine_provider_names(responses),
            usage=[] if cached else usage,
            cached=cached,
        )

    async def get_paper(self, paper_id: str) -> ProviderResponse:
        canonical = canonical_paper_id(paper_id)
        cached = self.cache.get_paper(canonical)
        if cached is not None:
            return ProviderResponse(
                data=cached,
                provider=_provider_label(cached) or "cache",
                usage=[],
                cached=True,
            )
        prefix = canonical.split(":", 1)[0]
        if prefix == "openalex":
            providers = (self.openalex,)
        elif prefix == "s2":
            if not self.s2_enabled:
                raise NotFound(
                    "Semantic Scholar is disabled",
                    details={"paper_id": canonical, "s2_enabled": False},
                )
            providers = (self.semantic_scholar,)
        elif prefix == "arxiv":
            providers = (
                (self.semantic_scholar, self.arxiv)
                if self.s2_enabled
                else (self.arxiv,)
            )
        elif prefix == "doi":
            providers = (
                (self.openalex, self.semantic_scholar)
                if self.s2_enabled
                else (self.openalex,)
            )
        elif prefix == "pmid":
            providers = (
                (self.openalex, self.semantic_scholar)
                if self.s2_enabled
                else (self.openalex,)
            )
        else:  # pragma: no cover
            raise NotFound("unsupported paper id", details={"paper_id": canonical})

        usage: list[ProviderUsage] = []
        last_error: CiteAgentError | None = None
        for provider in providers:
            try:
                response = await provider.get_paper(canonical)
            except CiteAgentError as exc:
                usage.extend(extract_usage(exc))
                last_error = exc
                continue
            usage.extend(response.usage)
            cached_flag = response.cached and not usage
            return ProviderResponse(
                data=response.data,
                provider=response.provider,
                usage=[] if cached_flag else usage,
                cached=cached_flag,
            )
        if last_error is not None:
            last_error.details["usage"] = usage_to_dicts(merge_usage(usage))
            raise last_error
        raise NotFound("paper was not found", details={"paper_id": canonical})

    # ------------------------------------------------------------------
    # Citations
    # ------------------------------------------------------------------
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
        if not self.s2_enabled or (search and str(search).strip()):
            response = await self.openalex.list_citations(
                paper_id,
                year_from=year_from,
                year_to=year_to,
                limit=limit,
                cursor=cursor,
                sort=sort,
                order=order,
                search=search,
                include_contexts=False,
                include_intents=False,
                include_abstract=include_abstract,
                include_tldr=False,
            )
            return ProviderResponse(
                data=response.data,
                provider="openalex",
                usage=response.usage,
                cached=response.cached,
            )
        try:
            response = await self.semantic_scholar.list_citations(
                paper_id,
                year_from=year_from,
                year_to=year_to,
                limit=limit,
                cursor=cursor,
                include_contexts=include_contexts,
                include_intents=include_intents,
                include_abstract=include_abstract,
                include_tldr=include_tldr,
            )
        except FALLBACK_ERRORS as exc:
            usage.extend(extract_usage(exc))
            try:
                fallback = await self.openalex.list_citations(
                    paper_id,
                    year_from=year_from,
                    year_to=year_to,
                    limit=limit,
                    cursor=cursor,
                    sort=sort,
                    order=order,
                    search=search,
                    include_contexts=False,
                    include_intents=False,
                    include_abstract=include_abstract,
                    include_tldr=False,
                )
            except CiteAgentError as fallback_exc:
                usage.extend(extract_usage(fallback_exc))
                fallback_exc.details["usage"] = usage_to_dicts(merge_usage(usage))
                raise
            usage.extend(fallback.usage)
            return ProviderResponse(
                data=fallback.data,
                provider="openalex",
                usage=usage,
                cached=False,
            )
        return response

    # ------------------------------------------------------------------
    # Fulltext sources
    # ------------------------------------------------------------------
    async def fulltext_sources(self, paper_id: str) -> ProviderResponse:
        canonical = canonical_paper_id(paper_id)
        prefix = canonical.split(":", 1)[0]
        if prefix == "openalex":
            providers = (self.openalex, self.arxiv)
        elif prefix == "s2":
            if not self.s2_enabled:
                raise NotFound(
                    "Semantic Scholar is disabled",
                    details={"paper_id": canonical, "s2_enabled": False},
                )
            providers = (self.semantic_scholar,)
        elif prefix == "arxiv":
            providers = (
                (self.arxiv, self.semantic_scholar)
                if self.s2_enabled
                else (self.arxiv,)
            )
        else:
            providers = (
                (self.openalex, self.arxiv, self.semantic_scholar)
                if self.s2_enabled
                else (self.openalex, self.arxiv)
            )
        usage: list[ProviderUsage] = []
        responses: list[ProviderResponse] = []
        for provider in providers:
            try:
                response = await provider.fulltext_sources(canonical)
            except CiteAgentError as exc:
                usage.extend(extract_usage(exc))
                continue
            usage.extend(response.usage)
            responses.append(response)

        sources, versions = self._merge_fulltext_responses(responses)
        if not sources:
            fallback_resp = await self.fallback_fulltext_sources(canonical)
            usage.extend(fallback_resp.usage)
            responses.append(fallback_resp)
            sources, versions = self._merge_fulltext_responses(responses)
        return ProviderResponse(
            data={
                "paper_id": canonical,
                "sources": sources,
                "available_versions": versions,
            },
            provider=_combine_provider_names(responses)
            if responses
            else (
                "openalex+arxiv+semantic_scholar"
                if self.s2_enabled
                else "openalex+arxiv"
            ),
            usage=merge_usage(usage),
            cached=bool(responses) and all(item.cached for item in responses) and not usage,
        )

    async def fallback_fulltext_sources(self, paper_id: str) -> ProviderResponse:
        """Secondary preprint / OA discovery triggered when primary sources are missing or fail."""

        canonical = canonical_paper_id(paper_id)
        usage: list[ProviderUsage] = []
        responses: list[ProviderResponse] = []
        if not canonical.startswith("arxiv:"):
            try:
                arxiv_resp = await self.arxiv.fulltext_sources(
                    canonical, allow_title_search=True
                )
            except CiteAgentError as exc:
                usage.extend(extract_usage(exc))
            else:
                usage.extend(arxiv_resp.usage)
                responses.append(arxiv_resp)
        if self.unpaywall.active:
            try:
                unpaywall_resp = await self.unpaywall.fulltext_sources(canonical)
            except CiteAgentError as exc:
                usage.extend(extract_usage(exc))
            else:
                usage.extend(unpaywall_resp.usage)
                responses.append(unpaywall_resp)
        if self.core.active:
            try:
                core_resp = await self.core.fulltext_sources(canonical)
            except CiteAgentError as exc:
                usage.extend(extract_usage(exc))
            else:
                usage.extend(core_resp.usage)
                responses.append(core_resp)
        sources, versions = self._merge_fulltext_responses(responses)
        return ProviderResponse(
            data={
                "paper_id": canonical,
                "sources": sources,
                "available_versions": versions,
            },
            provider=_combine_provider_names(responses) if responses else "fallback",
            usage=merge_usage(usage),
            cached=bool(responses) and all(item.cached for item in responses) and not usage,
        )

    @staticmethod
    def _merge_fulltext_responses(
        responses: Iterable[ProviderResponse],
    ) -> tuple[list[dict[str, Any]], list[str]]:
        sources: list[dict[str, Any]] = []
        versions: list[str] = []
        seen_sources: set[tuple[Any, Any, Any]] = set()
        for response in responses:
            data = response.data if isinstance(response.data, dict) else {}
            for item in data.get("sources") or []:
                if not isinstance(item, dict):
                    continue
                key = (item.get("source"), item.get("url"), item.get("version"))
                if key in seen_sources:
                    continue
                seen_sources.add(key)
                sources.append(item)
            for version in data.get("available_versions") or []:
                if version not in versions:
                    versions.append(version)
        return sources, versions
