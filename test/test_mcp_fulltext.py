from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Callable, Mapping

import pymupdf
import pytest

from src.core.errors import FulltextUnavailable, InvalidArgument, NotFound, UpstreamError
from src.mcp_tools.cache import Cache
from src.mcp_tools.contracts import ProviderResponse, ProviderUsage
from src.mcp_tools.http import HttpClient, HttpResponse
from src.mcp_tools.runtime import Runtime, RuntimeConfig
from src.mcp_tools.schemas import GetFulltextInput, SearchWithinPaperInput
from src.mcp_tools.search.fulltext import FulltextService
from src.utils import sha256_bytes, sha256_text
from src.mcp_tools.parsers import normalize_text

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PAPER_ID = "doi:10.1000/abc"


class FakeTransport:
    def __init__(self, routes: Mapping[str, Any] | None = None) -> None:
        self.routes = dict(routes or {})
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
        self.calls.append(
            {
                "method": method,
                "url": url,
                "params": dict(params or {}),
                "headers": dict(headers or {}),
                "timeout_s": timeout_s,
                "max_bytes": max_bytes,
            }
        )
        handler = self.routes.get(url)
        if handler is None:
            return HttpResponse(url=url, status_code=404, headers={}, content=b"")
        if callable(handler):
            result = handler()
        else:
            result = handler
        if isinstance(result, BaseException):
            raise result
        return result


class FakeProvider:
    def __init__(
        self,
        data: dict[str, Any] | None = None,
        *,
        error: BaseException | None = None,
        usage: list[ProviderUsage] | None = None,
    ) -> None:
        self.data = data or {"sources": [], "available_versions": []}
        self.error = error
        self.usage = list(usage or [])
        self.calls: list[str] = []

    async def fulltext_sources(self, paper_id: str) -> ProviderResponse:
        self.calls.append(paper_id)
        if self.error is not None:
            raise self.error
        return ProviderResponse(data=self.data, provider="fake", usage=self.usage)


def response(url: str, status: int = 200, content: bytes = b"", headers: dict[str, str] | None = None) -> HttpResponse:
    return HttpResponse(
        url=url,
        status_code=status,
        headers=headers or {"content-type": "application/octet-stream"},
        content=content,
    )


@pytest.fixture
def runtime_factory(tmp_path: Path):
    created: list[Runtime] = []

    def make(
        *,
        local_pdf_dir: Path | None = None,
        transport: FakeTransport | None = None,
        pdf_timeout_s: float = 5.0,
        max_pdf_bytes: int = 5 * 1024 * 1024,
        fulltext_cache_only: bool = False,
    ) -> Runtime:
        cache_dir = tmp_path / "cache"
        runs_dir = tmp_path / "runs"
        runs_dir.mkdir(parents=True, exist_ok=True)
        config = RuntimeConfig(
            runs_dir=runs_dir,
            cache_dir=cache_dir,
            local_pdf_dir=local_pdf_dir,
            pdf_timeout_s=pdf_timeout_s,
            max_pdf_bytes=max_pdf_bytes,
            fulltext_cache_only=fulltext_cache_only,
        )
        cache = Cache(cache_dir)
        http = HttpClient(transport or FakeTransport())
        runtime = Runtime(config, cache=cache, http=http)
        created.append(runtime)
        return runtime

    yield make
    for runtime in created:
        runtime.close()


def put_paper(runtime: Runtime, paper_id: str = PAPER_ID) -> None:
    runtime.cache.put_paper(
        paper_id,
        {
            "paper_id": paper_id,
            "title": "A Study of Test Methods",
            "external_ids": {"doi": "10.1000/abc", "arxiv": "2101.00001"},
            "year": 2024,
            "venue": "Test Venue",
            "abstract": "An abstract.",
            "abstract_sha256": sha256_text("An abstract."),
            "record_sha256": sha256_text("record"),
            "source": "openalex",
            "fetched_at": "2026-12-05T10:00:00Z",
        },
    )


