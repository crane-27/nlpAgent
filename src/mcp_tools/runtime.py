"""Server runtime: configuration, cache, HTTP client and provider limiters."""

from __future__ import annotations

import asyncio
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .cache import Cache
from .http import HttpClient, HttpxTransport
from .ratelimit import CircuitBreaker, MinIntervalLimiter, TokenBucket


def _env(name: str, default: str = "") -> str:
    value = os.environ.get(name)
    return value if value not in (None, "") else default


def _env_float(name: str, default: float) -> float:
    raw = _env(name)
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_bool(name: str, default: bool = False) -> bool:
    raw = _env(name)
    if not raw:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class RuntimeConfig:
    runs_dir: Path
    cache_dir: Path
    local_pdf_dir: Path | None = None
    session_id: str | None = None
    offline: bool = False
    fulltext_cache_only: bool = False
    archive_index: Path | None = None
    s2_enabled: bool = False
    s2_api_key: str | None = None
    openalex_enabled: bool = True
    grobid_context_extraction: bool = True
    openalex_api_key: str | None = None
    openalex_mailto: str | None = None
    grobid_url: str | None = None
    s2_base_url: str = "https://api.semanticscholar.org/graph/v1"
    openalex_base_url: str = "https://api.openalex.org"
    arxiv_api_url: str = "https://export.arxiv.org/api/query"
    unpaywall_enabled: bool = True
    unpaywall_email: str | None = None
    unpaywall_base_url: str = "https://api.unpaywall.org/v2"
    prestige_enabled: bool = True
    wikidata_api_url: str = "https://www.wikidata.org/w/api.php"
    wikipedia_api_base: str = "https://en.wikipedia.org/api/rest_v1/page/summary"
    orcid_api_base: str = "https://pub.orcid.org/v3.0"
    core_enabled: bool = False
    core_api_key: str | None = None
    core_base_url: str = "https://api.core.ac.uk/v3"
    ecosystem_enabled: bool = True
    github_token: str | None = None
    hf_token: str | None = None
    github_api_base: str = "https://api.github.com"
    hf_api_base: str = "https://huggingface.co/api"
    hn_api_base: str = "https://hn.algolia.com/api/v1"
    allow_loopback: bool = False
    http_timeout_s: float = 30.0
    pdf_timeout_s: float = 60.0
    max_pdf_bytes: int = 50 * 1024 * 1024
    metadata_ttl_days: int = 30
    citations_ttl_days: int = 7
    negative_ttl_minutes: int = 10

    @classmethod
    def from_env(cls) -> "RuntimeConfig":
        runs_dir = Path(_env("CITEAGENT_RUNS_DIR", _env("RUNS_DIR", "runs"))).expanduser()
        cache_dir = Path(_env("CITEAGENT_CACHE_DIR", _env("CACHE_DIR", "cache"))).expanduser()
        local_pdf = _env("CITEAGENT_LOCAL_PDF_DIR", _env("LOCAL_PDF_DIR", ""))
        s2_api_key = os.environ.get("S2_API_KEY") or None
        # No key means S2 is hard-disabled regardless of the env flag; with a
        # key, CITEAGENT_S2_ENABLED=false can still opt out.
        if os.environ.get("CITEAGENT_S2_ENABLED") is not None:
            s2_enabled = _env_bool("CITEAGENT_S2_ENABLED")
        else:
            s2_enabled = bool(s2_api_key)
        s2_enabled = bool(s2_enabled and s2_api_key)
        return cls(
            runs_dir=runs_dir,
            cache_dir=cache_dir,
            local_pdf_dir=Path(local_pdf).expanduser() if local_pdf else None,
            session_id=os.environ.get("CITEAGENT_SESSION_ID") or None,
            offline=_env_bool("CITEAGENT_OFFLINE"),
            fulltext_cache_only=_env_bool("CITEAGENT_FULLTEXT_CACHE_ONLY"),
            archive_index=Path(index) if (index := os.environ.get("CITEAGENT_ARCHIVE_INDEX")) else None,
            s2_enabled=s2_enabled,
            s2_api_key=s2_api_key,
            openalex_enabled=_env_bool("CITEAGENT_OPENALEX_ENABLED", True),
            grobid_context_extraction=_env_bool("CITEAGENT_GROBID_CONTEXT_EXTRACTION", True),
            openalex_api_key=os.environ.get("OPENALEX_API_KEY") or None,
            openalex_mailto=(
                os.environ.get("OPENALEX_MAILTO")
                or os.environ.get("CITEAGENT_OPENALEX_MAILTO")
                or None
            ),
            grobid_url=(
                os.environ.get("CITEAGENT_GROBID_URL")
                or os.environ.get("GROBID_URL")
                or None
            ),
            s2_base_url=_env(
                "CITEAGENT_S2_BASE_URL", "https://api.semanticscholar.org/graph/v1"
            ).rstrip("/"),
            openalex_base_url=_env(
                "CITEAGENT_OPENALEX_BASE_URL", "https://api.openalex.org"
            ).rstrip("/"),
            arxiv_api_url=_env(
                "CITEAGENT_ARXIV_API_URL", "https://export.arxiv.org/api/query"
            ),
            unpaywall_enabled=(
                _env_bool("CITEAGENT_UNPAYWALL_ENABLED", True)
                if os.environ.get("CITEAGENT_UNPAYWALL_ENABLED") is not None
                else True
            ),
            unpaywall_email=(
                os.environ.get("UNPAYWALL_EMAIL")
                or os.environ.get("CITEAGENT_UNPAYWALL_EMAIL")
                or os.environ.get("OPENALEX_MAILTO")
                or os.environ.get("CITEAGENT_OPENALEX_MAILTO")
                or None
            ),
            unpaywall_base_url=_env(
                "CITEAGENT_UNPAYWALL_BASE_URL", "https://api.unpaywall.org/v2"
            ).rstrip("/"),
            prestige_enabled=(
                _env_bool("CITEAGENT_PRESTIGE_ENABLED", True)
                if os.environ.get("CITEAGENT_PRESTIGE_ENABLED") is not None
                else True
            ),
            wikidata_api_url=_env(
                "CITEAGENT_WIKIDATA_API_URL", "https://www.wikidata.org/w/api.php"
            ),
            wikipedia_api_base=_env(
                "CITEAGENT_WIKIPEDIA_API_BASE",
                "https://en.wikipedia.org/api/rest_v1/page/summary",
            ).rstrip("/"),
            orcid_api_base=_env(
                "CITEAGENT_ORCID_API_BASE", "https://pub.orcid.org/v3.0"
            ).rstrip("/"),
            core_enabled=bool(
                (
                    _env_bool("CITEAGENT_CORE_ENABLED", False)
                    if os.environ.get("CITEAGENT_CORE_ENABLED") is not None
                    else bool(os.environ.get("CORE_API_KEY"))
                )
                and os.environ.get("CORE_API_KEY")
            ),
            core_api_key=os.environ.get("CORE_API_KEY") or None,
            core_base_url=_env(
                "CITEAGENT_CORE_BASE_URL", "https://api.core.ac.uk/v3"
            ).rstrip("/"),
            ecosystem_enabled=(
                _env_bool("CITEAGENT_ECOSYSTEM_ENABLED", True)
                if os.environ.get("CITEAGENT_ECOSYSTEM_ENABLED") is not None
                else True
            ),
            github_token=os.environ.get("GITHUB_TOKEN") or None,
            hf_token=os.environ.get("HF_TOKEN") or None,
            github_api_base=_env(
                "CITEAGENT_GITHUB_API_BASE", "https://api.github.com"
            ).rstrip("/"),
            hf_api_base=(
                _env("CITEAGENT_HF_API_BASE")
                or (
                    _env("HF_ENDPOINT").rstrip("/") + "/api"
                    if _env("HF_ENDPOINT")
                    else "https://huggingface.co/api"
                )
            ).rstrip("/"),
            hn_api_base=_env(
                "CITEAGENT_HN_API_BASE", "https://hn.algolia.com/api/v1"
            ).rstrip("/"),
            allow_loopback=_env_bool("CITEAGENT_ALLOW_LOOPBACK"),
            http_timeout_s=max(1.0, _env_float("CITEAGENT_HTTP_TIMEOUT_S", 30.0)),
            pdf_timeout_s=max(1.0, _env_float("CITEAGENT_PDF_TIMEOUT_S", 60.0)),
            max_pdf_bytes=max(1024, _env_int("CITEAGENT_MAX_PDF_MB", 50) * 1024 * 1024),
            metadata_ttl_days=max(0, _env_int("CITEAGENT_METADATA_TTL_DAYS", 30)),
            citations_ttl_days=max(0, _env_int("CITEAGENT_CITATIONS_TTL_DAYS", 7)),
            negative_ttl_minutes=max(0, _env_int("CITEAGENT_NEGATIVE_TTL_MINUTES", 10)),
        )

    @property
    def provider_mode(self) -> str:
        return "s2_enabled" if self.s2_enabled else "openalex_only"


