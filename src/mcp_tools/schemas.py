"""Strict Pydantic input contracts for the citeAgent MCP tools."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field, model_validator

from ..core.models import (
    EvidenceStatus,
    Relation,
    StrictModel,
    Verification,
)

SESSION_ID_PATTERN = r"^ses_[A-Za-z0-9]+$"
SHA256_PATTERN = r"^sha256:[0-9a-f]{64}$"
EVIDENCE_ID_PATTERN = r"^E\d{4,}$"


class ResolveFacultyInput(StrictModel):
    query: str = Field(min_length=1, max_length=300)
    affiliation: str | None = Field(default=None, max_length=500)


class SearchScholarsInput(StrictModel):
    name: str | None = Field(default=None, max_length=300)
    orcid: str | None = Field(default=None, max_length=64)
    affiliation: str | None = Field(default=None, max_length=500)
    homepage: str | None = Field(default=None, max_length=1000)
    limit: int = Field(default=10, ge=1, le=20)

    @model_validator(mode="after")
    def _require_name_or_orcid(self) -> "SearchScholarsInput":
        if not (self.name and self.name.strip()) and not (self.orcid and self.orcid.strip()):
            raise ValueError("name or orcid is required")
        return self


class GetScholarInput(StrictModel):
    author_id: str = Field(min_length=1, max_length=200)


class GetAuthorsInput(StrictModel):
    author_ids: list[str] = Field(min_length=1, max_length=50)


class VerifyScholarPrestigeInput(StrictModel):
    name: str = Field(min_length=1, max_length=300)
    author_id: str | None = Field(default=None, max_length=200)
    orcid: str | None = Field(default=None, max_length=64)
    affiliation: str | None = Field(default=None, max_length=500)


class AnalyzeOpenSourceImpactInput(StrictModel):
    paper_title: str = Field(min_length=1, max_length=500)
    paper_id: str | None = Field(default=None, max_length=500)
    keywords: list[str] = Field(default_factory=list, max_length=10)
    scholar_name: str | None = Field(default=None, max_length=300)
    repo_url: str | None = Field(default=None, max_length=1000)
    max_results: int = Field(default=5, ge=1, le=20)


class ListAuthorWorksInput(StrictModel):
    author_id: str = Field(min_length=1, max_length=200)
    year_from: int | None = Field(default=None, ge=1000, le=3000)
    year_to: int | None = Field(default=None, ge=1000, le=3000)
    sort: Literal["cited_by_count", "year", "title"] = "cited_by_count"
    order: Literal["desc", "asc"] = "desc"
    limit: int = Field(default=50, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _check_years(self) -> "ListAuthorWorksInput":
        if (
            self.year_from is not None
            and self.year_to is not None
            and self.year_from > self.year_to
        ):
            raise ValueError("year_from must be <= year_to")
        return self


class ResolvePaperInput(StrictModel):
    doi: str | None = Field(default=None, max_length=500)
    arxiv_id: str | None = Field(default=None, max_length=100)
    title: str | None = Field(default=None, max_length=1000)
    year: int | None = Field(default=None, ge=1000, le=3000)
    authors: list[str] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def _require_identifier(self) -> "ResolvePaperInput":
        if not any(value and str(value).strip() for value in (self.doi, self.arxiv_id, self.title)):
            raise ValueError("one of doi, arxiv_id or title is required")
        return self


class GetPaperInput(StrictModel):
    paper_id: str = Field(min_length=1, max_length=500)


class ListCitationsInput(StrictModel):
    paper_id: str = Field(min_length=1, max_length=500)
    year_from: int | None = Field(default=None, ge=1000, le=3000)
    year_to: int | None = Field(default=None, ge=1000, le=3000)
    limit: int = Field(default=50, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=2000)
    sort: Literal["is_influential", "citation_count", "year", "provider"] = "is_influential"
    order: Literal["desc", "asc"] = "desc"
    scan_limit: int | None = Field(default=None, ge=1, le=200)
    include_contexts: bool = True
    include_intents: bool = True
    include_abstract: bool = True
    include_tldr: bool = True

    @model_validator(mode="after")
    def _check_years(self) -> "ListCitationsInput":
        if (
            self.year_from is not None
            and self.year_to is not None
            and self.year_from > self.year_to
        ):
            raise ValueError("year_from must be <= year_to")
        return self


class GetFulltextInput(StrictModel):
    paper_id: str = Field(min_length=1, max_length=500)
    version: str | None = Field(default=None, max_length=100)
    source_sha256: str | None = Field(default=None, pattern=SHA256_PATTERN)
    parser: Literal["auto", "pymupdf", "pdftotext", "grobid"] = "auto"
    query: str | None = Field(default=None, max_length=2000)
    section: str | None = Field(default=None, max_length=500)
    max_chars: int = Field(default=4000, ge=200, le=12000)


class SearchWithinPaperInput(StrictModel):
    paper_id: str = Field(min_length=1, max_length=500)
    version: str | None = Field(default=None, max_length=100)
    source_sha256: str | None = Field(default=None, pattern=SHA256_PATTERN)
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=10, ge=1, le=50)
    context_chars: int = Field(default=300, ge=0, le=2000)


class RecordEvidenceInput(StrictModel):
    target_paper_id: str = Field(min_length=1, max_length=500)
    citing_paper_id: str = Field(min_length=1, max_length=500)
    quote: str = Field(default="", max_length=4000)
    locator: dict[str, Any] = Field(default_factory=dict)
    claim_zh: str = Field(min_length=1, max_length=4000)
    relations: list[Relation] = Field(min_length=1, max_length=10)
    source_sha256: str = Field(pattern=SHA256_PATTERN)
    verification: Verification
    needs_review: bool = False
    author_assessment: dict[str, Any] | None = None
    notes: str = Field(default="", max_length=4000)

    @model_validator(mode="after")
    def _check_relations(self) -> "RecordEvidenceInput":
        if len(set(self.relations)) != len(self.relations):
            raise ValueError("relations must not contain duplicates")
        if Relation.UNKNOWN in self.relations and len(self.relations) > 1:
            raise ValueError("unknown must be the only relation")
        if (
            Relation.POSITIVE_EVALUATION in self.relations
            and Relation.LIMITATION in self.relations
        ):
            raise ValueError(
                "positive_evaluation and limitation are contradictory"
            )
        return self


class ListEvidenceInput(StrictModel):
    target_paper_id: str | None = Field(default=None, max_length=500)
    citing_paper_id: str | None = Field(default=None, max_length=500)
    relations_any: list[Relation] = Field(default_factory=list, max_length=10)
    status: EvidenceStatus | None = None
    limit: int = Field(default=200, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


class GetEvidenceInput(StrictModel):
    evidence_id: str = Field(pattern=EVIDENCE_ID_PATTERN)


class WriteReportInput(StrictModel):
    session_id: str = Field(pattern=SESSION_ID_PATTERN)
    markdown: str = Field(min_length=1, max_length=200_000)
    overwrite: bool = False


class ReadReportInput(StrictModel):
    session_id: str = Field(pattern=SESSION_ID_PATTERN)
    offset: int = Field(default=0, ge=0)
    max_chars: int = Field(default=8000, ge=1, le=20_000)


class EditReportInput(StrictModel):
    session_id: str = Field(pattern=SESSION_ID_PATTERN)
    find: str = Field(min_length=1, max_length=20_000)
    replace: str = Field(default="", max_length=20_000)
    expected_count: int = Field(default=1, ge=0, le=1000)