@pytest.mark.anyio
async def test_local_pdf_double_hash_and_quote_locator(tmp_path: Path, runtime_factory) -> None:
    pdf_bytes = (FIXTURES / "tiny_paper.pdf").read_bytes()
    local_dir = tmp_path / "local_pdfs"
    local_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(FIXTURES / "tiny_paper.pdf", local_dir / "10.1000_abc.pdf")
    runtime = runtime_factory(local_pdf_dir=local_dir)
    put_paper(runtime)
    provider = FakeProvider({"sources": [], "available_versions": []})
    transport = FakeTransport()
    runtime.http = HttpClient(transport)
    service = FulltextService(runtime, provider)

    result = await service.get_fulltext(GetFulltextInput(paper_id=PAPER_ID))
    data = result.data

    assert data["source"] == "local_pdf"
    assert data["version"] == "published"
    assert data["selected_version"] == "published"
    assert data["available_versions"] == ["published"]
    assert data["pdf_sha256"] == sha256_bytes(pdf_bytes)
    assert data["parser"] in {"pymupdf", "pdftotext"}
    assert data["text_sha256"].startswith("sha256:")
    assert data["sections"]
    assert "adopt the proposed method" in normalize_text(data["excerpt"])
    assert transport.calls == []

    row = runtime.cache.get_fulltext(PAPER_ID, version="published", include_text=True)
    assert row is not None
    assert data["text_sha256"] == row["text_sha256"]

    within = await service.search_within_paper(
        SearchWithinPaperInput(
            paper_id=PAPER_ID,
            query="adopt the proposed method",
            limit=5,
            context_chars=40,
        )
    )
    snippets = within.data["snippets"]
    assert len(snippets) == 1
    assert "adopt the proposed method" in normalize_text(snippets[0]["quote"])
    locator = snippets[0]["locator"]
    assert locator["char_start"] >= 0
    assert locator["char_end"] > locator["char_start"]
    assert within.data["text_sha256"] == data["text_sha256"]
    assert transport.calls == []


@pytest.mark.anyio
@pytest.mark.parametrize("fulltext_cache_only", [False, True])
async def test_cached_version_is_read_without_provider(runtime_factory, fulltext_cache_only) -> None:
    runtime = runtime_factory(fulltext_cache_only=fulltext_cache_only)
    body = (
        "Cached body.\n\n"
        "We adopt the proposed method in our pipeline.\n"
        "The evaluation covers three datasets and three random seeds.\n"
        "Results are stable across runs and reproduce the reported gains.\n"
        "We also release the protocol and the implementation artifacts.\n"
    )
    row = runtime.cache.put_fulltext(
        paper_id=PAPER_ID,
        version="arxiv:v3",
        parser="pdftotext",
        parser_version="24.02.0",
        text=body,
        pdf_sha256="sha256:" + "1" * 64,
        provider="arxiv_pdf",
        url="https://example.test/paper-v3.pdf",
    )
    provider = FakeProvider({"sources": [], "available_versions": []})
    service = FulltextService(runtime, provider)

    result = await service.get_fulltext(
        GetFulltextInput(
            paper_id=PAPER_ID,
            source_sha256=None if fulltext_cache_only else row["text_sha256"],
        )
    )
    data = result.data
    assert data["version"] == "arxiv:v3"
    assert data["parser"] == "pdftotext"
    assert data["text_sha256"] == row["text_sha256"]
    assert result.cached is True
    if fulltext_cache_only:
        with pytest.raises(NotFound, match="supplied cache"):
            await service.get_fulltext(GetFulltextInput(paper_id="doi:10.1000/missing"))
    assert provider.calls == []


