"""Citation service: scan, dedupe, sort and truncate citing papers."""

from __future__ import annotations

import inspect
from typing import Any, Iterable, Mapping

from ..contracts import ProviderUsage
from ..envelope import ToolResult
from ..ids import PaperGroups, canonical_paper_id, normalize_title
from ..providers.base import merge_usage
from ..schemas import ListCitationsInput


def _citation_key(citation: Mapping[str, Any]) -> str:
    citing = citation.get("citing_paper") if isinstance(citation.get("citing_paper"), Mapping) else {}
    paper_id = citing.get("paper_id")
    if paper_id:
        return str(paper_id)
    title = normalize_title(citing.get("title"))
    year = citing.get("year")
    return f"title:{title}|{year}"


def _merge_list(target: list[Any], incoming: Iterable[Any]) -> None:
    seen = set()
    for item in target:
        try:
            seen.add(item)
        except TypeError:
            pass
    for item in incoming:
        if item in seen:
            continue
        target.append(item)
        try:
            seen.add(item)
        except TypeError:
            pass


def _merge_citation(target: dict[str, Any], other: Mapping[str, Any]) -> None:
    _merge_list(target.setdefault("contexts", []), other.get("contexts") or [])
    _merge_list(target.setdefault("intents", []), other.get("intents") or [])
    influential_values = [
        value
        for value in (target.get("is_influential"), other.get("is_influential"))
        if isinstance(value, bool)
    ]
    target["is_influential"] = (
        True if any(influential_values) else (False if influential_values else None)
    )
    target["is_influential_available"] = bool(influential_values)
    target["contexts_available"] = bool(target.get("contexts_available")) or bool(
        other.get("contexts_available")
    )
    target_citing = target.setdefault("citing_paper", {})
    other_citing = other.get("citing_paper") if isinstance(other.get("citing_paper"), Mapping) else {}
    if not isinstance(target_citing, dict):
        target["citing_paper"] = dict(other_citing)
        return
    for field in ("abstract", "abstract_sha256", "abstract_source", "tldr", "venue"):
        if target_citing.get(field) in (None, "") and other_citing.get(field) not in (None, ""):
            target_citing[field] = other_citing.get(field)
    for field in ("citation_count", "reference_count", "year"):
        left = target_citing.get(field)
        right = other_citing.get(field)
        if right is not None and (left is None or right > left):
            target_citing[field] = right
    target_external = target_citing.setdefault("external_ids", {})
    for key, value in (other_citing.get("external_ids") or {}).items():
        if target_external.get(key) in (None, "") and value not in (None, ""):
            target_external[key] = value

    target_versions = target_citing.setdefault("versions", [])
    seen = {
        (item.get("paper_id"), item.get("version"), item.get("source"), item.get("url"))
        for item in target_versions
        if isinstance(item, dict)
    }
    for item in other_citing.get("versions") or []:
        if not isinstance(item, dict):
            continue
        key = (item.get("paper_id"), item.get("version"), item.get("source"), item.get("url"))
        if key not in seen:
            seen.add(key)
            target_versions.append(dict(item))


def _sort_key(citation: Mapping[str, Any], sort: str, order: str):
    citing = citation.get("citing_paper") if isinstance(citation.get("citing_paper"), Mapping) else {}
    year = int(citing.get("year") or 0)
    paper_id = str(citing.get("paper_id") or "")
    if sort == "is_influential":
        primary = 1 if citation.get("is_influential") else 0
    elif sort == "citation_count":
        primary = int(citing.get("citation_count") or 0)
    else:
        primary = year
    if order == "desc":
        return (-primary, -year, paper_id)
    return (primary, -year, paper_id)


