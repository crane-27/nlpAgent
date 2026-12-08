"""Default phase handlers for the citation survey workflow."""

from __future__ import annotations

import csv
import io
import re
from typing import Any

from .errors import (
    BudgetExhausted,
    CiteAgentError,
    InternalError,
    InvalidArgument,
    NotFound,
    UpstreamError,
)
from .models import (
    Confidence,
    EvidenceStatus,
    Phase,
    ScholarCandidate,
)
from .orchestrator import PhaseContext, PhaseOutcome
from .tool_loop import ToolLoop, ToolLoopResult
from ..mcp_tools.report_rules import validate_report
from ..utils import json_dumps, parse_json_object, sha256_text, utc_now

EVIDENCE_CSV_COLUMNS = [
    "evidence_id",
    "target_paper_id",
    "target_title",
    "citing_paper_id",
    "citing_title",
    "year",
    "venue",
    "relations",
    "claim_zh",
    "quote",
    "page",
    "section",
    "verification",
    "status",
    "source_url",
    "source_version",
    "pdf_sha256",
    "text_sha256",
    "source_sha256",
    "parser",
    "parser_version",
    "retrieved_at",
    "author_name",
    "author_is_high_impact",
    "author_signals",
    "author_h_index",
    "author_cited_by_count",
    "paper_cited_by_count",
    "notes",
]


def _s2_enabled(ctx: PhaseContext) -> bool:
    value = getattr(ctx.config, "s2_enabled", None)
    return bool(value)


def _provider_mode(ctx: PhaseContext) -> str:
    value = getattr(ctx.config, "provider_mode", None)
    if value:
        return str(value)
    return "s2_enabled" if _s2_enabled(ctx) else "openalex_only"


def _citation_sort(ctx: PhaseContext) -> str:
    """S2-only sorts are invalid when the provider is off."""

    return "is_influential" if _s2_enabled(ctx) else "citation_count"


def _openalex_enabled(ctx: PhaseContext) -> bool:
    providers = getattr(ctx.config, "providers", None)
    openalex = getattr(providers, "openalex", None)
    return bool(getattr(openalex, "enabled", True))


