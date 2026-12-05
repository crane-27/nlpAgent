"""Writer MCP service: session-scoped ``report.md`` read/write/edit.

All paths come from :mod:`src.mcp_tools.paths`; the service never accepts an
arbitrary filesystem path.  Writes are atomic, validation runs through the
shared :mod:`src.mcp_tools.report_rules` predicate, and a failed validation or
size check leaves the previous report untouched.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from ..core.errors import InvalidArgument
from ..utils import sha256_text
from . import paths
from .contracts import WriterService
from .envelope import ToolResult
from .report_rules import ReportValidation, validate_report
from .runtime import Runtime
from .schemas import EditReportInput, ReadReportInput, WriteReportInput


class WriterServiceImpl(WriterService):
    """Concrete :class:`contracts.WriterService` backed by one session dir."""

    def __init__(self, runtime: Runtime, *, session_id: str | None = None) -> None:
        self.runtime = runtime
        self._session_id = (
            session_id
            or getattr(runtime, "session_id", None)
            or os.environ.get("CITEAGENT_SESSION_ID")
            or None
        )

    def _check_session(self, session_id: str) -> None:
        """Keep report tools inside the session this MCP process was started for."""

        if not self._session_id:
            raise InvalidArgument(
                "report tools require a bound session",
                details={
                    "reason": "session_id_required",
                    "hint": "set runtime.session_id or CITEAGENT_SESSION_ID",
                },
            )
        if session_id != self._session_id:
            raise InvalidArgument(
                "report tools may only access the current session",
                details={
                    "reason": "session_mismatch",
                    "expected": self._session_id,
                    "received": session_id,
                },
            )

    # ------------------------------------------------------------------
    # Public tools
    # ------------------------------------------------------------------
    async def write_report(self, payload: WriteReportInput) -> ToolResult:
        self._check_session(payload.session_id)
        encoded = payload.markdown.encode("utf-8")
        self._check_size(encoded)
        report_path = paths.writable_path(
            self.runtime.config.runs_dir, payload.session_id, "report.md"
        )
        async with self.runtime.report_lock(payload.session_id):
            if report_path.exists() and not payload.overwrite:
                raise InvalidArgument(
                    "report.md already exists; pass overwrite=true to replace it",
                    details={
                        "path": paths.relative_session_path(payload.session_id, "report.md"),
                        "overwrite": False,
                    },
                )
            validation = self._validate(payload.session_id, payload.markdown)
            written = paths.write_text(
                report_path, payload.markdown, max_bytes=paths.REPORT_MAX_BYTES
            )
            return ToolResult(
                data={
                    "path": paths.relative_session_path(payload.session_id, "report.md"),
                    "bytes": written,
                    "cited_evidence_ids": list(validation.cited_evidence_ids),
                    "warnings": list(validation.warnings),
                }
            )

    async def read_report(self, payload: ReadReportInput) -> ToolResult:
        self._check_session(payload.session_id)
        report_path = paths.writable_path(
            self.runtime.config.runs_dir, payload.session_id, "report.md"
        )
        async with self.runtime.report_lock(payload.session_id):
            text = paths.read_text(report_path)
            total_bytes = len(text.encode("utf-8"))
            start = payload.offset
            end = start + payload.max_chars
            content = text[start:end]
            truncated = end < len(text)
            return ToolResult(
                data={
                    "path": paths.relative_session_path(payload.session_id, "report.md"),
                    "content": content,
                    "bytes": total_bytes,
                    "sha256": sha256_text(text),
                    "truncated": truncated,
                    "next_offset": end if truncated else None,
                }
            )

    async def edit_report(self, payload: EditReportInput) -> ToolResult:
        self._check_session(payload.session_id)
        report_path = paths.writable_path(
            self.runtime.config.runs_dir, payload.session_id, "report.md"
        )
        async with self.runtime.report_lock(payload.session_id):
            text = paths.read_text(report_path)
            actual_count = text.count(payload.find)
            if actual_count != payload.expected_count:
                raise InvalidArgument(
                    "expected_count does not match the number of literal matches",
                    details={
                        "expected_count": payload.expected_count,
                        "actual_count": actual_count,
                        "find": payload.find,
                    },
                )

            edited = text.replace(payload.find, payload.replace)
            self._check_size(edited.encode("utf-8"))

            temp_path = self._write_temp(report_path, edited)
            try:
                # Re-read the temp file so validation happens on exactly the
                # bytes that will replace the report.
                written_text = temp_path.read_text(encoding="utf-8")
                self._check_size(written_text.encode("utf-8"))
                self._validate(payload.session_id, written_text)
                os.replace(temp_path, report_path)
                temp_path = None
            finally:
                if temp_path is not None:
                    try:
                        temp_path.unlink()
                    except FileNotFoundError:
                        pass

            return ToolResult(
                data={
                    "path": paths.relative_session_path(payload.session_id, "report.md"),
                    "replacements": actual_count,
                }
            )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _validate(self, session_id: str, markdown: str) -> ReportValidation:
        evidence = self._load_evidence(session_id)
        validation = validate_report(markdown, evidence, session_id=session_id)
        if not validation.ok:
            raise validation.to_error()
        return validation

    def _load_evidence(self, session_id: str) -> list[object]:
        evidence_path = paths.writable_path(
            self.runtime.config.runs_dir, session_id, "evidence.json"
        )
        if not evidence_path.exists():
            return []
        document = paths.read_json(evidence_path)
        document_session = document.get("session_id")
        if document_session not in (None, session_id):
            raise InvalidArgument(
                "evidence.json belongs to a different session",
                details={"expected": session_id, "actual": document_session},
            )
        evidence = document.get("evidence")
        if not isinstance(evidence, list):
            raise InvalidArgument("evidence.json must contain an evidence array")
        return evidence

    @staticmethod
    def _check_size(encoded: bytes) -> None:
        if len(encoded) > paths.REPORT_MAX_BYTES:
            raise InvalidArgument(
                "report.md exceeds the maximum size",
                details={"bytes": len(encoded), "max_bytes": paths.REPORT_MAX_BYTES},
            )

    @staticmethod
    def _write_temp(report_path: Path, text: str) -> Path:
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{report_path.name}.", suffix=".tmp", dir=report_path.parent
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
        except BaseException:
            try:
                tmp_path.unlink()
            except FileNotFoundError:
                pass
            raise
        return tmp_path


__all__ = ["WriterServiceImpl"]
