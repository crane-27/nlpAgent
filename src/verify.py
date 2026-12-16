"""Offline verification of a completed or in-progress session directory."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from .core.conversation import validate_messages
from .core.errors import CiteAgentError
from .core.models import SessionStatus
from .core.session import SessionStore
from .utils import REDACTED, is_secret_key, json_dumps, sha256_text


def _error(
    errors: list[dict[str, Any]],
    code: str,
    message: str,
    *,
    seq: int | None = None,
    path: str | Path | None = None,
) -> None:
    item: dict[str, Any] = {"code": code, "message": message}
    if seq is not None:
        item["seq"] = seq
    if path is not None:
        item["path"] = str(path)
    errors.append(item)


def _forbidden_key(key: Any) -> bool:
    return is_secret_key(str(key))


def _scan_secret_keys(value: Any, errors: list[dict[str, Any]], *, seq: int, path: str) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if _forbidden_key(key) and item != REDACTED:
                _error(
                    errors,
                    "SECRET_IN_LOG",
                    f"forbidden secret-like key {key!r}",
                    seq=seq,
                    path=path,
                )
            _scan_secret_keys(item, errors, seq=seq, path=path)
    elif isinstance(value, list):
        for item in value:
            _scan_secret_keys(item, errors, seq=seq, path=path)


def _resolve_json_pointer(document: Any, pointer: str) -> Any:
    if not pointer.startswith("/"):
        raise ValueError("JSON Pointer must start with '/'")
    current = document
    for raw_token in pointer[1:].split("/"):
        token = raw_token.replace("~1", "/").replace("~0", "~")
        if isinstance(current, list):
            if not token.isdigit():
                raise ValueError(f"invalid array index {token!r}")
            index = int(token)
            if index >= len(current):
                raise ValueError(f"array index out of range: {index}")
            current = current[index]
        elif isinstance(current, dict):
            if token not in current:
                raise ValueError(f"pointer token not found: {token!r}")
            current = current[token]
        else:
            raise ValueError(f"cannot traverse pointer token {token!r}")
    return current


def _message_reasoning(message: Any) -> str | None:
    if not isinstance(message, dict):
        return None
    for key in ("reasoning_content", "reasoning"):
        value = message.get(key)
        if value:
            return str(value)
    return None


def _parse_ts(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _usage_tokens(usage: Any) -> int:
    if not isinstance(usage, dict):
        return 0
    total = usage.get("total_tokens")
    if total is not None:
        try:
            return int(total)
        except (TypeError, ValueError):
            return 0
    try:
        return int(usage.get("prompt_tokens") or 0) + int(usage.get("completion_tokens") or 0)
    except (TypeError, ValueError):
        return 0


def _verify_grounding(root: Path, errors: list, warnings: list, stats: dict, cache: Path) -> None:
    """Re-read local source bytes without opening or modifying the cache database."""
    from .mcp_tools.evidence import locate_quote
    from .mcp_tools.parsers import normalize_text

    ledger = root / "evidence.json"
    manifest = root / "manifest.json"
    saved = _load_json(manifest) if manifest.is_file() else {}
    items = _load_json(ledger)["evidence"] if ledger.is_file() else []
    strict_locator = bool(saved.get("ledger_sha256"))
    stats.update(fulltext_quotes=0, quotes_rechecked=0, quotes_unavailable=0)
    for item in items:
        if item.get("verification") != "fulltext":
            continue
        stats["fulltext_quotes"] += 1
        eid = item.get("evidence_id", "?")
        digest = (item.get("source") or {}).get("text_sha256") or ""
        if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
            _error(errors, "INVALID_SOURCE_HASH", eid, path=ledger)
            continue
        source = cache / "fulltexts" / (digest[7:] + ".txt")
        if not source.is_file():
            stats["quotes_unavailable"] += 1
            _error(warnings, "SOURCE_UNAVAILABLE", eid, path=source)
            continue
        text = source.read_bytes().decode("utf8")
        if sha256_text(text) != digest:
            _error(errors, "SOURCE_HASH_MISMATCH", eid, path=source)
            continue
        index = source.with_suffix(".index.json")
        hint = item.get("locator") or {}
        quote = item.get("quote") or ""
        try:
            loc = locate_quote(text, _load_json(index) if index.exists() else {}, quote, hint)
        except CiteAgentError as exc:
            _error(errors, "QUOTE_NOT_GROUNDED", f"{eid} {exc.message}", path=ledger)
            continue
        if item.get("quote_hash") != sha256_text(normalize_text(quote)):
            _error(errors, "QUOTE_HASH_MISMATCH", eid, path=ledger)
            continue
        if not hint or hint.get("page") != loc.get("page"):
            _error(errors, "PAGE_MISMATCH", f"{eid} expected {loc.get('page')}", path=ledger)
            continue
        if any(hint.get(k) != loc.get(k) for k in ("char_start", "char_end", "section")):
            _error(errors if strict_locator else warnings, "LOCATOR_MISMATCH", f"{eid} expected {loc}", path=ledger)
            if strict_locator:
                continue
        stats["quotes_rechecked"] += 1
    if saved:
        for file, field in (("report.md", "report_sha256"), ("report.html", "report_html_sha256"),
                            ("evidence.csv", "csv_sha256"), ("evidence.json", "ledger_sha256")):
            if saved.get(field) and (not (root / file).is_file()
                    or sha256_text((root / file).read_bytes().decode("utf8")) != saved[field]):
                _error(errors, "ARTIFACT_HASH_MISMATCH", file, path=root / file)


def verify_session(path: str | Path, *, cache_dir: str | Path | None = None) -> dict[str, Any]:
    root = Path(path)
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    stats: dict[str, Any] = {
        "events": 0,
        "llm_calls": 0,
        "tool_calls": 0,
        "llm_tokens": 0,
    }

    if not root.exists() or not root.is_dir():
        _error(errors, "SESSION_NOT_FOUND", "session directory does not exist", path=root)
        return {"ok": False, "errors": errors, "warnings": warnings, "stats": stats}
    session_id = root.name

    for name in ("request.json", "status.json", "events.jsonl"):
        if not (root / name).exists():
            _error(errors, "MISSING_FILE", f"required file is missing: {name}", path=root / name)
    for name in ("tool_logs", "llm_logs"):
        if not (root / name).is_dir():
            _error(errors, "MISSING_DIR", f"required directory is missing: {name}", path=root / name)

    store: SessionStore | None = None
    try:
        store = SessionStore.open(root.parent, session_id)
    except CiteAgentError as exc:
        _error(errors, "SESSION_OPEN_FAILED", exc.message, path=root)

    def read_blob(ref: Any, seq: int) -> Any | None:
        if not isinstance(ref, str) or not ref:
            _error(errors, "INVALID_REF", "missing blob reference", seq=seq)
            return None
        try:
            if store is not None:
                return store.read_blob(ref)
            candidate = (root / ref).resolve()
            if not candidate.exists():
                _error(errors, "MISSING_BLOB", f"blob does not exist: {ref}", seq=seq)
                return None
            return _load_json(candidate)
        except CiteAgentError as exc:
            _error(errors, "BLOB_ERROR", f"cannot read blob {ref}: {exc.message}", seq=seq, path=ref)
            return None
        except (OSError, json.JSONDecodeError) as exc:
            _error(errors, "BLOB_ERROR", f"cannot read blob {ref}: {exc}", seq=seq, path=ref)
            return None

    # ---------------------------------------------------------------- events
    events: list[dict[str, Any]] = []
    events_path = root / "events.jsonl"
    if events_path.exists():
        expected = 1
        with events_path.open("r", encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    value = json.loads(line)
                except json.JSONDecodeError as exc:
                    _error(
                        errors,
                        "INVALID_EVENT",
                        f"line {line_number} is not valid JSON: {exc}",
                        seq=expected,
                        path=events_path,
                    )
                    expected += 1
                    continue
                if not isinstance(value, dict):
                    _error(
                        errors,
                        "INVALID_EVENT",
                        f"line {line_number} is not a JSON object",
                        seq=expected,
                        path=events_path,
                    )
                    expected += 1
                    continue
                events.append(value)
                seq = value.get("seq")
                if not isinstance(seq, int) or seq != expected:
                    _error(
                        errors,
                        "EVENT_SEQ_GAP",
                        f"expected seq {expected}, got {seq!r}",
                        seq=expected,
                        path=events_path,
                    )
                if _parse_ts(value.get("ts")) is None:
                    _error(
                        errors,
                        "INVALID_TIMESTAMP",
                        f"event seq {seq!r} has an unparsable ts",
                        seq=seq if isinstance(seq, int) else expected,
                        path=events_path,
                    )
                if value.get("session_id") not in (None, session_id):
                    _error(
                        errors,
                        "SESSION_ID_MISMATCH",
                        f"event belongs to {value.get('session_id')!r}, not {session_id!r}",
                        seq=seq if isinstance(seq, int) else expected,
                    )
                _scan_secret_keys(value, errors, seq=seq if isinstance(seq, int) else expected, path="events.jsonl")
                expected += 1
    stats["events"] = len(events)

    last_seq = events[-1].get("seq") if events else 0
    if events and not isinstance(last_seq, int):
        last_seq = 0

    # ---------------------------------------------------------------- status
    status: SessionStatus | None = None
    status_path = root / "status.json"
    if status_path.exists():
        try:
            status = SessionStatus.model_validate(_load_json(status_path))
        except Exception as exc:  # noqa: BLE001 - report any schema failure
            _error(errors, "INVALID_STATUS", f"status.json failed schema validation: {exc}", path=status_path)
        if status is not None:
            if status.session_id != session_id:
                _error(
                    errors,
                    "SESSION_ID_MISMATCH",
                    f"status.session_id {status.session_id!r} != directory {session_id!r}",
                    path=status_path,
                )
            if status.seq != last_seq:
                _error(
                    errors,
                    "STATUS_SEQ_MISMATCH",
                    f"status.seq {status.seq} != last event seq {last_seq}",
                    path=status_path,
                )

    llm_calls = 0
    tool_calls = 0
    llm_tokens = 0
    api_s2_requests = 0
    api_arxiv_requests = 0
    api_openalex_usd = 0.0
    api_usage_present = False
    for event in events:
        if not isinstance(event, dict):
            continue
        seq = event.get("seq") if isinstance(event.get("seq"), int) else 0
        event_type = event.get("type")
        if event_type == "llm_call":
            llm_calls += 1
            llm_tokens += _usage_tokens(event.get("usage"))
            request_ref = event.get("request_ref")
            response_ref = event.get("response_ref")
            expected_ref = f"llm_logs/{seq}.json"
            if isinstance(response_ref, str) and response_ref and response_ref != expected_ref:
                _error(
                    errors,
                    "REF_SEQ_MISMATCH",
                    f"response_ref {response_ref!r} must be {expected_ref!r}",
                    seq=seq,
                    path=response_ref,
                )
            if isinstance(request_ref, str) and request_ref and request_ref != expected_ref:
                _error(
                    errors,
                    "REF_SEQ_MISMATCH",
                    f"request_ref {request_ref!r} must be {expected_ref!r}",
                    seq=seq,
                    path=request_ref,
                )
            log = read_blob(response_ref, seq)
            if request_ref != response_ref:
                read_blob(request_ref, seq)
            if not isinstance(log, dict):
                continue
            _scan_secret_keys(log, errors, seq=seq, path=str(response_ref or "llm_logs"))
            headers = log.get("headers") if isinstance(log.get("headers"), dict) else {}
            lower_headers = {str(key).lower(): value for key, value in headers.items()}
            if lower_headers.get("user-agent") != "citeAgent/0.1.0":
                _error(
                    errors,
                    "BAD_USER_AGENT",
                    f"llm header user-agent is {lower_headers.get('user-agent')!r}",
                    seq=seq,
                    path=response_ref,
                )
            if lower_headers.get("x-opencode-session") != session_id:
                _error(
                    errors,
                    "BAD_SESSION_HEADER",
                    "llm header x-opencode-session does not match the session id",
                    seq=seq,
                    path=response_ref,
                )
            request = log.get("request") if isinstance(log.get("request"), dict) else {}
            messages = request.get("messages")
            if not isinstance(messages, list):
                _error(errors, "INVALID_LLM_LOG", "llm log request.messages is missing", seq=seq, path=response_ref)
            else:
                try:
                    validate_messages(messages)
                except Exception as exc:  # noqa: BLE001 - the validator raises CiteAgentError
                    _error(
                        errors,
                        "INVALID_MESSAGES",
                        f"request.messages failed validation: {exc}",
                        seq=seq,
                        path=response_ref,
                    )
            response = log.get("response") if isinstance(log.get("response"), dict) else {}
            try:
                message = response["choices"][0]["message"]
            except (KeyError, IndexError, TypeError):
                message = None
            reasoning = event.get("reasoning") if isinstance(event.get("reasoning"), dict) else {}
            reasoning_ref = reasoning.get("ref")
            if reasoning.get("present"):
                text = _message_reasoning(message)
                if text is None:
                    _error(
                        errors,
                        "REASONING_MISSING",
                        "event declares reasoning but the response has none",
                        seq=seq,
                        path=response_ref,
                    )
                else:
                    expected_chars = reasoning.get("chars")
                    if isinstance(expected_chars, int) and expected_chars != len(text):
                        _error(
                            errors,
                            "REASONING_LENGTH_MISMATCH",
                            f"reasoning chars {len(text)} != event chars {expected_chars}",
                            seq=seq,
                            path=response_ref,
                        )
                ref_error: str | None = None
                if not isinstance(reasoning_ref, str) or not reasoning_ref:
                    ref_error = "reasoning.present=true requires a non-empty ref"
                else:
                    base, separator, pointer = reasoning_ref.partition("#")
                    if (
                        not separator
                        or base != response_ref
                        or not pointer.startswith("/")
                    ):
                        ref_error = (
                            "ref must be '<response_ref>#/json/pointer' for this event"
                        )
                    else:
                        try:
                            resolved = _resolve_json_pointer(log, pointer)
                        except ValueError as exc:
                            ref_error = str(exc)
                        else:
                            if not isinstance(resolved, str) or resolved != text:
                                ref_error = "ref does not resolve to the reasoning text"
                if ref_error is not None:
                    _error(
                        errors,
                        "REASONING_REF_INVALID",
                        f"invalid reasoning.ref: {ref_error}",
                        seq=seq,
                        path=response_ref,
                    )
            elif reasoning_ref:
                _error(
                    errors,
                    "REASONING_REF_INVALID",
                    "reasoning.ref must be empty when present=false",
                    seq=seq,
                    path=response_ref,
                )
            elif _message_reasoning(message) is not None:
                _error(
                    errors,
                    "UNEXPECTED_REASONING",
                    "response contains reasoning but the event says present=false",
                    seq=seq,
                    path=response_ref,
                )
        elif event_type == "tool_call":
            tool_calls += 1
            seq = event.get("seq") if isinstance(event.get("seq"), int) else 0
            response_ref = event.get("response_ref")
            expected_ref = f"tool_logs/{seq}.json"
            if isinstance(response_ref, str) and response_ref and response_ref != expected_ref:
                _error(
                    errors,
                    "REF_SEQ_MISMATCH",
                    f"response_ref {response_ref!r} must be {expected_ref!r}",
                    seq=seq,
                    path=response_ref,
                )
            log = read_blob(response_ref, seq)
            if isinstance(log, dict):
                _scan_secret_keys(log, errors, seq=seq, path=str(response_ref or "tool_logs"))
            api_usage = event.get("api_usage")
            if isinstance(api_usage, list) and api_usage:
                api_usage_present = True
                for entry in api_usage:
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
                        api_s2_requests += count
                    elif provider == "arxiv":
                        api_arxiv_requests += count
                    elif provider == "openalex":
                        api_openalex_usd += cost_usd
            mcp_request = event.get("mcp_request") if isinstance(event.get("mcp_request"), dict) else {}
            if mcp_request.get("name") != event.get("tool"):
                _error(
                    errors,
                    "TOOL_NAME_MISMATCH",
                    "event.mcp_request.name does not match event.tool",
                    seq=seq,
                )
            if not isinstance(event.get("response_summary"), dict):
                _error(errors, "MISSING_RESPONSE_SUMMARY", "tool_call has no response_summary", seq=seq)
            if isinstance(log, dict):
                blob_request = log.get("request")
                if event.get("ok"):
                    if blob_request != mcp_request:
                        _error(
                            errors,
                            "TOOL_REQUEST_MISMATCH",
                            "logged request does not match event.mcp_request",
                            seq=seq,
                            path=response_ref,
                        )
                expected_sha = sha256_text(json_dumps(blob_request if blob_request is not None else mcp_request))
                if event.get("mcp_request_sha256") != expected_sha:
                    _error(
                        errors,
                        "TOOL_REQUEST_HASH_MISMATCH",
                        "event.mcp_request_sha256 does not match the logged request",
                        seq=seq,
                        path=response_ref,
                    )

    stats["llm_calls"] = llm_calls
    stats["tool_calls"] = tool_calls
    stats["llm_tokens"] = llm_tokens

    if status is not None:
        if status.budget.llm_calls != llm_calls:
            _error(
                errors,
                "BUDGET_LLM_CALLS_MISMATCH",
                f"status.budget.llm_calls {status.budget.llm_calls} != recomputed {llm_calls}",
                path=status_path,
            )
        if status.budget.tool_calls != tool_calls:
            _error(
                errors,
                "BUDGET_TOOL_CALLS_MISMATCH",
                f"status.budget.tool_calls {status.budget.tool_calls} != recomputed {tool_calls}",
                path=status_path,
            )
        if status.budget.llm_tokens != llm_tokens:
            _error(
                errors,
                "BUDGET_LLM_TOKENS_MISMATCH",
                f"status.budget.llm_tokens {status.budget.llm_tokens} != recomputed {llm_tokens}",
                path=status_path,
            )
        if api_usage_present:
            if status.budget.s2_requests != api_s2_requests:
                _error(
                    errors,
                    "BUDGET_S2_REQUESTS_MISMATCH",
                    f"status.budget.s2_requests {status.budget.s2_requests} != recomputed {api_s2_requests}",
                    path=status_path,
                )
            if status.budget.arxiv_requests != api_arxiv_requests:
                _error(
                    errors,
                    "BUDGET_ARXIV_REQUESTS_MISMATCH",
                    f"status.budget.arxiv_requests {status.budget.arxiv_requests} != recomputed {api_arxiv_requests}",
                    path=status_path,
                )
            if abs(status.budget.openalex_usd - round(api_openalex_usd, 6)) > 1e-9:
                _error(
                    errors,
                    "BUDGET_OPENALEX_USD_MISMATCH",
                    f"status.budget.openalex_usd {status.budget.openalex_usd} != recomputed {round(api_openalex_usd, 6)}",
                    path=status_path,
                )

    try:
        _verify_grounding(root, errors, warnings, stats,
                          Path(cache_dir) if cache_dir else root.parent.parent / "cache")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        _error(errors, "GROUNDING_READ_FAILED", str(exc), path=root)
    return {"ok": not errors, "errors": errors, "warnings": warnings, "stats": stats}


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify a citeAgent session directory")
    parser.add_argument("--session", required=True, help="path to runs/<session_id>")
    args = parser.parse_args(list(argv) if argv is not None else None)
    result = verify_session(args.session)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    sys.exit(main())
