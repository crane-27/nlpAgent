"""Unified MCP response envelope and tool-call error handling.

Every tool returns ``{"ok": ..., "data"| "error": ..., "meta": ...}``.  Domain
errors are returned as envelopes instead of MCP ``isError`` results so the
orchestrator keeps the frozen error code instead of normalizing everything to
``UPSTREAM_ERROR``.
"""

from __future__ import annotations

import logging
import secrets
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Mapping

from pydantic import BaseModel, ValidationError

from ..core.errors import CiteAgentError, InternalError, InvalidArgument
from ..utils import utc_now

logger = logging.getLogger(__name__)


@dataclass
class ToolResult:
    """A successful tool result plus its upstream-usage metadata."""

    data: Any
    provider: str | None = None
    cached: bool = False
    cost_usd: float = 0.0
    api_usage: list[dict[str, Any]] = field(default_factory=list)


def new_request_id() -> str:
    return "req_" + secrets.token_hex(8)


def _meta(
    *,
    request_id: str,
    provider: str | None = None,
    cached: bool = False,
    cost_usd: float = 0.0,
    api_usage: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    meta: dict[str, Any] = {
        "request_id": request_id,
        "provider": provider or "internal",
        "cached": bool(cached),
        "fetched_at": utc_now(),
        "cost_usd": round(max(0.0, float(cost_usd)), 8),
    }
    if api_usage:
        meta["api_usage"] = [
            {
                "provider": str(item.get("provider") or "unknown"),
                "count": max(0, int(item.get("count") or 0)),
                "cost_usd": round(max(0.0, float(item.get("cost_usd") or 0.0)), 8),
            }
            for item in api_usage
            if isinstance(item, Mapping)
        ]
    return meta


def ok(
    data: Any,
    *,
    request_id: str,
    provider: str | None = None,
    cached: bool = False,
    cost_usd: float = 0.0,
    api_usage: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "ok": True,
        "data": data,
        "meta": _meta(
            request_id=request_id,
            provider=provider,
            cached=cached,
            cost_usd=cost_usd,
            api_usage=api_usage,
        ),
    }


def fail(error: CiteAgentError, *, request_id: str) -> dict[str, Any]:
    payload = error.to_payload()
    usage = error.details.get("usage") if isinstance(error.details, dict) else None
    payload["meta"] = _meta(
        request_id=request_id,
        api_usage=usage if isinstance(usage, list) else None,
    )
    return payload


def raw_arguments(ctx: Any) -> dict[str, Any]:
    """Return the JSON-RPC ``arguments`` object for the current tool call.

    MCP 2.x exposes ``ctx.request_context.params`` as the full JSON-RPC params
    object (``{"name": ..., "arguments": {...}}``), not just the arguments.
    Tests with older SDKs may expose the arguments directly.
    """

    try:
        params = ctx.request_context.params
    except Exception:  # noqa: BLE001 - context shape is an SDK detail
        return {}
    if hasattr(params, "arguments"):
        arguments = getattr(params, "arguments", None)
        return dict(arguments) if isinstance(arguments, dict) else {}
    if hasattr(params, "model_dump"):
        params = params.model_dump(mode="json")
    if not isinstance(params, dict):
        return {}
    if "arguments" in params:
        arguments = params.get("arguments")
        return dict(arguments) if isinstance(arguments, dict) else {}
    return dict(params)


def _validation_details(exc: ValidationError) -> dict[str, Any]:
    errors: list[dict[str, Any]] = []
    for item in exc.errors(include_url=False, include_context=False, include_input=False):
        errors.append(
            {
                "loc": [str(part) for part in item.get("loc", ())],
                "msg": str(item.get("msg") or "invalid value"),
                "type": str(item.get("type") or "value_error"),
            }
        )
    return {"errors": errors}


def validate_input(model_cls: type[BaseModel], ctx: Any, values: dict[str, Any]) -> Any:
    """Validate flat tool arguments against a strict Pydantic model.

    The MCP SDK builds its own argument model and ignores unknown fields, so we
    compare against the raw JSON-RPC arguments first to preserve the project's
    ``extra="forbid"`` contract.
    """

    raw = raw_arguments(ctx)
    unknown = sorted(set(raw) - set(model_cls.model_fields))
    if unknown:
        raise InvalidArgument(
            "unknown tool argument(s): " + ", ".join(unknown),
            details={"unknown": unknown, "allowed": sorted(model_cls.model_fields)},
        )
    try:
        return model_cls.model_validate(values)
    except ValidationError as exc:
        raise InvalidArgument("invalid tool arguments", details=_validation_details(exc)) from exc


async def execute_tool(
    name: str,
    request_id: str,
    fn: Callable[[], Awaitable[ToolResult | dict[str, Any]]],
) -> dict[str, Any]:
    """Run one tool body and always return the unified envelope."""

    try:
        result = await fn()
        if isinstance(result, ToolResult):
            return ok(
                result.data,
                request_id=request_id,
                provider=result.provider,
                cached=result.cached,
                cost_usd=result.cost_usd,
                api_usage=result.api_usage,
            )
        return ok(result, request_id=request_id)
    except CiteAgentError as exc:
        logger.info("tool %s failed with %s: %s", name, exc.code.value, exc.message)
        return fail(exc, request_id=request_id)
    except ValidationError as exc:
        return fail(
            InvalidArgument("invalid tool output", details=_validation_details(exc)),
            request_id=request_id,
        )
    except Exception as exc:  # noqa: BLE001 - never leak a traceback to the model
        logger.exception("tool %s crashed", name)
        return fail(
            InternalError(
                f"{type(exc).__name__}: {exc}",
                details={"tool": name, "reason": "unexpected_exception"},
            ),
            request_id=request_id,
        )
