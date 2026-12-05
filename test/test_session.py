from __future__ import annotations

from pathlib import Path

import pytest

from src.core.errors import InvalidArgument, PathForbidden
from src.core.session import SessionStore, atomic_write_text


def test_atomic_write_leaves_no_temp_file(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "file.txt"
    atomic_write_text(target, "hello")
    assert target.read_text(encoding="utf-8") == "hello"
    leftovers = [p for p in target.parent.iterdir() if p.name.endswith(".tmp")]
    assert leftovers == []


def test_request_is_immutable(tmp_path: Path) -> None:
    store = SessionStore.create(tmp_path / "runs", "ses_abc123")
    store.write_request({"schema_version": "1.0"})
    with pytest.raises(InvalidArgument):
        store.write_request({"schema_version": "2.0"})


def test_event_sequence_and_blob_ref(tmp_path: Path) -> None:
    store = SessionStore.create(tmp_path / "runs", "ses_abc123")
    first = store.append_event({"type": "state", "state": "created", "phase": "CREATED"})
    second = store.append_event({"type": "state", "state": "running", "phase": "RESOLVING_SCHOLAR"})
    assert (first["seq"], second["seq"]) == (1, 2)

    blob = store.write_blob("tool_logs", 1, {"hello": "world"})
    assert store.read_blob(blob.ref) == {"hello": "world"}
    assert store.resolve_ref(blob.ref).exists()


def test_parent_traversal_is_forbidden(tmp_path: Path) -> None:
    store = SessionStore.create(tmp_path / "runs", "ses_abc123")
    with pytest.raises(PathForbidden):
        store.resolve_ref("../secret.json")
    with pytest.raises(PathForbidden):
        store.resolve_ref("tool_logs/../../secret.json")


def test_reopen_continues_sequence(tmp_path: Path) -> None:
    store = SessionStore.create(tmp_path / "runs", "ses_abc123")
    store.append_event({"type": "state"})
    reopened = SessionStore.open(tmp_path / "runs", "ses_abc123")
    third = reopened.append_event({"type": "state"})
    assert third["seq"] == 2
    assert [event["seq"] for event in reopened.read_events()] == [1, 2]
