"""Bounded LLM <-> MCP tool loop with full trajectory logging."""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any, Iterable

from .budget import BudgetTracker
from ..config import AppConfig
from .conversation import Conversation
from .errors import CiteAgentError, InternalError, InvalidArgument, RequestTimeout
from .llm import LLMClient, LLMResult, response_to_dict, response_usage_tokens
from ..utils.mcp_client import MCPCallResult, MCPClient
from .session import BlobRef, SessionStore
from ..utils import json_dumps, redact, sha256_text, truncate_text


@dataclass
class ToolLoopResult:
    final_text: str
    final_message: dict[str, Any] | None
    steps: int
    llm_seqs: list[int] = field(default_factory=list)
    tool_seqs: list[int] = field(default_factory=list)
    tool_results: list[dict[str, Any]] = field(default_factory=list)
    conversation: Conversation | None = None


def _reasoning_field(message: Any) -> tuple[str | None, str | None]:
    """Return the provider field that carried reasoning, plus its text."""
    for key in ("reasoning_content", "reasoning"):
        value = getattr(message, key, None)
        if value:
            return key, str(value)
    extra = getattr(message, "model_extra", None) or {}
    for key in ("reasoning_content", "reasoning"):
        value = extra.get(key)
        if value:
            return key, str(value)
    return None, None


def _summarize_payload(payload: Any) -> dict[str, Any]:
    if isinstance(payload, dict):
        summary: dict[str, Any] = {}
        if "ok" in payload:
            summary["ok"] = payload["ok"]
        data = payload.get("data")
        if isinstance(data, dict):
            for key in ("candidates", "citations", "works", "evidence", "snippets", "contexts"):
                value = data.get(key)
                if isinstance(value, list):
                    summary[key] = len(value)
            for key in ("total", "scanned", "returned", "deduped", "truncated"):
                if key in data:
                    summary[key] = data[key]
        error = payload.get("error")
        if isinstance(error, dict):
            summary["error_code"] = error.get("code")
        return summary or {"keys": len(payload)}
    if isinstance(payload, list):
        return {"items": len(payload)}
    if isinstance(payload, str):
        return {"chars": len(payload)}
    if payload is None:
        return {"empty": True}
    return {"type": type(payload).__name__}


def _error_envelope(error: CiteAgentError) -> dict[str, Any]:
    return {"ok": False, "error": error.to_payload()["error"], "meta": {}}


_REPORT_TOOLS = {"write_report", "edit_report"}
_LARGE_TEXT_ARGUMENTS = {"markdown", "find", "replace"}


def _normalize_usage(raw_usage: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_usage, list):
        return []
    entries: list[dict[str, Any]] = []
    for item in raw_usage:
        if not isinstance(item, dict) or not item.get("provider"):
            continue
        try:
            count = int(item.get("count", item.get("api_requests", 1)) or 0)
        except (TypeError, ValueError):
            count = 0
        try:
            cost_usd = float(item.get("cost_usd") or 0.0)
        except (TypeError, ValueError):
            cost_usd = 0.0
        entries.append(
            {"provider": str(item["provider"]), "count": count, "cost_usd": cost_usd}
        )
    return entries


def _extract_api_usage(payload: Any) -> list[dict[str, Any]]:
    """Normalize explicit upstream usage from a tool payload.

    ``meta.provider`` is descriptive only: cache hits and internal tools also
    carry a provider name, so inferring one request from it would bill work
    that never touched an upstream API.  Usage is read from ``meta.api_usage``
    and, for older external MCP servers, from ``error.details.usage``.
    """

    if not isinstance(payload, dict):
        return []
    meta = payload.get("meta")
    if isinstance(meta, dict):
        entries = _normalize_usage(meta.get("api_usage"))
        if entries:
            return entries

    error = payload.get("error")
    if isinstance(error, dict):
        details = error.get("details")
        if isinstance(details, dict):
            return _normalize_usage(details.get("usage"))
    return []


