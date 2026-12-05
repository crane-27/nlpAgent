"""Paper resolution helpers for ``resolve_paper``."""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from ..ids import title_similarity

HIGH_TITLE_SIMILARITY = 0.92
MEDIUM_TITLE_SIMILARITY = 0.75
RESOLVE_TITLE_THRESHOLD = 0.90


def title_match_confidence(similarity: float) -> str:
    if similarity >= HIGH_TITLE_SIMILARITY:
        return "high"
    if similarity >= MEDIUM_TITLE_SIMILARITY:
        return "medium"
    return "low"


def score_title_candidates(
    query: str, candidates: Iterable[Mapping[str, Any]]
) -> list[tuple[dict[str, Any], float]]:
    scored: list[tuple[dict[str, Any], float]] = []
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            continue
        try:
            similarity = title_similarity(query, candidate.get("title"))
        except Exception:  # noqa: BLE001 - normalize_title is defensive, keep going
            similarity = 0.0
        scored.append((dict(candidate), float(similarity)))
    scored.sort(key=lambda item: (-item[1], str(item[0].get("paper_id") or "")))
    return scored


def resolved_payload(paper: Mapping[str, Any], confidence: str = "high") -> dict[str, Any]:
    return {
        "resolved": True,
        "paper_id": paper.get("paper_id"),
        "external_ids": dict(paper.get("external_ids") or {}),
        "title": paper.get("title"),
        "year": paper.get("year"),
        "match_confidence": confidence,
    }


def candidate_payload(paper: Mapping[str, Any], similarity: float) -> dict[str, Any]:
    return {
        "paper_id": paper.get("paper_id"),
        "title": paper.get("title"),
        "year": paper.get("year"),
        "external_ids": dict(paper.get("external_ids") or {}),
        "match_confidence": title_match_confidence(similarity),
    }