class Runtime:
    def __init__(
        self,
        config: RuntimeConfig,
        *,
        cache: Cache | None = None,
        http: HttpClient | None = None,
        transport: Any | None = None,
    ) -> None:
        self.config = config
        self.archive = json.loads(config.archive_index.read_text(encoding="utf-8")) if config.archive_index else None
        self.session_id = config.session_id
        self.cache = cache or Cache(
            config.cache_dir,
            metadata_ttl_days=config.metadata_ttl_days,
            citations_ttl_days=config.citations_ttl_days,
            negative_ttl_minutes=config.negative_ttl_minutes,
        )
        if http is not None:
            self.http = http
        elif transport is not None:
            self.http = HttpClient(
                transport,
                timeout_s=config.http_timeout_s,
                max_download_bytes=config.max_pdf_bytes,
            )
        else:
            self.http = HttpClient(
                HttpxTransport(
                    timeout_s=config.http_timeout_s,
                    allow_loopback=config.allow_loopback,
                ),
                timeout_s=config.http_timeout_s,
                max_download_bytes=config.max_pdf_bytes,
            )

        # Provider limits follow docs/initialPlan.md 7.2.  S2 is serialized at
        # 1 RPS when keyed; anonymous requests still go through the same bucket
        # so retries cannot stampede the shared pool.
        self.s2_bucket = TokenBucket(1.0, capacity=1.0)
        self.s2_interval = MinIntervalLimiter(1.0)
        self.openalex_bucket = TokenBucket(
            30.0 if config.openalex_api_key else 10.0,
            capacity=1.0,
        )
        self.arxiv_interval = MinIntervalLimiter(3.0)
        self.unpaywall_bucket = TokenBucket(5.0, capacity=2.0)
        self.prestige_interval = MinIntervalLimiter(0.5)
        self.ecosystem_interval = MinIntervalLimiter(0.35)
        self.core_bucket = TokenBucket(2.0, capacity=1.0)
        self.grobid_semaphore = asyncio.Semaphore(2)
        self.s2_breaker = CircuitBreaker()
        self.openalex_breaker = CircuitBreaker()
        self.arxiv_breaker = CircuitBreaker()
        self.unpaywall_breaker = CircuitBreaker()
        self.prestige_breaker = CircuitBreaker()
        self.core_breaker = CircuitBreaker()
        self._locks: dict[str, asyncio.Lock] = {}

    @classmethod
    def from_env(cls) -> "Runtime":
        return cls(RuntimeConfig.from_env())

    def lock_for(self, key: str) -> asyncio.Lock:
        lock = self._locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[key] = lock
        return lock

    def evidence_lock(self, session_id: str) -> asyncio.Lock:
        return self.lock_for(f"evidence:{session_id}")

    def report_lock(self, session_id: str) -> asyncio.Lock:
        return self.lock_for(f"report:{session_id}")

    def close(self) -> None:
        self.cache.close()
