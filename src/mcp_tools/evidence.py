"""Evidence ledger (P4).

Records citation evidence for one session after validating it against the
Search cache: the citation edge must exist, quotes must be literal (after
normalisation) substrings of the referenced text, source hashes must match the
requested verification level and relation/evidence-level rules must hold.

The ledger lives at ``runs/<session_id>/evidence.json`` with the top-level
shape ``{"session_id": "...", "evidence": [...]}``.  Writes are serialized per
session through ``runtime.evidence_lock`` and are atomic.
"""

from __future__ import annotations

import os
import re
from typing import Any

from ..core.errors import (
    CitationEdgeNotFound,
    EvidenceConflict,
    InvalidArgument,
    NotFound,
    QuoteNotFound,
    SourceMismatch,
)
from ..core.models import EvidenceStatus, Relation, Verification
from ..core.session import validate_session_id
from ..utils import sha256_text, utc_now
from . import ids, paths
from .envelope import ToolResult
from .parsers import extract_sections, locator_at, normalize_text, normalize_with_map
from .schemas import GetEvidenceInput, ListEvidenceInput, RecordEvidenceInput

_FULLTEXT_ONLY_RELATIONS = {
    Relation.METHOD_USE,
    Relation.EXTENSION,
    Relation.POSITIVE_EVALUATION,
    Relation.LIMITATION,
}
_EVIDENCE_ID_RE = re.compile(r"^E(\d{4,})$")


def _relation_values(relations: list[Any]) -> list[str]:
    values: list[str] = []
    for relation in relations:
        value = relation.value if isinstance(relation, Relation) else str(relation)
        if value not in values:
            values.append(value)
    return values


def locate_quote(text: str, index: dict[str, Any], quote: str, hint: dict[str, Any]) -> dict[str, Any]:
    """Derive location from the cached text. Hints only select between real matches."""
    body, offsets = normalize_with_map(text)
    needle = normalize_text(quote)
    if not needle or needle not in body:
        raise QuoteNotFound("quote is not present in the cached fulltext")
    if not index.get("sections"):
        index = {**index, "sections": extract_sections(text)}
    start_hint = hint.get("char_start")
    pos = body.find(needle)
    candidates = []
    while pos >= 0:
        start, end = offsets[pos], offsets[pos + len(needle) - 1] + 1
        loc = locator_at(text, index, start, end)
        if not re.fullmatch(r"(?:\d+\.?\s*)?(?:references|bibliography|参考文献)[:：]?",
                            str(loc.get("section") or "").strip(), re.I):
            candidates.append(loc)
        if candidates and not hint.get("page") and type(start_hint) is not int:
            break
        pos = body.find(needle, pos + len(needle))
    if not candidates:
        raise InvalidArgument("短引仅位于参考文献区，请检索正文引用编号或记录为用途未知")
    def rank(loc: dict[str, Any]) -> tuple[bool, int]:
        return (str(loc.get("page")) != str(hint.get("page")),
                abs(loc["char_start"] - start_hint) if type(start_hint) is int else loc["char_start"])
    return min(candidates, key=rank)


def paper_link(paper_id: str) -> str | None:
    kind, _, value = paper_id.partition(":")
    base = {"doi": "https://doi.org/", "openalex": "https://openalex.org/",
            "arxiv": "https://arxiv.org/abs/"}.get(kind)
    return base + value if base else None


