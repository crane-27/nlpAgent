"""Scholar, work and paper search service implementations."""

from __future__ import annotations

import re
from typing import Any, Iterable, Mapping

from ...core.errors import CiteAgentError, NotFound
from ..contracts import ProviderUsage, ToolResult
from ..ids import canonical_author_id, canonical_paper_id, normalize_title
from ..providers.base import extract_usage, merge_usage, usage_to_dicts
from ..schemas import (
    AnalyzeOpenSourceImpactInput,
    GetAuthorsInput,
    GetPaperInput,
    GetScholarInput,
    ListAuthorWorksInput,
    ResolvePaperInput,
    SearchScholarsInput,
    VerifyScholarPrestigeInput,
)
from .papers import (
    RESOLVE_TITLE_THRESHOLD,
    candidate_payload,
    resolved_payload,
    score_title_candidates,
)
from .ecosystem import EcosystemImpactAnalyzer
from .prestige import ScholarPrestigeVerifier, _is_candidate_homepage, _html_to_plain_text
from .works import filter_and_sort_works, provider_tool_result

_CONFIDENCE_RANK = {"high": 0, "medium": 1, "low": 2}
_SOURCE_ORDER = ("openalex", "semantic_scholar", "arxiv")


def _result_usage(result: Any) -> list[ProviderUsage]:
    entries: list[ProviderUsage] = []
    for item in getattr(result, "api_usage", []) or []:
        if not isinstance(item, Mapping):
            continue
        try:
            entries.append(
                ProviderUsage(
                    provider=str(item.get("provider") or "unknown"),
                    count=max(0, int(item.get("count") or 0)),
                    cost_usd=max(0.0, float(item.get("cost_usd") or 0.0)),
                )
            )
        except (TypeError, ValueError):
            continue
    return entries


def _with_extra_usage(result: Any, extra: list[ProviderUsage]) -> Any:
    """Add usage from failed resolution attempts to a successful tool result."""

    if not extra:
        return result
    merged = merge_usage([*_result_usage(result), *extra])
    result.api_usage = [
        {
            "provider": item.provider,
            "count": max(0, int(item.count)),
            "cost_usd": round(max(0.0, float(item.cost_usd)), 8),
        }
        for item in merged
    ]
    result.cost_usd = round(sum(item.cost_usd for item in merged), 8)
    return result


def _attach_extra_usage(exc: CiteAgentError, extra: list[ProviderUsage]) -> None:
    combined = merge_usage([*extra, *extract_usage(exc)])
    if combined:
        exc.details["usage"] = usage_to_dicts(combined)


def _norm_orcid(value: Any) -> str | None:
    if value in (None, ""):
        return None
    text = str(value).strip()
    lowered = text.lower()
    if "orcid.org/" in lowered:
        text = text.split("orcid.org/", 1)[1]
    text = text.strip("/ ").lower()
    return text or None


def _candidate_sources(candidate: Mapping[str, Any]) -> list[str]:
    sources = [str(item) for item in (candidate.get("sources") or []) if item]
    if sources:
        return sources
    prefix = str(candidate.get("author_id") or "").split(":", 1)[0]
    if prefix == "openalex":
        return ["openalex"]
    if prefix == "s2":
        return ["semantic_scholar"]
    return []


def _compute_match(
    payload: SearchScholarsInput, merged: Mapping[str, Any]
) -> dict[str, Any]:
    reasons: list[str] = []
    confidence = "low"
    merged_orcid = _norm_orcid(merged.get("orcid"))
    orcid_match = bool(payload.orcid and merged_orcid and _norm_orcid(payload.orcid) == merged_orcid)
    names = {normalize_title(merged.get("name"))}
    names.update(normalize_title(alias) for alias in (merged.get("aliases") or []))
    names.discard("")
    name_match = bool(payload.name and normalize_title(payload.name) in names)
    affiliations = [
        normalize_title(item) for item in (merged.get("affiliations") or []) if normalize_title(item)
    ]
    affiliation_match = False
    if payload.affiliation:
        wanted = normalize_title(payload.affiliation)
        affiliation_match = bool(
            wanted
            and any(wanted in item or item in wanted for item in affiliations)
        )
    if orcid_match:
        confidence = "high"
        reasons.append("ORCID 精确匹配")
    else:
        if name_match and affiliation_match:
            confidence = "medium"
            reasons.append("姓名与机构一致")
        elif name_match:
            confidence = "low"
            reasons.append("仅姓名匹配")
        elif affiliation_match:
            confidence = "low"
            reasons.append("机构一致")
        else:
            confidence = "low"
            reasons.append("来源候选")
    return {"confidence": confidence, "reasons": reasons}


