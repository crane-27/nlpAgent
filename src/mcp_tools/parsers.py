"""PDF / text parsers used by :mod:`mcp_tools.search.fulltext`.

The fulltext chain separates *sources* (local PDF, OpenAlex, arXiv, S2) from
*parsers* (PyMuPDF, pdftotext, GROBID, S2 native text).  This module only
implements the parser half; source selection lives in the fulltext service.

Parser names are never invented: a text produced by ``pdftotext`` is reported
as ``pdftotext``, S2 already-parsed text as ``s2_native`` and so on.
"""

from __future__ import annotations

import asyncio
import importlib
import re
import shutil
import subprocess
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any, Protocol

from ..core.errors import (
    CiteAgentError,
    RateLimited,
    RequestTimeout,
    UpstreamError,
)

# ---------------------------------------------------------------------------
# Result containers
# ---------------------------------------------------------------------------


@dataclass
class ParseResult:
    text: str
    parser: str
    parser_version: str
    pages: list[dict[str, int]] = field(default_factory=list)
    sections: list[dict[str, Any]] = field(default_factory=list)

    citation_spans: list[dict[str, Any]] = field(default_factory=list)

    def index(self) -> dict[str, Any]:
        index = {"pages": list(self.pages), "sections": list(self.sections)}
        if self.citation_spans:
            index["citation_spans"] = list(self.citation_spans)
        return index


# ---------------------------------------------------------------------------
# Text normalisation shared with the evidence ledger
# ---------------------------------------------------------------------------

_LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\ufb05": "st",
    "\ufb06": "st",
}

_HYPHENS = {
    "\u2010",  # hyphen
    "\u2011",  # non-breaking hyphen
    "\u2012",  # figure dash
    "\u2013",  # en dash
    "\u2014",  # em dash
}

_WHITESPACE = set(" \t\r\n\f\v")


def normalize_with_map(text: str) -> tuple[str, list[int]]:
    """Normalise text and return an index map back to the original string.

    The normalised form collapses whitespace, drops soft hyphens and
    line-break hyphenation, folds ligatures/Unicode compatibility forms and
    case-folds.  ``map[i]`` is the original character index of normalised
    character ``i``; it is used to build locators for quote matches.
    """

    if not text:
        return "", []
    folded: list[str] = []
    mapping: list[int] = []
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char == "\u00ad":
            index += 1
            continue
        if char in _LIGATURES:
            for item in _LIGATURES[char]:
                folded.append(item)
                mapping.append(index)
            index += 1
            continue
        if char in _HYPHENS or char == "-":
            # A hyphen at a line break is an artefact of PDF text extraction.
            cursor = index + 1
            while cursor < length and text[cursor] in " \t":
                cursor += 1
            if cursor < length and text[cursor] in "\r\n":
                while cursor < length and text[cursor] in _WHITESPACE:
                    cursor += 1
                index = cursor
                continue
            folded.append("-")
            mapping.append(index)
            index += 1
            continue
        compat = unicodedata.normalize("NFKC", char)
        if compat != char:
            for item in compat.casefold():
                folded.append(item)
                mapping.append(index)
        else:
            for item in char.casefold():
                folded.append(item)
                mapping.append(index)
        index += 1

    collapsed: list[str] = []
    collapsed_map: list[int] = []
    previous_space = False
    for char, original in zip(folded, mapping):
        if char.isspace():
            if previous_space:
                continue
            collapsed.append(" ")
            collapsed_map.append(original)
            previous_space = True
        else:
            collapsed.append(char)
            collapsed_map.append(original)
            previous_space = False

    start = 0
    end = len(collapsed)
    while start < end and collapsed[start] == " ":
        start += 1
    while end > start and collapsed[end - 1] == " ":
        end -= 1
    return "".join(collapsed[start:end]), collapsed_map[start:end]


def normalize_text(text: str) -> str:
    return normalize_with_map(text)[0]


# ---------------------------------------------------------------------------
# Section / page locators
# ---------------------------------------------------------------------------

_HEADING_RE = re.compile(r"^(?:\d{1,2}(?:\.\d{1,2})*)[.)]?\s+\S.{0,140}$")
_NAMED_HEADINGS = {
    "abstract",
    "introduction",
    "related work",
    "background",
    "method",
    "methods",
    "methodology",
    "approach",
    "experiments",
    "experimental setup",
    "evaluation",
    "results",
    "discussion",
    "conclusion",
    "conclusions",
    "references",
    "appendix",
    "acknowledgments",
    "acknowledgements",
}


