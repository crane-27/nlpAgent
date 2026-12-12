"""Stable contracts between MCP tool registration, services and providers.

The P1-P5 implementation lanes code against these protocols so they can run in
parallel without importing each other's concrete classes.  The integration
lane wires the concrete providers/services into :class:`Services`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from .envelope import ToolResult
from .schemas import (
    AnalyzeOpenSourceImpactInput,
    EditReportInput,
    GetEvidenceInput,
    GetFulltextInput,
    GetPaperInput,
    GetScholarInput,
    GetAuthorsInput,
    ListAuthorWorksInput,
    ListCitationsInput,
    ListEvidenceInput,
    ReadReportInput,
    RecordEvidenceInput,
    ResolvePaperInput,
    SearchScholarsInput,
    SearchWithinPaperInput,
    VerifyScholarPrestigeInput,
    WriteReportInput,
)


@dataclass
class ProviderUsage:
    provider: str
    count: int = 1
    cost_usd: float = 0.0


@dataclass
class ProviderResponse:
    """One provider call result plus upstream usage accounting.

    ``data`` shapes are documented in ``docs/mcp-contracts.md``.  Providers do
    not return tool envelopes; services merge/normalize provider data and turn
    it into :class:`ToolResult`.
    """

    data: Any
    provider: str
    usage: list[ProviderUsage] = field(default_factory=list)
    cached: bool = False

    @property
    def cost_usd(self) -> float:
        return round(sum(max(0.0, item.cost_usd) for item in self.usage), 8)

    def api_usage(self) -> list[dict[str, Any]]:
        return [
            {
                "provider": item.provider,
                "count": max(0, int(item.count)),
                "cost_usd": round(max(0.0, float(item.cost_usd)), 8),
            }
            for item in self.usage
        ]


class ProviderBundle(Protocol):
    """Facade over Semantic Scholar / OpenAlex / arXiv.

    A provider method may internally call one or more upstream APIs.  It must
    report every request in ``ProviderResponse.usage`` even when the request
    fails and the facade falls back to another source.
    """

    async def search_authors(
        self,
        *,
        name: str | None = None,
        orcid: str | None = None,
        affiliation: str | None = None,
        homepage: str | None = None,
        limit: int = 10,
    ) -> ProviderResponse: ...

    async def get_author(self, author_id: str) -> ProviderResponse: ...

    async def get_authors(self, author_ids: list[str]) -> ProviderResponse: ...

    async def list_author_works(
        self,
        author_id: str,
        *,
        year_from: int | None = None,
        year_to: int | None = None,
        sort: str = "cited_by_count",
        order: str = "desc",
        limit: int = 50,
        cursor: str | None = None,
    ) -> ProviderResponse: ...

    async def search_papers(
        self,
        *,
        title: str | None = None,
        year: int | None = None,
        authors: list[str] | None = None,
        limit: int = 10,
    ) -> ProviderResponse: ...

    async def get_paper(self, paper_id: str) -> ProviderResponse: ...

    async def list_citations(
        self,
        paper_id: str,
        *,
        year_from: int | None = None,
        year_to: int | None = None,
        limit: int = 200,
        cursor: str | None = None,
        include_contexts: bool = True,
        include_intents: bool = True,
        include_abstract: bool = True,
        include_tldr: bool = True,
    ) -> ProviderResponse: ...

    async def fulltext_sources(self, paper_id: str) -> ProviderResponse: ...


class ScholarService(Protocol):
    async def search_scholars(self, payload: SearchScholarsInput) -> ToolResult: ...

    async def get_scholar(self, payload: GetScholarInput) -> ToolResult: ...

    async def get_authors(self, payload: GetAuthorsInput) -> ToolResult: ...

    async def verify_scholar_prestige(
        self, payload: VerifyScholarPrestigeInput
    ) -> ToolResult: ...

    async def analyze_open_source_impact(
        self, payload: AnalyzeOpenSourceImpactInput
    ) -> ToolResult: ...

    async def list_author_works(self, payload: ListAuthorWorksInput) -> ToolResult: ...

    async def resolve_paper(self, payload: ResolvePaperInput) -> ToolResult: ...

    async def get_paper(self, payload: GetPaperInput) -> ToolResult: ...


class CitationService(Protocol):
    async def list_citations(self, payload: ListCitationsInput) -> ToolResult: ...


class FulltextService(Protocol):
    async def get_fulltext(self, payload: GetFulltextInput) -> ToolResult: ...

    async def search_within_paper(self, payload: SearchWithinPaperInput) -> ToolResult: ...


class EvidenceService(Protocol):
    async def record_evidence(self, payload: RecordEvidenceInput) -> ToolResult: ...

    async def list_evidence(self, payload: ListEvidenceInput) -> ToolResult: ...

    async def get_evidence(self, payload: GetEvidenceInput) -> ToolResult: ...


class WriterService(Protocol):
    async def write_report(self, payload: WriteReportInput) -> ToolResult: ...

    async def read_report(self, payload: ReadReportInput) -> ToolResult: ...

    async def edit_report(self, payload: EditReportInput) -> ToolResult: ...


@dataclass
class Services:
    scholar: ScholarService
    citations: CitationService
    fulltext: FulltextService
    evidence: EvidenceService
    writer: WriterService