class EvidenceService:
    def __init__(self, runtime: Any, *, session_id: str | None = None) -> None:
        self.runtime = runtime
        self._session_id = session_id

    # ------------------------------------------------------------------
    # Public tools
    # ------------------------------------------------------------------
    async def record_evidence(self, payload: RecordEvidenceInput) -> ToolResult:
        session_id = self._resolve_session_id(payload)
        async with self.runtime.evidence_lock(session_id):
            return self._record_locked(session_id, payload)

    async def list_evidence(self, payload: ListEvidenceInput) -> ToolResult:
        session_id = self._resolve_session_id(payload)
        async with self.runtime.evidence_lock(session_id):
            ledger = self._read_ledger(session_id)
            items = [item for item in ledger["evidence"] if isinstance(item, dict)]

        target = (
            ids.canonical_paper_id(payload.target_paper_id)
            if payload.target_paper_id
            else None
        )
        citing = (
            ids.canonical_paper_id(payload.citing_paper_id)
            if payload.citing_paper_id
            else None
        )
        relations_any = {
            item.value if isinstance(item, Relation) else str(item)
            for item in payload.relations_any
        }
        status = payload.status.value if isinstance(payload.status, EvidenceStatus) else payload.status

        filtered: list[dict[str, Any]] = []
        for item in items:
            if target and item.get("target_paper_id") != target:
                continue
            if citing and item.get("citing_paper_id") != citing:
                continue
            if relations_any and not relations_any.intersection(item.get("relations") or []):
                continue
            if status and item.get("status") != status:
                continue
            filtered.append(item)

        start = min(payload.offset, len(filtered))
        end = min(len(filtered), start + payload.limit)
        page = [self._summary(item) for item in filtered[start:end]]
        return ToolResult(
            data={
                "session_id": session_id,
                "evidence": page,
                "total": len(filtered),
                "returned": len(page),
            },
            provider="evidence",
            cached=True,
            api_usage=[],
        )

    async def get_evidence(self, payload: GetEvidenceInput) -> ToolResult:
        session_id = self._resolve_session_id(payload)
        async with self.runtime.evidence_lock(session_id):
            ledger = self._read_ledger(session_id)
            for item in ledger["evidence"]:
                if isinstance(item, dict) and item.get("evidence_id") == payload.evidence_id:
                    return ToolResult(
                        data=item,
                        provider="evidence",
                        cached=True,
                        api_usage=[],
                    )
        raise NotFound(
            "evidence not found in this session",
            details={
                "session_id": session_id,
                "evidence_id": payload.evidence_id,
            },
        )

    # ------------------------------------------------------------------
    # Recording
    # ------------------------------------------------------------------
    def _record_locked(
        self, session_id: str, payload: RecordEvidenceInput
    ) -> ToolResult:
        target_id = ids.canonical_paper_id(payload.target_paper_id)
        citing_id = ids.canonical_paper_id(payload.citing_paper_id)

        edge = self.runtime.cache.get_citation_edge(target_id, citing_id)
        if edge is None:
            raise CitationEdgeNotFound(
                "citation edge does not exist in the cache",
                details={"target_paper_id": target_id, "citing_paper_id": citing_id},
            )

        target_paper = self._paper(target_id)
        citing_paper = self._paper(citing_id)
        if not citing_paper and isinstance(edge, dict):
            edge_citing = edge.get("citing_paper")
            if isinstance(edge_citing, dict):
                citing_paper = dict(edge_citing)

        relations = _relation_values(list(payload.relations))
        if (
            Relation.POSITIVE_EVALUATION.value in relations
            and Relation.LIMITATION.value in relations
        ):
            raise InvalidArgument(
                "positive_evaluation and limitation are contradictory",
                details={
                    "reason": "conflicting_relations",
                    "relations": relations,
                },
            )
        if Relation.UNKNOWN.value in relations and len(relations) > 1:
            raise InvalidArgument("unknown must be the only relation")
        if (
            Relation.UNKNOWN.value in relations
            and payload.verification != Verification.METADATA_ONLY
        ):
            raise InvalidArgument(
                "unknown relation requires verification=metadata_only",
                details={
                    "reason": "unknown_requires_metadata_only",
                    "verification": payload.verification.value,
                },
            )
        if payload.verification == Verification.METADATA_ONLY:
            if relations != [Relation.UNKNOWN.value]:
                raise InvalidArgument(
                    "metadata_only evidence must use relations=['unknown']"
                )
            if payload.quote.strip():
                raise InvalidArgument(
                    "metadata_only evidence must have an empty quote"
                )

        source_info, dedupe_version, quote_hash = self._verify_source(
            citing_id=citing_id,
            citing_paper=citing_paper,
            payload=payload,
            relations=relations,
        )

        ledger = self._read_ledger(session_id)
        existing = self._find_duplicate(
            ledger["evidence"],
            target_id=target_id,
            citing_id=citing_id,
            version=dedupe_version,
            quote_hash=quote_hash,
            source_info=source_info,
        )
        new_source_hash = self._source_hash(payload.verification, source_info)
        if existing is not None:
            existing_hash = self._source_hash(
                existing.get("verification"), existing.get("source") or {}
            )
            if existing_hash != new_source_hash:
                raise SourceMismatch(
                    "duplicate evidence key has a different source hash",
                    details={
                        "evidence_id": existing.get("evidence_id"),
                        "expected_source_sha256": existing_hash,
                        "received_source_sha256": new_source_hash,
                    },
                )
            if (
                existing.get("claim_zh") != payload.claim_zh
                or set(existing.get("relations") or []) != set(relations)
            ):
                raise EvidenceConflict(
                    "duplicate evidence key has a different claim or relations",
                    details={
                        "evidence_id": existing.get("evidence_id"),
                        "existing_claim_zh": existing.get("claim_zh"),
                        "existing_relations": existing.get("relations"),
                    },
                )
            return ToolResult(
                data={
                    "evidence_id": existing.get("evidence_id"),
                    "status": existing.get("status"),
                    "quote_hash": existing.get("quote_hash"),
                    "duplicate": True,
                    "warnings": [],
                },
                provider="evidence",
                cached=True,
                api_usage=[],
            )

        status = (
            EvidenceStatus.NEEDS_REVIEW
            if payload.verification == Verification.METADATA_ONLY or payload.needs_review
            else EvidenceStatus.VERIFIED
        )
        created_at = utc_now()
        source_info.setdefault("retrieved_at", created_at)
        if not source_info.get("url"):
            source_info["url"] = paper_link(citing_id)
        assessment = dict(payload.author_assessment or {})
        # Only the orchestrator may attach honors from the session tool log.
        for key in ("prestige_verifications", "prestige_verification", "verified_honors", "verified_memberships"):
            assessment.pop(key, None)
        evidence = {
            "evidence_id": self._next_evidence_id(ledger["evidence"]),
            "session_id": session_id,
            "target": {
                "paper_id": target_id,
                "title": target_paper.get("title"),
            },
            "citing": {
                "paper_id": citing_id,
                "title": citing_paper.get("title"),
                "year": citing_paper.get("year"),
            },
            "relations": relations,
            "claim_zh": payload.claim_zh,
            "quote": payload.quote,
            "quote_hash": quote_hash,
            "locator": dict(payload.locator or {}),
            "source": source_info,
            "verification": payload.verification.value,
            "status": status.value,
            "author_assessment": assessment or None,
            "created_at": created_at,
            "notes": payload.notes,
            # Compatibility fields consumed by the existing finalizer.
            "target_paper_id": target_id,
            "citing_paper_id": citing_id,
            "target_title": target_paper.get("title"),
            "citing_title": citing_paper.get("title"),
            "year": citing_paper.get("year"),
            "venue": citing_paper.get("venue"),
        }
        ledger["evidence"].append(evidence)
        self._write_ledger(session_id, ledger)
        return ToolResult(
            data={
                "evidence_id": evidence["evidence_id"],
                "status": evidence["status"],
                "quote_hash": evidence["quote_hash"],
                "duplicate": False,
                "warnings": [],
            },
            provider="evidence",
            cached=False,
            api_usage=[],
        )

    def _verify_source(
        self,
        *,
        citing_id: str,
        citing_paper: dict[str, Any],
        payload: RecordEvidenceInput,
        relations: list[str],
    ) -> tuple[dict[str, Any], str, str | None]:
        if payload.verification == Verification.FULLTEXT:
            if not payload.quote.strip():
                raise InvalidArgument("fulltext evidence requires a non-empty quote")
            row = self.runtime.cache.get_fulltext(
                citing_id,
                source_sha256=payload.source_sha256,
                include_text=True,
            )
            if row is None or row.get("text_sha256") != payload.source_sha256:
                raise SourceMismatch(
                    "source_sha256 does not match a cached fulltext for the citing paper",
                    details={
                        "citing_paper_id": citing_id,
                        "source_sha256": payload.source_sha256,
                        "available_versions": self.runtime.cache.list_fulltext_versions(
                            citing_id
                        ),
                    },
                )
            text = row.get("text") or ""
            if sha256_text(text) != payload.source_sha256:
                raise SourceMismatch("cached text does not match its digest")
            payload.locator = locate_quote(text, row.get("index") or {}, payload.quote, payload.locator)
            quote_hash = self._quote_hash(payload.quote)
            source = {
                "provider": row.get("provider"),
                "url": row.get("url"),
                "version": row.get("version"),
                "pdf_sha256": row.get("pdf_sha256"),
                "text_sha256": row.get("text_sha256"),
                "abstract_sha256": None,
                "record_sha256": None,
                "parser": row.get("parser"),
                "parser_version": row.get("parser_version"),
                "retrieved_at": row.get("fetched_at"),
            }
            return source, str(row.get("version")), quote_hash

        if payload.verification == Verification.ABSTRACT:
            for value in relations:
                try:
                    relation = Relation(value)
                except ValueError:  # pragma: no cover - schema validates first
                    continue
                if relation in _FULLTEXT_ONLY_RELATIONS:
                    raise InvalidArgument(
                        "method_use/extension/positive_evaluation/limitation require fulltext"
                    )
            if not payload.quote.strip():
                raise InvalidArgument("abstract evidence requires a non-empty quote")
            abstract_hash = citing_paper.get("abstract_sha256")
            if not abstract_hash or abstract_hash != payload.source_sha256:
                raise SourceMismatch(
                    "source_sha256 does not match the citing paper abstract",
                    details={
                        "citing_paper_id": citing_id,
                        "expected_abstract_sha256": abstract_hash,
                        "received_sha256": payload.source_sha256,
                    },
                )
            abstract = citing_paper.get("abstract") or ""
            if normalize_text(payload.quote) not in normalize_text(abstract):
                raise QuoteNotFound(
                    "quote is not present in the citing paper abstract",
                    details={
                        "citing_paper_id": citing_id,
                        "abstract_sha256": abstract_hash,
                    },
                )
            quote_hash = self._quote_hash(payload.quote)
            source = {
                "provider": citing_paper.get("source"),
                "url": None,
                "version": "abstract",
                "pdf_sha256": None,
                "text_sha256": None,
                "abstract_sha256": abstract_hash,
                "record_sha256": None,
                "parser": None,
                "parser_version": None,
                "retrieved_at": citing_paper.get("fetched_at"),
            }
            return source, "abstract", quote_hash

        # metadata_only
        record_hash = citing_paper.get("record_sha256")
        if not record_hash or record_hash != payload.source_sha256:
            raise SourceMismatch(
                "source_sha256 does not match the citing paper record hash",
                details={
                    "citing_paper_id": citing_id,
                    "expected_record_sha256": record_hash,
                    "received_sha256": payload.source_sha256,
                },
            )
        source = {
            "provider": citing_paper.get("source"),
            "url": None,
            "version": "metadata_only",
            "pdf_sha256": None,
            "text_sha256": None,
            "abstract_sha256": None,
            "record_sha256": record_hash,
            "parser": None,
            "parser_version": None,
            "retrieved_at": citing_paper.get("fetched_at"),
        }
        return source, "metadata_only", None

    # ------------------------------------------------------------------
    # Ledger helpers
    # ------------------------------------------------------------------
    def _resolve_session_id(self, payload: Any | None = None) -> str:
        candidates = [
            getattr(payload, "session_id", None) if payload is not None else None,
            self._session_id,
            getattr(self.runtime, "session_id", None),
            getattr(getattr(self.runtime, "config", None), "session_id", None),
            os.environ.get("CITEAGENT_SESSION_ID"),
        ]
        for candidate in candidates:
            if candidate:
                return validate_session_id(str(candidate))
        raise InvalidArgument(
            "evidence tools require a session context",
            details={
                "reason": "session_id_required",
                "hint": "set runtime.session_id, CITEAGENT_SESSION_ID or EvidenceService(session_id=...)",
            },
        )

    def _ledger_path(self, session_id: str):
        return paths.writable_path(
            self.runtime.config.runs_dir, session_id, "evidence.json"
        )

    def _read_ledger(self, session_id: str) -> dict[str, Any]:
        path = self._ledger_path(session_id)
        if not path.exists():
            return {"session_id": session_id, "evidence": []}
        payload = paths.read_json(path)
        evidence = payload.get("evidence")
        if not isinstance(evidence, list):
            raise InvalidArgument("evidence.json must contain an evidence list")
        stored_session = payload.get("session_id")
        if stored_session and stored_session != session_id:
            raise InvalidArgument(
                "evidence.json belongs to a different session",
                details={"expected": session_id, "found": stored_session},
            )
        return {"session_id": session_id, "evidence": evidence}

    def _write_ledger(self, session_id: str, ledger: dict[str, Any]) -> None:
        path = self._ledger_path(session_id)
        paths.write_json(
            path,
            {"session_id": session_id, "evidence": ledger["evidence"]},
            max_bytes=paths.EVIDENCE_MAX_BYTES,
        )

    def _paper(self, paper_id: str) -> dict[str, Any]:
        try:
            paper = self.runtime.cache.get_paper(paper_id)
        except Exception:  # noqa: BLE001 - cache read failure means no metadata
            paper = None
        return paper if isinstance(paper, dict) else {}

    @staticmethod
    def _quote_hash(quote: str) -> str:
        from ..utils import sha256_text

        return sha256_text(normalize_text(quote))

    @staticmethod
    def _source_hash(verification: Any, source: dict[str, Any]) -> str | None:
        value = (
            verification.value
            if isinstance(verification, Verification)
            else str(verification)
        )
        if value == Verification.FULLTEXT.value:
            return source.get("text_sha256")
        if value == Verification.ABSTRACT.value:
            return source.get("abstract_sha256")
        return source.get("record_sha256")

    def _find_duplicate(
        self,
        evidence: list[Any],
        *,
        target_id: str,
        citing_id: str,
        version: str,
        quote_hash: str | None,
        source_info: dict[str, Any],
    ) -> dict[str, Any] | None:
        for item in evidence:
            if not isinstance(item, dict):
                continue
            if item.get("target_paper_id") != target_id:
                continue
            if item.get("citing_paper_id") != citing_id:
                continue
            source = item.get("source") if isinstance(item.get("source"), dict) else {}
            if source.get("version") != version:
                continue
            if quote_hash is not None:
                if item.get("quote_hash") != quote_hash:
                    continue
            else:
                if source.get("record_sha256") != source_info.get("record_sha256"):
                    continue
            return item
        return None

    @staticmethod
    def _next_evidence_id(evidence: list[Any]) -> str:
        maximum = 0
        for item in evidence:
            if not isinstance(item, dict):
                continue
            match = _EVIDENCE_ID_RE.fullmatch(str(item.get("evidence_id") or ""))
            if match:
                maximum = max(maximum, int(match.group(1)))
        return f"E{maximum + 1:04d}"

    @staticmethod
    def _summary(item: dict[str, Any]) -> dict[str, Any]:
        return {
            "evidence_id": item.get("evidence_id"),
            "target_paper_id": item.get("target_paper_id"),
            "citing_paper_id": item.get("citing_paper_id"),
            "claim_zh": item.get("claim_zh"),
            "relations": item.get("relations") or [],
            "status": item.get("status"),
            "verification": item.get("verification"),
            "quote_hash": item.get("quote_hash"),
        }


__all__ = ["EvidenceService"]
