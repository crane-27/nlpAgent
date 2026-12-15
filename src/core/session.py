"""Session directory, atomic writes, append-only event log and blob refs."""

from __future__ import annotations

import json
import os
import re
import secrets
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

from .errors import InvalidArgument, NotFound, PathForbidden
from .models import SessionStatus
from ..utils import json_dumps, sha256_text, utc_now

SESSION_ID_RE = re.compile(r"^ses_[A-Za-z0-9]+$")
BLOB_KINDS = ("tool_logs", "llm_logs")


def generate_session_id() -> str:
    return "ses_" + secrets.token_hex(8)


def validate_session_id(session_id: str) -> str:
    if not SESSION_ID_RE.fullmatch(session_id):
        raise InvalidArgument(
            f"invalid session id: {session_id!r}",
            details={"pattern": SESSION_ID_RE.pattern},
        )
    return session_id


def _fsync_directory(path: Path) -> None:
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def atomic_write_text(path: Path, text: str) -> None:
    """Write text through a same-directory temp file and os.replace."""

    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
        _fsync_directory(path.parent)
    except BaseException:
        try:
            tmp_path.unlink()
        except FileNotFoundError:
            pass
        raise


@dataclass(frozen=True)
class BlobRef:
    ref: str
    sha256: str
    bytes: int


