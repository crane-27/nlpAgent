"""Supplementary OA fulltext providers: Unpaywall (email-only) and CORE (optional key)."""

from __future__ import annotations

from typing import Any, Mapping
from urllib.parse import quote

from ...core.errors import CiteAgentError, NotFound
from ..contracts import ProviderResponse, ProviderUsage
from ..ids import canonical_paper_id
from .base import ProviderBase, attach_usage, clean_text, dedupe_dicts

UNPAYWALL_BASE = "https://api.unpaywall.org/v2"
CORE_BASE = "https://api.core.ac.uk/v3"


def _normalize_oa_version(value: Any) -> str:
    text = (clean_text(value) or "").lower()
    if "published" in text:
        return "published"
    if "accepted" in text:
        return "accepted"
    if "submitted" in text:
        return "submitted"
    return text or "unknown"


class UnpaywallProvider(ProviderBase):
    """Discover legal open-access PDF links by DOI via Unpaywall.

    Requires no API key — only a contact email (``UNPAYWALL_EMAIL`` or
    ``OPENALEX_MAILTO``).  When unconfigured or disabled, returns empty sources
    without making network requests.
    """

    name = "unpaywall"

    def __init__(self, runtime: Any, **kwargs: Any) -> None:
        super().__init__(runtime, **kwargs)
        config = getattr(runtime, "config", None)
        self.enabled = bool(getattr(config, "unpaywall_enabled", True))
        self.email = clean_text(getattr(config, "unpaywall_email", None))
        self.base_url = str(
            getattr(config, "unpaywall_base_url", UNPAYWALL_BASE) or UNPAYWALL_BASE
        ).rstrip("/")
        self.bucket = getattr(runtime, "unpaywall_bucket", None)
        self.breaker = getattr(runtime, "unpaywall_breaker", None)

    @property
    def active(self) -> bool:
        return bool(self.enabled and self.email)

    async def fulltext_sources(
        self, paper_id: str, *, doi: str | None = None
    ) -> ProviderResponse:
        usage: list[ProviderUsage] = []
        canonical = canonical_paper_id(paper_id)
        if not self.active:
            return self._response(
                {"paper_id": canonical, "sources": [], "available_versions": []},
                usage,
            )
        resolved_doi = clean_text(doi)
        if not resolved_doi and canonical.startswith("doi:"):
            resolved_doi = canonical.split(":", 1)[1]
        if not resolved_doi:
            cached = self._cached_paper(canonical)
            if isinstance(cached, Mapping):
                resolved_doi = clean_text((cached.get("external_ids") or {}).get("doi"))
        if not resolved_doi:
            return self._response(
                {"paper_id": canonical, "sources": [], "available_versions": []},
                usage,
            )

        try:
            url = f"{self.base_url}/{quote(resolved_doi, safe='')}"
            payload = await self._get_json(
                url,
                params={"email": self.email},
                usage=usage,
                endpoint="unpaywall_doi",
                limiters=(self.bucket,),
                breaker=self.breaker,
            )
            if not isinstance(payload, Mapping):
                return self._response(
                    {"paper_id": canonical, "sources": [], "available_versions": []},
                    usage,
                )
            locations: list[Mapping[str, Any]] = []
            best = payload.get("best_oa_location")
            if isinstance(best, Mapping):
                locations.append(best)
            for item in payload.get("oa_locations") or []:
                if isinstance(item, Mapping):
                    locations.append(item)

            sources: list[dict[str, Any]] = []
            versions: list[str] = []
            for loc in locations:
                pdf_url = clean_text(loc.get("url_for_pdf"))
                if not pdf_url:
                    continue
                version = _normalize_oa_version(loc.get("version"))
                sources.append(
                    {
                        "source": "unpaywall_pdf",
                        "url": pdf_url,
                        "version": version,
                        "pdf": True,
                    }
                )
                if version not in versions:
                    versions.append(version)
            sources = dedupe_dicts(sources, ("source", "url", "version"))
            return self._response(
                {
                    "paper_id": canonical,
                    "sources": sources,
                    "available_versions": versions,
                },
                usage,
            )
        except NotFound:
            return self._response(
                {"paper_id": canonical, "sources": [], "available_versions": []},
                usage,
            )
        except CiteAgentError as exc:
            attach_usage(exc, usage)
            raise


class CoreProvider(ProviderBase):
    """Optional CORE API v3 open-access fulltext discovery (key-gated)."""

    name = "core"

    def __init__(self, runtime: Any, **kwargs: Any) -> None:
        super().__init__(runtime, **kwargs)
        config = getattr(runtime, "config", None)
        self.api_key = clean_text(getattr(config, "core_api_key", None))
        self.enabled = bool(getattr(config, "core_enabled", False) and self.api_key)
        self.base_url = str(
            getattr(config, "core_base_url", CORE_BASE) or CORE_BASE
        ).rstrip("/")
        self.bucket = getattr(runtime, "core_bucket", None)
        self.breaker = getattr(runtime, "core_breaker", None)

    @property
    def active(self) -> bool:
        return bool(self.enabled and self.api_key)

    async def fulltext_sources(
        self, paper_id: str, *, doi: str | None = None, title: str | None = None
    ) -> ProviderResponse:
        usage: list[ProviderUsage] = []
        canonical = canonical_paper_id(paper_id)
        if not self.active:
            return self._response(
                {"paper_id": canonical, "sources": [], "available_versions": []},
                usage,
            )
        resolved_doi = clean_text(doi)
        resolved_title = clean_text(title)
        if not resolved_doi and canonical.startswith("doi:"):
            resolved_doi = canonical.split(":", 1)[1]
        cached = self._cached_paper(canonical)
        if isinstance(cached, Mapping):
            if not resolved_doi:
                resolved_doi = clean_text((cached.get("external_ids") or {}).get("doi"))
            if not resolved_title:
                resolved_title = clean_text(cached.get("title"))
        if resolved_doi:
            query = f'doi:"{resolved_doi}"'
        elif resolved_title and len(resolved_title) >= 12:
            query = f'title:"{resolved_title}"'
        else:
            return self._response(
                {"paper_id": canonical, "sources": [], "available_versions": []},
                usage,
            )
        try:
            payload = await self._get_json(
                f"{self.base_url}/search/works",
                params={"q": query, "limit": 3},
                headers={"Authorization": f"Bearer {self.api_key}"},
                usage=usage,
                endpoint="core_search",
                limiters=(self.bucket,),
                breaker=self.breaker,
            )
            results = payload.get("results") if isinstance(payload, Mapping) else []
            sources: list[dict[str, Any]] = []
            versions: list[str] = []
            for item in results or []:
                if not isinstance(item, Mapping):
                    continue
                pdf_url = clean_text(item.get("downloadUrl"))
                if not pdf_url:
                    for link in item.get("links") or []:
                        if isinstance(link, Mapping) and str(link.get("type") or "").lower() == "download":
                            pdf_url = clean_text(link.get("url"))
                            if pdf_url:
                                break
                if not pdf_url:
                    continue
                version = "published" if resolved_doi else "submitted"
                sources.append(
                    {
                        "source": "core_pdf",
                        "url": pdf_url,
                        "version": version,
                        "pdf": True,
                    }
                )
                if version not in versions:
                    versions.append(version)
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


__all__ = ["CoreProvider", "UnpaywallProvider"]
