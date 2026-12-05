"""Production wiring for the MCP tool services.

The MCP server is started once per session by the orchestrator.  Provider
clients and the five service facades are created once at registration time and
shared by all tool calls in that process.
"""

from __future__ import annotations

from .contracts import Services
from .evidence import EvidenceService
from .providers.bundle import DefaultProviderBundle
from .report import WriterServiceImpl
from .runtime import Runtime
from .search.citations import CitationServiceImpl
from .search.fulltext import FulltextService
from .search.scholars import ScholarServiceImpl


def build_services(runtime: Runtime, *, session_id: str | None = None) -> Services:
    providers = DefaultProviderBundle(runtime)
    effective_session = session_id or getattr(runtime, "session_id", None)
    if effective_session is None:
        import os

        effective_session = os.environ.get("CITEAGENT_SESSION_ID") or None
    return Services(
        scholar=ScholarServiceImpl(runtime, providers),
        citations=CitationServiceImpl(runtime, providers),
        fulltext=FulltextService(runtime, providers),
        evidence=EvidenceService(runtime, session_id=effective_session),
        writer=WriterServiceImpl(runtime, session_id=effective_session),
    )


__all__ = ["build_services"]
