"""Fulltext retrieval and in-paper search (P3).

Source chain: ``local_pdf`` → ``openalex_pdf`` → ``arxiv_pdf`` →
``s2_full_document``.  Parser chain: PyMuPDF → pdftotext → GROBID (optional)
for PDFs, and ``s2_native`` for text already parsed by Semantic Scholar.

The service only talks to upstream sources through ``runtime.http`` (except
GROBID, which is parser-side and lives in :mod:`mcp_tools.parsers`).  Local
PDFs are matched from ``runtime.config.local_pdf_dir``; callers never pass a
filesystem path.
"""

from __future__ import annotations

import asyncio
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ...core.errors import (
    CiteAgentError,
    ErrorCode,
    FulltextUnavailable,
    InvalidArgument,
    RequestTimeout,
    NotFound,
    UpstreamError,
)
from .. import ids
from ..envelope import ToolResult
from ..parsers import (
    ParseResult,
    locator_at,
    normalize_text,
    normalize_with_map,
    parse_text_document,
    select_parsers,
)
from ..providers.base import extract_usage, usage_to_dicts
from ..schemas import GetFulltextInput, SearchWithinPaperInput

_SOURCE_ORDER = {
    "local_pdf": 0,
    "acl_anthology_pdf": 1,
    "openreview_pdf": 2,
    "openalex_pdf": 3,
    "unpaywall_pdf": 4,
    "arxiv_pdf": 5,
    "core_pdf": 6,
    "s2_full_document": 7,
}
_HTTP_SCHEMES = {"http", "https"}
_RETRYABLE_CODES = {
    ErrorCode.TIMEOUT,
    ErrorCode.RATE_LIMITED,
    ErrorCode.UPSTREAM_ERROR,
}
# A blank page, an error page or a parser stub is not a usable paper.  Real
# article fulltexts are much longer; this threshold rejects download/error
# pages that still contain a few lines of boilerplate.
MIN_FULLTEXT_CHARS = 200
_PLACEHOLDER_MARKERS = (
    "preparing to download",
    "hhs vulnerability disclosure",
    "access denied",
    "enable javascript",
    "just a moment",
    "checking your browser",
    "cf-browser-verification",
)
_PDF_MAGIC = b"%PDF-"
_HTML_PREFIXES = (
    b"<!doctype html",
    b"<html",
    b"<head",
    b"<body",
    b"<title",
)


def _looks_like_pdf(data: bytes, content_type: str | None) -> bool:
    if content_type and "application/pdf" in content_type.casefold():
        return True
    return data.lstrip().startswith(_PDF_MAGIC)


def _looks_like_html(data: bytes, content_type: str | None) -> bool:
    if content_type:
        lowered = content_type.casefold()
        if "text/html" in lowered or "application/xhtml" in lowered:
            return True
    stripped = data.lstrip().lower()
    return any(stripped.startswith(prefix) for prefix in _HTML_PREFIXES)


def _text_is_empty(text: str) -> bool:
    return len(normalize_text(text)) < MIN_FULLTEXT_CHARS


def _looks_like_placeholder(text: str) -> bool:
    """Reject download/error pages that survive the byte-length check."""
    normalized = normalize_text(text).casefold()
    if len(normalized) >= 2000:
        return False
    return any(marker in normalized for marker in _PLACEHOLDER_MARKERS)


@dataclass(frozen=True)
class _Source:
    source: str
    version: str
    url: str | None = None
    path: Path | None = None
    pdf: bool = True


_JSON_TEXT_KEYS = ("text", "content", "fullText", "full_text")
_JSON_PAGE_KEYS = ("pages", "page", "body")
_JSON_CONTAINER_KEYS = (
    "paper",
    "data",
    "document",
    "fullDocument",
    "full_document",
    "result",
)


def _looks_like_json(data: bytes, content_type: str | None) -> bool:
    if content_type and "json" in content_type.casefold():
        return True
    stripped = data.lstrip()
    if stripped.startswith(b"\xef\xbb\xbf"):
        stripped = stripped[3:].lstrip()
    return stripped.startswith(b"{") or stripped.startswith(b"[")


def _json_text_value(value: Any) -> str | None:
    """Extract plain text from the JSON shapes S2 has used for full text.

    Only known text-bearing fields and page containers are inspected; the
    function never treats arbitrary metadata strings as article text.
    """

    if isinstance(value, str):
        return value if value.strip() else None
    if isinstance(value, list):
        parts = [_json_text_value(item) for item in value]
        return "\n\n".join(part for part in parts if part) or None
    if isinstance(value, dict):
        for key in _JSON_TEXT_KEYS:
            if key in value:
                text = _json_text_value(value[key])
                if text:
                    return text
        for key in _JSON_PAGE_KEYS:
            if key in value:
                text = _json_text_value(value[key])
                if text:
                    return text
        for key in _JSON_CONTAINER_KEYS:
            if key in value:
                text = _json_text_value(value[key])
                if text:
                    return text
    return None