def _data(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    data = payload.get("data")
    if isinstance(data, dict):
        return data
    return payload


def _payload_error(payload: Any) -> str | None:
    if isinstance(payload, dict) and payload.get("ok") is False:
        error = payload.get("error")
        if isinstance(error, dict):
            return str(error.get("message") or error.get("code") or "MCP tool failed")
        return "MCP tool failed"
    return None


async def _call_tool(ctx: PhaseContext, name: str, arguments: dict[str, Any]) -> Any:
    """Deterministic tool call that still records events, blobs and budget."""
    loop = ToolLoop(
        llm=ctx.llm,
        mcp=ctx.mcp,
        store=ctx.store,
        budget=ctx.budget,
        config=ctx.config,
    )
    return await loop.call_tool_logged(name, arguments)


def _candidate_from_dict(item: Any) -> ScholarCandidate | None:
    if not isinstance(item, dict):
        return None
    allowed = set(ScholarCandidate.model_fields)
    clean = {key: value for key, value in item.items() if key in allowed}
    try:
        return ScholarCandidate.model_validate(clean)
    except Exception:  # noqa: BLE001 - tolerant parsing of upstream shapes
        author_id = item.get("author_id")
        name = item.get("name")
        if not author_id or not name:
            return None
        return ScholarCandidate(
            author_id=str(author_id),
            name=str(name),
            sources=[str(s) for s in item.get("sources") or [] if isinstance(s, str)],
        )


def _extract_candidates(tool_results: list[dict[str, Any]]) -> list[ScholarCandidate]:
    found: dict[str, ScholarCandidate] = {}
    for entry in tool_results:
        tool = entry.get("tool")
        if tool not in {"search_scholars", "get_scholar"}:
            continue
        payload = entry.get("payload")
        data = _data(payload)
        raw: Any = None
        if isinstance(data, dict):
            raw = data.get("candidates")
            if raw is None and tool == "get_scholar":
                if data.get("author_id") and data.get("name"):
                    raw = [data]
        if raw is None and isinstance(payload, dict):
            raw = payload.get("candidates")
        if isinstance(raw, dict):
            raw = [raw]
        if not isinstance(raw, list):
            continue
        for item in raw:
            candidate = _candidate_from_dict(item)
            if candidate is not None:
                found.setdefault(candidate.author_id, candidate)
    return list(found.values())


def _select(ctx: PhaseContext, candidate: ScholarCandidate) -> PhaseOutcome:
    ctx.selected_scholar = candidate
    ctx.status.selected_scholar = candidate
    ctx.save_status()
    return PhaseOutcome.advance(
        Phase.SELECTING_WORKS,
        f"selected scholar {candidate.author_id}",
    )


class ResolvingScholarPhase:
    phase = Phase.RESOLVING_SCHOLAR
    allowed_tools = {"search_scholars", "get_scholar"}

    def __init__(self) -> None:
        self.system_prompt = (
            "你是一名严谨的学术调研助手，正在定位请求中指定的学者。"
            "你必须先调用 search_scholars 检索候选；不得默认取第一条候选，"
            "也不得把同名作者直接当作同一人。可调用 get_scholar 补充候选详情。"
            "完成检索后，只输出一个严格 JSON 对象，不要 Markdown 代码块：\n"
            '{"action":"select","author_id":"..."}\n'
            "或\n"
            '{"action":"disambiguate","reason":"..."}\n'
            "只有当候选信息足以唯一确定目标学者时才 select；否则 disambiguate。"
        )

    async def run(self, ctx: PhaseContext) -> PhaseOutcome:
        user_prompt = (
            "目标学者信息：\n"
            + json_dumps(ctx.request.scholar.model_dump(mode="json"), pretty=True)
            + "\n\n请先调用 search_scholars。检索完成后按约定输出最终 JSON。"
        )
        loop = ToolLoop(
            llm=ctx.llm,
            mcp=ctx.mcp,
            store=ctx.store,
            budget=ctx.budget,
            config=ctx.config,
        )
        result = await loop.run(
            system_prompt=self.system_prompt,
            user_prompt=user_prompt,
            allowed_tools=self.allowed_tools,
        )
        return self._decide(ctx, result)

    def _decide(self, ctx: PhaseContext, result: ToolLoopResult) -> PhaseOutcome:
        candidates = _extract_candidates(result.tool_results)
        by_id = {candidate.author_id: candidate for candidate in candidates}
        try:
            decision = parse_json_object(result.final_text)
        except (ValueError, TypeError):
            decision = {}

        action = decision.get("action")
        if action == "select":
            author_id = decision.get("author_id")
            if isinstance(author_id, str) and author_id in by_id:
                candidate = by_id[author_id]
                if candidate.match.confidence == Confidence.HIGH:
                    high = [
                        item
                        for item in candidates
                        if item.match.confidence == Confidence.HIGH
                    ]
                    if len(high) == 1:
                        return _select(ctx, candidate)
                    # A model-chosen high candidate is still not unique.  Do
                    # not select one of several plausible identities without a
                    # human decision.
                    return PhaseOutcome.pause(
                        candidates,
                        "候选不唯一，存在多个 high confidence 候选，需要人工消歧",
                    )
                # A low/medium confidence candidate must not be selected just
                # because the model named it; fall through to the deterministic
                # fallback, which will pause when no strong signal exists.
        if action == "disambiguate":
            if candidates:
                reason = decision.get("reason")
                return PhaseOutcome.pause(
                    candidates,
                    str(reason) if reason else "候选不唯一，需要人工消歧",
                )
            return PhaseOutcome.fail(
                NotFound("search_scholars returned no candidates", details={"scholar": ctx.request.scholar.name})
            )

        return self._fallback(ctx, candidates)

    def _fallback(self, ctx: PhaseContext, candidates: list[ScholarCandidate]) -> PhaseOutcome:
        if not candidates:
            return PhaseOutcome.fail(
                NotFound("search_scholars returned no candidates", details={"scholar": ctx.request.scholar.name})
            )
        if len(candidates) == 1:
            candidate = candidates[0]
            if candidate.match.confidence == Confidence.HIGH:
                return _select(ctx, candidate)
            return PhaseOutcome.pause(
                candidates,
                "唯一候选不是 high confidence，需要人工确认",
            )
        high = [c for c in candidates if c.match.confidence == Confidence.HIGH]
        if len(high) == 1:
            return _select(ctx, high[0])
        if len(high) > 1:
            return PhaseOutcome.pause(
                candidates,
                "候选不唯一，存在多个 high confidence 候选，需要人工消歧",
            )
        return PhaseOutcome.pause(candidates, "候选不唯一且没有强信号，需要人工消歧")


def _canonical_paper_id(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    text = value.strip()
    match = re.match(r"^(arxiv:.+?)v\d+$", text)
    if match:
        return match.group(1)
    return text


def _work_paper_id(work: dict[str, Any]) -> str:
    paper_id = _canonical_paper_id(work.get("paper_id"))
    if paper_id:
        return paper_id
    for version in work.get("versions") or []:
        if isinstance(version, dict):
            paper_id = _canonical_paper_id(version.get("paper_id"))
            if paper_id:
                return paper_id
    return ""


def _work_year(work: dict[str, Any]) -> int | None:
    year = work.get("year")
    if isinstance(year, int):
        return year
    try:
        return int(year)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _candidate_citing(candidate: dict[str, Any]) -> dict[str, Any]:
    citing = candidate.get("citing_paper")
    return citing if isinstance(citing, dict) else {}


def _candidate_paper_id(candidate: dict[str, Any]) -> str:
    citing = _candidate_citing(candidate)
    value = candidate.get("paper_id") or citing.get("paper_id")
    return _canonical_paper_id(value)


def _normalize_candidate(candidate: dict[str, Any]) -> dict[str, Any]:
    """Add the flat fields required by the citations.json contract."""

    candidate = dict(candidate)
    citing = _candidate_citing(candidate)
    contexts = candidate.get("contexts")
    if not isinstance(contexts, list):
        contexts = []

    candidate["paper_id"] = _canonical_paper_id(
        candidate.get("paper_id") or citing.get("paper_id")
    )
    if not candidate.get("title"):
        candidate["title"] = citing.get("title") or ""
    if candidate.get("year") is None:
        candidate["year"] = citing.get("year")
    if candidate.get("venue") in (None, ""):
        candidate["venue"] = citing.get("venue")
    candidate["is_influential"] = bool(candidate.get("is_influential"))
    intents = candidate.get("intents")
    candidate["intents"] = list(intents) if isinstance(intents, list) else []
    if not isinstance(candidate.get("has_abstract"), bool):
        candidate["has_abstract"] = bool(
            citing.get("abstract") or citing.get("abstract_sha256")
        )
    if not isinstance(candidate.get("contexts_count"), int):
        candidate["contexts_count"] = len(contexts)
    if not isinstance(candidate.get("fulltext_checked"), bool):
        candidate["fulltext_checked"] = False
    if not isinstance(candidate.get("evidence_ids"), list):
        candidate["evidence_ids"] = []
    return candidate


def _refresh_work_fulltext(work: dict[str, Any]) -> None:
    candidates = work.get("candidates")
    if not isinstance(candidates, list):
        candidates = []
    work["fulltext_checked"] = sum(
        1
        for candidate in candidates
        if isinstance(candidate, dict) and candidate.get("fulltext_checked")
    )


def _backfill_evidence_links(ctx: PhaseContext) -> None:
    """Write candidate ``evidence_ids`` and work-level ``unknown`` counts."""

    path = ctx.store.root / "evidence.json"
    if not path.exists():
        return
    try:
        document = ctx.store.read_document("evidence.json")
    except CiteAgentError:
        return
    evidence = document.get("evidence") if isinstance(document, dict) else None
    if not isinstance(evidence, list):
        return

    links: dict[tuple[str, str], set[str]] = {}
    unknown: dict[str, int] = {}
    for item in evidence:
        if not isinstance(item, dict):
            continue
        target = _canonical_paper_id(item.get("target_paper_id"))
        citing = _canonical_paper_id(item.get("citing_paper_id"))
        target_block = item.get("target")
        if not target and isinstance(target_block, dict):
            target = _canonical_paper_id(target_block.get("paper_id"))
        citing_block = item.get("citing")
        if not citing and isinstance(citing_block, dict):
            citing = _canonical_paper_id(citing_block.get("paper_id"))
        evidence_id = item.get("evidence_id")
        if target and citing and isinstance(evidence_id, str) and evidence_id:
            links.setdefault((target, citing), set()).add(evidence_id)
        relations = item.get("relations")
        if target and isinstance(relations, list):
            values = [getattr(relation, "value", relation) for relation in relations]
            if any(str(value) == "unknown" for value in values):
                unknown[target] = unknown.get(target, 0) + 1

    works = ctx.citations.get("works")
    if not isinstance(works, list):
        return
    for work in works:
        if not isinstance(work, dict):
            continue
        target = _canonical_paper_id(work.get("target_paper_id"))
        candidates = work.get("candidates")
        if isinstance(candidates, list):
            for candidate in candidates:
                if not isinstance(candidate, dict):
                    continue
                citing = _candidate_paper_id(candidate)
                candidate["evidence_ids"] = sorted(
                    links.get((target, citing), set())
                )
        work["unknown"] = unknown.get(target, 0)


class SelectingWorksPhase:
    phase = Phase.SELECTING_WORKS
    allowed_tools: set[str] = set()

    async def run(self, ctx: PhaseContext) -> PhaseOutcome:
        selected = ctx.selected_scholar or ctx.status.selected_scholar
        if selected is None:
            return PhaseOutcome.fail(NotFound("no scholar has been selected"))
        scope = ctx.request.scope
        args = {
            "author_id": selected.author_id,
            "year_from": scope.year_from,
            "year_to": scope.year_to,
            "sort": "cited_by_count",
            "order": "desc",
            "limit": 100,
        }
        try:
            payload = await _call_tool(ctx, "list_author_works", args)
        except CiteAgentError as exc:
            return PhaseOutcome.fail(exc)
        error = _payload_error(payload)
        if error:
            return PhaseOutcome.fail(UpstreamError(error, details={"tool": "list_author_works"}))
        data = _data(payload)
        raw_works = data.get("works")
        if not isinstance(raw_works, list):
            raw_works = []

        filtered: list[tuple[int, int | None, str, dict[str, Any]]] = []
        for work in raw_works:
            if not isinstance(work, dict):
                continue
            year = _work_year(work)
            if year is not None and not (scope.year_from <= year <= scope.year_to):
                continue
            paper_id = _work_paper_id(work)
            if not paper_id:
                continue
            try:
                citation_count = int(work.get("citation_count") or 0)
            except (TypeError, ValueError):
                citation_count = 0
            filtered.append((citation_count, year, paper_id, work))

        filtered.sort(key=lambda item: (-item[0], -(item[1] or 0), item[2]))
        deduped: list[tuple[int, int | None, str, dict[str, Any]]] = []
        seen: set[str] = set()
        for item in filtered:
            if item[2] in seen:
                continue
            seen.add(item[2])
            deduped.append(item)
        chosen = deduped[: scope.max_works]

        works = []
        for citation_count, year, paper_id, work in chosen:
            works.append(
                {
                    "target_paper_id": paper_id,
                    "target_title": work.get("title") or "",
                    "year": year,
                    "venue": work.get("venue"),
                    "citation_count": citation_count,
                    "total": 0,
                    "scanned": 0,
                    "returned": 0,
                    "deduped": 0,
                    "contexts_available": _s2_enabled(ctx),
                    "fulltext_checked": 0,
                    "unknown": 0,
                    "candidates": [],
                }
            )

        ctx.citations = {
            "schema_version": "1.0",
            "session_id": ctx.store.session_id,
            "updated_at": utc_now(),
            "author_id": selected.author_id,
            "provider_mode": _provider_mode(ctx),
            "s2_enabled": _s2_enabled(ctx),
            "works": works,
            "coverage": {
                "works_total": len(works),
                "works_done": 0,
                "citations_scanned": 0,
                "citations_returned": 0,
                "fulltexts_done": 0,
                "fulltexts_total": 0,
                "evidence_verified": 0,
                "evidence_needs_review": 0,
                "unknown": 0,
            },
        }
        ctx.status.progress.works_total = len(works)
        ctx.status.progress.works_done = 0
        ctx.write_citations()
        ctx.save_status()
        return PhaseOutcome.advance(
            Phase.COLLECTING_CITATIONS,
            f"selected {len(works)} works",
        )


class CollectingCitationsPhase:
    phase = Phase.COLLECTING_CITATIONS
    allowed_tools: set[str] = set()

    async def run(self, ctx: PhaseContext) -> PhaseOutcome:
        works = ctx.citations.get("works")
        if not isinstance(works, list):
            works = []
            ctx.citations["works"] = works
        if not works:
            return PhaseOutcome.advance(Phase.TRIAGING_CITATIONS, "no works to collect")

        limit = ctx.request.scope.max_citations_per_work
        scan_limit = min(4 * limit, 200)
        any_success = False
        last_error: CiteAgentError | None = None

        for index, work in enumerate(works):
            if not isinstance(work, dict):
                continue
            paper_id = work.get("target_paper_id")
            if not paper_id:
                continue
            ctx.status.progress.current_work.paper_id = str(paper_id)
            args = {
                "paper_id": paper_id,
                "limit": limit,
                "scan_limit": scan_limit,
                "include_contexts": True,
                "include_intents": True,
                "include_abstract": True,
                "include_tldr": True,
                "sort": _citation_sort(ctx),
            }
            try:
                payload = await _call_tool(ctx, "list_citations", args)
            except BudgetExhausted:
                raise
            except CiteAgentError as exc:
                last_error = exc
                self._warn(ctx, "list_citations", paper_id, exc.message)
                work["error"] = exc.message
                ctx.status.progress.works_done = index + 1
                ctx.write_citations()
                ctx.save_status()
                continue
            except Exception as exc:  # noqa: BLE001 - one bad work must not abort all
                last_error = UpstreamError(f"list_citations failed: {exc}")
                self._warn(ctx, "list_citations", paper_id, str(exc))
                work["error"] = str(exc)
                ctx.status.progress.works_done = index + 1
                ctx.write_citations()
                ctx.save_status()
                continue

            error = _payload_error(payload)
            if error:
                last_error = UpstreamError(error, details={"tool": "list_citations"})
                self._warn(ctx, "list_citations", paper_id, error)
                work["error"] = error
                ctx.status.progress.works_done = index + 1
                ctx.write_citations()
                ctx.save_status()
                continue

            data = _data(payload)
            candidates = data.get("citations")
            if not isinstance(candidates, list):
                candidates = []
            work["total"] = _as_int(data.get("total"))
            work["scanned"] = _as_int(data.get("scanned"))
            work["returned"] = _as_int(data.get("returned"))
            work["deduped"] = _as_int(data.get("deduped"))
            contexts_available = data.get("contexts_available")
            work["contexts_available"] = bool(contexts_available) if contexts_available is not None else True
            work["candidates"] = [
                _normalize_candidate(candidate)
                for candidate in candidates
                if isinstance(candidate, dict)
            ]
            work["collected"] = True
            work.pop("error", None)
            any_success = True

            ctx.status.progress.citations_scanned += work["scanned"]
            ctx.status.progress.citations_returned += work["returned"]
            ctx.status.progress.current_work.citations_done = work["returned"]
            ctx.status.progress.current_work.citations_total = work["total"]
            ctx.status.progress.works_done = index + 1
            self._update_coverage(ctx)
            ctx.write_citations()
            ctx.save_status()

        ctx.status.progress.current_work.paper_id = None
        if works and not any_success:
            if last_error is not None:
                return PhaseOutcome.fail(last_error)
            return PhaseOutcome.fail(UpstreamError("all list_citations calls failed"))
        ctx.save_status()
        return PhaseOutcome.advance(Phase.TRIAGING_CITATIONS, "citations collected")

    def _warn(self, ctx: PhaseContext, tool: str, paper_id: Any, message: str) -> None:
        ctx.store.append_event(
            {
                "type": "warning",
                "code": "TOOL_CALL_FAILED",
                "tool": tool,
                "paper_id": paper_id,
                "message": message,
            }
        )

    def _update_coverage(self, ctx: PhaseContext) -> None:
        coverage = ctx.citations.setdefault("coverage", {})
        works = ctx.citations.get("works") or []
        coverage["works_total"] = len(works)
        coverage["works_done"] = sum(
            1 for w in works if isinstance(w, dict) and w.get("collected") and w.get("error") is None
        )
        coverage["citations_scanned"] = sum(_as_int(w.get("scanned")) for w in works if isinstance(w, dict))
        coverage["citations_returned"] = sum(_as_int(w.get("returned")) for w in works if isinstance(w, dict))
        ctx.citations["updated_at"] = utc_now()


def _as_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _recency_score(year: int | None) -> float:
    if year is None:
        return 0.0
    return max(0.0, min(1.0, (year - 2015) / 11.0))


POSITIVE_CONTEXT_WORDS = (
    "adopt",
    "use",
    "extend",
    "improve",
    "based on",
    "follow",
    "build on",
)
POSITIVE_TEXT_WORDS = (
    "method",
    "approach",
    "use",
    "extend",
    "improve",
    "adopt",
    "based on",
)


def _triage_score(candidate: dict[str, Any]) -> float:
    score = 0.0
    if candidate.get("is_influential"):
        score += 5.0
    intents = [str(item).lower() for item in candidate.get("intents") or []]
    if any(item in {"methodology", "result"} for item in intents):
        score += 3.0
    context_text = " ".join(str(item) for item in candidate.get("contexts") or []).lower()
    if any(word in context_text for word in POSITIVE_CONTEXT_WORDS):
        score += 2.0
    citing = candidate.get("citing_paper") if isinstance(candidate.get("citing_paper"), dict) else {}
    abstract_text = f"{citing.get('abstract') or ''} {citing.get('tldr') or ''}".lower()
    if any(word in abstract_text for word in POSITIVE_TEXT_WORDS):
        score += 1.0
    year = citing.get("year")
    if not isinstance(year, int):
        try:
            year = int(year)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            year = None
    score += 0.5 * _recency_score(year)
    return round(score, 4)


def _candidate_sort_key(candidate: dict[str, Any]) -> tuple[float, int, str]:
    score = _triage_score(candidate)
    citing = candidate.get("citing_paper") if isinstance(candidate.get("citing_paper"), dict) else {}
    year = citing.get("year")
    try:
        year_int = int(year) if year is not None else 0
    except (TypeError, ValueError):
        year_int = 0
    paper_id = str(citing.get("paper_id") or "")
    return (-score, -year_int, paper_id)


class TriagingCitationsPhase:
    phase = Phase.TRIAGING_CITATIONS
    allowed_tools: set[str] = set()

    async def run(self, ctx: PhaseContext) -> PhaseOutcome:
        works = ctx.citations.get("works")
        if not isinstance(works, list):
            works = []
        top_k = ctx.request.scope.triage_top_k
        for work in works:
            if not isinstance(work, dict):
                continue
            candidates = [c for c in work.get("candidates") or [] if isinstance(c, dict)]
            candidates.sort(key=_candidate_sort_key)
            for index, candidate in enumerate(candidates):
                candidate["triage_score"] = _triage_score(candidate)
                candidate["selected"] = index < top_k
            work["candidates"] = candidates
        ctx.citations["updated_at"] = utc_now()
        ctx.write_citations()
        ctx.save_status()
        return PhaseOutcome.advance(Phase.ENRICHING_IMPACT, "citations triaged")


IMPACT_RULES_VERSION = "impact-v1"


def _impact_config(ctx: PhaseContext) -> Any:
    return getattr(ctx.config, "impact", None)


def _percentile_value(value: Any) -> int | None:
    if isinstance(value, dict):
        for key in ("max", "min"):
            try:
                parsed = int(value.get(key))
            except (TypeError, ValueError):
                continue
            return parsed
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _metric_value(author: dict[str, Any], key: str) -> int | None:
    value = author.get(key)
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _impact_signals(
    authors: list[dict[str, Any]],
    paper_cited_by_count: int | None,
    impact: Any,
) -> tuple[list[str], bool | None]:
    if impact is None:
        return [], None
    h_threshold = getattr(impact, "author_h_index", None)
    cited_threshold = getattr(impact, "author_cited_by_count", None)
    paper_threshold = getattr(impact, "paper_cited_by_count", None)
    if all(value is None for value in (h_threshold, cited_threshold, paper_threshold)):
        return [], None
    signals: list[str] = []
    if h_threshold is not None:
        if any(
            value is not None and value >= int(h_threshold)
            for value in (_metric_value(author, "h_index") for author in authors)
        ):
            signals.append(f"author_h_index>={int(h_threshold)}")
    if cited_threshold is not None:
        if any(
            value is not None and value >= int(cited_threshold)
            for value in (
                _metric_value(author, "cited_by_count") for author in authors
            )
        ):
            signals.append(f"author_cited_by_count>={int(cited_threshold)}")
    if paper_threshold is not None and paper_cited_by_count is not None:
        if paper_cited_by_count >= int(paper_threshold):
            signals.append(f"paper_cited_by_count>={int(paper_threshold)}")
    return signals, bool(signals)


def _build_importance(
    ctx: PhaseContext,
    candidate: dict[str, Any],
    metrics_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    citing = _candidate_citing(candidate)
    raw_authors = citing.get("authors")
    if not isinstance(raw_authors, list):
        raw_authors = []
    authors: list[dict[str, Any]] = []
    for raw in raw_authors:
        if not isinstance(raw, dict):
            continue
        author_id = raw.get("author_id")
        metrics = metrics_by_id.get(str(author_id)) if author_id else None
        affiliations = []
        if isinstance(metrics, dict):
            for item in metrics.get("affiliations") or []:
                if item and item not in affiliations:
                    affiliations.append(str(item))
        if not affiliations:
            for item in raw.get("institutions") or []:
                if item and item not in affiliations:
                    affiliations.append(str(item))
        authors.append(
            {
                "name": raw.get("name") or (metrics or {}).get("name") or "",
                "author_id": author_id,
                "h_index": _metric_value(metrics or {}, "h_index"),
                "cited_by_count": _metric_value(metrics or {}, "cited_by_count"),
                "works_count": _metric_value(metrics or {}, "works_count"),
                "affiliations": affiliations,
                "author_position": raw.get("author_position"),
                "is_corresponding": raw.get("is_corresponding"),
            }
        )

    paper_cited = _metric_value(citing, "citation_count")
    paper_percentile = _percentile_value(citing.get("cited_by_percentile_year"))
    signals, high_impact = _impact_signals(authors, paper_cited, _impact_config(ctx))
    metric_sources = {
        source
        for metrics in metrics_by_id.values()
        for source in (metrics.get("sources") or [])
        if source
    }
    if "openalex" in metric_sources or str(citing.get("source") or "") == "openalex":
        source = "openalex"
    elif metric_sources:
        source = "+".join(sorted(metric_sources))
    else:
        source = "unknown"
    importance = {
        "authors": authors,
        "paper": {
            "cited_by_count": paper_cited,
            "cited_by_percentile_year": paper_percentile,
        },
        "signals": signals,
        "rules_version": IMPACT_RULES_VERSION,
        "source": source,
    }
    if high_impact is not None:
        importance["is_high_impact_proxy"] = high_impact
    return importance


class EnrichingImpactPhase:
    phase = Phase.ENRICHING_IMPACT
    allowed_tools: set[str] = set()

    async def run(self, ctx: PhaseContext) -> PhaseOutcome:
        works = ctx.citations.get("works")
        if not isinstance(works, list):
            works = []
        selected: list[dict[str, Any]] = []
        author_ids: list[str] = []
        for work in works:
            if not isinstance(work, dict):
                continue
            for candidate in work.get("candidates") or []:
                if not isinstance(candidate, dict) or not candidate.get("selected"):
                    continue
                selected.append(candidate)
                citing = _candidate_citing(candidate)
                raw_authors = citing.get("authors")
                if not isinstance(raw_authors, list):
                    continue
                for author in raw_authors:
                    if not isinstance(author, dict):
                        continue
                    author_id = author.get("author_id")
                    if isinstance(author_id, str) and author_id and author_id not in author_ids:
                        author_ids.append(author_id)

        metrics_by_id: dict[str, dict[str, Any]] = {}
        for start in range(0, len(author_ids), 50):
            chunk = author_ids[start : start + 50]
            try:
                payload = await _call_tool(
                    ctx, "get_authors", {"author_ids": chunk}
                )
            except BudgetExhausted:
                raise
            except CiteAgentError as exc:
                self._warn(ctx, exc.message)
                continue
            except Exception as exc:  # noqa: BLE001 - impact is best-effort
                self._warn(ctx, str(exc))
                continue
            error = _payload_error(payload)
            if error:
                self._warn(ctx, error)
                continue
            data = _data(payload)
            for author in data.get("authors") or []:
                if isinstance(author, dict) and author.get("author_id"):
                    metrics_by_id[str(author["author_id"])] = dict(author)

        for candidate in selected:
            candidate["importance"] = _build_importance(ctx, candidate, metrics_by_id)

        coverage = ctx.citations.setdefault("coverage", {})
        coverage["impact_enriched"] = len(selected)
        ctx.citations["updated_at"] = utc_now()
        ctx.write_citations()
        ctx.save_status()
        return PhaseOutcome.advance(Phase.FETCHING_FULLTEXT, "impact enriched")

    def _warn(self, ctx: PhaseContext, message: str) -> None:
        ctx.store.append_event(
            {
                "type": "warning",
                "code": "IMPACT_ENRICH_FAILED",
                "message": message,
            }
        )


class FetchingFulltextPhase:
    phase = Phase.FETCHING_FULLTEXT
    allowed_tools: set[str] = set()

    async def run(self, ctx: PhaseContext) -> PhaseOutcome:
        works = ctx.citations.get("works")
        if not isinstance(works, list):
            works = []
        max_fulltexts = ctx.request.scope.max_fulltexts
        selected: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for work in works:
            if not isinstance(work, dict):
                continue
            for candidate in work.get("candidates") or []:
                if isinstance(candidate, dict) and candidate.get("selected"):
                    selected.append((work, candidate))

        ctx.status.progress.fulltexts_total = min(len(selected), max_fulltexts)
        ctx.status.progress.fulltexts_done = 0
        coverage = ctx.citations.setdefault("coverage", {})
        coverage["fulltexts_total"] = min(len(selected), max_fulltexts)
        coverage["fulltexts_done"] = 0
        done = 0
        for work, candidate in selected:
            if done >= max_fulltexts:
                break
            citing = _candidate_citing(candidate)
            paper_id = _candidate_paper_id(candidate) or citing.get("paper_id")
            if not paper_id:
                candidate["fulltext_checked"] = False
                candidate["fulltext_error"] = "citing paper has no paper_id"
                _refresh_work_fulltext(work)
                done += 1
                ctx.status.progress.fulltexts_done = done
                coverage["fulltexts_done"] = done
                continue
            contexts = candidate.get("contexts")
            if not isinstance(contexts, list):
                contexts = []
            query = str(contexts[0])[:200] if contexts else ""
            args = {"paper_id": paper_id, "query": query, "max_chars": 4000}
            try:
                payload = await _call_tool(ctx, "get_fulltext", args)
            except BudgetExhausted:
                raise
            except CiteAgentError as exc:
                candidate["fulltext_checked"] = False
                candidate["fulltext_error"] = exc.message
                self._warn(ctx, paper_id, exc.message)
                _refresh_work_fulltext(work)
                done += 1
                ctx.status.progress.fulltexts_done = done
                coverage["fulltexts_done"] = done
                ctx.write_citations()
                ctx.save_status()
                continue
            except Exception as exc:  # noqa: BLE001 - keep going on a single paper
                candidate["fulltext_checked"] = False
                candidate["fulltext_error"] = str(exc)
                self._warn(ctx, paper_id, str(exc))
                _refresh_work_fulltext(work)
                done += 1
                ctx.status.progress.fulltexts_done = done
                coverage["fulltexts_done"] = done
                ctx.write_citations()
                ctx.save_status()
                continue

            error = _payload_error(payload)
            if error:
                candidate["fulltext_checked"] = False
                candidate["fulltext_error"] = error
                self._warn(ctx, paper_id, error)
            else:
                data = _data(payload)
                candidate["fulltext_checked"] = True
                candidate["fulltext_version"] = data.get("version") or data.get("selected_version")
                candidate["text_sha256"] = data.get("text_sha256")
                candidate["pdf_sha256"] = data.get("pdf_sha256")
                candidate["parser"] = data.get("parser")
                candidate["parser_version"] = data.get("parser_version")
                candidate["source"] = data.get("source")
                candidate.pop("fulltext_error", None)
            _refresh_work_fulltext(work)
            done += 1
            ctx.status.progress.fulltexts_done = done
            coverage["fulltexts_done"] = done
            ctx.write_citations()
            ctx.save_status()

        for work in works:
            if isinstance(work, dict):
                _refresh_work_fulltext(work)
        ctx.write_citations()
        ctx.save_status()
        return PhaseOutcome.advance(Phase.RECORDING_EVIDENCE, "fulltexts fetched")

    def _warn(self, ctx: PhaseContext, paper_id: Any, message: str) -> None:
        ctx.store.append_event(
            {
                "type": "warning",
                "code": "FULLTEXT_FAILED",
                "paper_id": paper_id,
                "message": message,
            }
        )


def _selected_candidate_summary(ctx: PhaseContext) -> list[dict[str, Any]]:
    summary: list[dict[str, Any]] = []
    works = ctx.citations.get("works") or []
    for work in works:
        if not isinstance(work, dict):
            continue
        for candidate in work.get("candidates") or []:
            if not isinstance(candidate, dict) or not candidate.get("selected"):
                continue
            citing = candidate.get("citing_paper") if isinstance(candidate.get("citing_paper"), dict) else {}
            summary.append(
                {
                    "target_paper_id": work.get("target_paper_id"),
                    "target_title": work.get("target_title"),
                    "citing_paper_id": citing.get("paper_id"),
                    "citing_title": citing.get("title"),
                    "year": citing.get("year"),
                    "venue": citing.get("venue"),
                    "contexts": candidate.get("contexts") or [],
                    "intents": candidate.get("intents") or [],
                    "is_influential": bool(candidate.get("is_influential")),
                    "citing_authors": citing.get("authors") or [],
                    "importance": candidate.get("importance"),
                    "triage_score": candidate.get("triage_score"),
                    "fulltext_checked": bool(candidate.get("fulltext_checked")),
                    "text_sha256": candidate.get("text_sha256"),
                    "abstract_sha256": citing.get("abstract_sha256"),
                    "record_sha256": citing.get("record_sha256"),
                    "abstract": (citing.get("abstract") or "")[:1200],
                    "tldr": citing.get("tldr"),
                }
            )
    return summary


class RecordingEvidencePhase:
    phase = Phase.RECORDING_EVIDENCE
    allowed_tools = {
        "search_within_paper",
        "get_fulltext",
        "record_evidence",
        "list_evidence",
        "get_evidence",
    }

    def __init__(self) -> None:
        self.system_prompt = (
            "你正在为引用调研报告记录可回查的证据。规则：\n"
            "1. 每条 claim 对应一条证据，证据必须能回到工具返回的原文；\n"
            "2. quote 必须逐字来自工具返回，不得改写；\n"
            "3. metadata_only 证据只能使用 relations=['unknown']、needs_review=true、"
            "quote 必须为空字符串，source_sha256 必须等于该 citing 论文的 record_sha256；\n"
            "4. abstract 证据的 quote 必须逐字来自摘要，source_sha256 必须等于 "
            "abstract_sha256；\n"
            "5. fulltext 证据的 quote 必须逐字来自 get_fulltext / search_within_paper "
            "返回的文本，source_sha256 必须等于 text_sha256；\n"
            "6. 先调用 search_within_paper 或 get_fulltext 定位原文，再调用 "
            "record_evidence；\n"
            "7. 全文确实不可得时，直接使用 metadata_only + unknown + 空 quote 记录，"
            "不要反复重试同一个错误；\n"
            "8. 不要编造 paper_id、hash 或引文；\n"
            "9. 候选带有 importance 时，author_assessment 必须原样传入该对象；"
            "不得声称诺贝尔奖、图灵奖、院士或 Fellow，只能使用 OpenAlex 指标代理；\n"
            "10. 完成必要证据后停止调用工具并输出简短总结。"
        )

    async def run(self, ctx: PhaseContext) -> PhaseOutcome:
        summary = _selected_candidate_summary(ctx)
        user_prompt = (
            f"session_id: {ctx.store.session_id}\n"
            "以下是 triage 后进入核查的候选（target 表示被调研的代表作，citing 表示引用它的论文）：\n"
            + json_dumps(summary, pretty=True)
            + "\n\n每条候选已给出 record_sha256 / abstract_sha256 / text_sha256；"
            "请按 verification 选择对应 hash。\n"
            "请为关键引用关系记录证据。"
        )
        loop = ToolLoop(
            llm=ctx.llm,
            mcp=ctx.mcp,
            store=ctx.store,
            budget=ctx.budget,
            config=ctx.config,
        )
        await loop.run(
            system_prompt=self.system_prompt,
            user_prompt=user_prompt,
            allowed_tools=self.allowed_tools,
        )
        self._backfill_author_assessment(ctx)
        self._update_evidence_count(ctx)
        ctx.write_citations()
        ctx.save_status()
        return PhaseOutcome.advance(Phase.WRITING_REPORT, "evidence recorded")

    def _backfill_author_assessment(self, ctx: PhaseContext) -> None:
        """Attach the deterministic impact structure when the model omitted it."""

        lookup: dict[tuple[str, str], dict[str, Any]] = {}
        for work in ctx.citations.get("works") or []:
            if not isinstance(work, dict):
                continue
            target = _canonical_paper_id(work.get("target_paper_id"))
            for candidate in work.get("candidates") or []:
                if not isinstance(candidate, dict):
                    continue
                importance = candidate.get("importance")
                if not target or not isinstance(importance, dict):
                    continue
                citing = _candidate_paper_id(candidate)
                if citing:
                    lookup[(target, citing)] = importance
        if not lookup:
            return
        path = ctx.store.root / "evidence.json"
        if not path.exists():
            return
        try:
            document = ctx.store.read_document("evidence.json")
        except CiteAgentError:
            return
        evidence = document.get("evidence") if isinstance(document, dict) else None
        if not isinstance(evidence, list):
            return
        changed = False
        for item in evidence:
            if not isinstance(item, dict) or item.get("author_assessment"):
                continue
            target = _canonical_paper_id(
                _first(
                    item.get("target_paper_id"),
                    _get_nested(item, "target", "paper_id"),
                )
            )
            citing = _canonical_paper_id(
                _first(
                    item.get("citing_paper_id"),
                    _get_nested(item, "citing", "paper_id"),
                )
            )
            importance = lookup.get((target, citing))
            if importance is not None:
                item["author_assessment"] = importance
                changed = True
        if changed:
            ctx.store.write_document("evidence.json", document)

    def _update_evidence_count(self, ctx: PhaseContext) -> None:
        _backfill_evidence_links(ctx)
        path = ctx.store.root / "evidence.json"
        if not path.exists():
            return
        try:
            document = ctx.store.read_document("evidence.json")
        except CiteAgentError:
            return
        evidence = document.get("evidence") if isinstance(document, dict) else None
        if isinstance(evidence, list):
            ctx.status.progress.evidence_count = len(evidence)


class WritingReportPhase:
    phase = Phase.WRITING_REPORT
    allowed_tools = {"write_report", "read_report", "edit_report"}

    def __init__(self) -> None:
        self.system_prompt = (
            "你是一名学术综述写作者。请使用 write_report 写入报告，并用 read_report / "
            "edit_report 自查与修改。报告中的每个实质性结论都要带 [E####] 引用，"
            "引用必须来自当前 session 的 evidence.json；不要编造引用。"
            "报告章节结构必须为：\n"
            "1 调研范围与方法\n"
            "2 学者消歧与代表作\n"
            "3 逐篇被引分析（每篇代表作使用 3.x.1 检索覆盖、3.x.2 实质性正向、"
            "3.x.3 背景/局限/数据复用、3.x.4 未核查/限制）\n"
            "4 高影响力引用者观察（可整节省略；若填写，只能基于 evidence.author_assessment "
            "的 OpenAlex h-index/总引用/论文被引指标，并带 [E####]；禁止声称诺贝尔奖、"
            "图灵奖、院士或 Fellow）\n"
            "5 覆盖统计与限制\n"
            "6 证据表\n"
            "第 7 节人工分析不要生成。"
        )

    async def run(self, ctx: PhaseContext) -> PhaseOutcome:
        evidence_summary: Any = []
        path = ctx.store.root / "evidence.json"
        if path.exists():
            try:
                document = ctx.store.read_document("evidence.json")
                if isinstance(document, dict):
                    evidence_summary = document.get("evidence") or []
            except CiteAgentError:
                evidence_summary = []
        works = ctx.citations.get("works") or []
        work_summary = [
            {
                "target_paper_id": work.get("target_paper_id"),
                "target_title": work.get("target_title"),
                "total": work.get("total"),
                "scanned": work.get("scanned"),
                "returned": work.get("returned"),
            }
            for work in works
            if isinstance(work, dict)
        ]
        user_prompt = (
            f"session_id: {ctx.store.session_id}\n"
            "数据源模式：\n"
            + json_dumps(
                {
                    "provider_mode": _provider_mode(ctx),
                    "s2_enabled": _s2_enabled(ctx),
                    "citation_sort": _citation_sort(ctx),
                    "s2_contexts_available": _s2_enabled(ctx),
                    "openalex_only": not _s2_enabled(ctx),
                },
                pretty=True,
            )
            + "\n第 1 节和第 5 节必须明确写出 provider_mode 与 s2_enabled；"
            "当 s2_enabled=false 时写明“OpenAlex-only”，不得声称拥有 S2 contexts 或 intents。\n"
            "代表作与覆盖统计：\n"
            + json_dumps(work_summary, pretty=True)
            + "\n\n可用证据：\n"
            + json_dumps(evidence_summary, pretty=True)
            + "\n\n请写入包含第 1-6 节的 report.md，第 7 节不要写。"
        )
        loop = ToolLoop(
            llm=ctx.llm,
            mcp=ctx.mcp,
            store=ctx.store,
            budget=ctx.budget,
            config=ctx.config,
        )
        await loop.run(
            system_prompt=self.system_prompt,
            user_prompt=user_prompt,
            allowed_tools=self.allowed_tools,
        )
        return PhaseOutcome.advance(Phase.FINALIZING, "report written")


def _get_nested(value: Any, *keys: str) -> Any:
    current = value
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _first(*values: Any) -> Any:
    for value in values:
        if value not in (None, ""):
            return value
    return None


def _locator_value(evidence: dict[str, Any], key: str) -> Any:
    locator = evidence.get("locator")
    if isinstance(locator, dict):
        return locator.get(key)
    return None


def _evidence_row(evidence: dict[str, Any]) -> list[Any]:
    source = evidence.get("source") if isinstance(evidence.get("source"), dict) else {}
    author = evidence.get("author_assessment") if isinstance(evidence.get("author_assessment"), dict) else {}
    citing = evidence.get("citing")
    if not isinstance(citing, dict):
        citing = evidence.get("citing_paper") if isinstance(evidence.get("citing_paper"), dict) else {}
    target = evidence.get("target")
    if not isinstance(target, dict):
        target = evidence.get("target_paper") if isinstance(evidence.get("target_paper"), dict) else {}
    relations = evidence.get("relations")
    if isinstance(relations, list):
        relations = ";".join(str(item) for item in relations)
    author_signals = author.get("signals")
    if isinstance(author_signals, list):
        author_signals = ";".join(str(item) for item in author_signals)
    author_items = author.get("authors")
    primary_author: dict[str, Any] = {}
    if isinstance(author_items, list):
        candidates = [item for item in author_items if isinstance(item, dict)]
        if candidates:
            primary_author = max(
                candidates,
                key=lambda item: (
                    _metric_value(item, "h_index") or -1,
                    _metric_value(item, "cited_by_count") or -1,
                ),
            )
    paper = author.get("paper") if isinstance(author.get("paper"), dict) else {}
    verification = str(evidence.get("verification") or "").lower()
    source_sha256 = _first(
        evidence.get("source_sha256"), source.get("source_sha256")
    )
    if source_sha256 is None:
        # The evidence ledger stores the per-verification hash on the source
        # object; the CSV contract calls it source_sha256.
        source_sha256 = _first(
            source.get("text_sha256") if verification == "fulltext" else None,
            source.get("abstract_sha256") if verification == "abstract" else None,
            source.get("record_sha256") if verification == "metadata_only" else None,
        )
    values = {
        "evidence_id": evidence.get("evidence_id"),
        "target_paper_id": _first(evidence.get("target_paper_id"), target.get("paper_id")),
        "target_title": _first(evidence.get("target_title"), target.get("title")),
        "citing_paper_id": _first(evidence.get("citing_paper_id"), citing.get("paper_id")),
        "citing_title": _first(evidence.get("citing_title"), citing.get("title")),
        "year": _first(evidence.get("year"), citing.get("year")),
        "venue": _first(evidence.get("venue"), citing.get("venue")),
        "relations": relations,
        "claim_zh": evidence.get("claim_zh"),
        "quote": evidence.get("quote"),
        "page": _locator_value(evidence, "page"),
        "section": _locator_value(evidence, "section"),
        "verification": evidence.get("verification"),
        "status": evidence.get("status"),
        "source_url": _first(evidence.get("source_url"), source.get("url")),
        "source_version": _first(evidence.get("source_version"), source.get("version")),
        "pdf_sha256": _first(evidence.get("pdf_sha256"), source.get("pdf_sha256")),
        "text_sha256": _first(evidence.get("text_sha256"), source.get("text_sha256")),
        "source_sha256": source_sha256,
        "parser": _first(evidence.get("parser"), source.get("parser")),
        "parser_version": _first(evidence.get("parser_version"), source.get("parser_version")),
        "retrieved_at": _first(evidence.get("retrieved_at"), source.get("retrieved_at")),
        "author_name": _first(
            evidence.get("author_name"),
            author.get("name"),
            primary_author.get("name"),
        ),
        "author_is_high_impact": _first(
            evidence.get("author_is_high_impact"),
            author.get("is_high_impact"),
            author.get("is_high_impact_proxy"),
        ),
        "author_signals": _first(evidence.get("author_signals"), author_signals),
        "author_h_index": _first(
            evidence.get("author_h_index"),
            author.get("h_index"),
            primary_author.get("h_index"),
        ),
        "author_cited_by_count": _first(
            evidence.get("author_cited_by_count"),
            author.get("cited_by_count"),
            primary_author.get("cited_by_count"),
        ),
        "paper_cited_by_count": _first(
            evidence.get("paper_cited_by_count"),
            author.get("paper_cited_by_count"),
            paper.get("cited_by_count"),
        ),
        "notes": evidence.get("notes"),
    }
    return ["" if values[column] is None else values[column] for column in EVIDENCE_CSV_COLUMNS]


def _render_evidence_csv(evidence: list[dict[str, Any]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(EVIDENCE_CSV_COLUMNS)
    for item in evidence:
        writer.writerow(_evidence_row(item))
    return buffer.getvalue()


class FinalizingPhase:
    phase = Phase.FINALIZING
    allowed_tools: set[str] = set()

    async def run(self, ctx: PhaseContext) -> PhaseOutcome:
        try:
            report = ctx.store.read_document("report.md")
        except NotFound:
            return PhaseOutcome.fail(NotFound("report.md does not exist"))
        if not isinstance(report, str) or not report.strip():
            return PhaseOutcome.fail(InvalidArgument("report.md is empty"))

        try:
            citations = ctx.store.read_document("citations.json")
        except NotFound:
            return PhaseOutcome.fail(NotFound("citations.json does not exist"))
        if not isinstance(citations, dict):
            citations = {}
        ctx.citations = citations

        evidence: list[dict[str, Any]] = []
        has_evidence = (ctx.store.root / "evidence.json").exists()
        if has_evidence:
            try:
                document = ctx.store.read_document("evidence.json")
            except CiteAgentError as exc:
                return PhaseOutcome.fail(exc)
            raw_evidence = document.get("evidence") if isinstance(document, dict) else None
            if not isinstance(raw_evidence, list):
                return PhaseOutcome.fail(InvalidArgument("evidence.json must contain an evidence array"))
            document_session = document.get("session_id") if isinstance(document, dict) else None
            if document_session not in (None, ctx.store.session_id):
                return PhaseOutcome.fail(
                    InvalidArgument(
                        "evidence.json belongs to a different session",
                        details={
                            "expected": ctx.store.session_id,
                            "actual": document_session,
                        },
                    )
                )
            for item in raw_evidence:
                if not isinstance(item, dict) or not item.get("evidence_id") or not item.get("status"):
                    return PhaseOutcome.fail(
                        InvalidArgument("every evidence item must have evidence_id and status")
                    )
                evidence.append(item)

        validation = validate_report(report, evidence, session_id=ctx.store.session_id)
        if not validation.ok:
            return PhaseOutcome.fail(validation.to_error())

        if has_evidence:
            csv_text = _render_evidence_csv(evidence)
            ctx.store.write_document("evidence.csv", csv_text)

        coverage = self._coverage(ctx, citations, evidence)
        sources = self._sources(evidence)
        works = citations.get("works") if isinstance(citations.get("works"), list) else []
        collected = [
            work
            for work in works
            if isinstance(work, dict) and work.get("collected")
        ]
        s2_contexts_available = bool(
            _s2_enabled(ctx)
            and collected
            and all(bool(work.get("contexts_available")) for work in collected)
        )
        manifest = {
            "schema_version": "1.0",
            "session_id": ctx.store.session_id,
            "generated_at": utc_now(),
            "report_sha256": sha256_text(report),
            "provider_mode": _provider_mode(ctx),
            "s2_enabled": _s2_enabled(ctx),
            "s2_contexts_available": s2_contexts_available,
            "providers": {
                "s2": {"enabled": _s2_enabled(ctx)},
                "openalex": {"enabled": _openalex_enabled(ctx)},
                "arxiv": {"enabled": True},
                "grobid": {
                    "enabled": bool(getattr(ctx.config, "grobid_url", "")),
                    "configured": bool(getattr(ctx.config, "grobid_url", "")),
                },
            },
            "coverage": coverage,
            "sources": sources,
        }
        ctx.store.write_document("manifest.json", manifest)
        citations["coverage"] = coverage
        citations["updated_at"] = utc_now()
        ctx.write_citations()

        ctx.status.progress.evidence_count = len(evidence)
        ctx.save_status()
        return PhaseOutcome.advance(Phase.COMPLETED, "session finalized")

    def _coverage(
        self,
        ctx: PhaseContext,
        citations: dict[str, Any],
        evidence: list[dict[str, Any]],
    ) -> dict[str, Any]:
        works = citations.get("works") if isinstance(citations.get("works"), list) else []
        previous = citations.get("coverage") if isinstance(citations.get("coverage"), dict) else {}
        fulltext_checked = 0
        unknown = 0
        for work in works:
            if not isinstance(work, dict):
                continue
            for candidate in work.get("candidates") or []:
                if isinstance(candidate, dict) and candidate.get("fulltext_checked"):
                    fulltext_checked += 1
        for item in evidence:
            relations = item.get("relations")
            if isinstance(relations, list) and any(str(rel) == "unknown" for rel in relations):
                unknown += 1
        works_done = 0
        for work in works:
            if not isinstance(work, dict):
                continue
            if work.get("collected") and work.get("error") is None:
                works_done += 1
        return {
            "works_total": _as_int(previous.get("works_total")) or len(works),
            "works_done": _as_int(previous.get("works_done")) or works_done,
            "citations_scanned": _as_int(previous.get("citations_scanned"))
            or sum(_as_int(work.get("scanned")) for work in works if isinstance(work, dict)),
            "citations_returned": _as_int(previous.get("citations_returned"))
            or sum(_as_int(work.get("returned")) for work in works if isinstance(work, dict)),
            "fulltext_checked": fulltext_checked,
            "impact_enriched": _as_int(previous.get("impact_enriched")),
            "evidence_verified": sum(
                1 for item in evidence if item.get("status") == EvidenceStatus.VERIFIED.value
            ),
            "evidence_needs_review": sum(
                1 for item in evidence if item.get("status") == EvidenceStatus.NEEDS_REVIEW.value
            ),
            "unknown": unknown,
        }

    def _sources(self, evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
        sources: dict[str, dict[str, Any]] = {}
        for item in evidence:
            source = item.get("source") if isinstance(item.get("source"), dict) else {}
            target = item.get("target") if isinstance(item.get("target"), dict) else {}
            entry = {
                "target_paper_id": _first(
                    item.get("target_paper_id"), target.get("paper_id")
                ),
                "provider": _first(source.get("provider"), item.get("provider")),
                "url": _first(source.get("url"), item.get("source_url")),
                "version": _first(source.get("version"), item.get("source_version")),
                "pdf_sha256": _first(item.get("pdf_sha256"), source.get("pdf_sha256")),
                "text_sha256": _first(item.get("text_sha256"), source.get("text_sha256")),
                "parser": _first(item.get("parser"), source.get("parser")),
                "parser_version": _first(
                    item.get("parser_version"), source.get("parser_version")
                ),
                "retrieved_at": _first(
                    item.get("retrieved_at"), source.get("retrieved_at")
                ),
            }
            if not any(
                entry.get(key) for key in ("url", "text_sha256", "pdf_sha256")
            ):
                continue
            key = str(
                entry.get("text_sha256")
                or entry.get("url")
                or json_dumps(entry)
            )
            sources.setdefault(key, entry)
        return sorted(
            sources.values(), key=lambda entry: str(entry.get("text_sha256") or "")
        )
