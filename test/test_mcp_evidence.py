from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.core.errors import (
    CitationEdgeNotFound,
    EvidenceConflict,
    InvalidArgument,
    NotFound,
    QuoteNotFound,
    SourceMismatch,
)
from src.core.models import Relation, Verification
from src.core.session import SessionStore
from src.mcp_tools.cache import Cache
from src.mcp_tools.evidence import EvidenceService
from src.mcp_tools.http import HttpClient, HttpResponse
from src.mcp_tools.paths import session_root
from src.mcp_tools.runtime import Runtime, RuntimeConfig
from src.mcp_tools.schemas import GetEvidenceInput, ListEvidenceInput, RecordEvidenceInput
from src.utils import sha256_text

TARGET = "doi:10.1000/target"
CITING = "doi:10.1000/citing"
SESSION_ID = "ses_evidencetest"

TARGET_TITLE = "Target Paper"
CITING_TITLE = "Citing Paper"
ABSTRACT = "We adopt the proposed method and report a clear improvement."
FULLTEXT = (
    "A Citing Paper\n\n"
    "1 Introduction\n"
    "We adopt the proposed method in our pipeline.\n\n"
    "2 Evaluation\n"
    "The proposed method improves accuracy by 2.1 points.\n"
)
ALT_FULLTEXT = FULLTEXT + "\n3 Discussion\nAn additional paragraph.\n"


class NoTransport:
    async def request(self, *args, **kwargs) -> HttpResponse:  # pragma: no cover
        raise AssertionError("evidence tests must not access the network")


@pytest.fixture
def ledger(tmp_path: Path):
    runs = tmp_path / "runs"
    store = SessionStore.create(runs, SESSION_ID)
    cache = Cache(tmp_path / "cache")
    config = RuntimeConfig(runs_dir=runs, cache_dir=cache.root)
    runtime = Runtime(config, cache=cache, http=HttpClient(NoTransport()))
    try:
        target_record = sha256_text("target-record")
        citing_record = sha256_text("citing-record")
        abstract_sha = sha256_text(ABSTRACT)
        runtime.cache.put_paper(
            TARGET,
            {
                "paper_id": TARGET,
                "title": TARGET_TITLE,
                "year": 2020,
                "venue": "Target Venue",
                "abstract": "Target abstract.",
                "abstract_sha256": sha256_text("Target abstract."),
                "record_sha256": target_record,
                "source": "openalex",
                "fetched_at": "2026-12-05T10:00:00Z",
            },
        )
        citing_paper = {
            "paper_id": CITING,
            "title": CITING_TITLE,
            "year": 2024,
            "venue": "Citing Venue",
            "abstract": ABSTRACT,
            "abstract_sha256": abstract_sha,
            "record_sha256": citing_record,
            "source": "semantic_scholar",
            "fetched_at": "2026-12-05T10:00:00Z",
        }
        runtime.cache.put_paper(CITING, citing_paper)
        runtime.cache.put_citation_edge(
            TARGET,
            CITING,
            {
                "citing_paper": citing_paper,
                "contexts": ["We adopt the proposed method."],
                "contexts_available": True,
                "source": "semantic_scholar",
            },
        )
        fulltext_row = runtime.cache.put_fulltext(
            paper_id=CITING,
            version="published",
            parser="pymupdf",
            parser_version="2.2",
            text=FULLTEXT,
            pdf_sha256="sha256:" + "2" * 64,
            provider="openalex_pdf",
            url="https://example.test/citing.pdf",
            index={
                "pages": [{"page": 1, "start": 0, "end": len(FULLTEXT)}],
                "sections": [{"title": "1 Introduction", "start": 0, "end": len(FULLTEXT)}],
            },
        )
        service = EvidenceService(runtime, session_id=SESSION_ID)
        yield {
            "store": store,
            "runtime": runtime,
            "service": service,
            "abstract_sha": abstract_sha,
            "citing_record": citing_record,
            "fulltext_sha": fulltext_row["text_sha256"],
        }
    finally:
        runtime.close()


def payload(**overrides) -> RecordEvidenceInput:
    base = {
        "target_paper_id": TARGET,
        "citing_paper_id": CITING,
        "quote": "We adopt the proposed method",
        "locator": {"page": 1, "section": "1 Introduction", "char_start": 24, "char_end": 54},
        "claim_zh": "该后续工作直接采用了目标方法。",
        "relations": [Relation.METHOD_USE],
        "verification": Verification.FULLTEXT,
        "notes": "",
    }
    base.update(overrides)
    return RecordEvidenceInput(**base)


def read_ledger(store: SessionStore) -> dict:
    path = session_root(store.runs_dir, SESSION_ID) / "evidence.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.anyio