def _sanitize_request_for_log(request: dict[str, Any]) -> dict[str, Any]:
    """Never persist full report Markdown or large replacement text."""
    if request.get("name") not in _REPORT_TOOLS:
        return request
    arguments = request.get("arguments")
    if not isinstance(arguments, dict):
        return request
    sanitized: dict[str, Any] = {}
    for key, value in arguments.items():
        if key in _LARGE_TEXT_ARGUMENTS and isinstance(value, str):
            sanitized[key] = {"chars": len(value), "sha256": sha256_text(value)}
        else:
            sanitized[key] = value
    return {"name": request["name"], "arguments": sanitized}


def log_llm_call(
    store: SessionStore,
    result: LLMResult,
    wire: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    *,
    role: str | None = None,
) -> int:
    """Record an LLM result as a verifiable ``llm_call`` event plus blob."""
    response = result.response
    choice = response.choices[0]
    message = choice.message
    reasoning_field, reasoning = _reasoning_field(message)
    next_seq = store.seq + 1
    ref = f"llm_logs/{next_seq}.json"
    reasoning_ref = (
        f"{ref}#/response/choices/0/message/{reasoning_field}"
        if reasoning is not None and reasoning_field is not None
        else None
    )
    payload = {
        "session_id": store.session_id,
        "model": result.request.get("model"),
        "headers": result.headers,
        "request": result.request,
        "response": response_to_dict(response),
        "reasoning_mode": result.reasoning_mode,
        "duration_ms": result.duration_ms,
    }
    tool_list = list(tools or [])
    tool_names = [
        call.function.name for call in (getattr(message, "tool_calls", None) or []) if call.function
    ]
    event = {
        "type": "llm_call",
        "model": result.request.get("model"),
        "duration_ms": result.duration_ms,
        "usage": (
            response.usage.model_dump(mode="json")
            if getattr(response, "usage", None) is not None and hasattr(response.usage, "model_dump")
            else {"total_tokens": response_usage_tokens(response)}
        ),
        "finish_reason": getattr(choice, "finish_reason", None),
        "tool_calls": tool_names,
        "reasoning": {
            "present": reasoning is not None,
            "chars": len(reasoning) if reasoning is not None else 0,
            "ref": reasoning_ref,
        },
        "request_ref": ref,
        "response_ref": ref,
        "log_sha256": None,
        "message_count": len(wire),
        "tool_count": len(tool_list),
    }
    if role:
        event["role"] = role
    stored, _blob = store.append_event_with_blob(event, kind="llm_logs", payload=payload)
    return int(stored["seq"])


