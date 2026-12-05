"""Small shared helpers used across the agent."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any

SECRET_KEY_RE = re.compile(r"(api[_-]?key|authorization|token|secret|password|cookie)", re.IGNORECASE)


def utc_now() -> str:
    """Return an ISO-8601 UTC timestamp with a trailing Z."""

    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def sha256_text(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def json_dumps(value: Any, *, pretty: bool = False) -> str:
    if pretty:
        return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=False)
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=False)


def redact(value: Any, *, max_string: int = 8000) -> Any:
    """Recursively redact obvious secrets and bound log string sizes."""

    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, item in value.items():
            if SECRET_KEY_RE.search(str(key)):
                out[str(key)] = "***REDACTED***"
            else:
                out[str(key)] = redact(item, max_string=max_string)
        return out
    if isinstance(value, (list, tuple)):
        return [redact(item, max_string=max_string) for item in value]
    if isinstance(value, str):
        if len(value) <= max_string:
            return value
        return value[:max_string] + f"...[truncated {len(value) - max_string} chars]"
    return value


def truncate_text(text: str, limit: int, *, marker: str = "\n...[truncated]") -> tuple[str, bool]:
    if limit <= 0 or len(text) <= limit:
        return text, False
    return text[:limit] + marker, True


def strip_code_fence(text: str) -> str:
    """Remove an optional Markdown code fence around a JSON payload."""

    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    lines = stripped.splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()


def parse_json_value(text: str) -> Any:
    """Parse JSON, tolerating a Markdown fence and surrounding prose.

    Raises ValueError when no JSON value can be decoded.
    """

    candidate = strip_code_fence(text)
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        pass

    decoder = json.JSONDecoder()
    for index, char in enumerate(candidate):
        if char not in "{[":
            continue
        try:
            value, _ = decoder.raw_decode(candidate[index:])
            return value
        except json.JSONDecodeError:
            continue
    raise ValueError("no JSON value found in text")


def parse_json_object(text: str) -> dict[str, Any]:
    value = parse_json_value(text)
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object, got {type(value).__name__}")
    return value