async def test_forged_quote_is_rejected(ledger) -> None:
    service = ledger["service"]
    with pytest.raises(QuoteNotFound):
        await service.record_evidence(
            payload(source_sha256=ledger["fulltext_sha"], quote="a sentence that is not in the paper")
        )
    path = session_root(ledger["store"].runs_dir, SESSION_ID) / "evidence.json"
    assert not path.exists()


@pytest.mark.anyio
async def test_metadata_only_is_forced_to_needs_review(ledger) -> None:
    service = ledger["service"]
    result = await service.record_evidence(
        payload(
            quote="",
            locator={},
            relations=[Relation.UNKNOWN],
            verification=Verification.METADATA_ONLY,
            source_sha256=ledger["citing_record"],
            needs_review=False,
        )
    )
    assert result.data["status"] == "needs_review"
    assert result.data["duplicate"] is False

    stored = read_ledger(ledger["store"])["evidence"]
    assert len(stored) == 1
    evidence = stored[0]
    assert evidence["status"] == "needs_review"
    assert evidence["source"]["record_sha256"] == ledger["citing_record"]
    assert evidence["source"]["text_sha256"] is None
    assert evidence["quote_hash"] is None
    assert evidence["target_paper_id"] == TARGET
    assert evidence["citing_paper_id"] == CITING
    assert evidence["target_title"] == TARGET_TITLE
    assert evidence["citing_title"] == CITING_TITLE
    assert evidence["year"] == 2024
    assert evidence["venue"] == "Citing Venue"


@pytest.mark.anyio
async def test_metadata_only_rejects_non_unknown_relation(ledger) -> None:
    service = ledger["service"]
    with pytest.raises(InvalidArgument):
        await service.record_evidence(
            payload(
                quote="",
                relations=[Relation.METHOD_USE],
                verification=Verification.METADATA_ONLY,
                source_sha256=ledger["citing_record"],
            )
        )


@pytest.mark.anyio
async def test_abstract_unknown_relation_is_rejected(ledger) -> None:
    service = ledger["service"]
    with pytest.raises(InvalidArgument) as exc:
        await service.record_evidence(
            payload(
                verification=Verification.ABSTRACT,
                relations=[Relation.UNKNOWN],
                source_sha256=ledger["abstract_sha"],
                quote="We adopt the proposed method",
            )
        )
    assert exc.value.details.get("reason") == "unknown_requires_metadata_only"


@pytest.mark.anyio
async def test_metadata_only_unknown_still_passes(ledger) -> None:
    service = ledger["service"]
    result = await service.record_evidence(
        payload(
            quote="",
            locator={},
            relations=[Relation.UNKNOWN],
            verification=Verification.METADATA_ONLY,
            source_sha256=ledger["citing_record"],
        )
    )
    assert result.data["status"] == "needs_review"
    assert result.data["duplicate"] is False
    stored = read_ledger(ledger["store"])["evidence"]
    assert len(stored) == 1
    assert stored[0]["relations"] == ["unknown"]
    assert stored[0]["verification"] == "metadata_only"
    assert stored[0]["quote"] == ""


@pytest.mark.anyio
async def test_duplicate_returns_existing_id(ledger) -> None:
    service = ledger["service"]
    first = await service.record_evidence(payload(source_sha256=ledger["fulltext_sha"]))
    second = await service.record_evidence(payload(source_sha256=ledger["fulltext_sha"]))
    assert second.data["duplicate"] is True
    assert second.data["evidence_id"] == first.data["evidence_id"]
    assert len(read_ledger(ledger["store"])["evidence"]) == 1


@pytest.mark.anyio
async def test_same_key_different_claim_conflicts(ledger) -> None:
    service = ledger["service"]
    await service.record_evidence(payload(source_sha256=ledger["fulltext_sha"]))
    with pytest.raises(EvidenceConflict):
        await service.record_evidence(
            payload(source_sha256=ledger["fulltext_sha"], claim_zh="另一个结论。")
        )
    assert len(read_ledger(ledger["store"])["evidence"]) == 1


@pytest.mark.anyio
async def test_same_key_different_source_hash_mismatches(ledger) -> None:
    runtime = ledger["runtime"]
    alternate = runtime.cache.put_fulltext(
        paper_id=CITING,
        version="published",
        parser="pymupdf",
        parser_version="2.2",
        text=ALT_FULLTEXT,
        pdf_sha256="sha256:" + "3" * 64,
        provider="openalex_pdf",
        url="https://example.test/citing-alt.pdf",
    )
    service = ledger["service"]
    await service.record_evidence(payload(source_sha256=ledger["fulltext_sha"]))
    with pytest.raises(SourceMismatch):
        await service.record_evidence(
            payload(source_sha256=alternate["text_sha256"])
        )