class SessionStore:
    """All filesystem access for one session.

    The orchestrator is the only writer of status.json / events.jsonl. MCP
    servers only return payloads; this class holds the single-writer logic.
    """

    def __init__(self, runs_dir: str | Path, session_id: str, *, create: bool = False) -> None:
        validate_session_id(session_id)
        self.session_id = session_id
        self.runs_dir = Path(runs_dir).resolve()
        if create:
            self.runs_dir.mkdir(parents=True, exist_ok=True)
        self.root = self.runs_dir / session_id
        if self.root.exists() and self.root.is_symlink():
            raise PathForbidden(f"session root must not be a symlink: {self.root}")
        if create:
            self.root.mkdir(parents=True, exist_ok=False)
        if not self.root.exists():
            raise NotFound(f"session does not exist: {session_id}")
        resolved = self.root.resolve()
        try:
            resolved.relative_to(self.runs_dir)
        except ValueError as exc:
            raise PathForbidden("session root escapes runs directory") from exc
        self.root = resolved
        # Re-entrant: append_event_with_blob holds the lock while calling
        # append_event, which also acquires it.
        self._lock = threading.RLock()
        self._seq = self._read_last_seq()
        if create:
            self.ensure_layout()

    @classmethod
    def create(cls, runs_dir: str | Path, session_id: str | None = None) -> "SessionStore":
        sid = session_id or generate_session_id()
        return cls(runs_dir, sid, create=True)

    @classmethod
    def open(cls, runs_dir: str | Path, session_id: str) -> "SessionStore":
        return cls(runs_dir, session_id, create=False)

    def ensure_layout(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        for kind in BLOB_KINDS:
            (self.root / kind).mkdir(parents=True, exist_ok=True)

    @property
    def request_path(self) -> Path:
        return self.root / "request.json"

    @property
    def status_path(self) -> Path:
        return self.root / "status.json"

    @property
    def events_path(self) -> Path:
        return self.root / "events.jsonl"

    def blob_dir(self, kind: str) -> Path:
        if kind not in BLOB_KINDS:
            raise InvalidArgument(f"unknown blob kind: {kind}")
        return self.root / kind

    def write_request(self, payload: dict[str, Any]) -> None:
        if self.request_path.exists():
            raise InvalidArgument("request.json already exists and is immutable")
        atomic_write_text(self.request_path, json_dumps(payload, pretty=True))

    def read_request(self) -> dict[str, Any]:
        return self._read_json_path(self.request_path)

    def write_status(self, status: SessionStatus | dict[str, Any]) -> None:
        if isinstance(status, SessionStatus):
            status.heartbeat_at = utc_now()
            status.seq = self._seq
            payload = status.model_dump(mode="json")
        elif isinstance(status, dict):
            payload = dict(status)
            payload["heartbeat_at"] = utc_now()
            payload["seq"] = self._seq
        else:  # pragma: no cover - defensive
            raise InvalidArgument("status must be SessionStatus or dict")
        atomic_write_text(self.status_path, json_dumps(payload, pretty=True))

    def read_status(self) -> SessionStatus:
        return SessionStatus.model_validate(self._read_json_path(self.status_path))

    def write_document(self, name: str, payload: Any) -> Path:
        """Write a whitelisted session document atomically."""

        allowed = {
            "citations.json",
            "resolution.json",
            "ecosystem.json",
            "evidence.json",
            "manifest.json",
            "report.md",
            "report.html",
            "evidence.csv",
        }
        if name not in allowed:
            raise InvalidArgument(f"document is not writable through SessionStore: {name}")
        path = self.root / name
        if isinstance(payload, str):
            text = payload
        else:
            text = json_dumps(payload, pretty=True)
        atomic_write_text(path, text)
        return path

    def read_document(self, name: str) -> Any:
        path = self.root / name
        if not path.exists():
            raise NotFound(f"document does not exist: {name}")
        if name.endswith(".json"):
            return self._read_json_path(path)
        return path.read_text(encoding="utf-8")

    def _read_json_path(self, path: Path) -> dict[str, Any]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise NotFound(f"file does not exist: {path.name}") from exc
        if not isinstance(data, dict):
            raise InvalidArgument(f"expected a JSON object in {path.name}")
        return data

    # ------------------------------------------------------------------
    # Event log
    # ------------------------------------------------------------------
    @property
    def seq(self) -> int:
        return self._seq

    def next_seq(self) -> int:
        with self._lock:
            self._seq += 1
            return self._seq

    def _read_last_seq(self) -> int:
        if not self.events_path.exists():
            return 0
        last = 0
        with self.events_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                try:
                    value = json.loads(line)
                except json.JSONDecodeError:
                    continue
                seq = value.get("seq")
                if isinstance(seq, int):
                    last = seq
        return last

    def append_event(self, event: dict[str, Any], *, seq: int | None = None) -> dict[str, Any]:
        payload = dict(event)
        payload.pop("seq", None)
        payload.pop("ts", None)
        with self._lock:
            if seq is None:
                self._seq += 1
                payload["seq"] = self._seq
            else:
                if seq != self._seq + 1:
                    raise InvalidArgument(f"event seq must be {self._seq + 1}, got {seq}")
                self._seq = seq
                payload["seq"] = seq
            payload["ts"] = utc_now()
            payload.setdefault("session_id", self.session_id)
            line = json_dumps(payload) + "\n"
            self.events_path.parent.mkdir(parents=True, exist_ok=True)
            with self.events_path.open("a", encoding="utf-8") as handle:
                handle.write(line)
                handle.flush()
                os.fsync(handle.fileno())
        return payload

    def write_blob(self, kind: str, seq: int, payload: Any) -> BlobRef:
        if seq <= 0:
            raise InvalidArgument("blob seq must be positive")
        directory = self.blob_dir(kind)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{seq}.json"
        text = json_dumps(payload, pretty=True)
        atomic_write_text(path, text)
        return BlobRef(ref=f"{kind}/{seq}.json", sha256=sha256_text(text), bytes=len(text.encode("utf-8")))

    def append_event_with_blob(
        self,
        event: dict[str, Any],
        *,
        kind: str,
        payload: Any,
    ) -> tuple[dict[str, Any], BlobRef]:
        with self._lock:
            seq = self._seq + 1
            blob = self.write_blob(kind, seq, payload)
            try:
                stored = self.append_event(event, seq=seq)
            except BaseException:
                try:
                    (self.root / blob.ref).unlink()
                except FileNotFoundError:
                    pass
                raise
            return stored, blob

    def resolve_ref(self, ref: str) -> Path:
        if not ref:
            raise PathForbidden("empty blob ref")
        raw = Path(ref)
        if raw.is_absolute() or ".." in raw.parts:
            raise PathForbidden(f"forbidden blob ref: {ref!r}")
        raw_path = self.root / raw
        if raw_path.is_symlink():
            raise PathForbidden(f"blob ref must not be a symlink: {ref!r}")
        path = raw_path.resolve()
        try:
            path.relative_to(self.root)
        except ValueError as exc:
            raise PathForbidden(f"blob ref escapes session: {ref!r}") from exc
        if not path.exists():
            raise NotFound(f"blob ref does not exist: {ref!r}")
        return path

    def read_blob(self, ref: str) -> Any:
        path = self.resolve_ref(ref)
        return json.loads(path.read_text(encoding="utf-8"))

    def read_events(self) -> Iterator[dict[str, Any]]:
        if not self.events_path.exists():
            return
        with self.events_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                yield json.loads(line)
