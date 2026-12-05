"""Budget accounting for one session."""

from __future__ import annotations

import time
from typing import Any

from .errors import BudgetExhausted
from .models import Budget, BudgetStatus


class BudgetTracker:
    def __init__(self, budget: Budget, *, started_at: float | None = None) -> None:
        self.budget = budget
        self.started_at = started_at if started_at is not None else time.monotonic()
        self.llm_calls = 0
        self.llm_tokens = 0
        self.tool_calls = 0
        self.triage_llm_calls = 0
        self.s2_requests = 0
        self.arxiv_requests = 0
        self.openalex_usd = 0.0
        self._exhausted_reason: str | None = None

    @property
    def elapsed_s(self) -> float:
        return max(0.0, time.monotonic() - self.started_at)

    @property
    def exhausted(self) -> bool:
        return self._exhausted_reason is not None

    @property
    def exhausted_reason(self) -> str | None:
        return self._exhausted_reason

    def check_wall(self) -> None:
        if self.elapsed_s > self.budget.max_wall_minutes * 60:
            self._exhaust("max_wall_minutes")
            raise BudgetExhausted(
                "wall-clock budget exhausted",
                details={"limit": self.budget.max_wall_minutes, "elapsed_s": round(self.elapsed_s, 3)},
            )

    def check_llm_call(self, *, triage: bool = False) -> None:
        self._check_not_exhausted()
        self.check_wall()
        if self.llm_calls >= self.budget.max_llm_calls:
            self._exhaust("max_llm_calls")
            raise BudgetExhausted(
                "LLM call budget exhausted",
                details={"limit": self.budget.max_llm_calls, "used": self.llm_calls},
            )
        if triage and self.triage_llm_calls >= self.budget.max_triage_llm_calls:
            self._exhaust("max_triage_llm_calls")
            raise BudgetExhausted(
                "triage LLM call budget exhausted",
                details={"limit": self.budget.max_triage_llm_calls, "used": self.triage_llm_calls},
            )

    def record_llm_call(self, *, total_tokens: int, triage: bool = False) -> None:
        self.llm_calls += 1
        self.llm_tokens += max(0, int(total_tokens))
        if triage:
            self.triage_llm_calls += 1
        if self.llm_tokens > self.budget.max_llm_tokens:
            self._exhaust("max_llm_tokens")
        if self.llm_calls >= self.budget.max_llm_calls:
            self._exhaust("max_llm_calls")

    def check_tool_call(self) -> None:
        self._check_not_exhausted()
        self.check_wall()
        if self.tool_calls >= self.budget.max_tool_calls:
            self._exhaust("max_tool_calls")
            raise BudgetExhausted(
                "tool call budget exhausted",
                details={"limit": self.budget.max_tool_calls, "used": self.tool_calls},
            )

    def record_tool_call(self) -> None:
        self.tool_calls += 1
        if self.tool_calls >= self.budget.max_tool_calls:
            self._exhaust("max_tool_calls")

    def record_api_request(self, provider: str, *, count: int = 1, cost_usd: float = 0.0) -> None:
        provider_lower = provider.lower()
        if provider_lower in {"semantic_scholar", "s2"}:
            self.s2_requests += count
            if self.s2_requests >= self.budget.max_s2_requests:
                self._exhaust("max_s2_requests")
        elif provider_lower == "arxiv":
            self.arxiv_requests += count
            if self.arxiv_requests >= self.budget.max_arxiv_requests:
                self._exhaust("max_arxiv_requests")
        elif provider_lower == "openalex":
            self.openalex_usd += cost_usd
            if self.openalex_usd >= self.budget.max_openalex_usd:
                self._exhaust("max_openalex_usd")

    def _check_not_exhausted(self) -> None:
        if self._exhausted_reason:
            raise BudgetExhausted(
                f"budget exhausted: {self._exhausted_reason}",
                details={"reason": self._exhausted_reason},
            )

    def _exhaust(self, reason: str) -> None:
        if self._exhausted_reason is None:
            self._exhausted_reason = reason

    def to_status(self) -> BudgetStatus:
        return BudgetStatus(
            elapsed_s=round(self.elapsed_s, 3),
            llm_calls=self.llm_calls,
            llm_tokens=self.llm_tokens,
            tool_calls=self.tool_calls,
            triage_llm_calls=self.triage_llm_calls,
            s2_requests=self.s2_requests,
            arxiv_requests=self.arxiv_requests,
            openalex_usd=round(self.openalex_usd, 6),
        )

    def snapshot(self) -> dict[str, Any]:
        return self.to_status().model_dump(mode="json")