@pytest.mark.anyio
async def test_fulltext_needs_review_flag(ledger) -> None:
    service = ledger["service"]
    result = await service.record_evidence(
        payload(source_sha256=ledger["fulltext_sha"], needs_review=True)
    )
    assert result.data["status"] == "needs_review"
    assert read_ledger(ledger["store"])["evidence"][0]["status"] == "needs_review"


@pytest.mark.anyio
async def test_abstract_rejects_fulltext_only_relation(ledger) -> None:
    service = ledger["service"]
    with pytest.raises(InvalidArgument):
        await service.record_evidence(
            payload(
                verification=Verification.ABSTRACT,
                source_sha256=ledger["abstract_sha"],
                quote="We adopt the proposed method",
            )
        )


@pytest.mark.anyio
async def test_missing_citation_edge_is_rejected(ledger) -> None:
    service = ledger["service"]
    with pytest.raises(CitationEdgeNotFound):
        await service.record_evidence(
            payload(
                citing_paper_id="doi:10.1000/not-a-citing-paper",
                source_sha256=ledger["fulltext_sha"],
            )
        )


@pytest.mark.anyio
async def test_concurrent_records_get_unique_evidence_ids(ledger) -> None:
    runtime = ledger["runtime"]
    sentences = [
        "We adopt the proposed method in our pipeline.",
        "The proposed method improves accuracy by 2.1 points.",
        "Our evaluation uses a held-out test set.",
        "We compare against a strong baseline.",
        "The results are consistent across seeds.",
    ]
    text = "\n\n".join(sentences)
    row = runtime.cache.put_fulltext(
        paper_id=CITING,
        version="accepted",
        parser="pymupdf",
        parser_version="2.2",
        text=text,
        pdf_sha256="sha256:" + "4" * 64,
        provider="openalex_pdf",
        url="https://example.test/citing-accepted.pdf",
    )
    service = ledger["service"]
    results = await asyncio.gather(
        *[
            service.record_evidence(
                payload(
                    quote=sentence,
                    source_sha256=row["text_sha256"],
                    relations=[Relation.BACKGROUND],
                )
            )
            for sentence in sentences
        ]
    )
    ids = sorted(item.data["evidence_id"] for item in results)
    assert ids == [f"E{index:04d}" for index in range(1, len(sentences) + 1)]
    assert len({item.data["evidence_id"] for item in results}) == len(sentences)
    assert len(read_ledger(ledger["store"])["evidence"]) == len(sentences)


@pytest.mark.anyio
async def test_list_and_get_evidence(ledger) -> None:
    service = ledger["service"]
    recorded = await service.record_evidence(payload(source_sha256=ledger["fulltext_sha"]))
    evidence_id = recorded.data["evidence_id"]

    listed = await service.list_evidence(
        ListEvidenceInput(target_paper_id=TARGET, relations_any=[Relation.METHOD_USE])
    )
    assert listed.data["total"] == 1
    assert listed.data["evidence"][0]["evidence_id"] == evidence_id
    assert listed.data["evidence"][0]["status"] == "verified"

    fetched = await service.get_evidence(GetEvidenceInput(evidence_id=evidence_id))
    assert fetched.data["evidence_id"] == evidence_id
    assert fetched.data["source"]["text_sha256"] == ledger["fulltext_sha"]
    assert fetched.data["relations"] == ["method_use"]

    with pytest.raises(NotFound):
        await service.get_evidence(GetEvidenceInput(evidence_id="E9999"))


def test_record_evidence_input_rejects_conflicting_relations() -> None:
    with pytest.raises(ValidationError) as exc:
        RecordEvidenceInput(
            target_paper_id=TARGET,
            citing_paper_id=CITING,
            quote="We adopt the proposed method",
            claim_zh="既肯定又批评。",
            relations=[Relation.POSITIVE_EVALUATION, Relation.LIMITATION],
            source_sha256="sha256:" + "0" * 64,
            verification=Verification.FULLTEXT,
        )
    assert "contradictory" in str(exc.value)


@pytest.mark.anyio
async def test_service_rejects_conflicting_relations_without_schema(ledger) -> None:
    service = ledger["service"]
    bypass = RecordEvidenceInput.model_construct(
        target_paper_id=TARGET,
        citing_paper_id=CITING,
        quote="We adopt the proposed method",
        locator={},
        claim_zh="既肯定又批评。",
        relations=[Relation.POSITIVE_EVALUATION, Relation.LIMITATION],
        source_sha256=ledger["fulltext_sha"],
        verification=Verification.FULLTEXT,
        needs_review=False,
        author_assessment=None,
        notes="",
    )

    with pytest.raises(InvalidArgument) as exc:
        await service.record_evidence(bypass)

    assert exc.value.details.get("reason") == "conflicting_relations"
    path = session_root(ledger["store"].runs_dir, SESSION_ID) / "evidence.json"
    assert not path.exists()
