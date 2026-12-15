"""Configuration loading.

Runtime secrets are never stored in config files: the config only names the
environment variable that holds the API key. `base_url`, model names and
headers live in `config.local.json` (gitignored) / `config.example.json`.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

from .core.models import ReasoningReplay

DEFAULT_CONFIG_FILE = "config.local.json"
EXAMPLE_CONFIG_FILE = "config.example.json"


class ConfigModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LLMConfig(ConfigModel):
    base_url: str = ""
    api_key_env: str = "OPENAI_API_KEY"
    model: str = ""
    default_headers: dict[str, str] = Field(default_factory=dict)
    request_headers: dict[str, str] = Field(default_factory=dict)
    reasoning_replay: ReasoningReplay = "tool_loop"
    timeout_s: float = Field(default=120.0, gt=0)
    max_retries: int = Field(default=2, ge=0, le=10)
    temperature: float | None = Field(default=0.2, ge=0, le=2)
    max_completion_tokens: int | None = Field(default=None, ge=1)

    def resolve_api_key(self) -> str | None:
        value = os.environ.get(self.api_key_env)
        return value or None

    def require_ready(self) -> None:
        missing: list[str] = []
        if not self.base_url.strip():
            missing.append("llm.base_url")
        if not self.model.strip():
            missing.append("llm.model")
        if not self.resolve_api_key():
            missing.append(f"environment variable {self.api_key_env}")
        if missing:
            raise ValueError("LLM configuration is incomplete: " + ", ".join(missing))


class MCPConfig(ConfigModel):
    command: str = ""
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    cwd: str | None = None
    startup_timeout_s: float = Field(default=30.0, gt=0)
    call_timeout_s: float = Field(default=120.0, gt=0)


class S2ProviderConfig(ConfigModel):
    enabled: bool = True
    api_key_env: str = "S2_API_KEY"


class OpenAlexProviderConfig(ConfigModel):
    enabled: bool = True
    api_key_env: str = "OPENALEX_API_KEY"
    mailto: str = ""


class GrobidProviderConfig(ConfigModel):
    url: str = ""
    context_extraction: bool = True


class UnpaywallProviderConfig(ConfigModel):
    enabled: bool = True
    email: str = ""


class PrestigeProviderConfig(ConfigModel):
    enabled: bool = True


class CoreProviderConfig(ConfigModel):
    enabled: bool = False
    api_key_env: str = "CORE_API_KEY"


class EcosystemProviderConfig(ConfigModel):
    enabled: bool = True
    github_token_env: str = "GITHUB_TOKEN"
    hf_token_env: str = "HF_TOKEN"


class ProvidersConfig(ConfigModel):
    s2: S2ProviderConfig = Field(default_factory=S2ProviderConfig)
    openalex: OpenAlexProviderConfig = Field(default_factory=OpenAlexProviderConfig)
    grobid: GrobidProviderConfig = Field(default_factory=GrobidProviderConfig)
    unpaywall: UnpaywallProviderConfig = Field(default_factory=UnpaywallProviderConfig)
    prestige: PrestigeProviderConfig = Field(default_factory=PrestigeProviderConfig)
    core: CoreProviderConfig = Field(default_factory=CoreProviderConfig)
    ecosystem: EcosystemProviderConfig = Field(default_factory=EcosystemProviderConfig)


class ImpactConfig(ConfigModel):
    """Explicit thresholds for the OpenAlex impact proxy.

    Every threshold is optional.  When none is configured, the pipeline records
    raw metrics only and must not emit ``is_high_impact_proxy``.
    """

    author_h_index: int | None = Field(default=None, ge=0)
    author_cited_by_count: int | None = Field(default=None, ge=0)
    paper_cited_by_count: int | None = Field(default=None, ge=0)

    @property
    def configured(self) -> bool:
        return any(
            value is not None
            for value in (
                self.author_h_index,
                self.author_cited_by_count,
                self.paper_cited_by_count,
            )
        )


class FacultyDirectory(ConfigModel):
    url: str = Field(pattern=r"^https://")
    institution: str = Field(min_length=2)
    aliases: list[str] = Field(default_factory=list)
    departments: list[str] = Field(default_factory=list)


class AppConfig(ConfigModel):
    faculty_directories: list[FacultyDirectory] | None = None
    llm: LLMConfig = Field(default_factory=LLMConfig)
    mcp: MCPConfig | None = None
    providers: ProvidersConfig = Field(default_factory=ProvidersConfig)
    impact: ImpactConfig = Field(default_factory=ImpactConfig)
    runs_dir: str = "runs"
    cache_dir: str = "cache"
    local_pdf_dir: str = ""
    max_tool_result_chars: int = Field(default=20_000, ge=500)
    max_agent_steps: int = Field(default=12, ge=1, le=100)

    _base_dir: Path = PrivateAttr(default_factory=Path.cwd)

    def set_base_dir(self, path: str | Path) -> None:
        self._base_dir = Path(path).resolve()

    @property
    def base_dir(self) -> Path:
        return self._base_dir

    @property
    def runs_path(self) -> Path:
        path = Path(self.runs_dir)
        return path if path.is_absolute() else self._base_dir / path

    @property
    def cache_path(self) -> Path:
        path = Path(self.cache_dir)
        return path if path.is_absolute() else self._base_dir / path

    @property
    def s2_enabled(self) -> bool:
        """Whether Semantic Scholar may be called at all.

        An API key is mandatory: without it the provider is forced off even if
        the config file asks for it.  With a key, ``providers.s2.enabled`` can
        still explicitly disable S2.
        """

        key_env = self.providers.s2.api_key_env or "S2_API_KEY"
        return bool(self.providers.s2.enabled and os.environ.get(key_env))

    @property
    def openalex_api_key(self) -> str:
        key_env = self.providers.openalex.api_key_env or "OPENALEX_API_KEY"
        return os.environ.get(key_env) or ""

    @property
    def openalex_mailto(self) -> str:
        configured = self.providers.openalex.mailto.strip()
        if configured:
            return configured
        return (
            os.environ.get("OPENALEX_MAILTO")
            or os.environ.get("CITEAGENT_OPENALEX_MAILTO")
            or ""
        )

    @property
    def unpaywall_email(self) -> str:
        configured = self.providers.unpaywall.email.strip()
        if configured:
            return configured
        return (
            os.environ.get("UNPAYWALL_EMAIL")
            or os.environ.get("CITEAGENT_UNPAYWALL_EMAIL")
            or self.openalex_mailto
        )

    @property
    def core_api_key(self) -> str:
        key_env = self.providers.core.api_key_env or "CORE_API_KEY"
        return os.environ.get(key_env) or ""

    @property
    def core_enabled(self) -> bool:
        return bool(self.providers.core.enabled and self.core_api_key)

    @property
    def github_token(self) -> str:
        key_env = self.providers.ecosystem.github_token_env or "GITHUB_TOKEN"
        return os.environ.get(key_env) or ""

    @property
    def hf_token(self) -> str:
        key_env = self.providers.ecosystem.hf_token_env or "HF_TOKEN"
        return os.environ.get(key_env) or ""

    @property
    def ecosystem_enabled(self) -> bool:
        return bool(self.providers.ecosystem.enabled)

    @property
    def provider_mode(self) -> str:
        return "s2_enabled" if self.s2_enabled else "openalex_only"

    @property
    def grobid_url(self) -> str:
        configured = self.providers.grobid.url.strip()
        if configured:
            return configured
        return (
            os.environ.get("CITEAGENT_GROBID_URL")
            or os.environ.get("GROBID_URL")
            or ""
        )


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"config file must contain a JSON object: {path}")
    return data


def _json_env(name: str) -> dict[str, Any] | None:
    raw = os.environ.get(name)
    if not raw:
        return None
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError(f"{name} must be a JSON object")
    return parsed


def _env_bool(name: str) -> bool | None:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return None
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _apply_provider_env(config: AppConfig) -> None:
    explicit = _env_bool("CITEAGENT_S2_ENABLED")
    if explicit is not None:
        config.providers.s2.enabled = explicit
    key_env = config.providers.s2.api_key_env or "S2_API_KEY"
    if not os.environ.get(key_env):
        config.providers.s2.enabled = False
    unpaywall_flag = _env_bool("CITEAGENT_UNPAYWALL_ENABLED")
    if unpaywall_flag is not None:
        config.providers.unpaywall.enabled = unpaywall_flag
    prestige_flag = _env_bool("CITEAGENT_PRESTIGE_ENABLED")
    if prestige_flag is not None:
        config.providers.prestige.enabled = prestige_flag
    core_flag = _env_bool("CITEAGENT_CORE_ENABLED")
    if core_flag is not None:
        config.providers.core.enabled = core_flag
    eco_flag = _env_bool("CITEAGENT_ECOSYSTEM_ENABLED")
    if eco_flag is not None:
        config.providers.ecosystem.enabled = eco_flag


def load_config(path: str | Path | None = None) -> AppConfig:
    """Load config and apply environment overrides.

    Search order:
    1. explicit path argument
    2. `CITEAGENT_CONFIG`
    3. `config.local.json` if it exists
    4. `config.example.json` if it exists
    5. built-in defaults
    """

    config_path: Path | None
    if path is not None:
        config_path = Path(path)
    elif os.environ.get("CITEAGENT_CONFIG"):
        config_path = Path(os.environ["CITEAGENT_CONFIG"])
    else:
        local = Path(DEFAULT_CONFIG_FILE)
        example = Path(EXAMPLE_CONFIG_FILE)
        if local.exists():
            config_path = local
        elif example.exists():
            config_path = example
        else:
            config_path = None

    data = _read_json(config_path) if config_path else {}
    config = AppConfig.model_validate(data)
    config.set_base_dir(config_path.parent if config_path else Path.cwd())
    _apply_provider_env(config)

    llm_updates: dict[str, Any] = {}
    for env_name, field_name in (
        ("LLM_BASE_URL", "base_url"),
        ("OPENAI_BASE_URL", "base_url"),
        ("LLM_MODEL", "model"),
        ("OPENAI_MODEL", "model"),
        ("LLM_API_KEY_ENV", "api_key_env"),
        ("LLM_REASONING_REPLAY", "reasoning_replay"),
    ):
        value = os.environ.get(env_name)
        if value:
            llm_updates[field_name] = value
    for env_name, field_name in (
        ("LLM_TIMEOUT_S", "timeout_s"),
        ("LLM_MAX_RETRIES", "max_retries"),
        ("LLM_MAX_COMPLETION_TOKENS", "max_completion_tokens"),
    ):
        value = os.environ.get(env_name)
        if value:
            llm_updates[field_name] = float(value) if field_name == "timeout_s" else int(value)
    default_headers = _json_env("LLM_DEFAULT_HEADERS")
    if default_headers is not None:
        llm_updates["default_headers"] = default_headers
    request_headers = _json_env("LLM_REQUEST_HEADERS")
    if request_headers is not None:
        llm_updates["request_headers"] = request_headers

    if llm_updates:
        config.llm = config.llm.model_copy(update=llm_updates)

    mcp_updates: dict[str, Any] = {}
    for env_name, field_name in (
        ("MCP_COMMAND", "command"),
        ("MCP_CWD", "cwd"),
    ):
        value = os.environ.get(env_name)
        if value:
            mcp_updates[field_name] = value
    mcp_args = os.environ.get("MCP_ARGS")
    if mcp_args:
        parsed_args = json.loads(mcp_args)
        if not isinstance(parsed_args, list):
            raise ValueError("MCP_ARGS must be a JSON array")
        mcp_updates["args"] = [str(item) for item in parsed_args]
    if mcp_updates:
        if config.mcp is None:
            config.mcp = MCPConfig()
        config.mcp = config.mcp.model_copy(update=mcp_updates)

    runs_dir = os.environ.get("RUNS_DIR")
    if runs_dir:
        config.runs_dir = runs_dir
    cache_dir = os.environ.get("CACHE_DIR")
    if cache_dir:
        config.cache_dir = cache_dir
    local_pdf_dir = os.environ.get("CITEAGENT_LOCAL_PDF_DIR") or os.environ.get("LOCAL_PDF_DIR")
    if local_pdf_dir:
        config.local_pdf_dir = local_pdf_dir

    return config
