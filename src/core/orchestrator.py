"""Session orchestration: phase dispatch, pause/resume and failure handling."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol

from .budget import BudgetTracker
from ..config import AppConfig, LLMConfig
from .errors import (
    CiteAgentError,
    ErrorCode,
    InternalError,
    InvalidArgument,
    NotFound,
    PhaseNotImplemented,
)
from .llm import LLMClient
from ..utils.mcp_client import MCPClient
from .models import (
    PHASE_ORDER,
    LastError,
    LifecycleState,
    Phase,
    ScholarCandidate,
    SessionRequest,
    SessionStatus,
)
from .session import SessionStore
from ..utils import utc_now


@dataclass
class PhaseOutcome:
    next_phase: Phase | None = None
    paused: bool = False
    candidates: list[ScholarCandidate] = field(default_factory=list)
    error: CiteAgentError | None = None
    message: str | None = None

    @classmethod
    def advance(cls, phase: Phase, message: str | None = None) -> "PhaseOutcome":
        return cls(next_phase=phase, message=message)

    @classmethod
    def pause(
        cls,
        candidates: list[ScholarCandidate],
        message: str | None = None,
    ) -> "PhaseOutcome":
        return cls(
            next_phase=Phase.NEEDS_DISAMBIGUATION,
            paused=True,
            candidates=list(candidates),
            message=message,
        )

    @classmethod
    def fail(cls, error: CiteAgentError) -> "PhaseOutcome":
        return cls(error=error)


@dataclass
class PhaseContext:
    store: SessionStore
    request: SessionRequest
    status: SessionStatus
    budget: BudgetTracker
    llm: LLMClient
    mcp: MCPClient
    config: AppConfig
    selected_scholar: ScholarCandidate | None = None
    citations: dict[str, Any] = field(default_factory=dict)
    state: dict[str, Any] = field(default_factory=dict)
    phase_llms: dict[Phase, LLMClient] = field(default_factory=dict)
    extra_llms: dict[str, LLMClient] = field(default_factory=dict)

    def llm_for(self, phase: Phase) -> LLMClient:
        return self.phase_llms.get(phase, self.llm)

    def llm_for_role(self, role: str) -> LLMClient:
        return self.extra_llms.get(role, self.llm)

    def set_phase(self, phase: Phase, message: str | None = None) -> None:
        self.status.phase = phase
        self.store.append_event(
            {
                "type": "state",
                "state": self.status.state,
                "phase": phase,
                "message": message,
            }
        )
        self.save_status()

    def save_status(self) -> None:
        self._sync_budget_from_events()
        self.status.budget = self.budget.to_status()
        if self.selected_scholar is not None:
            self.status.selected_scholar = self.selected_scholar
        self.store.write_status(self.status)

    def _sync_budget_from_events(self) -> None:
        """Keep status budget counts exact even for injected LLM clients.

        The real LLMClient already updates BudgetTracker, but tests and custom
        clients may not. Event counts are the source of truth for status.
        """
        llm_calls = 0
        triage_calls = 0
        tool_calls = 0
        llm_tokens = 0
        s2_requests = 0
        arxiv_requests = 0
        openalex_usd = 0.0
        for event in self.store.read_events():
            if event.get("type") == "llm_call":
                llm_calls += 1
                if event.get("role") in {"work_selection", "fulltext_supplement"}:
                    triage_calls += 1
                usage = event.get("usage")
                if isinstance(usage, dict):
                    total = usage.get("total_tokens")
                    if total is not None:
                        try:
                            llm_tokens += int(total)
                        except (TypeError, ValueError):
                            pass
                    else:
                        try:
                            llm_tokens += int(usage.get("prompt_tokens") or 0) + int(
                                usage.get("completion_tokens") or 0
                            )
                        except (TypeError, ValueError):
                            pass
            elif event.get("type") == "tool_call":
                tool_calls += 1
                usage = event.get("api_usage")
                if not isinstance(usage, list):
                    continue
                for entry in usage:
                    if not isinstance(entry, dict):
                        continue
                    provider = str(entry.get("provider") or "").lower()
                    try:
                        count = int(entry.get("count") or 0)
                    except (TypeError, ValueError):
                        count = 0
                    try:
                        cost_usd = float(entry.get("cost_usd") or 0.0)
                    except (TypeError, ValueError):
                        cost_usd = 0.0
                    if provider in {"semantic_scholar", "s2"}:
                        s2_requests += count
                    elif provider == "arxiv":
                        arxiv_requests += count
                    elif provider == "openalex":
                        openalex_usd += cost_usd
        self.budget.llm_calls = llm_calls
        self.budget.triage_llm_calls = triage_calls
        self.budget.tool_calls = tool_calls
        self.budget.llm_tokens = llm_tokens
        self.budget.s2_requests = s2_requests
        self.budget.arxiv_requests = arxiv_requests
        self.budget.openalex_usd = openalex_usd

    def write_citations(self) -> None:
        self.store.write_document("citations.json", self.citations)


class PhaseHandler(Protocol):
    phase: Phase
    allowed_tools: set[str]

    async def run(self, ctx: PhaseContext) -> PhaseOutcome: ...  # pragma: no cover


_DEFAULT_PHASE_ORDER: tuple[Phase, ...] = (
    Phase.RESOLVING_SCHOLAR,
    Phase.SELECTING_WORKS,
    Phase.COLLECTING_CITATIONS,
    Phase.ENRICHING_IMPACT,
    Phase.TRIAGING_CITATIONS,
    Phase.FETCHING_FULLTEXT,
    Phase.RECORDING_EVIDENCE,
    Phase.WRITING_REPORT,
    Phase.FINALIZING,
)


class Orchestrator:
    def __init__(
        self,
        config: AppConfig,
        *,
        llm: LLMClient | None = None,
        mcp: MCPClient | None = None,
        phase_llm_configs: Mapping[Phase, LLMConfig] | None = None,
        phase_llms: Mapping[Phase, LLMClient] | None = None,
        extra_llm_configs: Mapping[str, LLMConfig] | None = None,
        extra_llms: Mapping[str, LLMClient] | None = None,
    ) -> None:
        self.config = config
        self._llm = llm
        self._mcp = mcp
        self._phase_llm_configs: dict[Phase, LLMConfig] = dict(phase_llm_configs or {})
        self._phase_llms: dict[Phase, LLMClient] = dict(phase_llms or {})
        self._extra_llm_configs: dict[str, LLMConfig] = dict(extra_llm_configs or {})
        self._extra_llms: dict[str, LLMClient] = dict(extra_llms or {})
        self._handlers: dict[Phase, PhaseHandler] = {}
        self._last_session_id: str | None = None
        self._register_defaults()

    def _register_defaults(self) -> None:
        # Imported lazily so that phases can import PhaseContext/PhaseOutcome
        # from this module without a circular import at module load time.
        from . import phases

        self.register(phases.ResolvingScholarPhase())
        self.register(phases.SelectingWorksPhase())
        self.register(phases.CollectingCitationsPhase())
        self.register(phases.EnrichingImpactPhase())
        self.register(phases.TriagingCitationsPhase())
        self.register(phases.FetchingFulltextPhase())
        self.register(phases.RecordingEvidencePhase())
        self.register(phases.WritingReportPhase())
        self.register(phases.FinalizingPhase())

    def register(self, handler: PhaseHandler) -> None:
        self._handlers[handler.phase] = handler

    async def create(self, request: SessionRequest, session_id: str | None = None) -> SessionStore:
        store = SessionStore.create(self.config.runs_path, session_id)
        self._last_session_id = store.session_id
        payload = {
            "schema_version": "1.0",
            "received_at": utc_now(),
            **request.model_dump(mode="json"),
        }
        store.write_request(payload)
        status = SessionStatus(
            session_id=store.session_id,
            state=LifecycleState.CREATED,
            phase=Phase.CREATED,
            provider_mode=self.config.provider_mode,
            seq=0,
        )
        store.append_event(
            {
                "type": "state",
                "state": status.state,
                "phase": status.phase,
                "message": "session created",
            }
        )
        store.write_status(status)
        return store

    async def run(
        self,
        session_id: str | None = None,
        *,
        stop_after: Phase | None = None,
        archive_recovery: Any = None,
    ) -> SessionStatus:
        sid = session_id or self._last_session_id
        if not sid:
            raise InvalidArgument("run requires a session_id")
        store = SessionStore.open(self.config.runs_path, sid)
        raw_request = store.read_request()
        request = SessionRequest.model_validate(
            {key: value for key, value in raw_request.items() if key in SessionRequest.model_fields}
        )
        status = store.read_status()
        status.provider_mode = self.config.provider_mode

        if archive_recovery is not None:
            if (status.phase != Phase.FAILED or not status.last_error
                    or "402" not in status.last_error.message):
                raise InvalidArgument("expected an interrupted archive session")
            status.phase = Phase(status.last_error.phase)
            store.append_event({"type": "state", "phase": status.phase,
                                "state": LifecycleState.RUNNING, "message": "resume archived 402 checkpoint"})
        if status.phase in (Phase.COMPLETED, Phase.CANCELLED, Phase.FAILED, Phase.BUDGET_EXHAUSTED):
            return status
        if status.phase == Phase.NEEDS_DISAMBIGUATION:
            return status

        budget = BudgetTracker(request.budget)
        llm = self._llm
        owns_mcp = False
        mcp = self._mcp
        # The context exists before LLM/MCP are ready so initialization errors
        # can still be recorded through the normal failure path.
        ctx = PhaseContext(
            store=store,
            request=request,
            status=status,
            budget=budget,
            llm=llm,  # type: ignore[arg-type]
            mcp=mcp,  # type: ignore[arg-type]
            config=self.config,
            selected_scholar=status.selected_scholar,
            citations={},
        )
        if archive_recovery is not None:
            ctx.state["archive_recovery"] = archive_recovery
            budget.started_at -= status.budget.elapsed_s
            ctx._sync_budget_from_events()

        try:
            try:
                if llm is None:
                    llm = LLMClient(
                        self.config.llm,
                        budget=budget,
                        session_id=sid,
                    )
                if mcp is None:
                    if self.config.mcp is None:
                        raise InternalError("no MCP configuration available")
                    env_overrides = {
                        "CITEAGENT_RUNS_DIR": str(self.config.runs_path),
                        "CITEAGENT_CACHE_DIR": str(self.config.cache_path),
                        "CITEAGENT_LOCAL_PDF_DIR": self.config.local_pdf_dir,
                        "CITEAGENT_SESSION_ID": sid,
                        "CITEAGENT_S2_ENABLED": "1" if self.config.s2_enabled else "0",
                        "CITEAGENT_OPENALEX_ENABLED": "1" if self.config.providers.openalex.enabled else "0",
                        "CITEAGENT_GROBID_CONTEXT_EXTRACTION": "1" if self.config.providers.grobid.context_extraction else "0",
                        "CITEAGENT_GROBID_URL": self.config.grobid_url,
                        "CITEAGENT_UNPAYWALL_ENABLED": (
                            "1" if self.config.providers.unpaywall.enabled else "0"
                        ),
                        "CITEAGENT_PRESTIGE_ENABLED": (
                            "1" if self.config.providers.prestige.enabled else "0"
                        ),
                        "CITEAGENT_CORE_ENABLED": "1" if self.config.core_enabled else "0",
                        "CITEAGENT_ECOSYSTEM_ENABLED": (
                            "1" if self.config.ecosystem_enabled else "0"
                        ),
                    }
                    if self.config.s2_api_key:
                        env_overrides["S2_API_KEY"] = self.config.s2_api_key
                    if self.config.openalex_api_key:
                        env_overrides["OPENALEX_API_KEY"] = self.config.openalex_api_key
                    if self.config.openalex_mailto:
                        env_overrides["OPENALEX_MAILTO"] = self.config.openalex_mailto
                    if self.config.unpaywall_email:
                        env_overrides["UNPAYWALL_EMAIL"] = self.config.unpaywall_email
                    if self.config.core_api_key:
                        env_overrides["CORE_API_KEY"] = self.config.core_api_key
                    if self.config.github_token:
                        env_overrides["GITHUB_TOKEN"] = self.config.github_token
                    if self.config.hf_token:
                        env_overrides["HF_TOKEN"] = self.config.hf_token
                    mcp = MCPClient(
                        self.config.mcp,
                        env_overrides=env_overrides,
                        cwd=str(self.config.base_dir),
                    )
                    owns_mcp = True

                if hasattr(mcp, "start") and (
                    owns_mcp or getattr(mcp, "_session", None) is None
                ):
                    await mcp.start()

                citations: dict[str, Any] = {}
                try:
                    citations = store.read_document("citations.json")
                except NotFound:
                    citations = {}
                except InvalidArgument:
                    citations = {}

                ctx.llm = llm  # type: ignore[assignment]
                ctx.mcp = mcp  # type: ignore[assignment]
                ctx.citations = citations
                # Instantiate dedicated per-phase LLM clients (e.g., Gemini for WRITING_REPORT)
                # sharing the same session budget tracker.
                resolved_phase_llms: dict[Phase, LLMClient] = dict(self._phase_llms)
                for phase_key, phase_cfg in self._phase_llm_configs.items():
                    if phase_key not in resolved_phase_llms:
                        resolved_phase_llms[phase_key] = LLMClient(
                            phase_cfg,
                            budget=budget,
                            session_id=sid,
                        )
                ctx.phase_llms = resolved_phase_llms
                resolved_extra_llms: dict[str, LLMClient] = dict(self._extra_llms)
                for role_key, role_cfg in self._extra_llm_configs.items():
                    if role_key not in resolved_extra_llms:
                        resolved_extra_llms[role_key] = LLMClient(
                            role_cfg,
                            budget=budget,
                            session_id=sid,
                        )
                ctx.extra_llms = resolved_extra_llms
            except CiteAgentError as exc:
                return self._fail(ctx, exc)
            except Exception as exc:  # noqa: BLE001 - config/init failures become FAILED
                return self._fail(ctx, InternalError(f"{type(exc).__name__}: {exc}"))

            status.state = LifecycleState.RUNNING
            status.last_error = None
            if status.phase == Phase.CREATED:
                ctx.set_phase(Phase.RESOLVING_SCHOLAR, "开始学者消歧")
            else:
                ctx.save_status()

            handled = 0
            while True:
                phase = status.phase
                handler = self._handlers.get(phase)
                if request.evidence_harness == "single" and phase == Phase.RESOLVING_SCHOLAR:
                    from .ablation import SingleConversationPhase

                    handler = SingleConversationPhase()
                elif request.evidence_harness == "generic" and phase == Phase.RECORDING_EVIDENCE:
                    from .ablation import GenericEvidencePhase

                    handler = GenericEvidencePhase()
                if handler is None:
                    return self._fail(ctx, PhaseNotImplemented(phase.value))

                default_llm = ctx.llm
                active_phase_llm = ctx.phase_llms.get(phase)
                if active_phase_llm is not None:
                    ctx.llm = active_phase_llm
                    model_label = getattr(
                        getattr(active_phase_llm, "config", None), "model", None
                    )
                    if model_label:
                        store.append_event(
                            {
                                "type": "state",
                                "state": status.state,
                                "phase": phase,
                                "message": f"切换专用模型 {model_label} 执行 {phase.value}",
                            }
                        )
                try:
                    outcome = await handler.run(ctx)
                except CiteAgentError as exc:
                    return self._fail(ctx, exc)
                except Exception as exc:  # noqa: BLE001 - surface as a session failure
                    return self._fail(ctx, InternalError(f"{type(exc).__name__}: {exc}"))
                finally:
                    ctx.llm = default_llm

                status.budget = budget.to_status()
                if ctx.selected_scholar is not None:
                    status.selected_scholar = ctx.selected_scholar

                if outcome.error is not None:
                    return self._fail(ctx, outcome.error)
                if outcome.paused:
                    status.state = LifecycleState.PAUSED
                    status.phase = Phase.NEEDS_DISAMBIGUATION
                    status.candidates = list(outcome.candidates)
                    store.append_event(
                        {
                            "type": "state",
                            "state": status.state,
                            "phase": status.phase,
                            "message": outcome.message or "需要人工消歧",
                        }
                    )
                    ctx.save_status()
                    return status
                if outcome.next_phase is None:
                    ctx.save_status()
                    return status

                next_phase = outcome.next_phase
                if next_phase == Phase.COMPLETED:
                    status.state = LifecycleState.COMPLETED
                    status.phase = Phase.COMPLETED
                    store.append_event(
                        {
                            "type": "state",
                            "state": status.state,
                            "phase": status.phase,
                            "message": outcome.message or "session completed",
                        }
                    )
                    ctx.save_status()
                    return status

                ctx.set_phase(next_phase, outcome.message)
                handled += 1
                if stop_after is not None and phase == stop_after:
                    ctx.save_status()
                    return status
                if handled > len(PHASE_ORDER) + 20:
                    return self._fail(
                        ctx,
                        InternalError(
                            "phase dispatch exceeded the expected bound",
                            details={"phase": phase.value},
                        ),
                    )
        finally:
            if owns_mcp and mcp is not None:
                try:
                    await mcp.close()
                except Exception:  # noqa: BLE001 - never mask the session result
                    pass

    def _fail(
        self,
        ctx: PhaseContext,
        error: CiteAgentError,
        *,
        message: str | None = None,
    ) -> SessionStatus:
        previous_phase = ctx.status.phase
        ctx.status.state = LifecycleState.FAILED
        if error.code == ErrorCode.BUDGET_EXHAUSTED:
            ctx.status.phase = Phase.BUDGET_EXHAUSTED
        else:
            ctx.status.phase = Phase.FAILED
        ctx.status.last_error = LastError(
            code=error.code.value,
            message=message or error.message,
            retryable=error.retryable,
            phase=previous_phase.value,
            at=utc_now(),
        )
        ctx.store.append_event(
            {
                "type": "error",
                "code": error.code.value,
                "message": error.message,
                "retryable": error.retryable,
                "phase": previous_phase.value,
                "details": error.details,
            }
        )
        ctx.save_status()
        return ctx.status

    async def disambiguate(self, session_id: str, author_id: str) -> SessionStatus:
        store = SessionStore.open(self.config.runs_path, session_id)
        status = store.read_status()
        if status.phase != Phase.NEEDS_DISAMBIGUATION:
            raise InvalidArgument(
                "session is not waiting for disambiguation",
                details={"phase": status.phase.value},
            )
        selected = None
        for candidate in status.candidates:
            if candidate.author_id == author_id:
                selected = candidate
                break
        if selected is None:
            raise NotFound(
                "author_id is not one of the paused candidates",
                details={"author_id": author_id},
            )
        status.selected_scholar = selected
        status.candidates = []
        status.state = LifecycleState.RUNNING
        status.phase = Phase.SELECTING_WORKS
        store.append_event(
            {
                "type": "state",
                "state": status.state,
                "phase": status.phase,
                "message": f"disambiguated to {author_id}",
            }
        )
        store.write_status(status)
        return status

    async def cancel(self, session_id: str) -> SessionStatus:
        store = SessionStore.open(self.config.runs_path, session_id)
        status = store.read_status()
        status.state = LifecycleState.CANCELLED
        status.phase = Phase.CANCELLED
        store.append_event(
            {
                "type": "state",
                "state": status.state,
                "phase": status.phase,
                "message": "session cancelled",
            }
        )
        store.write_status(status)
        return status
