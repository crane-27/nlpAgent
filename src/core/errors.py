"""Error codes and exceptions shared by the orchestrator and tools."""

from __future__ import annotations

from enum import StrEnum
from typing import Any


class ErrorCode(StrEnum):
    INVALID_ARGUMENT = "INVALID_ARGUMENT"
    NOT_FOUND = "NOT_FOUND"
    RATE_LIMITED = "RATE_LIMITED"
    UPSTREAM_ERROR = "UPSTREAM_ERROR"
    TIMEOUT = "TIMEOUT"
    BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"
    FULLTEXT_UNAVAILABLE = "FULLTEXT_UNAVAILABLE"
    QUOTE_NOT_FOUND = "QUOTE_NOT_FOUND"
    CITATION_EDGE_NOT_FOUND = "CITATION_EDGE_NOT_FOUND"
    SOURCE_MISMATCH = "SOURCE_MISMATCH"
    EVIDENCE_CONFLICT = "EVIDENCE_CONFLICT"
    PATH_FORBIDDEN = "PATH_FORBIDDEN"
    INTERNAL = "INTERNAL"


class CiteAgentError(Exception):
    """Base exception carrying the frozen error-code contract."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        retryable: bool = False,
        retry_after_s: float | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable
        self.retry_after_s = retry_after_s
        self.details = details or {}

    def to_payload(self) -> dict[str, Any]:
        error: dict[str, Any] = {
            "code": self.code.value,
            "message": self.message,
            "retryable": self.retryable,
            "details": self.details,
        }
        if self.retry_after_s is not None:
            error["retry_after_s"] = self.retry_after_s
        return {"ok": False, "error": error}

    def __repr__(self) -> str:  # pragma: no cover - debugging convenience
        return f"{type(self).__name__}(code={self.code.value!r}, message={self.message!r})"


class InvalidArgument(CiteAgentError):
    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(ErrorCode.INVALID_ARGUMENT, message, details=details)


class NotFound(CiteAgentError):
    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(ErrorCode.NOT_FOUND, message, details=details)


class RateLimited(CiteAgentError):
    def __init__(self, message: str, *, retry_after_s: float | None = None, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            ErrorCode.RATE_LIMITED,
            message,
            retryable=True,
            retry_after_s=retry_after_s,
            details=details,
        )


class UpstreamError(CiteAgentError):
    def __init__(
        self,
        message: str,
        *,
        retryable: bool = True,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            ErrorCode.UPSTREAM_ERROR,
            message,
            retryable=retryable,
            details=details,
        )


class RequestTimeout(CiteAgentError):
    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(ErrorCode.TIMEOUT, message, retryable=True, details=details)


class BudgetExhausted(CiteAgentError):
    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(ErrorCode.BUDGET_EXHAUSTED, message, retryable=False, details=details)


class FulltextUnavailable(CiteAgentError):
    def __init__(
        self,
        message: str,
        *,
        retryable: bool = False,
        retry_after_s: float | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            ErrorCode.FULLTEXT_UNAVAILABLE,
            message,
            retryable=retryable,
            retry_after_s=retry_after_s,
            details=details,
        )


class QuoteNotFound(CiteAgentError):
    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(ErrorCode.QUOTE_NOT_FOUND, message, details=details)


class CitationEdgeNotFound(CiteAgentError):
    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(ErrorCode.CITATION_EDGE_NOT_FOUND, message, details=details)


class SourceMismatch(CiteAgentError):
    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(ErrorCode.SOURCE_MISMATCH, message, details=details)


class EvidenceConflict(CiteAgentError):
    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(ErrorCode.EVIDENCE_CONFLICT, message, details=details)


class PathForbidden(CiteAgentError):
    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(ErrorCode.PATH_FORBIDDEN, message, details=details)


class InternalError(CiteAgentError):
    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(ErrorCode.INTERNAL, message, details=details)


class PhaseNotImplemented(InternalError):
    def __init__(self, phase: str) -> None:
        super().__init__(
            f"phase handler is not implemented: {phase}",
            details={"reason": "phase_not_implemented", "phase": phase},
        )


class LLMError(CiteAgentError):
    """An error raised by the LLM transport, mapped to a frozen code."""

    @classmethod
    def from_code(cls, code: ErrorCode, message: str, **kwargs: Any) -> "LLMError":
        error = cls(code, message, **kwargs)
        return error
