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


class AppConfig(ConfigModel):
    llm: LLMConfig = Field(default_factory=LLMConfig)
    mcp: MCPConfig | None = None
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
