"""Shared provider plumbing for Semantic Scholar, OpenAlex and arXiv.

Providers only perform upstream HTTP, field normalization, cache reads/writes
and :class:`ProviderUsage` accounting.  They never touch session files.
"""

from __future__ import annotations

import logging
from typing import Any, Iterable, Mapping

from ...core.errors import (
    CiteAgentError,
    NotFound,
    RateLimited,
    RequestTimeout,
    UpstreamError,
)
from ...utils import is_secret_key, sha256_text, utc_now
from ..contracts import ProviderResponse, ProviderUsage
from ..http import params_hash
from ..ids import (
    canonical_paper_id,
    normalize_external_ids,
    paper_aliases,
    stable_record_sha256,
)
from ..ratelimit import retry_async

logger = logging.getLogger(__name__)

RETRYABLE_ERRORS: tuple[type[BaseException], ...] = (RateLimited, UpstreamError, RequestTimeout)
FALLBACK_ERRORS: tuple[type[BaseException], ...] = (
    RateLimited,
    UpstreamError,
    RequestTimeout,
    NotFound,
)


def usage_to_dicts(usage: Iterable[ProviderUsage]) -> list[dict[str, Any]]:
    return [
        {
            "provider": item.provider,
            "count": max(0, int(item.count)),
            "cost_usd": round(max(0.0, float(item.cost_usd)), 8),
        }
        for item in usage
    ]


def attach_usage(exc: CiteAgentError, usage: Iterable[ProviderUsage]) -> None:
    """Attach already-accounted usage to a provider error.

    The bundle inspects ``details['usage']`` so a failed primary source still
    contributes to ``api_usage`` when a fallback provider succeeds.
    """

    entries = usage_to_dicts(usage)
    if not entries:
        return
    existing = exc.details.get("usage") if isinstance(exc.details, dict) else None
    if isinstance(existing, list):
        merged = list(existing)
        for entry in entries:
            for current in merged:
                if current.get("provider") == entry["provider"]:
                    current["count"] = int(current.get("count") or 0) + entry["count"]
                    current["cost_usd"] = round(
                        float(current.get("cost_usd") or 0.0) + entry["cost_usd"], 8
                    )
                    break
            else:
                merged.append(entry)
        exc.details["usage"] = merged
    else:
        exc.details["usage"] = entries


def extract_usage(exc: BaseException) -> list[ProviderUsage]:
    if not isinstance(exc, CiteAgentError) or not isinstance(exc.details, dict):
        return []
    raw = exc.details.get("usage")
    if not isinstance(raw, list):
        return []
    usage: list[ProviderUsage] = []
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        try:
            usage.append(
                ProviderUsage(
                    provider=str(item.get("provider") or "unknown"),
                    count=max(1, int(item.get("count") or 1)),
                    cost_usd=max(0.0, float(item.get("cost_usd") or 0.0)),
                )
            )
        except (TypeError, ValueError):
            continue
    return usage


def merge_usage(items: Iterable[ProviderUsage]) -> list[ProviderUsage]:
    """Sum usage entries per provider while preserving first-seen order."""

    order: list[str] = []
    totals: dict[str, ProviderUsage] = {}
    for item in items:
        key = str(item.provider)
        if key not in totals:
            totals[key] = ProviderUsage(provider=key, count=0, cost_usd=0.0)
            order.append(key)
        totals[key].count += max(0, int(item.count))
        totals[key].cost_usd = round(totals[key].cost_usd + max(0.0, float(item.cost_usd)), 8)
    return [totals[key] for key in order]


def choose_paper_id(external_ids: Mapping[str, Any] | None, fallback: str) -> str:
    """Apply the project priority: DOI > arXiv > S2 > OpenAlex."""

    normalized = normalize_external_ids(dict(external_ids or {}))
    try:
        if normalized.get("doi"):
            return canonical_paper_id("doi:" + str(normalized["doi"]))
        if normalized.get("arxiv"):
            return canonical_paper_id("arxiv:" + str(normalized["arxiv"]))
        if normalized.get("s2"):
            return canonical_paper_id("s2:" + str(normalized["s2"]))
        if normalized.get("openalex"):
            return canonical_paper_id("openalex:" + str(normalized["openalex"]))
    except CiteAgentError:
        pass
    return canonical_paper_id(fallback)


