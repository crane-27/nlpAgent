from __future__ import annotations

import time
from pathlib import Path

from src.core.errors import RateLimited
from src.mcp_tools.cache import Cache


def test_paper_cache_and_aliases(tmp_path: Path) -> None:
    cache = Cache(tmp_path / "cache")
    cache.put_paper(
        "doi:10.1000/abc",
        {"paper_id": "doi:10.1000/abc", "title": "A Paper"},
        source="openalex",
        aliases={"arxiv:1706.03762", "openalex:W123"},
    )
    assert cache.get_paper("doi:10.1000/abc")["title"] == "A Paper"
    assert cache.get_paper("arxiv:1706.03762")["title"] == "A Paper"
    assert cache.get_paper("openalex:W123")["title"] == "A Paper"
    assert cache.get_paper("doi:10.1000/missing") is None
    cache.close()


def test_author_ttl_expires(tmp_path: Path) -> None:
    cache = Cache(tmp_path / "cache")
    cache.put_author("openalex:A1", {"author_id": "openalex:A1"}, ttl_days=0)
    time.sleep(0.01)
    assert cache.get_author("openalex:A1") is None
    cache.close()


def test_citation_edge_cache(tmp_path: Path) -> None:
    cache = Cache(tmp_path / "cache")
    edge = {"contexts": ["we use it"], "intents": ["methodology"]}
    cache.put_citation_edge("doi:target", "doi:citing", edge, source="semantic_scholar")
    assert cache.get_citation_edge("doi:target", "doi:citing") == edge
    assert cache.get_citation_edge("doi:target", "doi:missing") is None
    cache.close()


def test_fulltext_cache_roundtrip(tmp_path: Path) -> None:
    cache = Cache(tmp_path / "cache")
    text = "We adopt the proposed method.\n\nIt improves results."
    row = cache.put_fulltext(
        paper_id="doi:citing",
        version="published",
        parser="pymupdf",
        parser_version="1.24.0",
        text=text,
        pdf_sha256="sha256:" + "b" * 64,
        provider="openalex_pdf",
        url="https://example.org/paper.pdf",
        index={"pages": [{"page": 1, "start": 0, "end": len(text)}]},
    )
    assert row["text_sha256"].startswith("sha256:")
    loaded = cache.get_fulltext("doi:citing", source_sha256=row["text_sha256"], include_text=True)
    assert loaded is not None
    assert loaded["text"] == text
    assert loaded["index"]["pages"][0]["page"] == 1
    assert cache.list_fulltext_versions("doi:citing") == ["published"]
    cache.close()


def test_store_pdf(tmp_path: Path) -> None:
    cache = Cache(tmp_path / "cache")
    data = b"%PDF-1.4 fake"
    digest, path = cache.store_pdf(data)
    assert digest.startswith("sha256:")
    assert path.exists()
    assert path.read_bytes() == data
    cache.close()


def test_negative_cache(tmp_path: Path) -> None:
    cache = Cache(tmp_path / "cache")
    cache.put_negative("s2:paper:doi:10.1000/abc", RateLimited("429", retry_after_s=2))
    entry = cache.get_negative("s2:paper:doi:10.1000/abc")
    assert entry is not None
    assert entry["code"] == "RATE_LIMITED"
    assert entry["retryable"] == 1
    assert entry["retry_after_s"] == 2
    cache.close()


def test_clear_expired(tmp_path: Path) -> None:
    cache = Cache(tmp_path / "cache")
    cache.put_author("openalex:A1", {"author_id": "openalex:A1"}, ttl_days=0)
    time.sleep(0.01)
    cache.clear_expired()
    assert cache.get_author("openalex:A1") is None
    cache.close()