@pytest.mark.anyio
async def test_cached_result_after_provider_discovery_is_not_marked_cached(
    runtime_factory,
) -> None:
    runtime = runtime_factory()
    body = (
        "Cached body.\n\n"
        "We adopt the proposed method in our pipeline.\n"
        "The evaluation covers three datasets and three random seeds.\n"
        "Results are stable across runs and reproduce the reported gains.\n"
        "We also release the protocol and the implementation artifacts.\n"
    )
    runtime.cache.put_fulltext(
        paper_id=PAPER_ID,
        version="arxiv:v3",
        parser="pdftotext",
        parser_version="24.02.0",
        text=body,
        pdf_sha256="sha256:" + "2" * 64,
        provider="arxiv_pdf",
        url="https://example.test/paper-v3.pdf",
    )
    provider = FakeProvider(
        {"sources": [], "available_versions": ["arxiv:v3"]},
        usage=[ProviderUsage(provider="arxiv", count=1, cost_usd=0.0)],
    )
    service = FulltextService(runtime, provider)

    result = await service.get_fulltext(GetFulltextInput(paper_id=PAPER_ID))

    assert provider.calls == [PAPER_ID]
    assert result.api_usage == [{"provider": "arxiv", "count": 1, "cost_usd": 0.0}]
    assert result.cached is False


@pytest.mark.anyio
async def test_explicit_version_not_available_returns_not_found(runtime_factory) -> None:
    runtime = runtime_factory()
    url = "https://example.test/published.pdf"
    transport = FakeTransport({url: response(url, content=b"%PDF-1.4")})
    runtime.http = HttpClient(transport)
    provider = FakeProvider(
        {
            "sources": [
                {
                    "source": "openalex_pdf",
                    "url": url,
                    "version": "publishedVersion",
                    "pdf": True,
                }
            ],
            "available_versions": ["publishedVersion"],
        }
    )
    service = FulltextService(runtime, provider)

    with pytest.raises(NotFound) as exc:
        await service.get_fulltext(GetFulltextInput(paper_id=PAPER_ID, version="accepted"))
    assert exc.value.details["available_versions"] == ["published"]


@pytest.mark.anyio
async def test_fulltext_unavailable_attempts_include_retryable_upstream(runtime_factory) -> None:
    runtime = runtime_factory()
    url = "https://example.test/broken.pdf"
    transport = FakeTransport({url: response(url, status=500, content=b"boom")})
    runtime.http = HttpClient(transport)
    provider = FakeProvider(
        {
            "sources": [
                {
                    "source": "openalex_pdf",
                    "url": url,
                    "version": "published",
                    "pdf": True,
                }
            ],
            "available_versions": ["published"],
        }
    )
    service = FulltextService(runtime, provider)

    with pytest.raises(FulltextUnavailable) as exc:
        await service.get_fulltext(GetFulltextInput(paper_id=PAPER_ID))
    assert exc.value.retryable is True
    attempts = exc.value.details["attempts"]
    assert any(
        item["source"] == "openalex_pdf"
        and item["code"] == "UPSTREAM_ERROR"
        and item["retryable"] is True
        for item in attempts
    )


@pytest.mark.anyio
async def test_s2_native_text_has_no_pdf_hash(runtime_factory) -> None:
    runtime = runtime_factory()
    text = (FIXTURES / "s2_fulltext.txt").read_text(encoding="utf-8")
    url = "https://example.test/fulltext.txt"
    transport = FakeTransport({url: response(url, content=text.encode("utf-8"))})
    runtime.http = HttpClient(transport)
    provider = FakeProvider(
        {
            "sources": [
                {
                    "source": "s2_full_document",
                    "url": url,
                    "version": "s2",
                    "pdf": False,
                }
            ],
            "available_versions": ["s2"],
        }
    )
    service = FulltextService(runtime, provider)

    result = await service.get_fulltext(GetFulltextInput(paper_id=PAPER_ID))
    data = result.data
    assert data["source"] == "s2_full_document"
    assert data["parser"] == "s2_native"
    assert data["pdf_sha256"] is None
    assert data["text_sha256"] == sha256_text(text)
    assert "adopt the proposed method" in normalize_text(data["excerpt"])
    assert data["version"] == "s2"


