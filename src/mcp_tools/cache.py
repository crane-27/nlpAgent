"""SQLite cache shared by the Search and Evidence services.

Only the Search side writes provider data and fulltexts.  Evidence reads the
same rows to validate citation edges and source hashes; it never mutates this
cache.  The database lives under ``cache/cache.db`` and is gitignored.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Iterable

from ..core.errors import CiteAgentError, InternalError
from ..core.session import atomic_write_text
from ..utils import json_dumps, sha256_text
from .paths import atomic_write_bytes

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE IF NOT EXISTS authors (
    author_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    source TEXT,
    fetched_at TEXT NOT NULL,
    expires_at REAL
);

CREATE TABLE IF NOT EXISTS papers (
    paper_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    source TEXT,
    fetched_at TEXT NOT NULL,
    expires_at REAL
);

CREATE TABLE IF NOT EXISTS aliases (
    alias TEXT PRIMARY KEY,
    paper_id TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS citation_edges (
    target_id TEXT NOT NULL,
    citing_id TEXT NOT NULL,
    payload TEXT NOT NULL,
    source TEXT,
    fetched_at TEXT NOT NULL,
    expires_at REAL,
    PRIMARY KEY (target_id, citing_id)
);

CREATE TABLE IF NOT EXISTS fulltexts (
    paper_id TEXT NOT NULL,
    version TEXT NOT NULL,
    parser TEXT NOT NULL,
    parser_version TEXT NOT NULL,
    text_sha256 TEXT NOT NULL,
    pdf_sha256 TEXT,
    provider TEXT,
    url TEXT,
    text_path TEXT NOT NULL,
    index_path TEXT,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (paper_id, version, parser, parser_version, text_sha256)
);

CREATE TABLE IF NOT EXISTS api_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider TEXT NOT NULL,
    endpoint TEXT NOT NULL,
    params_hash TEXT,
    status TEXT,
    cost_usd REAL NOT NULL DEFAULT 0,
    ts TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS negative_cache (
    key TEXT PRIMARY KEY,
    code TEXT NOT NULL,
    message TEXT NOT NULL,
    retryable INTEGER NOT NULL DEFAULT 0,
    retry_after_s REAL,
    expires_at REAL NOT NULL
);
"""


def _now() -> float:
    return time.time()


def _iso_now() -> str:
    from ..utils import utc_now

    return utc_now()


def cached_fulltext_hashes(root: Path, paper_ids: Iterable[str]) -> dict[str, str]:
    """Read-only shortlist hints. No new database, network calls or schema writes."""
    db = Path(root).resolve() / "cache.db"
    hits = {}
    if not db.is_file():
        return hits
    try:
        conn = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=1)
        try:
            for pid in set(paper_ids):
                rows = conn.execute(
                    "SELECT text_sha256, text_path FROM fulltexts WHERE paper_id=? "
                    "ORDER BY (version='published') DESC, fetched_at DESC", (pid,))
                for digest, relative in rows:
                    try:
                        path = (db.parent / relative).resolve()
                        if not path.is_relative_to(db.parent / "fulltexts"):
                            continue
                        text = path.read_bytes().decode("utf-8")
                        if text.strip() and sha256_text(text) == digest:
                            hits[pid] = digest
                            break
                    except (OSError, UnicodeError):
                        continue
        finally:
            conn.close()
    except sqlite3.Error as exc:
        logger.warning("Unable to inspect fulltext cache: %s", exc)
    return hits