def _extract_s2_json_text(
    data: bytes, content_type: str | None
) -> tuple[str | None, str | None, str | None]:
    """Return ``(text, error_code, error_message)`` for a JSON response."""

    try:
        payload = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, "UPSTREAM_ERROR", f"invalid S2 full-document JSON: {exc}"
    text = _json_text_value(payload)
    if not text:
        return None, "FULLTEXT_UNAVAILABLE", "S2 full-document JSON contains no extractable text"
    return text, None, None


def _attempt(
    source: str,
    code: str,
    message: str,
    *,
    retryable: bool = False,
    parser: str | None = None,
    retry_after_s: float | None = None,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "source": source,
        "code": code,
        "retryable": bool(retryable),
        "message": message,
    }
    if parser:
        item["parser"] = parser
    if retry_after_s is not None:
        item["retry_after_s"] = float(retry_after_s)
    return item


def _attempt_from_error(
    source: str,
    exc: CiteAgentError,
    *,
    parser: str | None = None,
) -> dict[str, Any]:
    return _attempt(
        source,
        exc.code.value,
        exc.message,
        retryable=exc.retryable or exc.code in _RETRYABLE_CODES,
        parser=parser,
        retry_after_s=exc.retry_after_s,
    )


def _version_rank(version: str) -> tuple[int, int]:
    value = _normalize_version(version)
    if value == "published":
        return (0, 0)
    if value == "accepted":
        return (1, 0)
    if value == "submitted":
        return (2, 0)
    if value == "arxiv":
        return (3, -(10**9))
    match = re.fullmatch(r"arxiv:v(\d+)", value)
    if match:
        # Highest arXiv version sorts first.
        return (3, -int(match.group(1)))
    if value == "s2":
        return (4, 0)
    return (5, 0)


def _sort_versions(versions: Any) -> list[str]:
    unique = {
        _normalize_version(str(item))
        for item in versions
        if item is not None and str(item).strip()
    }
    unique.discard("")
    return sorted(unique, key=lambda item: (_version_rank(item), item))


def _source_rank(source: str) -> int:
    return _SOURCE_ORDER.get(source, 99)


def _normalize_version(value: Any) -> str:
    text = str(value or "").strip()
    lowered = text.casefold()
    aliases = {
        "published": "published",
        "publishedversion": "published",
        "accepted": "accepted",
        "acceptedversion": "accepted",
        "submitted": "submitted",
        "submittedversion": "submitted",
        "arxiv": "arxiv",
        "s2": "s2",
        "s2_native": "s2",
    }
    if lowered in aliases:
        return aliases[lowered]
    match = re.fullmatch(r"(?:arxiv:)?v?(\d+)", lowered)
    if match:
        return f"arxiv:v{int(match.group(1))}"
    if lowered.startswith("arxiv:"):
        tail = lowered.split(":", 1)[1].strip()
        match = re.fullmatch(r"v?(\d+)", tail)
        if match:
            return f"arxiv:v{int(match.group(1))}"
        if tail in {"arxiv", "latest", ""}:
            return "arxiv"
        if tail in {"published", "publishedversion"}:
            return "published"
        if tail in {"accepted", "acceptedversion"}:
            return "accepted"
        if tail in {"submitted", "submittedversion"}:
            return "submitted"
        return "arxiv:" + tail
    return lowered


def _default_version(source: str) -> str:
    if source == "openalex_pdf":
        return "published"
    if source == "arxiv_pdf":
        return "arxiv"
    if source == "s2_full_document":
        return "s2"
    return "published"


def _normalize_filename(value: str) -> str:
    text = unicodedata.normalize("NFKC", str(value)).casefold()
    return "".join(char for char in text if char.isalnum())


def _local_version(path: Path) -> str:
    stem = path.stem.casefold()
    if "accepted" in stem:
        return "accepted"
    if "submitted" in stem:
        return "submitted"
    if "arxiv" in stem:
        match = re.search(r"arxiv[^v]*v(\d+)", stem)
        if match:
            return f"arxiv:v{int(match.group(1))}"
        match = re.search(r"(?:^|[_\-])v(\d+)(?:$|[_\-])", stem)
        if match:
            return f"arxiv:v{int(match.group(1))}"
        return "arxiv"
    return "published"


