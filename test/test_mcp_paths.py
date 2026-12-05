from __future__ import annotations

from pathlib import Path

import pytest

from src.core.errors import InvalidArgument, NotFound, PathForbidden
from src.core.session import SessionStore
from src.mcp_tools.paths import (
    file_sha256,
    read_json,
    relative_session_path,
    session_root,
    write_json,
    write_text,
    writable_path,
)


def test_session_root_and_writable_path(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    SessionStore.create(runs, "ses_test")
    root = session_root(runs, "ses_test")
    assert root.name == "ses_test"
    report = writable_path(runs, "ses_test", "report.md", must_exist=False)
    assert report == root / "report.md"
    assert relative_session_path("ses_test", "report.md") == "runs/ses_test/report.md"


def test_session_root_rejects_invalid_id(tmp_path: Path) -> None:
    with pytest.raises(InvalidArgument):
        session_root(tmp_path / "runs", "../../etc/passwd")


def test_session_root_missing(tmp_path: Path) -> None:
    with pytest.raises(NotFound):
        session_root(tmp_path / "runs", "ses_missing")


def test_session_root_rejects_symlink(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    SessionStore.create(runs, "ses_real")
    (runs / "ses_link").symlink_to(runs / "ses_real", target_is_directory=True)
    with pytest.raises(PathForbidden):
        session_root(runs, "ses_link")


def test_writable_path_rejects_non_mcp_file(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    SessionStore.create(runs, "ses_test")
    with pytest.raises(PathForbidden):
        writable_path(runs, "ses_test", "citations.json")


def test_writable_path_rejects_symlink_file(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    SessionStore.create(runs, "ses_test")
    target = tmp_path / "outside.md"
    target.write_text("outside", encoding="utf-8")
    (runs / "ses_test" / "report.md").symlink_to(target)
    with pytest.raises(PathForbidden):
        writable_path(runs, "ses_test", "report.md")


def test_write_text_enforces_size_and_read_json(tmp_path: Path) -> None:
    path = tmp_path / "evidence.json"
    with pytest.raises(InvalidArgument):
        write_text(path, "hello", max_bytes=1)
    assert write_json(path, {"evidence": []}) > 0
    assert read_json(path) == {"evidence": []}
    assert file_sha256(path).startswith("sha256:")
