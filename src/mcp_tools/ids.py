"""Canonical identifiers and stable hashes for papers and authors."""

from __future__ import annotations

import difflib
import json
import re
import unicodedata
from typing import Any, Iterable
from urllib.parse import unquote, urlparse

from ..core.errors import InvalidArgument
from ..utils import sha256_text

_DOI_URL_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)(.+)$", re.IGNORECASE)
_ARXIV_URL_RE = re.compile(
    r"^(?:https?://(?:www\.)?arxiv\.org/(?:abs|pdf)/|arxiv:\s*)(.+)$",
    re.IGNORECASE,
)
_ARXIV_ID_RE = re.compile(
    r"^(?P<id>(?:\d{4}\.\d{4,5})|(?:[a-z][a-z-]*(?:\.[A-Z]{2})?/\d{7}))"
    r"(?:v\d+)?(?:\.pdf)?$",
    re.IGNORECASE,
)
_S2_ID_RE = re.compile(r"^[0-9a-f]{40}$", re.IGNORECASE)
_OPENALEX_WORK_RE = re.compile(r"^(?:https?://openalex\.org/)?(W\d+)$", re.IGNORECASE)
_OPENALEX_AUTHOR_RE = re.compile(r"^(?:https?://openalex\.org/)?(A\d+)$", re.IGNORECASE)

_EXTERNAL_ID_KEYS = {
    "doi": "doi",
    "arxiv": "arxiv",
    "arxivid": "arxiv",
    "s2": "s2",
    "paperid": "s2",
    "corpusid": "s2_corpus",
    "openalex": "openalex",
    "pmid": "pmid",
}


def normalize_doi(value: str) -> str:
    text = unquote(str(value).strip())
    match = _DOI_URL_RE.match(text)
    if match:
        text = match.group(1)
    text = text.strip().rstrip(".,;")
    if not text.lower().startswith("10."):
        raise InvalidArgument(f"not a DOI: {value!r}")
    return text.lower()


def normalize_arxiv(value: str) -> str:
    text = unquote(str(value).strip())
    match = _ARXIV_URL_RE.match(text)
    if match:
        text = match.group(1)
    text = text.strip()
    if text.lower().startswith("arxiv:"):
        text = text[6:].strip()
    if text.lower().endswith(".pdf"):
        text = text[:-4]
    text = re.sub(r"v\d+$", "", text, flags=re.IGNORECASE)
    if not text:
        raise InvalidArgument(f"not an arXiv id: {value!r}")
    return text


def canonical_paper_id(value: str) -> str:
    """Return a prefixed canonical paper id.

    Supported forms: ``doi:``, ``arxiv:``, ``s2:``, ``openalex:`` plus their
    common URL/raw equivalents.  Version suffixes are removed from arXiv ids.
    """

    if not isinstance(value, str) or not value.strip():
        raise InvalidArgument("paper_id must not be empty")
    text = value.strip()

    lowered = text.lower()
    if lowered.startswith("doi:") or lowered.startswith("https://doi.org/") or lowered.startswith("http://doi.org/"):
        return "doi:" + normalize_doi(text)
    if lowered.startswith("https://dx.doi.org/") or lowered.startswith("http://dx.doi.org/"):
        return "doi:" + normalize_doi(text)
    if text.startswith("10."):
        return "doi:" + normalize_doi(text)

    if lowered.startswith("arxiv:") or "arxiv.org/" in lowered:
        return "arxiv:" + normalize_arxiv(text)
    if _ARXIV_ID_RE.match(text):
        return "arxiv:" + normalize_arxiv(text)

    if lowered.startswith("s2:"):
        identifier = text[3:].strip()
        if not identifier:
            raise InvalidArgument("s2 paper id must not be empty")
        return "s2:" + identifier
    if _S2_ID_RE.match(text):
        return "s2:" + text

    if lowered.startswith("openalex:"):
        identifier = text.split(":", 1)[1].strip()
        if not identifier:
            raise InvalidArgument("openalex paper id must not be empty")
        return "openalex:" + identifier.upper()
    match = _OPENALEX_WORK_RE.match(text)
    if match:
        return "openalex:" + match.group(1).upper()

    raise InvalidArgument(
        f"unrecognized paper_id: {value!r}",
        details={"accepted_prefixes": ["doi:", "arxiv:", "s2:", "openalex:"]},
    )