class FulltextService:
    def __init__(self, runtime: Any, providers: Any) -> None:
        self.runtime = runtime
        self.providers = providers

    # ------------------------------------------------------------------
    # Public tools
    # ------------------------------------------------------------------
    async def get_fulltext(self, payload: GetFulltextInput) -> ToolResult:
        try:
            async with asyncio.timeout(payload.timeout_s):
                return await self._get_fulltext(payload)
        except TimeoutError as exc:
            raise RequestTimeout(f"fulltext lookup exceeded {payload.timeout_s}s") from exc

    async def _get_fulltext(self, payload: GetFulltextInput) -> ToolResult:
        paper_id = ids.canonical_paper_id(payload.paper_id)
        # An exact source hash is a reproduction request against the cache.
        if payload.source_sha256:
            cached_versions = self.runtime.cache.list_fulltext_versions(paper_id)
            row = self.runtime.cache.get_fulltext(
                paper_id,
                source_sha256=payload.source_sha256,
                include_text=True,
            )
            if row is None or _text_is_empty(row.get("text") or ""):
                raise NotFound(
                    "no usable cached fulltext matches source_sha256",
                    details={
                        "paper_id": paper_id,
                        "source_sha256": payload.source_sha256,
                        "available_versions": _sort_versions(cached_versions),
                    },
                )
            return self._cached_result(
                row, cached_versions, payload, provider="cache", api_usage=[]
            )

        if self.runtime.config.fulltext_cache_only:
            rows = self._cached_rows(paper_id)
            versions = _sort_versions(rows)
            requested_version = _normalize_version(payload.version) if payload.version else None
            for version in versions:
                row = rows[version]
                if (requested_version is None or version == requested_version) and self._parser_ok(row, payload.parser):
                    return self._cached_result(row, versions, payload, provider="cache", api_usage=[])
            raise NotFound(
                "no usable fulltext in the supplied cache",
                details={"paper_id": paper_id, "available_versions": versions, "reason": "cache_only"},
            )

        paper = self._get_paper(paper_id)
        local_source = self._local_source(paper_id, paper)
        cached_rows = {} if payload.refresh else self._cached_rows(paper_id)
        cached_versions = list(cached_rows)
        if payload.version:
            target = _normalize_version(payload.version)
            row = cached_rows.get(target)
            if row is not None and self._parser_ok(row, payload.parser):
                return self._cached_result(
                    row, cached_versions, payload, provider="cache", api_usage=[]
                )
        else:
            best_cached = _sort_versions(cached_versions)
            if best_cached and _version_rank(best_cached[0])[0] == 0:
                row = cached_rows.get(best_cached[0])
                if row is not None and self._parser_ok(row, payload.parser):
                    return self._cached_result(
                        row, cached_versions, payload, provider="cache", api_usage=[]
                    )

        provider_sources, provider_versions, provider_response, provider_error = (
            await self._provider_sources(paper_id)
        )
        if provider_error is None and provider_response is not None:
            api_usage = provider_response.api_usage()
        elif provider_error is not None:
            # Failed provider discovery still consumed upstream requests.  Use
            # the usage attached to the error when available; otherwise keep a
            # neutral placeholder so the event ledger does not pretend the
            # request was free.
            error_usage = usage_to_dicts(extract_usage(provider_error))
            api_usage = error_usage or [
                {"provider": "fulltext_sources", "count": 1, "cost_usd": 0.0}
            ]
        else:
            api_usage = []

        sources: list[_Source] = []
        if local_source is not None:
            sources.append(local_source)
        sources.extend(provider_sources)

        versions = _sort_versions(
            [*cached_versions, *provider_versions, *[item.version for item in sources]]
        )
        # Only sources that can actually produce text are candidates.  A
        # landing-page OA location is recorded by some providers without a
        # PDF; it must not shadow a usable submitted/arXiv PDF.
        usable_sources = [
            item for item in sources if item.pdf or item.source == "s2_full_document"
        ]

        if payload.version:
            target = _normalize_version(payload.version)
            if target not in versions:
                if provider_error is not None:
                    raise self._with_api_usage(
                        FulltextUnavailable(
                            "could not resolve the requested fulltext version",
                            retryable=self._aggregate_retryable(
                                [_attempt_from_error("provider", provider_error)]
                            ),
                            details={
                                "paper_id": paper_id,
                                "attempts": [
                                    _attempt_from_error("provider", provider_error)
                                ],
                                "available_versions": versions,
                            },
                        ),
                        api_usage,
                    )
                raise self._with_api_usage(
                    NotFound(
                        "requested fulltext version is not available",
                        details={
                            "paper_id": paper_id,
                            "version": target,
                            "available_versions": versions,
                        },
                    ),
                    api_usage,
                )
        else:
            if not versions:
                attempts = (
                    [_attempt_from_error("provider", provider_error)]
                    if provider_error is not None
                    else []
                )
                raise self._with_api_usage(
                    FulltextUnavailable(
                        "no fulltext source is available",
                        retryable=self._aggregate_retryable(attempts),
                        details={
                            "paper_id": paper_id,
                            "attempts": attempts,
                            "available_versions": [],
                        },
                    ),
                    api_usage,
                )
            target = versions[0]
            for candidate_version in versions:
                if any(item.version == candidate_version for item in usable_sources):
                    target = candidate_version
                    break

        if payload.version:
            target_versions = [target]
        else:
            # Try versions in priority order (published -> accepted -> submitted
            # -> arxiv -> s2) so a blocked publisher PDF can fall back to an
            # open preprint version automatically.
            target_versions = [
                candidate_version
                for candidate_version in versions
                if any(item.version == candidate_version for item in usable_sources)
                or (
                    candidate_version in cached_rows
                    and self._parser_ok(cached_rows[candidate_version], payload.parser)
                )
            ] or [target]

        # A cache row may satisfy the top target version when the parser matches.
        for candidate_version in target_versions:
            row = cached_rows.get(candidate_version)
            if row is not None and self._parser_ok(row, payload.parser):
                return self._cached_result(
                    row,
                    versions,
                    payload,
                    provider="cache",
                    api_usage=api_usage,
                    cached=not bool(api_usage),
                )

        candidates = sorted(
            (item for item in usable_sources if item.version in target_versions),
            key=lambda item: (
                _version_rank(item.version),
                _source_rank(item.source),
                item.source,
            ),
        )

        if payload.parser == "grobid" and not any(item.pdf for item in candidates):
            raise self._with_api_usage(
                InvalidArgument(
                    "GROBID requires a PDF source; no PDF is available for this paper",
                    details={
                        "paper_id": paper_id,
                        "version": target,
                        "available_versions": versions,
                    },
                ),
                api_usage,
            )

        if not candidates:
            attempts = [
                _attempt(
                    "cache",
                    "FULLTEXT_UNAVAILABLE",
                    "cached text exists but a different parser was requested",
                )
            ]
            raise self._with_api_usage(
                FulltextUnavailable(
                    "no source can produce the requested fulltext version",
                    retryable=self._aggregate_retryable(attempts),
                    details={
                        "paper_id": paper_id,
                        "attempts": attempts,
                        "available_versions": versions,
                    },
                ),
                api_usage,
            )

        attempts: list[dict[str, Any]] = []
        tried_keys: set[tuple[str, str | None, str]] = set()
        for source in candidates:
            key = (source.source, source.url, source.version)
            tried_keys.add(key)
            record, source_attempts = await self._process_source(paper_id, source, payload)
            attempts.extend(source_attempts)
            if record is not None:
                return self._cached_result(
                    record,
                    versions,
                    payload,
                    provider=source.source,
                    api_usage=api_usage,
                    cached=False,
                )

        # If no explicit version was requested and every primary source failed,
        # attempt secondary preprint/OA discovery (arXiv title fallback,
        # Unpaywall, CORE) before giving up.
        if not payload.version and hasattr(self.providers, "fallback_fulltext_sources"):
            fb_sources, fb_versions, fb_response, _ = await self._fallback_provider_sources(
                paper_id
            )
            if fb_response is not None:
                api_usage.extend(usage_to_dicts(extract_usage(fb_response)))
            if fb_versions:
                versions = _sort_versions([*versions, *fb_versions])
            fb_candidates = sorted(
                (
                    item
                    for item in fb_sources
                    if (item.pdf or item.source == "s2_full_document")
                    and (item.source, item.url, item.version) not in tried_keys
                ),
                key=lambda item: (
                    _version_rank(item.version),
                    _source_rank(item.source),
                    item.source,
                ),
            )
            for source in fb_candidates:
                record, source_attempts = await self._process_source(
                    paper_id, source, payload
                )
                attempts.extend(source_attempts)
                if record is not None:
                    return self._cached_result(
                        record,
                        versions,
                        payload,
                        provider=source.source,
                        api_usage=api_usage,
                        cached=False,
                    )

        raise self._with_api_usage(
            FulltextUnavailable(
                "all fulltext sources failed",
                retryable=self._aggregate_retryable(attempts),
                retry_after_s=self._aggregate_retry_after(attempts),
                details={
                    "paper_id": paper_id,
                    "version": target,
                    "attempts": attempts,
                    "available_versions": versions,
                },
            ),
            api_usage,
        )

    async def search_within_paper(self, payload: SearchWithinPaperInput) -> ToolResult:
        paper_id = ids.canonical_paper_id(payload.paper_id)
        versions = _sort_versions(self.runtime.cache.list_fulltext_versions(paper_id))

        row: dict[str, Any] | None = None
        if payload.source_sha256:
            row = self.runtime.cache.get_fulltext(
                paper_id,
                source_sha256=payload.source_sha256,
                include_text=True,
            )
        elif payload.version:
            row = self.runtime.cache.get_fulltext(
                paper_id,
                version=_normalize_version(payload.version),
                include_text=True,
            )
        elif versions:
            for candidate in versions:
                row = self.runtime.cache.get_fulltext(
                    paper_id, version=candidate, include_text=True
                )
                if row is not None:
                    break

        if row is None or _text_is_empty(row.get("text") or ""):
            raise NotFound(
                "no usable cached fulltext for this paper; call get_fulltext first",
                details={
                    "paper_id": paper_id,
                    "available_versions": versions,
                    "reason": "cache_only",
                },
            )

        text = row.get("text") or ""
        index = row.get("index") or {}
        snippets = self._search_snippets(
            text,
            index,
            payload.query,
            limit=payload.limit,
            context_chars=payload.context_chars,
        )
        data = {
            "paper_id": paper_id,
            "source": row.get("provider"),
            "version": row.get("version"),
            "parser": row.get("parser"),
            "parser_version": row.get("parser_version"),
            "pdf_sha256": row.get("pdf_sha256"),
            "text_sha256": row.get("text_sha256"),
            "snippets": snippets,
            "locator": snippets[0]["locator"] if snippets else {},
        }
        return ToolResult(
            data=data,
            provider=str(row.get("provider") or "cache"),
            cached=True,
            api_usage=[],
        )

    # ------------------------------------------------------------------
    # Source discovery
    # ------------------------------------------------------------------
    def _get_paper(self, paper_id: str) -> dict[str, Any]:
        try:
            paper = self.runtime.cache.get_paper(paper_id)
        except Exception:  # noqa: BLE001 - cache read must not break fulltext
            paper = None
        return paper if isinstance(paper, dict) else {}

    def _cached_rows(self, paper_id: str) -> dict[str, dict[str, Any]]:
        rows: dict[str, dict[str, Any]] = {}
        for version in self.runtime.cache.list_fulltext_versions(paper_id):
            row = self.runtime.cache.get_fulltext(
                paper_id, version=version, include_text=True
            )
            if row is not None and not _text_is_empty(row.get("text") or ""):
                rows[version] = row
        return rows

    async def _provider_sources(
        self, paper_id: str
    ) -> tuple[list[_Source], list[str], Any | None, CiteAgentError | None]:
        try:
            response = await self.providers.fulltext_sources(paper_id)
        except CiteAgentError as exc:
            return [], [], None, exc
        except Exception as exc:  # noqa: BLE001 - provider facade is external
            return [], [], None, UpstreamError(f"fulltext provider failed: {exc}")

        data = getattr(response, "data", None)
        if not isinstance(data, dict):
            return [], [], response, None

        sources: list[_Source] = []
        for item in data.get("sources") or []:
            if not isinstance(item, dict):
                continue
            name = str(item.get("source") or "")
            if name not in _SOURCE_ORDER or name == "local_pdf":
                continue
            url = item.get("url") or item.get("pdf_url")
            if not url:
                continue
            pdf = item.get("pdf")
            if pdf is None:
                pdf = name != "s2_full_document"
            version = _normalize_version(item.get("version")) or _default_version(name)
            sources.append(
                _Source(
                    source=name,
                    version=version,
                    url=str(url),
                    pdf=bool(pdf),
                )
            )

        versions: list[str] = []
        for item in data.get("available_versions") or []:
            if isinstance(item, (str, int, float)) and str(item).strip():
                versions.append(_normalize_version(item))
        return sources, versions, response, None

    async def _fallback_provider_sources(
        self, paper_id: str
    ) -> tuple[list[_Source], list[str], Any | None, CiteAgentError | None]:
        try:
            response = await self.providers.fallback_fulltext_sources(paper_id)
        except CiteAgentError as exc:
            return [], [], None, exc
        except Exception as exc:  # noqa: BLE001
            return [], [], None, UpstreamError(f"fallback fulltext provider failed: {exc}")
        data = getattr(response, "data", None)
        if not isinstance(data, dict):
            return [], [], response, None
        sources: list[_Source] = []
        for item in data.get("sources") or []:
            if not isinstance(item, dict):
                continue
            name = str(item.get("source") or "")
            if name not in _SOURCE_ORDER or name == "local_pdf":
                continue
            url = item.get("url") or item.get("pdf_url")
            if not url:
                continue
            pdf = item.get("pdf")
            if pdf is None:
                pdf = name != "s2_full_document"
            version = _normalize_version(item.get("version")) or _default_version(name)
            sources.append(
                _Source(
                    source=name,
                    version=version,
                    url=str(url),
                    pdf=bool(pdf),
                )
            )
        versions = [
            _normalize_version(item)
            for item in data.get("available_versions") or []
            if isinstance(item, (str, int, float)) and str(item).strip()
        ]
        return sources, versions, response, None

    def _local_source(self, paper_id: str, paper: dict[str, Any]) -> _Source | None:
        configured = getattr(self.runtime.config, "local_pdf_dir", None)
        if not configured:
            return None
        root = Path(configured).expanduser()
        try:
            root = root.resolve()
        except OSError:
            return None
        if not root.is_dir():
            return None

        keys = self._local_match_keys(paper_id, paper)
        if not keys:
            return None

        best_path: Path | None = None
        best_score = 0
        try:
            candidates = sorted(root.glob("*.pdf"))
        except OSError:
            return None
        for path in candidates:
            if path.is_symlink():
                continue
            try:
                resolved = path.resolve()
                resolved.relative_to(root)
            except (OSError, ValueError):
                continue
            if not resolved.is_file():
                continue
            stem = _normalize_filename(resolved.stem)
            score = self._match_local_stem(stem, keys)
            if score > best_score:
                best_score = score
                best_path = resolved
        if best_path is None:
            return None
        return _Source(
            source="local_pdf",
            version=_local_version(best_path),
            path=best_path,
            pdf=True,
        )

    @staticmethod
    def _local_match_keys(paper_id: str, paper: dict[str, Any]) -> list[str]:
        values: list[str] = [paper_id, paper_id.split(":", 1)[-1]]
        external = paper.get("external_ids") if isinstance(paper, dict) else None
        if isinstance(external, dict):
            for key in ("doi", "arxiv", "s2", "openalex", "pmid"):
                value = external.get(key)
                if value:
                    values.append(str(value))
        title = paper.get("title") if isinstance(paper, dict) else None
        if title:
            values.append(str(title))
        keys: list[str] = []
        for value in values:
            normalized = _normalize_filename(value)
            if len(normalized) >= 4 and normalized not in keys:
                keys.append(normalized)
        return keys

    @staticmethod
    def _match_local_stem(stem: str, keys: list[str]) -> int:
        if not stem:
            return 0
        best = 0
        for key in keys:
            if stem == key:
                best = max(best, 1000 + len(key))
            elif stem.endswith(key):
                best = max(best, 500 + len(key))
            elif len(stem) >= 8 and key.endswith(stem):
                best = max(best, 400 + len(stem))
        return best

    # ------------------------------------------------------------------
    # Download + parse
    # ------------------------------------------------------------------
    async def _process_source(
        self,
        paper_id: str,
        source: _Source,
        payload: GetFulltextInput,
    ) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        timeout = max(1.0, float(self.runtime.config.pdf_timeout_s))
        if payload.timeout_s:
            # Leave time for a different public version when a source stalls.
            timeout = min(timeout, max(1.0, payload.timeout_s * 0.6))
        try:
            return await asyncio.wait_for(
                self._process_source_inner(paper_id, source, payload),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            return None, [
                _attempt(
                    source.source,
                    "TIMEOUT",
                    f"download and parse exceeded {timeout:g}s",
                    retryable=True,
                )
            ]

    async def _process_source_inner(
        self,
        paper_id: str,
        source: _Source,
        payload: GetFulltextInput,
    ) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        attempts: list[dict[str, Any]] = []
        max_bytes = int(self.runtime.config.max_pdf_bytes)
        timeout = float(self.runtime.config.pdf_timeout_s)
        pdf_sha256: str | None = None
        content_type: str | None = None

        if source.path is not None:
            try:
                size = source.path.stat().st_size
                if size > max_bytes:
                    attempts.append(
                        _attempt(
                            source.source,
                            "UPSTREAM_ERROR",
                            "local PDF exceeds max_pdf_bytes",
                            retryable=False,
                        )
                    )
                    return None, attempts
                data = source.path.read_bytes()
            except OSError as exc:
                attempts.append(
                    _attempt(
                        source.source,
                        "UPSTREAM_ERROR",
                        f"could not read local PDF: {exc}",
                    )
                )
                return None, attempts
        elif source.url:
            url = source.url
            scheme = url.split(":", 1)[0].lower() if ":" in url else ""
            if scheme not in _HTTP_SCHEMES:
                attempts.append(
                    _attempt(
                        source.source,
                        "INVALID_ARGUMENT",
                        "fulltext URL must use http or https",
                    )
                )
                return None, attempts
            if source.pdf:
                accept = "application/pdf"
            elif source.source == "s2_full_document":
                # The URL can be either a PDF or already-extracted text.
                accept = "application/pdf, text/plain, application/json;q=0.9, text/html;q=0.1"
            else:
                accept = "text/plain, text/html, application/json;q=0.9"
            try:
                data, response = await self.runtime.http.get_bytes(
                    url,
                    headers={"Accept": accept},
                    timeout_s=timeout,
                    max_bytes=max_bytes,
                )
                content_type = (response.headers or {}).get("content-type")
            except CiteAgentError as exc:
                attempts.append(_attempt_from_error(source.source, exc))
                return None, attempts
            except Exception as exc:  # noqa: BLE001 - transport boundary
                attempts.append(
                    _attempt(
                        source.source,
                        "UPSTREAM_ERROR",
                        f"download failed: {type(exc).__name__}: {exc}",
                        retryable=True,
                    )
                )
                return None, attempts
        else:
            attempts.append(
                _attempt(source.source, "INVALID_ARGUMENT", "fulltext source has no URL")
            )
            return None, attempts

        if len(data) > max_bytes:
            attempts.append(
                _attempt(
                    source.source,
                    "UPSTREAM_ERROR",
                    "fulltext exceeds max_pdf_bytes",
                    retryable=False,
                )
            )
            return None, attempts

        # A provider may advertise a PDF URL but return an HTML interstitial
        # (e.g. PMC's "Preparing to download ..." page).  Reject it before the
        # PDF parser or cache sees it.
        if _looks_like_html(data, content_type):
            attempts.append(
                _attempt(
                    source.source,
                    "FULLTEXT_UNAVAILABLE",
                    "fulltext response is an HTML page, not paper text",
                    retryable=False,
                )
            )
            return None, attempts

        # S2 advertises text sources by URL, but arXiv's ``/pdf/<id>`` form
        # often has no ``.pdf`` suffix.  Trust the bytes/content type as well as
        # the provider hint so a real PDF is never fed to the UTF-8 decoder.
        is_pdf = source.pdf or _looks_like_pdf(data, content_type)
        if is_pdf:
            from ...utils import sha256_bytes

            pdf_sha256 = sha256_bytes(data)
            try:
                self.runtime.cache.store_pdf(data)
            except Exception as exc:  # noqa: BLE001 - cache persistence is best effort
                attempts.append(
                    _attempt(
                        source.source,
                        "INTERNAL",
                        f"could not persist PDF bytes: {type(exc).__name__}",
                    )
                )

            parsers = select_parsers(payload.parser, self.runtime)
            if not parsers:
                attempts.append(
                    _attempt(
                        source.source,
                        "INVALID_ARGUMENT",
                        f"unknown parser: {payload.parser}",
                    )
                )
                return None, attempts
            for parser in parsers:
                if not parser.available():
                    attempts.append(
                        _attempt(
                            source.source,
                            "INTERNAL",
                            f"parser is not available: {parser.name}",
                            parser=parser.name,
                        )
                    )
                    continue
                try:
                    result: ParseResult = await parser.parse(data)
                except CiteAgentError as exc:
                    attempts.append(
                        _attempt_from_error(source.source, exc, parser=parser.name)
                    )
                    continue
                except Exception as exc:  # noqa: BLE001 - parser boundary
                    attempts.append(
                        _attempt(
                            source.source,
                            "FULLTEXT_UNAVAILABLE",
                            f"parse failed: {type(exc).__name__}: {exc}",
                            parser=parser.name,
                        )
                    )
                    continue
                if _text_is_empty(result.text):
                    attempts.append(
                        _attempt(
                            source.source,
                            "FULLTEXT_UNAVAILABLE",
                            "parsed PDF text is empty or too short",
                            parser=parser.name,
                        )
                    )
                    continue
                if _looks_like_placeholder(result.text):
                    attempts.append(
                        _attempt(
                            source.source,
                            "FULLTEXT_UNAVAILABLE",
                            "parsed PDF text is a download/error page",
                            parser=parser.name,
                        )
                    )
                    continue
                record = self._store_fulltext(paper_id, source, result, pdf_sha256)
                return record, attempts
            return None, attempts

        # S2 native text: no PDF and no PDF parser may be used.
        if source.source != "s2_full_document":
            attempts.append(
                _attempt(
                    source.source,
                    "INVALID_ARGUMENT",
                    "non-PDF fulltext source cannot be parsed as text",
                )
            )
            return None, attempts
        if payload.parser not in {"auto"}:
            attempts.append(
                _attempt(
                    source.source,
                    "INVALID_ARGUMENT",
                    "S2 native text cannot be parsed as a PDF",
                )
            )
            return None, attempts
        try:
            if _looks_like_json(data, content_type):
                text, error_code, error = _extract_s2_json_text(data, content_type)
                if error is not None:
                    attempts.append(
                        _attempt(
                            source.source,
                            error_code or "UPSTREAM_ERROR",
                            error,
                            retryable=error_code == "UPSTREAM_ERROR",
                        )
                    )
                    return None, attempts
                assert text is not None
            else:
                text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            attempts.append(
                _attempt(
                    source.source,
                    "UPSTREAM_ERROR",
                    f"S2 full text is not valid UTF-8: {exc}",
                )
            )
            return None, attempts
        if _text_is_empty(text):
            attempts.append(
                _attempt(
                    source.source,
                    "FULLTEXT_UNAVAILABLE",
                    "S2 full text is empty or too short",
                )
            )
            return None, attempts
        if _looks_like_placeholder(text):
            attempts.append(
                _attempt(
                    source.source,
                    "FULLTEXT_UNAVAILABLE",
                    "S2 full text is a download/error page",
                )
            )
            return None, attempts
        result = parse_text_document(text, parser="s2_native", parser_version="s2")
        record = self._store_fulltext(paper_id, source, result, None)
        return record, attempts

    def _store_fulltext(
        self,
        paper_id: str,
        source: _Source,
        result: ParseResult,
        pdf_sha256: str | None,
    ) -> dict[str, Any]:
        record = self.runtime.cache.put_fulltext(
            paper_id=paper_id,
            version=source.version,
            parser=result.parser,
            parser_version=result.parser_version,
            text=result.text,
            pdf_sha256=pdf_sha256,
            provider=source.source,
            url=source.url,
            index=result.index(),
        )
        # ``put_fulltext`` returns the row without text/index; the caller needs
        # both to build the excerpt and locator immediately.
        hydrated = self.runtime.cache.get_fulltext(
            paper_id,
            version=source.version,
            source_sha256=record["text_sha256"],
            include_text=True,
        )
        return hydrated or record

    # ------------------------------------------------------------------
    # Results / excerpts
    # ------------------------------------------------------------------
    @staticmethod
    def _with_api_usage(error: CiteAgentError, api_usage: list[dict[str, Any]]) -> CiteAgentError:
        if api_usage:
            error.details["usage"] = api_usage
        return error

    def _cached_result(
        self,
        row: dict[str, Any],
        versions: list[str],
        payload: GetFulltextInput,
        *,
        provider: str,
        api_usage: list[dict[str, Any]],
        cached: bool = True,
    ) -> ToolResult:
        text = row.get("text") or ""
        index = row.get("index") or {}
        excerpt, locator, matched = self._excerpt(text, index, payload)
        safe_versions = _sort_versions([*versions, row.get("version")])
        data = {
            "paper_id": row.get("paper_id"),
            "source": row.get("provider") or provider,
            "parser": row.get("parser"),
            "parser_version": row.get("parser_version"),
            "version": row.get("version"),
            "selected_version": row.get("version"),
            "available_versions": safe_versions,
            "pdf_sha256": row.get("pdf_sha256"),
            "text_sha256": row.get("text_sha256"),
            "url": row.get("url"),
            "excerpt": excerpt,
            "locator": locator,
            "sections": index.get("sections") or [],
            "truncated": len(excerpt) < len(text),
            "query_matched": matched,
        }
        cost_usd = round(
            sum(float(item.get("cost_usd") or 0.0) for item in api_usage), 8
        )
        return ToolResult(
            data=data,
            provider=provider,
            cached=cached,
            cost_usd=cost_usd,
            api_usage=api_usage,
        )

    @staticmethod
    def _parser_ok(row: dict[str, Any], requested: str) -> bool:
        return requested == "auto" or row.get("parser") == requested

    def _excerpt(
        self,
        text: str,
        index: dict[str, Any],
        payload: GetFulltextInput,
    ) -> tuple[str, dict[str, Any], bool]:
        if not text:
            return "", {}, False
        max_chars = max(1, int(payload.max_chars))
        range_start = 0
        range_end = len(text)

        if payload.section:
            wanted = normalize_text(payload.section)
            for section in index.get("sections") or []:
                if not isinstance(section, dict):
                    continue
                title = normalize_text(str(section.get("title") or ""))
                if wanted and (wanted in title or title.startswith(wanted)):
                    range_start = int(section.get("start") or 0)
                    range_end = int(section.get("end") or len(text))
                    break

        if payload.query:
            query = normalize_text(payload.query)
            if not query:
                return "", {}, False
            normalized, mapping = normalize_with_map(text)
            position = normalized.find(query)
            if position < 0:
                return "", {}, False
            match_start = mapping[position]
            match_end = mapping[position + len(query) - 1] + 1
            if not (range_start <= match_start < range_end):
                # The query occurs, but not inside the requested section.
                return "", {}, False
            start = max(range_start, match_start - max_chars // 2)
            end = min(range_end, start + max_chars)
            start = max(range_start, end - max_chars)
            return text[start:end], locator_at(text, index, match_start, match_end), True

        start = range_start
        end = min(range_end, start + max_chars)
        return text[start:end], locator_at(text, index, start, end), False

    @staticmethod
    def _search_snippets(
        text: str,
        index: dict[str, Any],
        query: str,
        *,
        limit: int,
        context_chars: int,
    ) -> list[dict[str, Any]]:
        needle = normalize_text(query)
        if not needle or not text:
            return []
        normalized, mapping = normalize_with_map(text)
        snippets: list[dict[str, Any]] = []
        cursor = 0
        while len(snippets) < limit:
            position = normalized.find(needle, cursor)
            if position < 0:
                break
            match_start = mapping[position]
            match_end = mapping[position + len(needle) - 1] + 1
            start = max(0, match_start - context_chars)
            end = min(len(text), match_end + context_chars)
            snippet = text[start:end]
            snippets.append(
                {
                    "quote": snippet,
                    "locator": locator_at(text, index, start, end),
                    "score": 1.0,
                }
            )
            cursor = position + 1
        return snippets

    @staticmethod
    def _aggregate_retryable(attempts: list[dict[str, Any]]) -> bool:
        return any(
            item.get("retryable")
            or str(item.get("code") or "") in {code.value for code in _RETRYABLE_CODES}
            for item in attempts
        )

    @staticmethod
    def _aggregate_retry_after(attempts: list[dict[str, Any]]) -> float | None:
        values = [
            float(item["retry_after_s"])
            for item in attempts
            if item.get("retry_after_s") is not None
        ]
        return max(values) if values else None


__all__ = ["FulltextService"]
