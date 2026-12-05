"""Session-scoped path resolution and atomic file helpers for MCP tools."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from ..core.errors import InvalidArgument, NotFound, PathForbidden
from ..core.session import atomic_write_text, validate_session_id
from ..utils import json_dumps, sha256_bytes

EVIDENCE_MAX_BYTES = 5 * 1024 * 1024
REPORT_MAX_BYTES = 200 * 1024
MCP_WRITABLE_FILES = frozenset({"evidence.json", "report.md"})


def runs_root(path: str | Path) -> Path:
    return Path(path).expanduser().resolve()


def session_root(runs_dir: str | Path, session_id: str, *, must_exist: bool = True) -> Path:
    validate_session_id(session_id)
    root = runs_root(runs_dir)
    session = root / session_id
    if session.is_symlink():
        raise PathForbidden(f"session directory must not be a symlink: {session_id}")
    if must_exist and not session.exists():
        raise NotFound(f"session does not exist: {session_id}")
    resolved = session.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise PathForbidden("session path escapes runs directory") from exc
    if must_exist and not resolved.is_dir():
        raise PathForbidden(f"session path is not a directory: {session_id}")
    return resolved


def writable_path(
    runs_dir: str | Path,
    session_id: str,
    name: str,
    *,
    must_exist: bool = True,
) -> Path:
    if name not in MCP_WRITABLE_FILES:
        raise PathForbidden(f"file is not writable through MCP: {name}")
    root = session_root(runs_dir, session_id, must_exist=must_exist)
    path = root / name
    if path.is_symlink():
        raise PathForbidden(f"refusing to write through symlink: {name}")
    resolved = path.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise PathForbidden(f"file path escapes session directory: {name}") from exc
    if resolved.parent != root:
        raise PathForbidden(f"file path is not directly inside session directory: {name}")
    return resolved


def relative_session_path(session_id: str, name: str) -> str:
    validate_session_id(session_id)
    return f"runs/{session_id}/{name}"


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise NotFound(f"file does not exist: {path.name}") from exc


def read_json(path: Path) -> dict[str, Any]:
    text = read_text(path)
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise InvalidArgument(f"invalid JSON in {path.name}: {exc}") from exc
    if not isinstance(payload, dict):
        raise InvalidArgument(f"expected a JSON object in {path.name}")
    return payload


def write_text(path: Path, text: str, *, max_bytes: int | None = None) -> int:
    encoded = text.encode("utf-8")
    if max_bytes is not None and len(encoded) > max_bytes:
        raise InvalidArgument(
            f"{path.name} exceeds the maximum size",
            details={"bytes": len(encoded), "max_bytes": max_bytes},
        )
    atomic_write_text(path, text)
    return len(encoded)


def write_json(path: Path, payload: dict[str, Any], *, max_bytes: int | None = None) -> int:
    return write_text(path, json_dumps(payload, pretty=True), max_bytes=max_bytes)


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        try:
            tmp_path.unlink()
        except FileNotFoundError:
            pass
        raise


def file_sha256(path: Path) -> str:
    try:
        return sha256_bytes(path.read_bytes())
    except FileNotFoundError as exc:
        raise NotFound(f"file does not exist: {path.name}") from exc