@pytest.mark.anyio
async def test_s2_native_json_wrapped_text(runtime_factory) -> None:
    runtime = runtime_factory()
    text = (FIXTURES / "s2_fulltext.txt").read_text(encoding="utf-8")
    url = "https://example.test/fulltext.json"
    payload = {"paper": {"text": text}}
    transport = FakeTransport(
        {
            url: response(
                url,
                content=json.dumps(payload).encode("utf-8"),
                headers={"content-type": "application/json; charset=utf-8"},
            )
        }
    )
    runtime.http = HttpClient(transport)
    provider = FakeProvider(
        {
            "sources": [
                {
                    "source": "s2_full_document",
                    "url": url,
                    "version": "s2",
                    "pdf": False,
                }
            ],
            "available_versions": ["s2"],
        }
    )
    service = FulltextService(runtime, provider)

    result = await service.get_fulltext(GetFulltextInput(paper_id=PAPER_ID))
    data = result.data
    assert data["source"] == "s2_full_document"
    assert data["parser"] == "s2_native"
    assert data["pdf_sha256"] is None
    assert data["text_sha256"] == sha256_text(text)
    assert "adopt the proposed method" in normalize_text(data["excerpt"])


@pytest.mark.anyio
async def test_s2_native_json_without_text_fails_with_attempt(runtime_factory) -> None:
    runtime = runtime_factory()
    url = "https://example.test/fulltext.json"
    payload = {
        "paper": {"title": "No full text here"},
        "data": {"pages": [{"number": 1}, {"number": 2}]},
    }
    transport = FakeTransport(
        {
            url: response(
                url,
                content=json.dumps(payload).encode("utf-8"),
                headers={"content-type": "application/json"},
            )
        }
    )
    runtime.http = HttpClient(transport)
    provider = FakeProvider(
        {
            "sources": [
                {
                    "source": "s2_full_document",
                    "url": url,
                    "version": "s2",
                    "pdf": False,
                }
            ],
            "available_versions": ["s2"],
        }
    )
    service = FulltextService(runtime, provider)

    with pytest.raises(FulltextUnavailable) as exc:
        await service.get_fulltext(GetFulltextInput(paper_id=PAPER_ID))
    attempts = exc.value.details["attempts"]
    assert any(
        item["source"] == "s2_full_document"
        and item["code"] == "FULLTEXT_UNAVAILABLE"
        for item in attempts
    )
    assert runtime.cache.list_fulltext_versions(PAPER_ID) == []


@pytest.mark.anyio
async def test_default_version_prefers_published_then_latest_arxiv(runtime_factory) -> None:
    runtime = runtime_factory()
    published = "https://example.test/published.pdf"
    accepted = "https://example.test/accepted.pdf"
    v2 = "https://example.test/arxiv-v2.pdf"
    v7 = "https://example.test/arxiv-v7.pdf"
    pdf_bytes = (FIXTURES / "tiny_paper.pdf").read_bytes()
    transport = FakeTransport(
        {
            published: response(published, content=pdf_bytes),
            accepted: response(accepted, content=pdf_bytes),
            v2: response(v2, content=pdf_bytes),
            v7: response(v7, content=pdf_bytes),
        }
    )
    runtime.http = HttpClient(transport)
    provider = FakeProvider(
        {
            "sources": [
                {"source": "arxiv_pdf", "url": v2, "version": "arxiv:v2", "pdf": True},
                {"source": "arxiv_pdf", "url": v7, "version": "arxiv:v7", "pdf": True},
                {"source": "openalex_pdf", "url": accepted, "version": "accepted", "pdf": True},
                {"source": "openalex_pdf", "url": published, "version": "published", "pdf": True},
            ],
            "available_versions": ["arxiv:v7", "accepted", "published"],
        }
    )
    service = FulltextService(runtime, provider)

    result = await service.get_fulltext(GetFulltextInput(paper_id=PAPER_ID))
    assert result.data["version"] == "published"
    assert [call["url"] for call in transport.calls] == [published]