def _merge_group(
    group: list[Mapping[str, Any]], payload: SearchScholarsInput
) -> dict[str, Any]:
    def _primary_score(candidate: Mapping[str, Any]) -> tuple[int, int, int]:
        orcid_match = int(
            bool(
                payload.orcid
                and candidate.get("orcid")
                and _norm_orcid(payload.orcid) == _norm_orcid(candidate.get("orcid"))
            )
        )
        return (
            orcid_match,
            int(candidate.get("cited_by_count") or 0),
            int(candidate.get("works_count") or 0),
        )

    primary = max(group, key=_primary_score)
    aliases: set[str] = set()
    affiliations: list[str] = []
    sources: list[str] = []
    orcid: str | None = None
    homepage: str | None = None
    works_count: int | None = None
    cited_by_count: int | None = None
    h_index: int | None = None
    for candidate in group:
        name = candidate.get("name")
        if name and name != primary.get("name"):
            aliases.add(str(name))
        for alias in candidate.get("aliases") or []:
            if alias and alias != primary.get("name"):
                aliases.add(str(alias))
        for item in candidate.get("affiliations") or []:
            if item and item not in affiliations:
                affiliations.append(str(item))
        for source in _candidate_sources(candidate):
            if source not in sources:
                sources.append(source)
        candidate_orcid = candidate.get("orcid")
        if candidate_orcid:
            if orcid is None or (
                payload.orcid and _norm_orcid(candidate_orcid) == _norm_orcid(payload.orcid)
            ):
                orcid = str(candidate_orcid)
        if homepage is None and candidate.get("homepage"):
            # Display-only field: only S2 candidates may carry a homepage and
            # it never participates in match/merge/confidence.
            homepage = str(candidate.get("homepage"))
        for field in ("works_count", "cited_by_count", "h_index"):
            value = candidate.get(field)
            if value is not None:
                if field == "works_count":
                    works_count = max(works_count or 0, int(value))
                elif field == "cited_by_count":
                    cited_by_count = max(cited_by_count or 0, int(value))
                else:
                    h_index = max(h_index or 0, int(value))
    order = {name: index for index, name in enumerate(_SOURCE_ORDER)}
    sources.sort(key=lambda item: order.get(item, len(order)))
    merged: dict[str, Any] = {
        "author_id": primary.get("author_id"),
        "name": primary.get("name"),
        "aliases": sorted(aliases),
        "orcid": orcid,
        "affiliations": affiliations,
        "homepage": homepage,
        "works_count": works_count,
        "cited_by_count": cited_by_count,
        "h_index": h_index,
        "sources": sources,
    }
    merged["match"] = _compute_match(payload, merged)
    return merged