def extract_sections(text: str) -> list[dict[str, Any]]:
    """Extract lightweight section spans from extracted text.

    PDFs do not carry a single reliable heading representation, so this is a
    deliberately conservative line-based heuristic: numbered headings and a
    small set of conventional names.  Wrong headings only affect locator
    quality, never quote verification.
    """

    matches: list[tuple[int, str]] = []
    offset = 0
    for raw_line in text.splitlines(keepends=True):
        stripped = raw_line.strip()
        if 0 < len(stripped) <= 180 and not stripped.endswith("."):
            lowered = stripped.casefold().rstrip(":")
            if _HEADING_RE.match(stripped) or lowered in _NAMED_HEADINGS:
                matches.append((offset, stripped[:200]))
        offset += len(raw_line)
    sections: list[dict[str, Any]] = []
    for position, (start, title) in enumerate(matches):
        end = matches[position + 1][0] if position + 1 < len(matches) else len(text)
        sections.append({"title": title, "start": start, "end": end})
    return sections


def locator_at(
    text: str,
    index: dict[str, Any] | None,
    char_start: int,
    char_end: int | None = None,
) -> dict[str, Any]:
    """Build a page/section/paragraph locator for a character span."""

    index = index or {}
    start = max(0, min(int(char_start), len(text)))
    end = min(len(text), max(start, int(char_end if char_end is not None else start)))
    locator: dict[str, Any] = {"char_start": start, "char_end": end}

    page_number: int | None = None
    for page in index.get("pages") or []:
        if not isinstance(page, dict):
            continue
        page_start = int(page.get("start") or 0)
        page_end = int(page.get("end") or 0)
        if page_start <= start < page_end or (start == page_end and page_end == page_start):
            page_number = int(page.get("page") or 0) or None
            break
    if page_number is not None:
        locator["page"] = page_number

    for section in index.get("sections") or []:
        if not isinstance(section, dict):
            continue
        section_start = int(section.get("start") or 0)
        section_end = int(section.get("end") or 0)
        if section_start <= start < section_end:
            locator["section"] = section.get("title")
            break

    targets = [target for span in index.get("citation_spans") or []
               if span["start"] < end and start < span["end"] for target in span["targets"]]
    if targets:
        locator["citation_targets"] = list(dict.fromkeys(targets))
    prefix = text[:start]
    paragraph = len(re.findall(r"\n[ \t]*\n", prefix)) + 1
    locator["paragraph"] = paragraph
    return locator


def _pages_from_form_feeds(raw: str) -> tuple[str, list[dict[str, int]]]:
    segments = raw.split("\f")
    if segments and segments[-1] == "":
        segments = segments[:-1]
    chunks: list[str] = []
    pages: list[dict[str, int]] = []
    cursor = 0
    for position, segment in enumerate(segments):
        if position:
            chunks.append("\n")
            cursor += 1
        start = cursor
        chunks.append(segment)
        cursor += len(segment)
        pages.append({"page": position + 1, "start": start, "end": cursor})
    return "".join(chunks), pages


# ---------------------------------------------------------------------------
# Parsers
# ---------------------------------------------------------------------------


class Parser(Protocol):
    name: str
    parser_version: str

    def available(self) -> bool: ...

    async def parse(self, data: bytes) -> ParseResult: ...


class PymupdfParser:
    name = "pymupdf"

    def __init__(self) -> None:
        self._module: Any | None = None
        self.parser_version = "unknown"
        try:
            module = importlib.import_module("pymupdf")
        except ImportError:  # pragma: no cover - depends on environment
            try:
                module = importlib.import_module("fitz")
            except ImportError:
                module = None
        self._module = module
        if module is not None:
            version = getattr(module, "__version__", None) or getattr(
                module, "VersionBind", None
            )
            self.parser_version = str(version) if version else "unknown"

    def available(self) -> bool:
        return self._module is not None

    def _parse_sync(self, data: bytes) -> ParseResult:
        module = self._module
        if module is None:  # pragma: no cover - guarded by available()
            raise UpstreamError("PyMuPDF is not installed")
        document = module.open(stream=data, filetype="pdf")
        try:
            chunks: list[str] = []
            pages: list[dict[str, int]] = []
            cursor = 0
            for position, page in enumerate(document):
                if position:
                    chunks.append("\n\n")
                    cursor += 2
                page_text = page.get_text("text") or ""
                start = cursor
                chunks.append(page_text)
                cursor += len(page_text)
                pages.append({"page": position + 1, "start": start, "end": cursor})
            text = "".join(chunks)
        finally:
            document.close()
        return ParseResult(
            text=text,
            parser=self.name,
            parser_version=self.parser_version,
            pages=pages,
            sections=extract_sections(text),
        )

    async def parse(self, data: bytes) -> ParseResult:
        return await asyncio.to_thread(self._parse_sync, data)


