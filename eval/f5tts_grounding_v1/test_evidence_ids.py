import pytest

from src.core.errors import InvalidArgument
from src.mcp_tools.parsers import ParseResult

from eval.f5tts_grounding_v1.run_ablation import ClaimEvidence, parse_answer, parse_generic_answer


def evidence_catalog():
    text = "One page.\n\nNext page."
    pages = [{"page": 1, "start": 0, "end": 9}, {"page": 2, "start": 11, "end": len(text)}]
    document = ParseResult(text, "pymupdf", "test", pages=pages)
    return ClaimEvidence("First line. Another sentence.", document)


def test_cross_page_hit_uses_original_offsets_and_stable_ids():
    catalog = evidence_catalog()
    data = {
        "text_sha256": catalog.text_hash, "version": "published",
        "snippets": [{"quote": "page.\n\nNext page.", "locator": {"char_start": 4, "char_end": 21, "page": 1}}],
    }
    chunks = catalog.number_snippets(data, "page")
    assert chunks == catalog.number_snippets(data, "page")
    assert [(chunk["page"], chunk["quote"]) for chunk in chunks] == [(1, "page."), (2, "Next page.")]
    assert catalog.number_snippets(data, "Next") == [chunks[1]]
    answer = catalog.resolve({"verdict": "supported", "evidence_id": chunks[1]["evidence_id"], "page": 99, "quote": "translated"})
    assert answer["page"] == 2
    assert answer["quote"] == "Next page."
    assert answer["locator"] == {"char_start": 11, "char_end": 21, "page": 2}


def test_unissued_identifier_does_not_confirm_claim():
    catalog = evidence_catalog()
    answer = parse_answer('supported S999\nexample', catalog)
    assert answer["verdict"] == "unknown"
    assert answer["source"] == "none"
    assert answer["evidence_error"] == "unavailable_evidence_id"
    abstract = catalog.resolve({"verdict": "supported", "evidence_id": catalog.abstract[1]["evidence_id"]})
    assert abstract["quote"] == "Another sentence."
    assert abstract["page"] is None


def test_search_rejects_unlocked_text_and_modified_snippet():
    catalog = evidence_catalog()
    with pytest.raises(InvalidArgument):
        catalog.number_snippets({"text_sha256": "wrong"}, "page")
    with pytest.raises(InvalidArgument):
        catalog.number_snippets({"text_sha256": catalog.text_hash, "snippets": [
            {"quote": "unexpected", "locator": {"char_start": 0, "char_end": 9}},
        ]}, "page")


def test_generic_answer_keeps_model_supplied_quote_and_page():
    text = 'Contradicted fulltext 4\nQuote: original\ntext\nReason: a reason'
    assert parse_generic_answer(text) == {
        "verdict": "contradicted", "source": "fulltext", "page": 4,
        "quote": "original\ntext", "reason": "a reason",
    }
    skipped = parse_generic_answer("unknown none none\nQuote: \nReason: insufficient evidence")
    assert skipped["quote"] == ""
    assert skipped["page"] is None