def canonical_author_id(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InvalidArgument("author_id must not be empty")
    text = value.strip()
    lowered = text.lower()

    if lowered.startswith("s2:"):
        identifier = text[3:].strip()
        if not identifier:
            raise InvalidArgument("s2 author id must not be empty")
        return "s2:" + identifier
    if lowered.startswith("openalex:"):
        identifier = text.split(":", 1)[1].strip()
        if not identifier:
            raise InvalidArgument("openalex author id must not be empty")
        return "openalex:" + identifier.upper()
    match = _OPENALEX_AUTHOR_RE.match(text)
    if match:
        return "openalex:" + match.group(1).upper()
    if _S2_ID_RE.match(text):
        return "s2:" + text
    raise InvalidArgument(
        f"unrecognized author_id: {value!r}",
        details={"accepted_prefixes": ["openalex:", "s2:"]},
    )


def paper_aliases(paper_id: str, external_ids: dict[str, Any] | None = None) -> set[str]:
    """Build all identifier aliases that should point at one canonical paper."""

    aliases: set[str] = {paper_id}
    for key, raw in (external_ids or {}).items():
        if raw in (None, ""):
            continue
        key_l = str(key).lower().replace("_", "")
        canonical_key = _EXTERNAL_ID_KEYS.get(key_l, key_l)
        try:
            if canonical_key == "doi":
                aliases.add("doi:" + normalize_doi(str(raw)))
            elif canonical_key == "arxiv":
                aliases.add("arxiv:" + normalize_arxiv(str(raw)))
            elif canonical_key in {"s2", "s2_corpus"}:
                aliases.add(f"{canonical_key}:" + str(raw).strip())
            elif canonical_key == "openalex":
                match = _OPENALEX_WORK_RE.match(str(raw))
                if match:
                    aliases.add("openalex:" + match.group(1).upper())
            elif canonical_key == "pmid":
                aliases.add("pmid:" + str(raw).strip())
        except InvalidArgument:
            continue
    return aliases


def normalize_external_ids(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Normalize provider external-id maps to the project's key names."""

    normalized: dict[str, Any] = {
        "doi": None,
        "arxiv": None,
        "s2": None,
        "openalex": None,
        "pmid": None,
    }
    for key, value in (raw or {}).items():
        if value in (None, ""):
            continue
        key_l = str(key).lower().replace("_", "").replace("-", "")
        target = _EXTERNAL_ID_KEYS.get(key_l, key_l)
        if target not in normalized:
            continue
        try:
            if target == "doi":
                normalized["doi"] = normalize_doi(str(value))
            elif target == "arxiv":
                normalized["arxiv"] = normalize_arxiv(str(value))
            elif target == "openalex":
                match = _OPENALEX_WORK_RE.match(str(value))
                normalized["openalex"] = match.group(1).upper() if match else str(value)
            else:
                normalized[target] = str(value).strip()
        except InvalidArgument:
            continue
    return normalized


def normalize_title(value: str | None) -> str:
    if not value:
        return ""
    text = unicodedata.normalize("NFKC", str(value)).casefold()
    text = text.replace("_", " ")
    text = re.sub(r"[^\w\u4e00-\u9fff]+", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def title_similarity(left: str | None, right: str | None) -> float:
    a = normalize_title(left)
    b = normalize_title(right)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def _author_key(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            "author_id": value.get("author_id"),
            "name": value.get("name") or value.get("display_name"),
        }
    return str(value)


def stable_record_sha256(
    *,
    paper_id: str,
    external_ids: dict[str, Any] | None,
    title: str | None,
    year: int | None,
    venue: str | None,
    authors: Iterable[Any] | None,
    abstract_sha256: str | None,
) -> str:
    """Hash stable bibliographic fields, excluding fetched_at/citation_count."""

    payload = {
        "paper_id": paper_id,
        "external_ids": {
            key: value
            for key, value in (external_ids or {}).items()
            if value not in (None, "")
        },
        "title": title,
        "year": year,
        "venue": venue,
        "authors": [_author_key(item) for item in (authors or [])],
        "abstract_sha256": abstract_sha256,
    }
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256_text(text)


def host_of(url: str | None) -> str:
    if not url:
        return ""
    try:
        parsed = urlparse(url)
    except ValueError:
        return ""
    return (parsed.hostname or "").lower()


class PaperGroups:
    """Group identifiers, explicit version aliases and matching preprint titles."""

    def __init__(self) -> None:
        self.aliases: dict[str, str] = {}
        self.titles: dict[str, list[tuple[str, bool, int, str]]] = {}

    def key(self, paper: dict[str, Any]) -> str:
        raw = [paper.get("paper_id")]
        raw.extend(v.get("paper_id") for v in paper.get("versions") or [] if isinstance(v, dict))
        ext = paper.get("external_ids") or {}
        raw.extend(f"{k}:{ext[k]}" for k in ("doi", "arxiv", "openalex") if ext.get(k))
        ids = []
        for value in raw:
            if not value:
                continue
            try:
                pid = canonical_paper_id(str(value))
            except InvalidArgument:
                pid = str(value).strip()
            ids.append(pid.replace("doi:10.48550/arxiv.", "arxiv:"))
        title = normalize_title(paper.get("title"))
        year = int(paper["year"]) if str(paper.get("year")).isdigit() else 0
        authors = paper.get("authors") or []
        author = normalize_title(authors[0].get("name")) if authors and isinstance(authors[0], dict) else ""
        preprint = any(pid.startswith("arxiv:") for pid in ids)
        group = next((self.aliases[i] for i in ids if i in self.aliases), None)
        if not group and title:
            for gid, pre, yr, first in self.titles.get(title, []):
                if (pre != preprint and (not yr or not year or abs(yr - year) <= 3)
                        and (not first or not author or first == author)):
                    group = gid
                    break
        group = group or (ids[0] if ids else f"title:{title}|{year}")
        for pid in ids:
            self.aliases[pid] = group
        if title:
            self.titles.setdefault(title, []).append((group, preprint, year, author))
        return group