class PdftotextParser:
    name = "pdftotext"
    _version: str | None = None

    def __init__(self) -> None:
        self._binary = shutil.which("pdftotext")
        if PdftotextParser._version is None:
            PdftotextParser._version = self._detect_version()
        self.parser_version = PdftotextParser._version or "unknown"

    @staticmethod
    def _detect_version() -> str:
        binary = shutil.which("pdftotext")
        if not binary:
            return "unknown"
        try:
            result = subprocess.run(
                [binary, "-v"],
                capture_output=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return "unknown"
        output = (result.stderr or result.stdout or b"").decode("utf-8", "replace")
        match = re.search(r"pdftotext version\s+([0-9][^\s]*)", output, re.IGNORECASE)
        return match.group(1) if match else "unknown"

    def available(self) -> bool:
        return bool(self._binary)

    def _parse_sync(self, data: bytes) -> ParseResult:
        if not self._binary:
            raise UpstreamError("pdftotext is not installed")
        try:
            result = subprocess.run(
                [self._binary, "-layout", "-", "-"],
                input=data,
                capture_output=True,
                timeout=55,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RequestTimeout("pdftotext timed out") from exc
        except OSError as exc:
            raise UpstreamError(f"pdftotext failed to start: {exc}") from exc
        if result.returncode != 0:
            message = (result.stderr or b"").decode("utf-8", "replace").strip()
            raise UpstreamError(
                "pdftotext failed",
                details={"returncode": result.returncode, "stderr": message[:500]},
            )
        text, pages = _pages_from_form_feeds(result.stdout.decode("utf-8", "replace"))
        return ParseResult(
            text=text,
            parser=self.name,
            parser_version=self.parser_version,
            pages=pages,
            sections=extract_sections(text),
        )

    async def parse(self, data: bytes) -> ParseResult:
        return await asyncio.to_thread(self._parse_sync, data)


class GrobidParser:
    name = "grobid"

    def __init__(self, runtime: Any) -> None:
        self._runtime = runtime
        base = getattr(getattr(runtime, "config", None), "grobid_url", None)
        self._base_url = str(base).rstrip("/") if base else None
        # GROBID does not expose a stable parser version in the TEI payload;
        # report the service contract version rather than inventing one.
        self.parser_version = "tei"
        self._contexts = getattr(getattr(runtime, "config", None), "grobid_context_extraction", True)

    def available(self) -> bool:
        return bool(self._base_url)

    async def _post(self, data: bytes) -> bytes:
        if not self._base_url:
            raise UpstreamError("GROBID is not configured")
        try:
            import httpx2 as httpx  # type: ignore[import-not-found]
        except ImportError:  # pragma: no cover - environment fallback
            try:
                import httpx  # type: ignore[no-redef]
            except ImportError as exc:  # pragma: no cover
                raise UpstreamError("no HTTP client available for GROBID") from exc

        timeout = float(getattr(self._runtime.config, "pdf_timeout_s", 60.0))
        url = self._base_url + "/api/processFulltextDocument"
        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
                response = await client.post(
                    url,
                    files={"input": ("paper.pdf", data, "application/pdf")},
                    data={
                        "consolidateCitations": "1" if self._contexts else "0",
                        "includeRawCitations": "1" if self._contexts else "0",
                    },
                    headers={"Accept": "application/xml"},
                )
        except httpx.TimeoutException as exc:
            raise RequestTimeout("GROBID request timed out") from exc
        except httpx.RequestError as exc:  # type: ignore[union-attr]
            raise UpstreamError(f"GROBID request failed: {type(exc).__name__}") from exc
        status = int(response.status_code)
        if status == 429:
            raise RateLimited("GROBID rate limit exceeded")
        if status >= 500:
            raise UpstreamError("GROBID server error", details={"status": status})
        if not 200 <= status < 300:
            raise UpstreamError(
                "GROBID rejected the request",
                details={"status": status},
            )
        if len(response.content) > 20 * 1024 * 1024:
            raise UpstreamError("GROBID response exceeds the size limit")
        return response.content

    @staticmethod
    def _local_name(tag: str) -> str:
        return tag.rsplit("}", 1)[-1].lower()

    def _parse_tei(self, payload: bytes) -> ParseResult:
        try:
            root = ET.fromstring(payload)
        except ET.ParseError as exc:
            raise UpstreamError(f"GROBID returned invalid TEI XML: {exc}") from exc

        chunks: list[str] = []
        cursor = 0
        pages: list[dict[str, int]] = []
        page_number = 1
        page_start = 0

        def append(text: str) -> None:
            nonlocal cursor
            text = text.strip()
            if not text:
                return
            if chunks:
                chunks.append("\n\n")
                cursor += 2
            chunks.append(text)
            cursor += len(text)

        spans = []

        def collect_refs(element: Any, start: int) -> int:
            # Traverse mixed TEI content in the same order as itertext().
            pos = start + len(element.text or "")
            for node in element:
                pos = collect_refs(node, pos) + len(node.tail or "")
            if self._local_name(element.tag) == "ref" and element.get("type") == "bibr":
                targets = (element.get("target") or "").split()
                if targets and pos > start:
                    spans.append({"start": start, "end": pos, "targets": targets})
            return pos

        def walk(element: Any) -> None:
            nonlocal page_number, page_start
            for child in element:
                tag = self._local_name(child.tag)
                if tag == "pb":
                    page_end = cursor
                    pages.append(
                        {"page": page_number, "start": page_start, "end": page_end}
                    )
                    page_number += 1
                    page_start = cursor
                elif tag in {"p", "head", "item", "note", "title", "figure", "figdesc"}:
                    raw = "".join(child.itertext())
                    append(raw)
                    if self._contexts and raw.strip():
                        collect_refs(child, cursor - len(raw.rstrip()))
                else:
                    walk(child)

        body = None
        for element in root.iter():
            if self._local_name(element.tag) == "body":
                body = element
                break
        if body is not None:
            walk(body)
        else:  # No TEI body: fall back to all textual nodes.
            append("".join(root.itertext()))
        pages.append({"page": page_number, "start": page_start, "end": cursor})
        text = "".join(chunks)
        return ParseResult(
            text=text,
            parser=self.name,
            parser_version=self.parser_version,
            pages=pages,
            sections=extract_sections(text),
            citation_spans=spans,
        )

    async def parse(self, data: bytes) -> ParseResult:
        semaphore = getattr(self._runtime, "grobid_semaphore", None)
        if semaphore is not None:
            async with semaphore:
                payload = await self._post(data)
        else:  # pragma: no cover - Runtime always exposes the semaphore
            payload = await self._post(data)
        return await asyncio.to_thread(self._parse_tei, payload)


# ---------------------------------------------------------------------------
# Text-only documents (S2 native full text)
# ---------------------------------------------------------------------------


def parse_text_document(
    text: str,
    *,
    parser: str = "s2_native",
    parser_version: str = "s2",
) -> ParseResult:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return ParseResult(
        text=text,
        parser=parser,
        parser_version=parser_version,
        pages=[{"page": 1, "start": 0, "end": len(text)}],
        sections=extract_sections(text),
    )


# ---------------------------------------------------------------------------
# Parser chain selection
# ---------------------------------------------------------------------------

PDF_PARSER_NAMES = ("pymupdf", "pdftotext", "grobid")


def select_parsers(requested: str, runtime: Any) -> list[Parser]:
    """Return the parser chain to try for one PDF.

    ``auto`` uses PyMuPDF → pdftotext → GROBID (when configured).  An explicit
    parser returns only that parser; the fulltext service records a parse
    attempt failure if it is unavailable.
    """

    grobid = GrobidParser(runtime)
    available = {
        "pymupdf": PymupdfParser(),
        "pdftotext": PdftotextParser(),
        "grobid": grobid,
    }
    if requested and requested != "auto":
        parser = available.get(requested)
        return [parser] if parser is not None else []
    parsers = [available["pymupdf"], available["pdftotext"]]
    if getattr(getattr(runtime, "config", None), "grobid_context_extraction", True):
        parsers.append(grobid)
    return parsers


def explicit_pdf_parser(requested: str) -> bool:
    return requested in PDF_PARSER_NAMES


__all__ = [
    "GrobidParser",
    "ParseResult",
    "Parser",
    "PdftotextParser",
    "PymupdfParser",
    "PDF_PARSER_NAMES",
    "explicit_pdf_parser",
    "extract_sections",
    "locator_at",
    "normalize_text",
    "normalize_with_map",
    "parse_text_document",
    "select_parsers",
]
