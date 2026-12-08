"""Work-list helpers shared by the scholar service."""

from __future__ import annotations

import copy
from typing import Any, Iterable, Mapping

from ..contracts import ProviderResponse
from ..envelope import ToolResult
from ..ids import canonical_paper_id, normalize_title


def provider_tool_result(response: ProviderResponse, data: Any) -> ToolResult:
    """Convert a single provider response into a tool result."""

    return ToolResult(
        data=data,
        provider=response.provider,
        cached=response.cached,
        cost_usd=response.cost_usd,
        api_usage=response.api_usage(),
    )


def _canonical_or_raw(work: Mapping[str, Any]) -> str:
    paper_id = work.get("paper_id")
    if not paper_id:
        return ""
    try:
        return canonical_paper_id(str(paper_id))
    except Exception:  # noqa: BLE001 - provider payload is untrusted
        return str(paper_id)


def _is_first_position(value: Any) -> bool:
    return isinstance(value, str) and value.strip().lower() == "first"


def _merge_author_role(target: dict[str, Any], other: Mapping[str, Any]) -> None:
    """Merge the target author's role as a ``(position, corresponding)`` pair.

    The two fields describe one authorship record, so they must never be
    borrowed from different copies.  ``first`` always wins; otherwise the first
    non-empty position (and its own flag) is kept.
    """

    target_position = target.get("author_position")
    other_position = other.get("author_position")
    if _is_first_position(target_position):
        return
    if _is_first_position(other_position):
        target["author_position"] = other_position
        target["is_corresponding"] = other.get("is_corresponding")
        return
    if target_position not in (None, ""):
        return
    if other_position not in (None, ""):
        target["author_position"] = other_position
        target["is_corresponding"] = other.get("is_corresponding")


def _merge_versions(target: dict[str, Any], other: Mapping[str, Any]) -> None:
    target_versions = target.setdefault("versions", [])
    seen = {
        (item.get("paper_id"), item.get("version"), item.get("source"), item.get("url"))
        for item in target_versions
        if isinstance(item, dict)
    }
    for item in other.get("versions") or []:
        if not isinstance(item, dict):
            continue
        key = (item.get("paper_id"), item.get("version"), item.get("source"), item.get("url"))
        if key not in seen:
            seen.add(key)
            target_versions.append(dict(item))

    target_locations = target.setdefault("oa_locations", [])
    seen_locations = {
        (item.get("url"), item.get("version"), item.get("pdf_url"))
        for item in target_locations
        if isinstance(item, dict)
    }
    for item in other.get("oa_locations") or []:
        if not isinstance(item, dict):
            continue
        key = (item.get("url"), item.get("version"), item.get("pdf_url"))
        if key not in seen_locations:
            seen_locations.add(key)
            target_locations.append(dict(item))

    target_external = target.setdefault("external_ids", {})
    for key, value in (other.get("external_ids") or {}).items():
        if target_external.get(key) in (None, "") and value not in (None, ""):
            target_external[key] = value

    for field in ("title", "year", "venue", "abstract", "abstract_sha256", "publication_date"):
        if target.get(field) in (None, "") and other.get(field) not in (None, ""):
            target[field] = other.get(field)
    for field in ("citation_count", "reference_count"):
        left = target.get(field)
        right = other.get(field)
        if right is not None and (left is None or right > left):
            target[field] = right
    _merge_author_role(target, other)


def merge_works(works: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate works by canonical paper id and merge their versions."""

    merged: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for work in works:
        if not isinstance(work, Mapping):
            continue
        key = _canonical_or_raw(work)
        if not key:
            continue
        if key not in merged:
            merged[key] = copy.deepcopy(dict(work))
            order.append(key)
        else:
            _merge_versions(merged[key], work)
    return [merged[key] for key in order]


def sort_works(
    works: list[dict[str, Any]],
    *,
    sort: str = "cited_by_count",
    order: str = "desc",
) -> list[dict[str, Any]]:
    reverse = order == "desc"
    if sort == "title":
        works.sort(
            key=lambda item: (
                normalize_title(item.get("title")),
                str(item.get("paper_id") or ""),
            ),
            reverse=reverse,
        )
        return works

    def _key(item: Mapping[str, Any]) -> tuple[Any, Any, str]:
        if sort == "year":
            primary = item.get("year") or 0
        else:
            primary = item.get("citation_count") or 0
        year = item.get("year") or 0
        paper_id = str(item.get("paper_id") or "")
        if reverse:
            return (-int(primary), -int(year), paper_id)
        return (int(primary), -int(year), paper_id)

    works.sort(key=_key)
    return works


def filter_and_sort_works(
    works: Iterable[Mapping[str, Any]],
    *,
    year_from: int | None = None,
    year_to: int | None = None,
    sort: str = "cited_by_count",
    order: str = "desc",
) -> list[dict[str, Any]]:
    merged = merge_works(works)
    filtered = []
    for work in merged:
        year = work.get("year")
        if year is not None:
            try:
                year_value = int(year)
            except (TypeError, ValueError):
                year_value = None
            if year_value is not None:
                if year_from is not None and year_value < year_from:
                    continue
                if year_to is not None and year_value > year_to:
                    continue
        filtered.append(work)
    return sort_works(filtered, sort=sort, order=order)