@pytest.mark.anyio
async def test_non_pdf_published_source_does_not_shadow_submitted_pdf(runtime_factory) -> None:
    runtime = runtime_factory()
    published = "https://example.test/landing-page"
    submitted = "https://example.test/submitted.pdf"
    pdf_bytes = (FIXTURES / "tiny_paper.pdf").read_bytes()
    transport = FakeTransport({submitted: response(submitted, content=pdf_bytes)})
    runtime.http = HttpClient(transport)
    provider = FakeProvider(
        {
            "sources": [
                {"source": "openalex_pdf", "url": published, "version": "published", "pdf": False},
                {"source": "arxiv_pdf", "url": submitted, "version": "submitted", "pdf": True},
            ],
            "available_versions": ["published", "submitted"],
        }
    )
    service = FulltextService(runtime, provider)

    result = await service.get_fulltext(GetFulltextInput(paper_id=PAPER_ID))
    assert result.data["version"] == "submitted"
    assert [call["url"] for call in transport.calls] == [submitted]


@pytest.mark.anyio
async def test_latest_arxiv_version_preferred(runtime_factory) -> None:
    runtime = runtime_factory()
    v2 = "https://example.test/arxiv-v2.pdf"
    v7 = "https://example.test/arxiv-v7.pdf"
    pdf_bytes = (FIXTURES / "tiny_paper.pdf").read_bytes()
    transport = FakeTransport(
        {
            v2: response(v2, content=pdf_bytes),
            v7: response(v7, content=pdf_bytes),
        }
    )
    runtime.http = HttpClient(transport)
    provider = FakeProvider(
        {
            "sources": [
                {"source": "arxiv_pdf", "url": v2, "version": "arxiv:v2", "pdf": True},
                {"source": "arxiv_pdf", "url": v7, "version": "arxiv:v7", "pdf": True},
            ],
            "available_versions": ["arxiv:v2", "arxiv:v7"],
        }
    )
    service = FulltextService(runtime, provider)

    result = await service.get_fulltext(GetFulltextInput(paper_id=PAPER_ID))
    assert result.data["version"] == "arxiv:v7"
    assert [call["url"] for call in transport.calls] == [v7]


@pytest.mark.anyio
async def test_search_within_paper_never_downloads(runtime_factory) -> None:
    runtime = runtime_factory()
    url = "https://example.test/paper.pdf"
    transport = FakeTransport({url: response(url, content=(FIXTURES / "tiny_paper.pdf").read_bytes())})
    runtime.http = HttpClient(transport)
    provider = FakeProvider(
        {
            "sources": [
                {"source": "openalex_pdf", "url": url, "version": "published", "pdf": True}
            ],
            "available_versions": ["published"],
        }
    )
    service = FulltextService(runtime, provider)

    with pytest.raises(NotFound):
        await service.search_within_paper(
            SearchWithinPaperInput(paper_id=PAPER_ID, query="adopt")
        )
    assert transport.calls == []
    assert provider.calls == []


@pytest.mark.anyio
async def test_grobid_without_pdf_is_rejected(runtime_factory) -> None:
    runtime = runtime_factory()
    url = "https://example.test/fulltext.txt"
    transport = FakeTransport({url: response(url, content=b"text")})
    runtime.http = HttpClient(transport)
    provider = FakeProvider(
        {
            "sources": [
                {
                    "source": "s2_full_document",
                    "url": url,
                    "version": "s2",
                    "pdf": False,
                }
            ],
            "available_versions": ["s2"],
        }
    )
    service = FulltextService(runtime, provider)

    with pytest.raises(InvalidArgument) as exc:
        await service.get_fulltext(GetFulltextInput(paper_id=PAPER_ID, parser="grobid"))
    assert "GROBID" in exc.value.message
    assert transport.calls == []


