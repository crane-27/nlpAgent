"""Pydantic models for the session protocol, status and events."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SCHEMA_VERSION = "1.0"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Phase(StrEnum):
    CREATED = "CREATED"
    RESOLVING_SCHOLAR = "RESOLVING_SCHOLAR"
    NEEDS_DISAMBIGUATION = "NEEDS_DISAMBIGUATION"
    SELECTING_WORKS = "SELECTING_WORKS"
    COLLECTING_CITATIONS = "COLLECTING_CITATIONS"
    TRIAGING_CITATIONS = "TRIAGING_CITATIONS"
    ENRICHING_IMPACT = "ENRICHING_IMPACT"
    FETCHING_FULLTEXT = "FETCHING_FULLTEXT"
    RECORDING_EVIDENCE = "RECORDING_EVIDENCE"
    WRITING_REPORT = "WRITING_REPORT"
    FINALIZING = "FINALIZING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"


PHASE_ORDER: tuple[Phase, ...] = (
    Phase.CREATED,
    Phase.RESOLVING_SCHOLAR,
    Phase.NEEDS_DISAMBIGUATION,
    Phase.SELECTING_WORKS,
    Phase.COLLECTING_CITATIONS,
    Phase.ENRICHING_IMPACT,
    Phase.TRIAGING_CITATIONS,
    Phase.FETCHING_FULLTEXT,
    Phase.RECORDING_EVIDENCE,
    Phase.WRITING_REPORT,
    Phase.FINALIZING,
    Phase.COMPLETED,
)


class LifecycleState(StrEnum):
    CREATED = "created"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Confidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class MatchInfo(StrictModel):
    confidence: Confidence = Confidence.LOW
    reasons: list[str] = Field(default_factory=list)


class ScholarInput(StrictModel):
    name: str | None = None
    orcid: str | None = None
    affiliation: str | None = None
    homepage: str | None = None
    aliases: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _require_name_or_orcid(self) -> "ScholarInput":
        if not (self.name and self.name.strip()) and not (self.orcid and self.orcid.strip()):
            raise ValueError("scholar.name or scholar.orcid is required")
        return self

    def cleaned(self) -> dict[str, object]:
        return self.model_dump(exclude_none=True, exclude_defaults=True)


class Scope(StrictModel):
    year_from: int = 2015
    year_to: int = 2026
    citation_year_from: int | None = Field(default=None, ge=1000, le=3000)
    citation_year_to: int | None = Field(default=None, ge=1000, le=3000)
    max_works: int = Field(default=5, ge=1, le=20)
    max_citations_per_work: int = Field(default=50, ge=1, le=100)
    max_fulltexts: int = Field(default=30, ge=0, le=200)
    fulltexts_per_work: int = Field(default=5, ge=1, le=100)
    max_fulltext_downloads: int = Field(default=60, ge=0, le=2000)
    fulltext_timeout_s: int = Field(default=45, ge=1, le=600)
    fulltext_concurrency: int = Field(default=3, ge=1, le=8)
    reuse_fulltext_cache: bool = True
    fulltext_backfill: bool = True
    triage_top_k: int = Field(default=20, ge=1, le=100)
    work_author_role_policy: Literal["plan_c", "include_corresponding", "any"] = "plan_c"
    include_ecosystem: bool = False
    enable_independence_audit: bool = False
    enable_critic_review: bool = False

    @field_validator("citation_year_from", "citation_year_to", mode="before")
    @classmethod
    def _blank_year(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @model_validator(mode="after")
    def _check_years(self) -> "Scope":
        if (self.citation_year_from is not None and self.citation_year_to is not None
                and self.citation_year_from > self.citation_year_to):
            raise ValueError("被引检索起始年份不能晚于截止年份")
        if self.year_from > self.year_to:
            raise ValueError("scope.year_from must be <= scope.year_to")
        return self


class Budget(StrictModel):
    max_wall_minutes: float = Field(default=360, gt=0)
    max_llm_calls: int = Field(default=1000, ge=0)
    max_llm_tokens: int = Field(default=100_000_000, ge=0)
    max_tool_calls: int = Field(default=3000, ge=0)
    max_triage_llm_calls: int = Field(default=200, ge=0)
    max_s2_requests: int = Field(default=2000, ge=0)
    max_openalex_usd: float = Field(default=20.0, ge=0)
    max_arxiv_requests: int = Field(default=500, ge=0)


class SessionRequest(StrictModel):
    schema_version: str = SCHEMA_VERSION
    scholar: ScholarInput
    scope: Scope = Field(default_factory=Scope)
    budget: Budget = Field(default_factory=Budget)
    focus: list[str] = Field(default_factory=list)
    watchlist: list[str] = Field(default_factory=list)
    evidence_harness: Literal["staged", "abstract", "generic", "single"] = "staged"

    @field_validator("focus", "watchlist", mode="before")
    @classmethod
    def _coerce_string_list(cls, value: object) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            stripped = value.strip()
            return [stripped] if stripped else []
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return value  # type: ignore[return-value]


class ScholarCandidate(StrictModel):
    author_id: str
    name: str
    aliases: list[str] = Field(default_factory=list)
    orcid: str | None = None
    affiliations: list[str] = Field(default_factory=list)
    homepage: str | None = None
    works_count: int | None = None
    cited_by_count: int | None = None
    h_index: int | None = None
    sources: list[str] = Field(default_factory=list)
    match: MatchInfo = Field(default_factory=MatchInfo)


class CurrentWork(StrictModel):
    paper_id: str | None = None
    citations_done: int = 0
    citations_total: int = 0


class Progress(StrictModel):
    works_done: int = 0
    works_total: int = 0
    current_work: CurrentWork = Field(default_factory=CurrentWork)
    citations_scanned: int = 0
    citations_returned: int = 0
    fulltexts_done: int = 0
    fulltexts_total: int = 0
    fulltext_cache_hits: int = 0
    fulltext_download_attempts: int = 0
    fulltext_failures: int = 0
    evidence_count: int = 0


class BudgetStatus(StrictModel):
    elapsed_s: float = 0
    llm_calls: int = 0
    llm_tokens: int = 0
    tool_calls: int = 0
    triage_llm_calls: int = 0
    s2_requests: int = 0
    arxiv_requests: int = 0
    openalex_usd: float = 0


class LastError(StrictModel):
    code: str
    message: str
    retryable: bool = False
    phase: str | None = None
    at: str | None = None


class SessionStatus(StrictModel):
    schema_version: str = SCHEMA_VERSION
    session_id: str
    state: LifecycleState = LifecycleState.CREATED
    phase: Phase = Phase.CREATED
    provider_mode: str = "unknown"
    progress: Progress = Field(default_factory=Progress)
    budget: BudgetStatus = Field(default_factory=BudgetStatus)
    last_error: LastError | None = None
    candidates: list[ScholarCandidate] = Field(default_factory=list)
    selected_scholar: ScholarCandidate | None = None
    heartbeat_at: str | None = None
    seq: int = 0


class ToolResponseMeta(StrictModel):
    request_id: str | None = None
    provider: str | None = None
    cached: bool | None = None
    fetched_at: str | None = None
    cost_usd: float | None = None


class ToolResponseEnvelope(StrictModel):
    ok: bool
    data: dict | list | None = None
    error: dict | None = None
    meta: dict = Field(default_factory=dict)


class EvidenceStatus(StrEnum):
    VERIFIED = "verified"
    NEEDS_REVIEW = "needs_review"


class Relation(StrEnum):
    METHOD_USE = "method_use"
    EXTENSION = "extension"
    POSITIVE_EVALUATION = "positive_evaluation"
    DATA_REUSE = "data_reuse"
    BACKGROUND = "background"
    LIMITATION = "limitation"
    UNKNOWN = "unknown"


class Verification(StrEnum):
    FULLTEXT = "fulltext"
    ABSTRACT = "abstract"
    METADATA_ONLY = "metadata_only"


ReasoningReplay = Literal["tool_loop", "always", "never"]