class CitationServiceImpl:
    def __init__(self, runtime: Any, providers: Any) -> None:
        self.runtime = runtime
        self.cache = runtime.cache
        self.providers = providers

    async def list_citations(self, payload: ListCitationsInput) -> ToolResult:
        target = canonical_paper_id(payload.paper_id)
        limit = payload.limit
        if archive := getattr(self.runtime, "archive", None):
            candidates = [
                citation for citation in archive["citations"].get(target, [])
                if (payload.year_from is None or (citation["citing_paper"].get("year") or 0) >= payload.year_from)
                and (payload.year_to is None or (citation["citing_paper"].get("year") or 9999) <= payload.year_to)
            ]
            if payload.sort != "provider":
                candidates.sort(key=lambda item: _sort_key(item, payload.sort, payload.order))
            start = int(payload.cursor or 0)
            end = start + limit
            return ToolResult(data={
                "paper_id": target, "citations": candidates[start:end],
                "next_cursor": str(end) if end < len(candidates) else None,
                "total": len(candidates), "scanned": min(len(candidates) - min(start, len(candidates)), limit),
                "returned": len(candidates[start:end]), "deduped": 0, "contexts_available": False,
            }, provider="archive", cached=True)
        scan_limit = payload.scan_limit
        if scan_limit is None:
            scan_limit = min(4 * limit, 200)
        scan_limit = max(1, min(int(scan_limit), 200))

        raw: list[dict[str, Any]] = []
        responses: list[Any] = []
        scanned = 0
        total: int | None = None
        contexts_available = True
        next_cursor: str | None = None
        cursor = payload.cursor
        seen_cursors: set[str] = set()

        while scanned < scan_limit:
            page_limit = min(100, scan_limit - scanned)
            if page_limit <= 0:
                break
            list_kwargs: dict[str, Any] = {
                "year_from": payload.year_from,
                "year_to": payload.year_to,
                "limit": page_limit,
                "cursor": cursor,
                "include_contexts": payload.include_contexts,
                "include_intents": payload.include_intents,
                "include_abstract": payload.include_abstract,
                "include_tldr": payload.include_tldr,
            }
            try:
                sig = inspect.signature(self.providers.list_citations)
                has_var_kw = any(
                    param.kind == inspect.Parameter.VAR_KEYWORD
                    for param in sig.parameters.values()
                )
                if "sort" in sig.parameters or has_var_kw:
                    list_kwargs["sort"] = payload.sort
                    list_kwargs["order"] = payload.order
                if payload.search and ("search" in sig.parameters or has_var_kw):
                    list_kwargs["search"] = payload.search
            except (TypeError, ValueError):
                pass
            response = await self.providers.list_citations(target, **list_kwargs)
            responses.append(response)
            data = response.data if isinstance(response.data, Mapping) else {}
            if total is None:
                total = data.get("total")
            contexts_available = contexts_available and bool(
                data.get("contexts_available", True)
            )
            next_cursor = data.get("next")
            page = [dict(item) for item in (data.get("citations") or []) if isinstance(item, Mapping)]
            if not page:
                break
            raw.extend(page)
            scanned += len(page)
            if not next_cursor:
                next_cursor = None
                break
            cursor_key = str(next_cursor)
            if cursor_key in seen_cursors:
                next_cursor = None
                break
            seen_cursors.add(cursor_key)
            cursor = cursor_key

        if payload.year_from is not None or payload.year_to is not None:
            # Some providers (or cached pages) may return out-of-range records.
            raw = [c for c in raw if str(year := (c.get("citing_paper") or {}).get("year")).isdigit()
                   and (payload.year_from is None or int(year) >= payload.year_from)
                   and (payload.year_to is None or int(year) <= payload.year_to)]

        unique: dict[str, dict[str, Any]] = {}
        order: list[str] = []
        groups = PaperGroups()
        for citation in raw:
            key = groups.key(citation.get("citing_paper") or {})
            if key in unique:
                if _citation_key(unique[key]) == _citation_key(citation):
                    _merge_citation(unique[key], citation)
                else:
                    unique[key].setdefault("alternate_paper_ids", []).append(_citation_key(citation))
            else:
                unique[key] = citation
                order.append(key)
        deduped = max(0, len(raw) - len(order))
        citations = [unique[key] for key in order]
        for citation in citations:
            if not isinstance(citation.get("is_influential"), bool):
                citation["is_influential"] = None
            citation["is_influential_available"] = isinstance(
                citation.get("is_influential"), bool
            )

        if payload.sort != "provider":
            citations.sort(key=lambda item: _sort_key(item, payload.sort, payload.order))

        returned = citations[:limit]
        for citation in returned:
            citing = citation.get("citing_paper")
            citing_id = citing.get("paper_id") if isinstance(citing, Mapping) else None
            if citing_id:
                self.cache.put_citation_edge(
                    target,
                    str(citing_id),
                    citation,
                    source=citation.get("source"),
                )

        usage_entries: list[ProviderUsage] = []
        for response in responses:
            usage_entries.extend(response.usage)
        usage = merge_usage(usage_entries)
        provider_names: list[str] = []
        for response in responses:
            for part in str(response.provider or "").split("+"):
                if part and part not in provider_names:
                    provider_names.append(part)
        for item in usage:
            if item.provider and item.provider not in provider_names:
                provider_names.append(item.provider)
        cached = bool(responses) and all(bool(response.cached) for response in responses)
        cost_usd = round(sum(max(0.0, float(item.cost_usd)) for item in usage), 8)

        data = {
            "paper_id": target,
            "citations": returned,
            "next_cursor": next_cursor,
            "total": int(total) if total is not None else len(raw),
            "scanned": scanned,
            "returned": len(returned),
            "deduped": deduped,
            "contexts_available": contexts_available,
        }
        return ToolResult(
            data=data,
            provider="+".join(provider_names) if provider_names else None,
            cached=cached,
            cost_usd=cost_usd,
            api_usage=[
                {
                    "provider": item.provider,
                    "count": max(0, int(item.count)),
                    "cost_usd": round(max(0.0, float(item.cost_usd)), 8),
                }
                for item in usage
            ],
        )