def _blank_pdf() -> bytes:
    document = pymupdf.open()
    document.new_page()
    data = document.tobytes()
    document.close()
    return data


def _pdf_with_text(text: str) -> bytes:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_textbox(
        pymupdf.Rect(72, 72, 540, 770), text, fontsize=10, fontname="helv"
    )
    data = document.tobytes()
    document.close()
    return data


@pytest.mark.anyio
async def test_empty_pdf_is_not_cached_as_fulltext(runtime_factory) -> None:
    runtime = runtime_factory()
    url = "https://example.test/blank.pdf"
    transport = FakeTransport(
        {url: response(url, content=_blank_pdf(), headers={"content-type": "application/pdf"})}
    )
    runtime.http = HttpClient(transport)
    provider = FakeProvider(
        {
            "sources": [
                {"source": "openalex_pdf", "url": url, "version": "published", "pdf": True}
            ],
            "available_versions": ["published"],
        }
    )
    service = FulltextService(runtime, provider)

    with pytest.raises(FulltextUnavailable) as exc:
        await service.get_fulltext(GetFulltextInput(paper_id=PAPER_ID))
    assert any(item["code"] == "FULLTEXT_UNAVAILABLE" for item in exc.value.details["attempts"])
    assert runtime.cache.list_fulltext_versions(PAPER_ID) == []


@pytest.mark.anyio
async def test_boilerplate_pdf_text_is_not_cached_as_fulltext(runtime_factory) -> None:
    runtime = runtime_factory()
    url = "https://example.test/boilerplate.pdf"
    boilerplate = "Preparing to download ...\n" + (
        "This is filler text for a failed download page. " * 20
    )
    transport = FakeTransport(
        {
            url: response(
                url,
                content=_pdf_with_text(boilerplate),
                headers={"content-type": "application/pdf"},
            )
        }
    )
    runtime.http = HttpClient(transport)
    provider = FakeProvider(
        {
            "sources": [
                {"source": "openalex_pdf", "url": url, "version": "published", "pdf": True}
            ],
            "available_versions": ["published"],
        }
    )
    service = FulltextService(runtime, provider)

    with pytest.raises(FulltextUnavailable) as exc:
        await service.get_fulltext(GetFulltextInput(paper_id=PAPER_ID))
    attempts = exc.value.details["attempts"]
    assert any(
        item["source"] == "openalex_pdf"
        and item["code"] == "FULLTEXT_UNAVAILABLE"
        and "download/error page" in item["message"]
        for item in attempts
    )
    assert runtime.cache.list_fulltext_versions(PAPER_ID) == []


@pytest.mark.anyio
async def test_html_error_page_is_not_cached_as_s2_text(runtime_factory) -> None:
    runtime = runtime_factory()
    url = "https://example.test/fulltext"
    html = b"<!doctype html><html><body>Access Denied</body></html>"
    transport = FakeTransport(
        {url: response(url, content=html, headers={"content-type": "text/html"})}
    )
    runtime.http = HttpClient(transport)
    provider = FakeProvider(
        {
            "sources": [
                {"source": "s2_full_document", "url": url, "version": "s2", "pdf": False}
            ],
            "available_versions": ["s2"],
        }
    )
    service = FulltextService(runtime, provider)

    with pytest.raises(FulltextUnavailable) as exc:
        await service.get_fulltext(GetFulltextInput(paper_id=PAPER_ID))
    assert any(item["code"] == "FULLTEXT_UNAVAILABLE" for item in exc.value.details["attempts"])
    assert runtime.cache.list_fulltext_versions(PAPER_ID) == []