class ToolLoop:
    def __init__(
        self,
        *,
        llm: LLMClient,
        mcp: MCPClient,
        store: SessionStore,
        budget: BudgetTracker,
        config: AppConfig,
        triage: bool = False,
        fulltext_ids: set[str] | None = None,
        evidence_pairs: set[tuple[str, str]] | None = None,
        scholar_homepage: str | None = None,
    ) -> None:
        self.llm = llm
        self.mcp = mcp
        self.store = store
        self.budget = budget
        self.config = config
        self.triage = triage
        self.fulltext_ids = fulltext_ids
        self.fulltext_hashes: dict[str, str] = {}
        self.evidence_pairs = evidence_pairs
        self.scholar_homepage = scholar_homepage

    async def run(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        allowed_tools: Iterable[str] | None = None,
        max_steps: int | None = None,
        archive_recovery: Any = None,
    ) -> ToolLoopResult:
        allowed_set = set(allowed_tools) if allowed_tools is not None else None
        tools = await self.mcp.openai_tools(allowed_set)
        if not tools:
            raise InvalidArgument(
                "no MCP tools available for this phase",
                details={"allowed_tools": sorted(allowed_set) if allowed_set else None},
            )

        conversation = Conversation(system_prompt)
        conversation.add_user(user_prompt)
        steps_limit = max_steps or self.config.max_agent_steps
        tool_seqs: list[int] = []
        llm_seqs: list[int] = []
        tool_results: list[dict[str, Any]] = []

        prior_steps = 0
        if archive_recovery is not None:
            prior_steps, complete = archive_recovery.restore(self, conversation, tools)
            if complete:
                final = conversation.messages[-1]
                return ToolLoopResult(final_text=final.get("content") or "", final_message=final,
                                      steps=prior_steps, conversation=conversation)
        for step in range(prior_steps + 1, steps_limit + 1):
            # A provider may reject reasoning_content. Retry once with it
            # stripped, but keep the original text in the raw trajectory.
            try:
                wire = conversation.build_wire_messages(self.llm.reasoning_mode)
                result = await self.llm.chat(wire, tools=tools, triage=self.triage)
            except CiteAgentError as exc:
                if self._is_reasoning_rejection(exc) and self.llm.reasoning_mode != "never":
                    wire = conversation.build_wire_messages("never")
                    result = await self.llm.chat(wire, tools=tools, triage=self.triage)
                    self.store.append_event(
                        {
                            "type": "warning",
                            "code": "REASONING_REPLAY_FALLBACK",
                            "message": "provider rejected reasoning content; retried without it",
                        }
                    )
                else:
                    raise

            llm_seq = self._log_llm_call(result, wire, tools)
            llm_seqs.append(llm_seq)
            message = result.response.choices[0].message
            conversation.add_assistant(message)

            tool_calls = getattr(message, "tool_calls", None) or []
            if not tool_calls:
                content = getattr(message, "content", None) or ""
                return ToolLoopResult(
                    final_text=content,
                    final_message=message.model_dump(exclude_none=True)
                    if hasattr(message, "model_dump")
                    else None,
                    steps=step,
                    llm_seqs=llm_seqs,
                    tool_seqs=tool_seqs,
                    tool_results=tool_results,
                    conversation=conversation,
                )

            for tool_call in tool_calls:
                tool_seq, tool_payload, raw_payload = await self._execute_tool_call(
                    tool_call,
                    allowed_set=allowed_set,
                )
                tool_seqs.append(tool_seq)
                tool_results.append(
                    {"tool": tool_call.function.name, "payload": raw_payload, "seq": tool_seq}
                )
                conversation.add_tool_result(tool_call.id, tool_payload)

        raise InternalError(
            "agent step limit exceeded",
            details={"reason": "max_agent_steps", "limit": steps_limit},
        )

    async def call_tool_logged(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        """Call one MCP tool outside the LLM loop, with identical logging/budgeting."""
        tool_call = SimpleNamespace(
            id=f"deterministic_{name}",
            function=SimpleNamespace(name=name, arguments=json_dumps(arguments or {})),
        )
        _seq, _payload, raw_payload = await self._execute_tool_call(tool_call, allowed_set=None)
        return raw_payload

    @staticmethod
    def _is_reasoning_rejection(exc: CiteAgentError) -> bool:
        text = f"{exc.message} {exc.details}".lower()
        return "reasoning_content" in text or "reasoning content" in text

    def _log_llm_call(self, result: LLMResult, wire: list[dict[str, Any]], tools: list[dict[str, Any]]) -> int:
        # The verifier recomputes the hash from the referenced blob, so the event
        # keeps a null log_sha256 field.
        return log_llm_call(self.store, result, wire, tools)

    async def _execute_tool_call(
        self,
        tool_call: Any,
        *,
        allowed_set: set[str] | None,
    ) -> tuple[int, Any, Any]:
        name = tool_call.function.name
        raw_arguments = tool_call.function.arguments or ""
        call_id = tool_call.id
        request = {"name": name, "arguments": {}}

        if allowed_set is not None and name not in allowed_set:
            error = InvalidArgument(
                f"tool {name!r} is not allowed in this phase",
                details={"allowed_tools": sorted(allowed_set)},
            )
            self.budget.check_tool_call()
            self.budget.record_tool_call()
            seq, payload, _ = self._log_error_tool_call(request, error)
            return seq, payload, payload

        try:
            parsed = json.loads(raw_arguments) if raw_arguments.strip() else {}
        except json.JSONDecodeError as exc:
            error = InvalidArgument(
                f"tool call {name!r} has invalid JSON arguments: {exc}",
                details={"raw_arguments": raw_arguments},
            )
            request["arguments"] = {"_raw": raw_arguments}
            self.budget.check_tool_call()
            self.budget.record_tool_call()
            seq, payload, _ = self._log_error_tool_call(request, error)
            return seq, payload, payload

        if not isinstance(parsed, dict):
            error = InvalidArgument(
                f"tool call {name!r} arguments must be a JSON object",
                details={"raw_arguments": raw_arguments},
            )
            request["arguments"] = {"_raw": raw_arguments}
            self.budget.check_tool_call()
            self.budget.record_tool_call()
            seq, payload, _ = self._log_error_tool_call(request, error)
            return seq, payload, payload

        if name == "search_scholars":
            if self.scholar_homepage:
                parsed["homepage"] = self.scholar_homepage
            else:
                parsed.pop("homepage", None)
        request["arguments"] = parsed
        self.budget.check_tool_call()
        if self.fulltext_ids is not None:
            if name == "verify_scholar_prestige" and parsed.get("author_id"):
                parsed.pop("orcid", None)
                parsed.pop("affiliation", None)
            from ..mcp_tools.ids import canonical_paper_id
            try:
                if name in {"get_fulltext", "search_within_paper"}:
                    if canonical_paper_id(parsed.get("paper_id") or "") not in self.fulltext_ids:
                        raise InvalidArgument("本篇不在全文额度内，请按元数据记录用途未知")
                    if self.fulltext_hashes:
                        digest = self.fulltext_hashes[canonical_paper_id(parsed["paper_id"])]
                        parsed["source_sha256"] = digest
                        parsed.pop("version", None)
                        parsed.pop("refresh", None)
                if name == "record_evidence":
                    pair = tuple(canonical_paper_id(parsed.get(k) or "")
                                 for k in ("target_paper_id", "citing_paper_id"))
                    if self.evidence_pairs is not None and pair not in self.evidence_pairs:
                        raise InvalidArgument("引用关系不在本次入选候选中")
                    if parsed.get("verification") == "fulltext" and pair[1] not in self.fulltext_ids:
                        raise InvalidArgument("全文证据超出本次全文额度")
                    if (parsed.get("verification") == "fulltext" and self.fulltext_hashes
                            and parsed.get("source_sha256") != self.fulltext_hashes.get(pair[1])):
                        raise InvalidArgument("请使用本次实际取得的全文哈希")
            except CiteAgentError as exc:
                self.budget.record_tool_call()
                seq, payload, _ = self._log_error_tool_call(request, exc)
                return seq, payload, payload
        started = time.monotonic()
        try:
            deadline = parsed.get("timeout_s") if name == "get_fulltext" else None
            if type(deadline) is int and 1 <= deadline <= 600:
                try:
                    async with asyncio.timeout(deadline):
                        if isinstance(self.mcp, MCPClient):
                            result = await self.mcp.call_tool(name, parsed, timeout_s=deadline)
                        else:
                            result = await self.mcp.call_tool(name, parsed)
                except TimeoutError as timeout:
                    raise RequestTimeout(f"get_fulltext 超过 {deadline} 秒") from timeout
            else:
                result = await self.mcp.call_tool(name, parsed)
        except CiteAgentError as exc:
            self.budget.record_tool_call()
            seq, payload, _ = self._log_tool_failure(request, exc, int((time.monotonic() - started) * 1000))
            return seq, payload, payload
        self.budget.record_tool_call()
        return self._log_tool_success(result, request)

    def _log_tool_success(self, result: MCPCallResult, request: dict[str, Any]) -> tuple[int, Any, Any]:
        logged_request = _sanitize_request_for_log(request)
        event_request = redact(logged_request)
        api_usage = _extract_api_usage(result.payload)
        for entry in api_usage:
            self.budget.record_api_request(
                entry["provider"],
                count=entry["count"],
                cost_usd=entry["cost_usd"],
            )
        log_payload = {
            "session_id": self.store.session_id,
            "request": event_request,
            "mcp_response": result.response,
            "payload": result.payload,
            "is_error": result.is_error,
            "duration_ms": result.duration_ms,
        }
        summary = _summarize_payload(result.payload)
        payload_ok = not (
            isinstance(result.payload, dict) and result.payload.get("ok") is False
        )
        next_seq = self.store.seq + 1
        event = {
            "type": "tool_call",
            "tool": result.name,
            "mcp_request": event_request,
            "mcp_request_sha256": sha256_text(json_dumps(event_request)),
            "ok": not result.is_error and payload_ok,
            "duration_ms": result.duration_ms,
            "response_summary": summary,
            "response_ref": f"tool_logs/{next_seq}.json",
        }
        if api_usage:
            event["api_usage"] = api_usage
        stored, blob = self.store.append_event_with_blob(event, kind="tool_logs", payload=log_payload)
        payload = self._payload_for_model(result.payload, blob)
        return int(stored["seq"]), payload, result.payload

    def _log_tool_failure(self, request: dict[str, Any], error: CiteAgentError, duration_ms: int = 0) -> tuple[int, Any, BlobRef]:
        logged_request = _sanitize_request_for_log(request)
        event_request = redact(logged_request)
        log_payload = {
            "session_id": self.store.session_id,
            "request": event_request,
            "error": error.to_payload(),
        }
        next_seq = self.store.seq + 1
        event = {
            "type": "tool_call",
            "tool": request["name"],
            "mcp_request": event_request,
            "mcp_request_sha256": sha256_text(json_dumps(event_request)),
            "ok": False,
            "duration_ms": duration_ms,
            "error": error.to_payload()["error"],
            "response_summary": {"error_code": error.code.value},
            "response_ref": f"tool_logs/{next_seq}.json",
        }
        stored, blob = self.store.append_event_with_blob(event, kind="tool_logs", payload=log_payload)
        return int(stored["seq"]), _error_envelope(error), blob

    def _log_error_tool_call(self, request: dict[str, Any], error: CiteAgentError) -> tuple[int, Any, BlobRef]:
        return self._log_tool_failure(request, error)

    def _payload_for_model(self, payload: Any, blob: BlobRef) -> Any:
        text = json_dumps(payload)
        limit = self.config.max_tool_result_chars
        if len(text) <= limit:
            return payload
        preview, truncated = truncate_text(text, limit)
        result: dict[str, Any] = {
            "truncated": truncated,
            "note": f"full MCP response is stored at {blob.ref}",
            "preview": preview,
        }
        if isinstance(payload, dict) and payload.get("ok") is False:
            # A large error must stay an error.  Flattening it to ok=true makes
            # the model retry a successful-looking call or report success.
            error = payload.get("error")
            if isinstance(error, dict):
                summary: dict[str, Any] = {
                    key: error.get(key)
                    for key in ("code", "retryable")
                    if error.get(key) is not None
                }
                message = error.get("message")
                if message is not None:
                    summary["message"] = truncate_text(str(message), min(1000, limit))[0]
                details = error.get("details")
                if isinstance(details, dict):
                    details_text = json_dumps(details)
                    if len(details_text) <= min(2000, limit):
                        summary["details"] = details
                result["error"] = summary
            result["ok"] = False
        else:
            result["ok"] = True
        return result