def merge_scholar_candidates(
    candidates: Iterable[Mapping[str, Any]], payload: SearchScholarsInput
) -> list[dict[str, Any]]:
    """Merge candidates using ORCID and name+affiliation signals only.

    ``homepage`` is a display-only field that only S2 candidates can provide;
    it never unions groups and never raises ``match.confidence``.
    """
    items = [dict(item) for item in candidates if isinstance(item, Mapping)]
    if not items:
        return []
    parent = list(range(len(items)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        left_root = find(left)
        right_root = find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    owners: dict[tuple[Any, ...], int] = {}

    def link(key: tuple[Any, ...], index: int) -> None:
        existing = owners.get(key)
        if existing is None:
            owners[key] = index
        else:
            union(existing, index)

    for index, candidate in enumerate(items):
        orcid = _norm_orcid(candidate.get("orcid"))
        if orcid:
            link(("orcid", orcid), index)
        affiliations = [
            normalize_title(item)
            for item in (candidate.get("affiliations") or [])
            if normalize_title(item)
        ]
        names = [normalize_title(candidate.get("name"))]
        names.extend(normalize_title(alias) for alias in (candidate.get("aliases") or []))
        names = [name for name in names if name]
        for affiliation in affiliations:
            for name in names:
                link(("name_aff", name, affiliation), index)

    groups: dict[int, list[Mapping[str, Any]]] = {}
    for index, candidate in enumerate(items):
        groups.setdefault(find(index), []).append(candidate)
    merged = [_merge_group(group, payload) for group in groups.values()]
    merged.sort(
        key=lambda item: (
            _CONFIDENCE_RANK.get(str((item.get("match") or {}).get("confidence")), 3),
            -int(item.get("cited_by_count") or 0),
            -int(item.get("works_count") or 0),
            str(item.get("name") or "").casefold(),
        )
    )
    return merged


def rerank_candidates_locally(
    candidates: list[dict[str, Any]], payload: SearchScholarsInput
) -> list[dict[str, Any]]:
    """Re-rank OpenAlex-only results using the caller's local signals.

    OpenAlex author search only accepts name/ORCID and does not expose a
    homepage field.  ORCID is the strongest signal; affiliation separates
    same-name authors before citation counts break the tie.  Homepage is
    intentionally not part of the OpenAlex-only rerank.
    """

    def sort_key(candidate: Mapping[str, Any]) -> tuple[int, int, int, int, int, str]:
        orcid_match = int(
            bool(
                payload.orcid
                and candidate.get("orcid")
                and _norm_orcid(payload.orcid) == _norm_orcid(candidate.get("orcid"))
            )
        )
        affiliations = [
            normalize_title(item)
            for item in (candidate.get("affiliations") or [])
            if normalize_title(item)
        ]
        wanted_affiliation = normalize_title(payload.affiliation)
        affiliation_match = int(
            bool(
                wanted_affiliation
                and any(
                    wanted_affiliation in item or item in wanted_affiliation
                    for item in affiliations
                )
            )
        )
        names = {normalize_title(candidate.get("name"))}
        names.update(normalize_title(alias) for alias in (candidate.get("aliases") or []))
        names.discard("")
        name_match = int(bool(payload.name and normalize_title(payload.name) in names))
        confidence = _CONFIDENCE_RANK.get(
            str((candidate.get("match") or {}).get("confidence")), 3
        )
        return (
            -orcid_match,
            -affiliation_match,
            -name_match,
            confidence,
            -int(candidate.get("cited_by_count") or 0),
            normalize_title(candidate.get("name")),
        )

    return sorted(candidates, key=sort_key)


class ScholarServiceImpl:
    def __init__(self, runtime: Any, providers: Any) -> None:
        self.runtime = runtime
        self.providers = providers

    async def search_scholars(self, payload: SearchScholarsInput):
        if archive := getattr(self.runtime, "archive", None):
            scholar = archive["scholar"]
            expected_name = {normalize_title(name) for name in [scholar["name"], *scholar.get("aliases", [])]}
            if payload.orcid:
                matches = payload.orcid.rstrip("/").split("/")[-1] == scholar.get("orcid")
            else:
                matches = normalize_title(payload.name or "") in expected_name
            if not matches:
                raise NotFound("scholar is outside the archive")
            return ToolResult(data={"candidates": [scholar]}, provider="archive", cached=True)
        # Only adopt a single ORCID linked on a page bearing the named scholar.
        homepage_verified = False
        if payload.homepage and payload.name and not payload.orcid and _is_candidate_homepage(payload.homepage):
            try:
                raw, _ = await self.runtime.http.get_bytes(payload.homepage, timeout_s=8.0, max_bytes=512_000)
                names = normalize_title(_html_to_plain_text(raw)[:2000])
                ids = set(re.findall(r"orcid\.org/(\d{4}-\d{4}-\d{4}-\d{3}[\dX])\b", raw.decode("utf8", "ignore"), re.I))
                if len(ids) == 1 and normalize_title(payload.name) in names:
                    payload = payload.model_copy(update={"orcid": ids.pop()})
                    homepage_verified = True
            except (CiteAgentError, AttributeError, OSError):
                pass  # Continue with the original name and affiliation.
        response = await self.providers.search_authors(
            name=payload.name,
            orcid=payload.orcid,
            affiliation=payload.affiliation,
            homepage=payload.homepage,
            limit=payload.limit,
        )
        data = response.data if isinstance(response.data, Mapping) else {}
        merged = merge_scholar_candidates(data.get("candidates") or [], payload)
        if homepage_verified:
            for candidate in merged:
                if candidate.get("orcid") == payload.orcid:
                    candidate["homepage"] = payload.homepage
                    candidate["match"]["reasons"].append("homepage_orcid")
                    if normalize_title(candidate.get("name")) != normalize_title(payload.name):
                        candidate["match"]["confidence"] = "medium"
        if not merged:
            raise NotFound(
                "no scholar candidates found",
                details={"name": payload.name, "orcid": payload.orcid},
            )
        if not bool(getattr(self.providers, "s2_enabled", True)):
            merged = rerank_candidates_locally(merged, payload)
        return provider_tool_result(response, {"candidates": merged[: payload.limit]})

    async def get_scholar(self, payload: GetScholarInput):
        canonical = canonical_author_id(payload.author_id)
        if archive := getattr(self.runtime, "archive", None):
            if canonical != canonical_author_id(archive["scholar"]["author_id"]):
                raise NotFound("scholar is outside the archive")
            return ToolResult(data=archive["scholar"], provider="archive", cached=True)
        response = await self.providers.get_author(canonical)
        data = dict(response.data) if isinstance(response.data, Mapping) else response.data
        if isinstance(data, dict):
            data.setdefault("match", {"confidence": "low", "reasons": []})
        return provider_tool_result(response, data)

    async def get_authors(self, payload: GetAuthorsInput):
        if (archive := getattr(self.runtime, "archive", None)) and "snapshots" in archive:
            authors = archive["snapshots"]["get_authors"]
            ids = [canonical_author_id(key) for key in payload.author_ids]
            return ToolResult(data={"authors": [authors[key] for key in ids if key in authors],
                                    "missing": [key for key in ids if key not in authors],
                                    "requested": ids}, provider="archive", cached=True)
        response = await self.providers.get_authors(list(payload.author_ids))
        data = response.data if isinstance(response.data, Mapping) else {}
        return provider_tool_result(
            response,
            {
                "authors": data.get("authors") or [],
                "missing": data.get("missing") or [],
                "requested": data.get("requested") or list(payload.author_ids),
            },
        )

    async def list_author_works(self, payload: ListAuthorWorksInput):
        canonical = canonical_author_id(payload.author_id)
        if archive := getattr(self.runtime, "archive", None):
            if canonical != canonical_author_id(archive["scholar"]["author_id"]):
                raise NotFound("scholar is outside the archive")
            works = filter_and_sort_works(
                archive["works"], year_from=payload.year_from, year_to=payload.year_to,
                sort=payload.sort, order=payload.order,
            )
            start = int(payload.cursor or 0)
            end = start + payload.limit
            return ToolResult(data={
                "author_id": canonical, "works": works[start:end], "total": len(works),
                "next_cursor": str(end) if end < len(works) else None,
            }, provider="archive", cached=True)
        response = await self.providers.list_author_works(
            canonical,
            year_from=payload.year_from,
            year_to=payload.year_to,
            sort=payload.sort,
            order=payload.order,
            limit=payload.limit,
            cursor=payload.cursor,
        )
        data = response.data if isinstance(response.data, Mapping) else {}
        works = filter_and_sort_works(
            data.get("works") or [],
            year_from=payload.year_from,
            year_to=payload.year_to,
            sort=payload.sort,
            order=payload.order,
        )
        return provider_tool_result(
            response,
            {
                "author_id": canonical,
                "works": works,
                "total": data.get("total"),
                "next_cursor": data.get("next_cursor"),
            },
        )

    async def resolve_paper(self, payload: ResolvePaperInput):
        extra_usage: list[ProviderUsage] = []

        if payload.doi:
            try:
                response = await self.providers.get_paper(
                    canonical_paper_id(payload.doi)
                )
            except NotFound as exc:
                extra_usage.extend(extract_usage(exc))
            except CiteAgentError as exc:
                _attach_extra_usage(exc, extra_usage)
                raise
            else:
                return _with_extra_usage(
                    provider_tool_result(
                        response, resolved_payload(response.data, "high")
                    ),
                    extra_usage,
                )

        if payload.arxiv_id:
            try:
                response = await self.providers.get_paper(
                    canonical_paper_id(payload.arxiv_id)
                )
            except NotFound as exc:
                extra_usage.extend(extract_usage(exc))
            except CiteAgentError as exc:
                _attach_extra_usage(exc, extra_usage)
                raise
            else:
                return _with_extra_usage(
                    provider_tool_result(
                        response, resolved_payload(response.data, "high")
                    ),
                    extra_usage,
                )

        if payload.title:
            try:
                response = await self.providers.search_papers(
                    title=payload.title,
                    year=payload.year,
                    authors=list(payload.authors),
                    limit=10,
                )
            except CiteAgentError as exc:
                _attach_extra_usage(exc, extra_usage)
                raise
            data = response.data if isinstance(response.data, Mapping) else {}
            scored = score_title_candidates(payload.title, data.get("candidates") or [])
            if not scored:
                return _with_extra_usage(
                    provider_tool_result(
                        response, {"resolved": False, "candidates": []}
                    ),
                    extra_usage,
                )
            best, similarity = scored[0]
            if similarity >= RESOLVE_TITLE_THRESHOLD:
                return _with_extra_usage(
                    provider_tool_result(
                        response, resolved_payload(best, "high")
                    ),
                    extra_usage,
                )
            return _with_extra_usage(
                provider_tool_result(
                    response,
                    {
                        "resolved": False,
                        "candidates": [
                            candidate_payload(candidate, score)
                            for candidate, score in scored
                        ],
                    },
                ),
                extra_usage,
            )

        error = NotFound(
            "paper could not be resolved",
            details={"doi": payload.doi, "arxiv_id": payload.arxiv_id},
        )
        _attach_extra_usage(error, extra_usage)
        raise error

    async def get_paper(self, payload: GetPaperInput):
        canonical = canonical_paper_id(payload.paper_id)
        response = await self.providers.get_paper(canonical)
        return provider_tool_result(response, response.data)

    async def verify_scholar_prestige(self, payload: VerifyScholarPrestigeInput):
        if (archive := getattr(self.runtime, "archive", None)) and "snapshots" in archive:
            data = archive["snapshots"]["verify_scholar_prestige"].get(payload.author_id)
            if not data or normalize_title(data["name"]) != normalize_title(payload.name):
                raise NotFound("No matching prestige record in the fixed archive")
            return ToolResult(data=data, provider="archive", cached=True)
        verifier = ScholarPrestigeVerifier(self.runtime, self.providers)
        return await verifier.verify(payload)

    async def analyze_open_source_impact(self, payload: AnalyzeOpenSourceImpactInput):
        if (archive := getattr(self.runtime, "archive", None)) and "snapshots" in archive:
            data = archive["snapshots"]["analyze_open_source_impact"].get(payload.paper_id)
            if not data:
                raise NotFound("No matching ecosystem record in the fixed archive")
            return ToolResult(data=data, provider="archive", cached=True)
        analyzer = EcosystemImpactAnalyzer(self.runtime)
        return await analyzer.analyze(payload)