class Cache:
    def __init__(
        self,
        cache_dir: str | Path,
        *,
        metadata_ttl_days: int = 30,
        citations_ttl_days: int = 7,
        negative_ttl_minutes: int = 10,
    ) -> None:
        self.root = Path(cache_dir).expanduser().resolve()
        self.db_path = self.root / "cache.db"
        self.fulltexts_dir = self.root / "fulltexts"
        self.pdfs_dir = self.root / "pdfs"
        self.metadata_ttl_days = max(0, int(metadata_ttl_days))
        self.citations_ttl_days = max(0, int(citations_ttl_days))
        self.negative_ttl_minutes = max(0, int(negative_ttl_minutes))
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None

    # ------------------------------------------------------------------
    # Connection/schema
    # ------------------------------------------------------------------
    def connect(self) -> sqlite3.Connection:
        with self._lock:
            if self._conn is not None:
                return self._conn
            self.root.mkdir(parents=True, exist_ok=True)
            self.fulltexts_dir.mkdir(parents=True, exist_ok=True)
            self.pdfs_dir.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(
                self.db_path,
                check_same_thread=False,
                timeout=5.0,
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA busy_timeout=5000")
            conn.executescript(_SCHEMA)
            version = int(conn.execute("PRAGMA user_version").fetchone()[0])
            if version == 0:
                conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            elif version > SCHEMA_VERSION:
                conn.close()
                raise InternalError(
                    "cache schema is newer than this build",
                    details={"found": version, "supported": SCHEMA_VERSION},
                )
            conn.commit()
            self._conn = conn
            return conn

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _ttl(self, days: int) -> float:
        return _now() + max(0, days) * 86400.0

    def _loads(self, raw: str | bytes | None) -> dict[str, Any] | None:
        if raw is None:
            return None
        try:
            value = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            return None
        return value if isinstance(value, dict) else None

    def _get_json_row(self, table: str, key_column: str, key: str) -> dict[str, Any] | None:
        conn = self.connect()
        with self._lock:
            row = conn.execute(
                f"SELECT payload, expires_at FROM {table} WHERE {key_column} = ?",
                (key,),
            ).fetchone()
            if row is None:
                return None
            expires_at = row["expires_at"]
            if expires_at is not None and float(expires_at) < _now():
                conn.execute(f"DELETE FROM {table} WHERE {key_column} = ?", (key,))
                conn.commit()
                return None
            return self._loads(row["payload"])

    def _put_json_row(
        self,
        table: str,
        key_column: str,
        key: str,
        payload: dict[str, Any],
        *,
        source: str | None,
        expires_at: float | None,
    ) -> None:
        conn = self.connect()
        with self._lock:
            conn.execute(
                f"""
                INSERT INTO {table} ({key_column}, payload, source, fetched_at, expires_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT({key_column}) DO UPDATE SET
                    payload=excluded.payload,
                    source=excluded.source,
                    fetched_at=excluded.fetched_at,
                    expires_at=excluded.expires_at
                """,
                (key, json_dumps(payload), source, _iso_now(), expires_at),
            )
            conn.commit()

    # ------------------------------------------------------------------
    # Authors / papers / aliases
    # ------------------------------------------------------------------
    def get_author(self, author_id: str) -> dict[str, Any] | None:
        return self._get_json_row("authors", "author_id", author_id)

    def put_author(
        self,
        author_id: str,
        payload: dict[str, Any],
        *,
        source: str | None = None,
        ttl_days: int | None = None,
    ) -> None:
        self._put_json_row(
            "authors",
            "author_id",
            author_id,
            payload,
            source=source,
            expires_at=self._ttl(self.metadata_ttl_days if ttl_days is None else ttl_days),
        )

    def get_alias(self, alias: str) -> str | None:
        conn = self.connect()
        with self._lock:
            row = conn.execute("SELECT paper_id FROM aliases WHERE alias = ?", (alias,)).fetchone()
            return str(row["paper_id"]) if row is not None else None

    def put_alias(self, alias: str, paper_id: str) -> None:
        if not alias or not paper_id:
            return
        conn = self.connect()
        with self._lock:
            conn.execute(
                """
                INSERT INTO aliases (alias, paper_id) VALUES (?, ?)
                ON CONFLICT(alias) DO UPDATE SET paper_id=excluded.paper_id
                """,
                (alias, paper_id),
            )
            conn.commit()

    def get_paper(self, paper_id: str) -> dict[str, Any] | None:
        payload = self._get_json_row("papers", "paper_id", paper_id)
        if payload is not None:
            return payload
        alias_target = self.get_alias(paper_id)
        if alias_target and alias_target != paper_id:
            return self._get_json_row("papers", "paper_id", alias_target)
        return None

    def put_paper(
        self,
        paper_id: str,
        payload: dict[str, Any],
        *,
        source: str | None = None,
        ttl_days: int | None = None,
        aliases: Iterable[str] = (),
    ) -> None:
        self._put_json_row(
            "papers",
            "paper_id",
            paper_id,
            payload,
            source=source,
            expires_at=self._ttl(self.metadata_ttl_days if ttl_days is None else ttl_days),
        )
        if isinstance(aliases, str):
            aliases = [aliases]
        for alias in {paper_id, *aliases}:
            self.put_alias(str(alias), paper_id)

    # ------------------------------------------------------------------
    # Citation edges
    # ------------------------------------------------------------------
    def get_citation_edge(self, target_id: str, citing_id: str) -> dict[str, Any] | None:
        conn = self.connect()
        with self._lock:
            row = conn.execute(
                """
                SELECT payload, expires_at FROM citation_edges
                WHERE target_id = ? AND citing_id = ?
                """,
                (target_id, citing_id),
            ).fetchone()
            if row is None:
                return None
            expires_at = row["expires_at"]
            if expires_at is not None and float(expires_at) < _now():
                conn.execute(
                    "DELETE FROM citation_edges WHERE target_id = ? AND citing_id = ?",
                    (target_id, citing_id),
                )
                conn.commit()
                return None
            return self._loads(row["payload"])

    def put_citation_edge(
        self,
        target_id: str,
        citing_id: str,
        payload: dict[str, Any],
        *,
        source: str | None = None,
        ttl_days: int | None = None,
    ) -> None:
        conn = self.connect()
        with self._lock:
            conn.execute(
                """
                INSERT INTO citation_edges
                    (target_id, citing_id, payload, source, fetched_at, expires_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(target_id, citing_id) DO UPDATE SET
                    payload=excluded.payload,
                    source=excluded.source,
                    fetched_at=excluded.fetched_at,
                    expires_at=excluded.expires_at
                """,
                (
                    target_id,
                    citing_id,
                    json_dumps(payload),
                    source,
                    _iso_now(),
                    self._ttl(self.citations_ttl_days if ttl_days is None else ttl_days),
                ),
            )
            conn.commit()

    # ------------------------------------------------------------------
    # Fulltexts
    # ------------------------------------------------------------------
    def _fulltext_path(self, text_sha256: str) -> Path:
        if not text_sha256.startswith("sha256:"):
            raise InternalError("fulltext text hash must start with sha256:")
        digest = text_sha256.split(":", 1)[1]
        if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
            raise InternalError("fulltext text hash is not a lowercase sha256")
        return self.fulltexts_dir / f"{digest}.txt"

    def _index_path(self, text_sha256: str) -> Path:
        return self._fulltext_path(text_sha256).with_suffix(".index.json")

    def get_fulltext(
        self,
        paper_id: str,
        *,
        version: str | None = None,
        source_sha256: str | None = None,
        include_text: bool = False,
    ) -> dict[str, Any] | None:
        conn = self.connect()
        clauses = ["paper_id = ?"]
        params: list[Any] = [paper_id]
        if version:
            clauses.append("version = ?")
            params.append(version)
        if source_sha256:
            clauses.append("text_sha256 = ?")
            params.append(source_sha256)
        query = (
            "SELECT * FROM fulltexts WHERE "
            + " AND ".join(clauses)
            + " ORDER BY fetched_at DESC LIMIT 1"
        )
        with self._lock:
            row = conn.execute(query, tuple(params)).fetchone()
            if row is None:
                return None
            result = dict(row)
        if include_text:
            text_path = self.root / result["text_path"]
            try:
                result["text"] = text_path.read_bytes().decode("utf-8")
            except (FileNotFoundError, UnicodeError):
                return None
            if sha256_text(result["text"]) != result["text_sha256"]:
                return None
            index_path = result.get("index_path")
            if index_path:
                try:
                    result["index"] = json.loads((self.root / str(index_path)).read_text(encoding="utf-8"))
                except (FileNotFoundError, json.JSONDecodeError):
                    result["index"] = None
        return result

    def list_fulltext_versions(self, paper_id: str) -> list[str]:
        conn = self.connect()
        with self._lock:
            rows = conn.execute(
                "SELECT DISTINCT version FROM fulltexts WHERE paper_id = ? ORDER BY version",
                (paper_id,),
            ).fetchall()
            return [str(row["version"]) for row in rows]

    def put_fulltext(
        self,
        *,
        paper_id: str,
        version: str,
        parser: str,
        parser_version: str,
        text: str,
        pdf_sha256: str | None,
        provider: str | None,
        url: str | None,
        index: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        text_sha256 = sha256_text(text)
        text_path = self._fulltext_path(text_sha256)
        if not text_path.exists() or text_path.read_bytes() != text.encode("utf8"):
            atomic_write_text(text_path, text)
        index_ref: str | None = None
        if index is not None:
            index_path = self._index_path(text_sha256)
            atomic_write_text(index_path, json_dumps(index, pretty=False))
            index_ref = str(index_path.relative_to(self.root))
        text_ref = str(text_path.relative_to(self.root))
        conn = self.connect()
        with self._lock:
            conn.execute(
                """
                INSERT INTO fulltexts
                    (paper_id, version, parser, parser_version, text_sha256,
                     pdf_sha256, provider, url, text_path, index_path, fetched_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(paper_id, version, parser, parser_version, text_sha256)
                DO UPDATE SET
                    pdf_sha256=excluded.pdf_sha256,
                    provider=excluded.provider,
                    url=excluded.url,
                    text_path=excluded.text_path,
                    index_path=excluded.index_path,
                    fetched_at=excluded.fetched_at
                """,
                (
                    paper_id,
                    version,
                    parser,
                    parser_version,
                    text_sha256,
                    pdf_sha256,
                    provider,
                    url,
                    text_ref,
                    index_ref,
                    _iso_now(),
                ),
            )
            conn.commit()
        row = self.get_fulltext(paper_id, version=version, source_sha256=text_sha256)
        if row is None:  # pragma: no cover - defensive
            raise InternalError("fulltext row disappeared after write")
        return row

    def store_pdf(self, data: bytes) -> tuple[str, Path]:
        from ..utils import sha256_bytes

        digest = sha256_bytes(data)
        filename = digest.split(":", 1)[1] + ".pdf"
        path = self.pdfs_dir / filename
        if not path.exists():
            atomic_write_bytes(path, data)
        return digest, path

    # ------------------------------------------------------------------
    # API calls / negative cache
    # ------------------------------------------------------------------
    def record_api_call(
        self,
        provider: str,
        endpoint: str,
        *,
        params_hash: str | None = None,
        status: str | None = None,
        cost_usd: float = 0.0,
    ) -> None:
        conn = self.connect()
        with self._lock:
            conn.execute(
                """
                INSERT INTO api_calls (provider, endpoint, params_hash, status, cost_usd, ts)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (provider, endpoint, params_hash, status, float(cost_usd), _iso_now()),
            )
            conn.commit()

    def get_negative(self, key: str) -> dict[str, Any] | None:
        conn = self.connect()
        with self._lock:
            row = conn.execute(
                """
                SELECT code, message, retryable, retry_after_s, expires_at
                FROM negative_cache WHERE key = ?
                """,
                (key,),
            ).fetchone()
            if row is None:
                return None
            if float(row["expires_at"]) < _now():
                conn.execute("DELETE FROM negative_cache WHERE key = ?", (key,))
                conn.commit()
                return None
            return dict(row)

    def put_negative(self, key: str, error: CiteAgentError) -> None:
        conn = self.connect()
        with self._lock:
            conn.execute(
                """
                INSERT INTO negative_cache
                    (key, code, message, retryable, retry_after_s, expires_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    code=excluded.code,
                    message=excluded.message,
                    retryable=excluded.retryable,
                    retry_after_s=excluded.retry_after_s,
                    expires_at=excluded.expires_at
                """,
                (
                    key,
                    error.code.value,
                    error.message,
                    1 if error.retryable else 0,
                    error.retry_after_s,
                    _now() + self.negative_ttl_minutes * 60.0,
                ),
            )
            conn.commit()

    def clear_expired(self) -> None:
        conn = self.connect()
        now = _now()
        with self._lock:
            conn.execute("DELETE FROM authors WHERE expires_at IS NOT NULL AND expires_at < ?", (now,))
            conn.execute("DELETE FROM papers WHERE expires_at IS NOT NULL AND expires_at < ?", (now,))
            conn.execute(
                "DELETE FROM citation_edges WHERE expires_at IS NOT NULL AND expires_at < ?",
                (now,),
            )
            conn.execute("DELETE FROM negative_cache WHERE expires_at < ?", (now,))
            conn.commit()