@pytest.mark.anyio
async def test_html_error_page_is_not_cached_as_pdf(runtime_factory) -> None:
    runtime = runtime_factory()
    url = "https://example.test/paper.pdf"
    html = (
        b"<!doctype html><html><head><title>Preparing to download ...</title>"
        b"</head><body>HHS Vulnerability Disclosure</body></html>"
    )
    transport = FakeTransport(
        {url: response(url, content=html, headers={"content-type": "application/pdf"})}
    )
    runtime.http = HttpClient(transport)
    provider = FakeProvider(
        {
            "sources": [
                {"source": "openalex_pdf", "url": url, "version": "published", "pdf": True}
            ],
            "available_versions": ["published"],
        }
    )
    service = FulltextService(runtime, provider)

    with pytest.raises(FulltextUnavailable) as exc:
        await service.get_fulltext(GetFulltextInput(paper_id=PAPER_ID))
    attempts = exc.value.details["attempts"]
    assert any(
        item["source"] == "openalex_pdf"
        and item["code"] == "FULLTEXT_UNAVAILABLE"
        and "HTML" in item["message"]
        for item in attempts
    )
    assert runtime.cache.list_fulltext_versions(PAPER_ID) == []
    assert list(runtime.cache.pdfs_dir.glob("*.pdf")) == []


@pytest.mark.anyio
async def test_failed_source_discovery_keeps_usage(runtime_factory) -> None:
    runtime = runtime_factory()
    provider = FakeProvider(
        error=UpstreamError(
            "provider failed",
            details={
                "usage": [
                    {"provider": "semantic_scholar", "count": 1, "cost_usd": 0.0}
                ]
            },
        )
    )
    service = FulltextService(runtime, provider)

    with pytest.raises(FulltextUnavailable) as exc:
        await service.get_fulltext(GetFulltextInput(paper_id=PAPER_ID))

    assert exc.value.details["usage"] == [
        {"provider": "semantic_scholar", "count": 1, "cost_usd": 0.0}
    ]


@pytest.mark.anyio
async def test_empty_cached_fulltext_is_ignored(runtime_factory) -> None:
    runtime = runtime_factory()
    put_paper(runtime)
    runtime.cache.put_fulltext(
        paper_id=PAPER_ID,
        version="published",
        parser="s2_native",
        parser_version="s2",
        text="",
        pdf_sha256=None,
        provider="s2_full_document",
        url="https://example.test/empty",
    )
    url = "https://example.test/paper.pdf"
    pdf_bytes = (FIXTURES / "tiny_paper.pdf").read_bytes()
    transport = FakeTransport({url: response(url, content=pdf_bytes)})
    runtime.http = HttpClient(transport)
    provider = FakeProvider(
        {
            "sources": [
                {"source": "openalex_pdf", "url": url, "version": "published", "pdf": True}
            ],
            "available_versions": ["published"],
        }
    )
    service = FulltextService(runtime, provider)

    result = await service.get_fulltext(GetFulltextInput(paper_id=PAPER_ID))
    assert result.data["text_sha256"] != sha256_text("")
    assert "adopt" in normalize_text(result.data["excerpt"]).lower()


@pytest.mark.anyio
async def test_s2_arxiv_pdf_url_without_suffix_is_parsed_as_pdf(runtime_factory) -> None:
    runtime = runtime_factory()
    url = "https://arxiv.org/pdf/2101.00001"
    pdf_bytes = (FIXTURES / "tiny_paper.pdf").read_bytes()
    transport = FakeTransport(
        {url: response(url, content=pdf_bytes, headers={"content-type": "application/pdf"})}
    )
    runtime.http = HttpClient(transport)
    provider = FakeProvider(
        {
            "sources": [
                {"source": "s2_full_document", "url": url, "version": "s2", "pdf": False}
            ],
            "available_versions": ["s2"],
        }
    )
    service = FulltextService(runtime, provider)

    result = await service.get_fulltext(GetFulltextInput(paper_id=PAPER_ID))
    assert result.data["pdf_sha256"] == sha256_bytes(pdf_bytes)
    assert result.data["parser"] in {"pymupdf", "pdftotext"}