def build_paper_record(
    *,
    paper_id: str,
    external_ids: Mapping[str, Any] | None,
    title: str | None,
    abstract: str | None,
    authors: list[dict[str, Any]],
    year: int | None,
    venue: str | None,
    publication_date: str | None,
    citation_count: int | None,
    reference_count: int | None,
    oa_locations: list[dict[str, Any]],
    versions: list[dict[str, Any]],
    source: str,
    abstract_source: str | None = None,
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    normalized_external = normalize_external_ids(dict(external_ids or {}))
    clean_abstract = abstract.strip() if isinstance(abstract, str) and abstract.strip() else None
    abstract_sha256 = sha256_text(clean_abstract) if clean_abstract else None
    record_sha256 = stable_record_sha256(
        paper_id=paper_id,
        external_ids=normalized_external,
        title=title,
        year=year,
        venue=venue,
        authors=authors,
        abstract_sha256=abstract_sha256,
    )
    payload: dict[str, Any] = {
        "paper_id": paper_id,
        "external_ids": normalized_external,
        "title": title,
        "abstract": clean_abstract,
        "abstract_sha256": abstract_sha256,
        "record_sha256": record_sha256,
        "authors": authors,
        "year": year,
        "venue": venue,
        "publication_date": publication_date,
        "citation_count": citation_count,
        "reference_count": reference_count,
        "oa_locations": oa_locations,
        "versions": versions,
        "source": source,
        "abstract_source": abstract_source or source,
        "fetched_at": utc_now(),
    }
    if extra:
        payload.update(dict(extra))
    return payload


def reconstruct_abstract(inverted_index: Mapping[str, Any] | None) -> str | None:
    """Rebuild OpenAlex's ``abstract_inverted_index`` into plain text."""

    if not isinstance(inverted_index, Mapping) or not inverted_index:
        return None
    positions: list[tuple[int, str]] = []
    for word, offsets in inverted_index.items():
        if not isinstance(offsets, (list, tuple)):
            continue
        for offset in offsets:
            try:
                positions.append((int(offset), str(word)))
            except (TypeError, ValueError):
                continue
    if not positions:
        return None
    positions.sort(key=lambda item: item[0])
    return " ".join(word for _, word in positions)


def clean_text(value: Any) -> str | None:
    if value in (None, ""):
        return None
    text = " ".join(str(value).split())
    return text or None


def strip_orcid(value: Any) -> str | None:
    if value in (None, ""):
        return None
    text = str(value).strip()
    lowered = text.lower()
    if "orcid.org/" in lowered:
        text = text.split("orcid.org/", 1)[1]
    text = text.strip("/ ")
    return text or None


def dedupe_dicts(items: Iterable[dict[str, Any]], key_fields: tuple[str, ...]) -> list[dict[str, Any]]:
    seen: set[tuple[Any, ...]] = set()
    result: list[dict[str, Any]] = []
    for item in items:
        key = tuple(item.get(field) for field in key_fields)
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def _safe_params_hash(params: Mapping[str, Any] | None) -> str:
    """Hash request parameters without persisting credentials."""

    sanitized = {
        str(key): value
        for key, value in (params or {}).items()
        if not is_secret_key(str(key))
    }
    return params_hash(sanitized)


class ProviderBase:
    """Common request, retry, breaker and accounting behaviour."""

    name = "provider"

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
        self.http = runtime.http
        self.retry_attempts = max(1, int(retry_attempts))
        self.retry_base_delay_s = max(0.0, float(retry_base_delay_s))
        self.retry_max_delay_s = max(self.retry_base_delay_s, float(retry_max_delay_s))

    # ------------------------------------------------------------------
    # HTTP helpers
    # ------------------------------------------------------------------
    def _headers(self) -> dict[str, str]:
        return {}

    async def _get_json(
        self,
        url: str,
        *,
        params: Mapping[str, Any] | None,
        usage: list[ProviderUsage],
        endpoint: str,
        cost_usd: float = 0.0,
        limiters: Iterable[Any] = (),
        breaker: Any | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> Any:
        if self.name == "openalex" and not getattr(self.runtime.config, "openalex_enabled", True):
            raise UpstreamError("OpenAlex disabled in provider settings")
        async def attempt() -> Any:
            for limiter in limiters:
                if limiter is not None:
                    await limiter.acquire()
            if breaker is not None and not await breaker.allow():
                raise UpstreamError(
                    "provider circuit breaker is open",
                    details={"provider": self.name},
                )
            try:
                payload, _response = await self.http.get_json(
                    url,
                    params=params,
                    headers=dict(headers or self._headers()),
                )
            except CiteAgentError as exc:
                self.cache.record_api_call(
                    self.name,
                    endpoint,
                    params_hash=_safe_params_hash(params),
                    status=exc.code.value,
                    cost_usd=0.0,
                )
                usage.append(ProviderUsage(provider=self.name, count=1, cost_usd=0.0))
                if breaker is not None and isinstance(exc, RETRYABLE_ERRORS):
                    await breaker.record_failure()
                raise
            self.cache.record_api_call(
                self.name,
                endpoint,
                params_hash=_safe_params_hash(params),
                status="ok",
                cost_usd=float(cost_usd),
            )
            usage.append(
                ProviderUsage(provider=self.name, count=1, cost_usd=max(0.0, float(cost_usd)))
            )
            if breaker is not None:
                await breaker.record_success()
            return payload

        return await retry_async(
            attempt,
            attempts=self.retry_attempts,
            base_delay_s=self.retry_base_delay_s,
            max_delay_s=self.retry_max_delay_s,
        )

    async def _get_bytes(
        self,
        url: str,
        *,
        params: Mapping[str, Any] | None,
        usage: list[ProviderUsage],
        endpoint: str,
        cost_usd: float = 0.0,
        limiters: Iterable[Any] = (),
        breaker: Any | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> bytes:
        async def attempt() -> bytes:
            for limiter in limiters:
                if limiter is not None:
                    await limiter.acquire()
            if breaker is not None and not await breaker.allow():
                raise UpstreamError(
                    "provider circuit breaker is open",
                    details={"provider": self.name},
                )
            try:
                content, _response = await self.http.get_bytes(
                    url,
                    params=params,
                    headers=dict(headers or self._headers()),
                )
            except CiteAgentError as exc:
                self.cache.record_api_call(
                    self.name,
                    endpoint,
                    params_hash=_safe_params_hash(params),
                    status=exc.code.value,
                    cost_usd=0.0,
                )
                usage.append(ProviderUsage(provider=self.name, count=1, cost_usd=0.0))
                if breaker is not None and isinstance(exc, RETRYABLE_ERRORS):
                    await breaker.record_failure()
                raise
            self.cache.record_api_call(
                self.name,
                endpoint,
                params_hash=_safe_params_hash(params),
                status="ok",
                cost_usd=float(cost_usd),
            )
            usage.append(
                ProviderUsage(provider=self.name, count=1, cost_usd=max(0.0, float(cost_usd)))
            )
            if breaker is not None:
                await breaker.record_success()
            return content

        return await retry_async(
            attempt,
            attempts=self.retry_attempts,
            base_delay_s=self.retry_base_delay_s,
            max_delay_s=self.retry_max_delay_s,
        )

    # ------------------------------------------------------------------
    # Cache helpers
    # ------------------------------------------------------------------
    def _cached_author(self, author_id: str) -> dict[str, Any] | None:
        return self.cache.get_author(author_id)

    def _put_author(self, payload: dict[str, Any]) -> None:
        author_id = payload.get("author_id")
        if not author_id:
            return
        self.cache.put_author(str(author_id), payload, source=self.name)

    def _cached_paper(self, paper_id: str) -> dict[str, Any] | None:
        return self.cache.get_paper(paper_id)

    def _put_paper(self, payload: dict[str, Any]) -> None:
        paper_id = payload.get("paper_id")
        if not paper_id:
            return
        aliases = paper_aliases(str(paper_id), payload.get("external_ids") or {})
        self.cache.put_paper(
            str(paper_id),
            payload,
            source=str(payload.get("source") or self.name),
            aliases=aliases,
        )

    # ------------------------------------------------------------------
    # Response helpers
    # ------------------------------------------------------------------
    def _response(
        self,
        data: Any,
        usage: list[ProviderUsage],
        *,
        cached: bool = False,
        provider: str | None = None,
    ) -> ProviderResponse:
        return ProviderResponse(
            data=data,
            provider=provider or self.name,
            usage=[] if cached else list(usage),
            cached=cached,
        )
