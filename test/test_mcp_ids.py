from __future__ import annotations

import pytest

from src.core.errors import InvalidArgument
from src.mcp_tools.ids import (
    canonical_author_id,
    canonical_paper_id,
    normalize_external_ids,
    normalize_title,
    paper_aliases,
    stable_record_sha256,
    title_similarity,
)


def test_canonical_paper_ids() -> None:
    assert (
        canonical_paper_id("https://doi.org/10.48550/arXiv.1706.03762")
        == "doi:10.48550/arxiv.1706.03762"
    )
    assert canonical_paper_id("doi:10.1000/ABC") == "doi:10.1000/abc"
    assert canonical_paper_id("ARXIV:1706.03762v7") == "arxiv:1706.03762"
    assert canonical_paper_id("https://arxiv.org/pdf/1706.03762v3.pdf") == "arxiv:1706.03762"
    assert canonical_paper_id("1706.03762") == "arxiv:1706.03762"
    assert canonical_paper_id("W2626778328") == "openalex:W2626778328"
    assert canonical_paper_id("openalex:w2626778328") == "openalex:W2626778328"
    assert canonical_paper_id("s2:204e307") == "s2:204e307"


def test_canonical_paper_id_rejects_unknown() -> None:
    with pytest.raises(InvalidArgument):
        canonical_paper_id("")
    with pytest.raises(InvalidArgument):
        canonical_paper_id("not-a-real-id")


def test_canonical_author_ids() -> None:
    assert canonical_author_id("openalex:a123") == "openalex:A123"
    assert canonical_author_id("A123") == "openalex:A123"
    assert canonical_author_id("s2:abc") == "s2:abc"
    with pytest.raises(InvalidArgument):
        canonical_author_id("Ada Lovelace")


def test_aliases_and_external_ids() -> None:
    aliases = paper_aliases(
        "doi:10.1000/abc",
        {
            "ArXiv": "1706.03762v2",
            "OpenAlex": "https://openalex.org/W123",
            "PaperId": "204e307",
            "PMID": "12345",
        },
    )
    assert aliases == {
        "doi:10.1000/abc",
        "arxiv:1706.03762",
        "openalex:W123",
        "s2:204e307",
        "pmid:12345",
    }
    normalized = normalize_external_ids({"DOI": "10.1000/ABC", "ArXiv": "1706.03762v2"})
    assert normalized["doi"] == "10.1000/abc"
    assert normalized["arxiv"] == "1706.03762"


def test_title_normalization_and_similarity() -> None:
    assert normalize_title("Attention Is All You Need!") == "attention is all you need"
    assert normalize_title("  ﬁne-tuning  ") == "fine tuning"
    assert title_similarity("Attention Is All You Need", "attention is all you need") == 1.0
    assert title_similarity("Attention Is All You Need", "A completely different title") < 0.5


def test_stable_record_hash_ignores_volatile_fields() -> None:
    base = dict(
        paper_id="doi:10.1000/abc",
        external_ids={"doi": "10.1000/abc", "arxiv": "1706.03762"},
        title="A Paper",
        year=2020,
        venue="NeurIPS",
        authors=[{"name": "Ada", "author_id": "openalex:A1"}],
        abstract_sha256="sha256:" + "a" * 64,
    )
    first = stable_record_sha256(**base)
    second = stable_record_sha256(**base)
    assert first == second
    changed = dict(base)
    changed["title"] = "A Different Paper"
    assert stable_record_sha256(**changed) != first
