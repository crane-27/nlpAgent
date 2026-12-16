"""Local settings and gitignored secrets persistence for the CiteTrace Web UI.

Non-secret configuration lives in ``config.local.json``; runtime API keys live
in ``.citeagent.secrets.json`` (both gitignored) and are applied immediately to
``os.environ`` so subsequent sessions pick them up without restarting.
Raw secret values are never returned to the browser — only masked previews.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Mapping

from ..config import AppConfig, DEFAULT_CONFIG_FILE, load_config
from ..core.session import atomic_write_text

SECRETS_FILE = ".citeagent.secrets.json"
MODELS_FILE = ".citeagent.models.json"
TASK_MODEL_ROLES = ("research", "report", "critic", "parser")
VALID_EFFORTS = {None, "", "low", "medium", "high", "xhigh"}
_PROFILE_ID_RE = re.compile(r"[^a-zA-Z0-9_-]+")

SECRET_ENV_KEYS = (
    "OPENAI_API_KEY",
    "DEEPSEEK_API_KEY",
    "GEMINI_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENROUTER_API_KEY",
    "DASHSCOPE_API_KEY",
    "S2_API_KEY",
    "OPENALEX_API_KEY",
    "OPENALEX_MAILTO",
    "UNPAYWALL_EMAIL",
    "GITHUB_TOKEN",
    "HF_TOKEN",
    "HF_ENDPOINT",
    "CORE_API_KEY",
    "GROBID_URL",
)

NON_SECRET_ENV_KEYS = ("OPENALEX_MAILTO", "UNPAYWALL_EMAIL", "HF_ENDPOINT", "GROBID_URL")


def mask_secret(value: str | None) -> str:
    if not value:
        return ""
    text = value.strip()
    if len(text) <= 6:
        return "*" * len(text)
    return f"{text[:3]}***{text[-4:]}"


class SettingsStore:
    """Read/write local Web UI settings without leaking secrets."""

    def __init__(self, base_dir: Path | str | None = None, config_path: str | None = None) -> None:
        self.base_dir = Path(base_dir or Path.cwd()).resolve()
        self.config_path = (
            Path(config_path).resolve()
            if config_path
            else (self.base_dir / DEFAULT_CONFIG_FILE)
        )
        self.secrets_path = self.base_dir / SECRETS_FILE
        self.models_path = self.base_dir / MODELS_FILE
        self.apply_saved_secrets()

    def _read_secrets_file(self) -> dict[str, str]:
        if not self.secrets_path.exists():
            return {}
        try:
            raw = json.loads(self.secrets_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        if not isinstance(raw, dict):
            return {}
        return {
            str(k): str(v)
            for k, v in raw.items()
            if isinstance(k, str) and isinstance(v, str) and v.strip()
        }

    def apply_saved_secrets(self) -> None:
        """Load saved local secrets into process environment (without overwriting explicit env)."""
        for key, value in self._read_secrets_file().items():
            if value and not os.environ.get(key):
                os.environ[key] = value

    def load_app_config(self) -> AppConfig:
        self.apply_saved_secrets()
        explicit = str(self.config_path) if self.config_path.exists() else None
        cfg = load_config(explicit)
        if not self.config_path.exists():
            cfg.set_base_dir(self.base_dir)
        return cfg

    @staticmethod
    def _norm_effort(raw: Any) -> str | None:
        if raw is None:
            return None
        val = str(raw).strip().lower()
        if val in ("", "default", "none", "auto"):
            return None
        if val not in ("low", "medium", "high", "xhigh"):
            raise ValueError(f"invalid reasoning_effort: {raw!r}")
        return val

    @staticmethod
    def _slug_profile_id(raw: str, fallback: str) -> str:
        slug = _PROFILE_ID_RE.sub("_", (raw or "").strip()).strip("_").lower()
        return slug[:40] or fallback

    @staticmethod
    def _clean_task_models(raw_tasks: Any, valid_ids: set[str]) -> dict[str, str | None]:
        cleaned: dict[str, str | None] = {role: None for role in TASK_MODEL_ROLES}
        if not isinstance(raw_tasks, Mapping):
            return cleaned
        for role in TASK_MODEL_ROLES:
            val = raw_tasks.get(role)
            if isinstance(val, str):
                pid = val.strip()
                if pid and pid in valid_ids:
                    cleaned[role] = pid
        return cleaned

    def _load_model_profiles_raw(self, cfg: AppConfig) -> dict[str, Any]:
        """Load saved multi-model profiles, bootstrapping from current AppConfig if absent."""
        if self.models_path.exists():
            try:
                raw = json.loads(self.models_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and isinstance(raw.get("profiles"), list) and raw["profiles"]:
                    profiles: list[dict[str, Any]] = []
                    seen_ids: set[str] = set()
                    for idx, item in enumerate(raw["profiles"]):
                        if not isinstance(item, Mapping):
                            continue
                        pid = self._slug_profile_id(str(item.get("id") or ""), f"model_{idx + 1}")
                        if pid in seen_ids:
                            pid = f"{pid}_{idx + 1}"
                        seen_ids.add(pid)
                        model_name = str(item.get("model") or "").strip()
                        profiles.append(
                            {
                                "id": pid,
                                "name": str(item.get("name") or model_name or f"模型 {idx + 1}").strip(),
                                "base_url": str(item.get("base_url") or "").strip(),
                                "model": model_name,
                                "api_key_env": str(item.get("api_key_env") or "OPENAI_API_KEY").strip()
                                or "OPENAI_API_KEY",
                                "temperature": (
                                    None
                                    if item.get("temperature") in ("", None)
                                    else float(item["temperature"])
                                ),
                                "reasoning_effort": self._norm_effort(item.get("reasoning_effort")),
                            }
                        )
                    if profiles:
                        active_id = str(raw.get("active_id") or profiles[0]["id"])
                        if active_id not in seen_ids:
                            active_id = profiles[0]["id"]
                        task_models = self._clean_task_models(raw.get("task_models"), seen_ids)
                        return {
                            "active_id": active_id,
                            "profiles": profiles,
                            "task_models": task_models,
                        }
            except (OSError, json.JSONDecodeError, ValueError, TypeError):
                pass

        default_model = cfg.llm.model.strip()
        default_profile = {
            "id": "default",
            "name": default_model or "默认模型",
            "base_url": cfg.llm.base_url.strip(),
            "model": default_model,
            "api_key_env": cfg.llm.api_key_env or "OPENAI_API_KEY",
            "temperature": cfg.llm.temperature,
            "reasoning_effort": cfg.llm.reasoning_effort,
        }
        return {
            "active_id": "default",
            "profiles": [default_profile],
            "task_models": {role: None for role in TASK_MODEL_ROLES},
        }

    def get_public_models(self, cfg: AppConfig | None = None) -> dict[str, Any]:
        app_cfg = cfg or self.load_app_config()
        raw = self._load_model_profiles_raw(app_cfg)
        enriched: list[dict[str, Any]] = []
        active_profile: dict[str, Any] | None = None
        for prof in raw["profiles"]:
            env_name = prof["api_key_env"] or "OPENAI_API_KEY"
            key_val = os.environ.get(env_name) or ""
            item = {
                **prof,
                "api_key_configured": bool(key_val.strip()),
                "api_key_masked": mask_secret(key_val),
                "ready": bool(prof["base_url"] and prof["model"] and key_val.strip()),
            }
            enriched.append(item)
            if item["id"] == raw["active_id"]:
                active_profile = item
        if active_profile is None and enriched:
            active_profile = enriched[0]
        return {
            "active_id": raw["active_id"],
            "active": active_profile,
            "profiles": enriched,
            "task_models": raw.get("task_models") or {role: None for role in TASK_MODEL_ROLES},
        }

    def resolve_app_config(
        self,
        *,
        model_id: str | None = None,
        reasoning_effort: str | None = None,
        override_effort: bool = False,
    ) -> AppConfig:
        """Load AppConfig optionally bound to a specific saved model profile and reasoning effort."""
        cfg = self.load_app_config()
        raw = self._load_model_profiles_raw(cfg)
        chosen: dict[str, Any] | None = None
        target_id = (model_id or "").strip() or raw["active_id"]
        for prof in raw["profiles"]:
            if prof["id"] == target_id or (model_id and prof["model"] == model_id):
                chosen = prof
                break
        if chosen is not None:
            data = cfg.model_dump(mode="json")
            llm = data.setdefault("llm", {})
            if chosen.get("base_url"):
                llm["base_url"] = chosen["base_url"]
            if chosen.get("model"):
                llm["model"] = chosen["model"]
            if chosen.get("api_key_env"):
                llm["api_key_env"] = chosen["api_key_env"]
            if chosen.get("temperature") is not None:
                llm["temperature"] = chosen["temperature"]
            llm["reasoning_effort"] = (
                self._norm_effort(reasoning_effort)
                if override_effort
                else chosen.get("reasoning_effort")
            )
            validated = AppConfig.model_validate(data)
            validated.set_base_dir(cfg.base_dir)
            return validated
        if override_effort:
            data = cfg.model_dump(mode="json")
            data.setdefault("llm", {})["reasoning_effort"] = self._norm_effort(reasoning_effort)
            validated = AppConfig.model_validate(data)
            validated.set_base_dir(cfg.base_dir)
            return validated
        return cfg

    def resolve_task_configs(
        self,
        *,
        model_id: str | None = None,
        reasoning_effort: str | None = None,
        override_effort: bool = False,
    ) -> dict[str, AppConfig]:
        """Resolve per-role AppConfigs (research / report / parser) honoring task routing."""
        cfg = self.load_app_config()
        raw = self._load_model_profiles_raw(cfg)
        task_models = raw.get("task_models") or {}

        research_pid = (model_id or "").strip() or task_models.get("research") or raw["active_id"]
        research_cfg = self.resolve_app_config(
            model_id=research_pid,
            reasoning_effort=reasoning_effort,
            override_effort=override_effort,
        )

        report_pid = task_models.get("report")
        report_cfg = (
            self.resolve_app_config(model_id=report_pid)
            if report_pid
            else research_cfg
        )

        critic_pid = task_models.get("critic")
        critic_cfg = (
            self.resolve_app_config(model_id=critic_pid)
            if critic_pid
            else report_cfg
        )

        parser_pid = task_models.get("parser")
        parser_cfg = (
            self.resolve_app_config(model_id=parser_pid)
            if parser_pid
            else research_cfg
        )

        return {
            "research": research_cfg,
            "report": report_cfg,
            "critic": critic_cfg,
            "parser": parser_cfg,
        }

    def activate_model(
        self,
        *,
        profile_id: str | None = None,
        reasoning_effort: Any = "__KEEP__",
    ) -> dict[str, Any]:
        """Quickly switch the active model profile and/or reasoning effort and sync config.local.json."""
        cfg = self.load_app_config()
        raw = self._load_model_profiles_raw(cfg)
        profiles = raw["profiles"]
        active_id = raw["active_id"]

        if profile_id is not None and str(profile_id).strip():
            wanted = str(profile_id).strip()
            if not any(p["id"] == wanted for p in profiles):
                raise ValueError(f"model profile not found: {wanted}")
            active_id = wanted

        active_prof = next((p for p in profiles if p["id"] == active_id), profiles[0])
        if reasoning_effort != "__KEEP__":
            active_prof["reasoning_effort"] = self._norm_effort(reasoning_effort)

        atomic_write_text(
            self.models_path,
            json.dumps(
                {
                    "active_id": active_id,
                    "profiles": profiles,
                    "task_models": raw.get("task_models")
                    or {role: None for role in TASK_MODEL_ROLES},
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
        )
        # Keep config.local.json synced with the active model profile
        data = cfg.model_dump(mode="json")
        llm = data.setdefault("llm", {})
        llm["base_url"] = active_prof["base_url"]
        llm["model"] = active_prof["model"]
        llm["api_key_env"] = active_prof["api_key_env"]
        if active_prof.get("temperature") is not None:
            llm["temperature"] = active_prof["temperature"]
        llm["reasoning_effort"] = active_prof.get("reasoning_effort")
        validated = AppConfig.model_validate(data)
        atomic_write_text(
            self.config_path,
            json.dumps(validated.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n",
        )
        return self.get_public_settings()

    def get_public_settings(self) -> dict[str, Any]:
        cfg = self.load_app_config()
        models_pub = self.get_public_models(cfg)
        llm_key_env = cfg.llm.api_key_env or "OPENAI_API_KEY"
        llm_key_val = os.environ.get(llm_key_env) or ""

        key_status: dict[str, dict[str, Any]] = {}
        profile_envs = [p["api_key_env"] for p in models_pub["profiles"] if p.get("api_key_env")]
        tracked_envs = list(dict.fromkeys([llm_key_env, *profile_envs, *SECRET_ENV_KEYS]))
        for env_name in tracked_envs:
            val = os.environ.get(env_name) or ""
            is_plain = env_name in NON_SECRET_ENV_KEYS
            key_status[env_name] = {
                "configured": bool(val.strip()),
                "value": val if is_plain else "",
                "masked": val if is_plain else mask_secret(val),
            }

        defaults = self._load_ui_defaults()
        return {
            "llm": {
                "base_url": cfg.llm.base_url,
                "api_key_env": llm_key_env,
                "model": cfg.llm.model,
                "temperature": cfg.llm.temperature,
                "timeout_s": cfg.llm.timeout_s,
                "max_retries": cfg.llm.max_retries,
                "reasoning_effort": cfg.llm.reasoning_effort,
                "api_key_configured": bool(llm_key_val.strip()),
                "api_key_masked": mask_secret(llm_key_val),
            },
            "models": models_pub,
            "providers": {
                "s2": {
                    "enabled": cfg.providers.s2.enabled,
                    "api_key_env": cfg.providers.s2.api_key_env,
                },
                "openalex": {
                    "enabled": cfg.providers.openalex.enabled,
                    "api_key_env": cfg.providers.openalex.api_key_env,
                    "mailto": cfg.openalex_mailto,
                },
                "unpaywall": {
                    "enabled": cfg.providers.unpaywall.enabled,
                    "email": cfg.unpaywall_email,
                },
                "prestige": {"enabled": cfg.providers.prestige.enabled},
                "core": {
                    "enabled": cfg.providers.core.enabled,
                    "api_key_env": cfg.providers.core.api_key_env,
                },
                "ecosystem": {
                    "enabled": cfg.providers.ecosystem.enabled,
                    "github_token_env": cfg.providers.ecosystem.github_token_env,
                    "hf_token_env": cfg.providers.ecosystem.hf_token_env,
                },
                "grobid": {
                    "url": cfg.grobid_url,
                    "context_extraction": cfg.providers.grobid.context_extraction,
                },
            },
            "impact": {
                "author_h_index": cfg.impact.author_h_index,
                "author_cited_by_count": cfg.impact.author_cited_by_count,
                "paper_cited_by_count": cfg.impact.paper_cited_by_count,
            },
            "runtime": {
                "runs_dir": cfg.runs_dir,
                "cache_dir": cfg.cache_dir,
                "local_pdf_dir": cfg.local_pdf_dir,
                "max_agent_steps": cfg.max_agent_steps,
                "max_tool_result_chars": cfg.max_tool_result_chars,
                "provider_mode": cfg.provider_mode,
            },
            "secrets": key_status,
            "defaults": defaults,
        }

    def _ui_defaults_path(self) -> Path:
        return self.base_dir / ".citeagent.ui.json"

    def _load_ui_defaults(self) -> dict[str, Any]:
        default_payload: dict[str, Any] = {
            "year_from": 2015,
            "year_to": 2026,
            "max_works": 2,
            "max_citations_per_work": 30,
            "max_fulltexts": 30,
            "fulltexts_per_work": 5,
            "max_fulltext_downloads": 60,
            "fulltext_concurrency": 3,
            "fulltext_timeout_s": 45,
            "reuse_fulltext_cache": True,
            "fulltext_backfill": True,
            "triage_top_k": 20,
            "work_author_role_policy": "plan_c",
            "include_ecosystem": True,
            "enable_independence_audit": False,
            "enable_critic_review": False,
            "max_wall_minutes": 360,
            "max_llm_calls": 1000,
            "max_llm_tokens": 100_000_000,
            "max_tool_calls": 3000,
            "max_triage_llm_calls": 200,
            "max_openalex_usd": 20.0,
            "max_arxiv_requests": 500,
        }
        path = self._ui_defaults_path()
        if not path.exists():
            return default_payload
        try:
            stored = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return default_payload
        if isinstance(stored, dict):
            default_payload.update({k: v for k, v in stored.items() if k in default_payload})
        return default_payload

    def save_settings(self, update: Mapping[str, Any]) -> dict[str, Any]:
        cfg = self.load_app_config()
        data = cfg.model_dump(mode="json")

        # 1. Multi-model profiles update (if provided) and/or direct LLM non-secret updates
        extra_profile_secrets: dict[str, str] = {}
        models_in = update.get("models")
        if isinstance(models_in, Mapping) and isinstance(models_in.get("profiles"), list):
            clean_profiles: list[dict[str, Any]] = []
            seen_ids: set[str] = set()
            for idx, item in enumerate(models_in["profiles"]):
                if not isinstance(item, Mapping):
                    continue
                pid = self._slug_profile_id(str(item.get("id") or ""), f"model_{idx + 1}")
                if pid in seen_ids:
                    pid = f"{pid}_{idx + 1}"
                seen_ids.add(pid)
                model_str = str(item.get("model") or "").strip()
                env_name = str(item.get("api_key_env") or "OPENAI_API_KEY").strip() or "OPENAI_API_KEY"
                raw_key = item.get("api_key_value")
                if isinstance(raw_key, str) and raw_key.strip():
                    extra_profile_secrets[env_name] = raw_key.strip()
                clean_profiles.append(
                    {
                        "id": pid,
                        "name": str(item.get("name") or model_str or f"模型 {idx + 1}").strip(),
                        "base_url": str(item.get("base_url") or "").strip(),
                        "model": model_str,
                        "api_key_env": env_name,
                        "temperature": (
                            None
                            if item.get("temperature") in ("", None)
                            else float(item["temperature"])
                        ),
                        "reasoning_effort": self._norm_effort(item.get("reasoning_effort")),
                    }
                )
            if clean_profiles:
                active_id = str(models_in.get("active_id") or clean_profiles[0]["id"])
                if active_id not in seen_ids:
                    active_id = clean_profiles[0]["id"]
                existing_raw = self._load_model_profiles_raw(cfg)
                raw_tasks = (
                    models_in.get("task_models")
                    if "task_models" in models_in
                    else existing_raw.get("task_models")
                )
                clean_tasks = self._clean_task_models(raw_tasks, seen_ids)
                atomic_write_text(
                    self.models_path,
                    json.dumps(
                        {
                            "active_id": active_id,
                            "profiles": clean_profiles,
                            "task_models": clean_tasks,
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                    + "\n",
                )
                active_prof = next(
                    (p for p in clean_profiles if p["id"] == active_id), clean_profiles[0]
                )
                llm_out = data.setdefault("llm", {})
                llm_out["base_url"] = active_prof["base_url"]
                llm_out["model"] = active_prof["model"]
                llm_out["api_key_env"] = active_prof["api_key_env"]
                if active_prof["temperature"] is not None:
                    llm_out["temperature"] = active_prof["temperature"]
                llm_out["reasoning_effort"] = active_prof["reasoning_effort"]

        llm_in = update.get("llm")
        if isinstance(llm_in, Mapping):
            llm_out = data.setdefault("llm", {})
            for field in ("base_url", "api_key_env", "model", "temperature", "timeout_s", "max_retries"):
                if field in llm_in and llm_in[field] is not None:
                    llm_out[field] = llm_in[field]
            if "reasoning_effort" in llm_in:
                llm_out["reasoning_effort"] = self._norm_effort(llm_in["reasoning_effort"])
            # Keep active model profile synced if models were not explicitly replaced above
            if not (isinstance(models_in, Mapping) and isinstance(models_in.get("profiles"), list)):
                cur_models = self._load_model_profiles_raw(cfg)
                for prof in cur_models["profiles"]:
                    if prof["id"] == cur_models["active_id"]:
                        prof["base_url"] = llm_out.get("base_url", prof["base_url"])
                        prof["model"] = llm_out.get("model", prof["model"])
                        prof["api_key_env"] = llm_out.get("api_key_env", prof["api_key_env"])
                        prof["temperature"] = llm_out.get("temperature", prof["temperature"])
                        prof["reasoning_effort"] = llm_out.get("reasoning_effort")
                        if not prof["name"] or prof["name"] == "默认模型":
                            prof["name"] = prof["model"] or "默认模型"
                        break
                atomic_write_text(
                    self.models_path,
                    json.dumps(cur_models, ensure_ascii=False, indent=2) + "\n",
                )

        # 2. Provider non-secret updates
        prov_in = update.get("providers")
        if isinstance(prov_in, Mapping):
            prov_out = data.setdefault("providers", {})
            if isinstance(prov_in.get("s2"), Mapping):
                s2_cfg = prov_out.setdefault("s2", {})
                for field in ("enabled", "api_key_env"):
                    if field in prov_in["s2"] and prov_in["s2"][field] is not None:
                        s2_cfg[field] = prov_in["s2"][field]
            if isinstance(prov_in.get("openalex"), Mapping):
                oa = prov_out.setdefault("openalex", {})
                for field in ("enabled", "api_key_env", "mailto"):
                    if field in prov_in["openalex"] and prov_in["openalex"][field] is not None:
                        oa[field] = prov_in["openalex"][field]
            if isinstance(prov_in.get("unpaywall"), Mapping):
                up = prov_out.setdefault("unpaywall", {})
                for field in ("enabled", "email"):
                    if field in prov_in["unpaywall"] and prov_in["unpaywall"][field] is not None:
                        up[field] = prov_in["unpaywall"][field]
            if isinstance(prov_in.get("prestige"), Mapping):
                pr = prov_out.setdefault("prestige", {})
                if "enabled" in prov_in["prestige"]:
                    pr["enabled"] = bool(prov_in["prestige"]["enabled"])
            if isinstance(prov_in.get("core"), Mapping):
                co = prov_out.setdefault("core", {})
                for field in ("enabled", "api_key_env"):
                    if field in prov_in["core"] and prov_in["core"][field] is not None:
                        co[field] = prov_in["core"][field]
            if isinstance(prov_in.get("ecosystem"), Mapping):
                ec = prov_out.setdefault("ecosystem", {})
                for field in ("enabled", "github_token_env", "hf_token_env"):
                    if field in prov_in["ecosystem"] and prov_in["ecosystem"][field] is not None:
                        ec[field] = prov_in["ecosystem"][field]
            if isinstance(prov_in.get("grobid"), Mapping):
                gr = prov_out.setdefault("grobid", {})
                if "context_extraction" in prov_in["grobid"]:
                    gr["context_extraction"] = bool(prov_in["grobid"]["context_extraction"])
                if "url" in prov_in["grobid"] and prov_in["grobid"]["url"] is not None:
                    gr["url"] = str(prov_in["grobid"]["url"]).strip()

        # 3. Impact thresholds
        imp_in = update.get("impact")
        if isinstance(imp_in, Mapping):
            imp_out = data.setdefault("impact", {})
            for field in ("author_h_index", "author_cited_by_count", "paper_cited_by_count"):
                if field in imp_in:
                    val = imp_in[field]
                    imp_out[field] = None if val in ("", None) else int(val)

        # 4. Runtime fields
        rt_in = update.get("runtime")
        if isinstance(rt_in, Mapping):
            for field in ("local_pdf_dir", "max_agent_steps", "max_tool_result_chars"):
                if field in rt_in and rt_in[field] is not None:
                    data[field] = rt_in[field]

        # Validate strictly with AppConfig before saving
        validated = AppConfig.model_validate(data)
        atomic_write_text(
            self.config_path,
            json.dumps(validated.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n",
        )

        # 5. Save secrets & env values to gitignored .citeagent.secrets.json + os.environ
        secrets_in = update.get("secrets")
        merged_secrets_in: dict[str, Any] = dict(extra_profile_secrets)
        if isinstance(secrets_in, Mapping):
            merged_secrets_in.update(secrets_in)
        if merged_secrets_in:
            existing_secrets = self._read_secrets_file()
            for env_name, raw_val in merged_secrets_in.items():
                key = str(env_name).strip()
                if not key:
                    continue
                if raw_val is None:
                    continue
                text = str(raw_val).strip()
                if text == "__CLEAR__":
                    existing_secrets.pop(key, None)
                    os.environ.pop(key, None)
                elif text:
                    existing_secrets[key] = text
                    os.environ[key] = text
            atomic_write_text(
                self.secrets_path,
                json.dumps(existing_secrets, ensure_ascii=False, indent=2) + "\n",
            )

        # 6. UI default scope & budget preferences
        defaults_in = update.get("defaults")
        if isinstance(defaults_in, Mapping):
            merged_defaults = self._load_ui_defaults()
            bounds: dict[str, tuple[int, int]] = {
                "year_from": (1950, 2030),
                "year_to": (1950, 2030),
                "max_works": (1, 20),
                "max_citations_per_work": (1, 100),
                "max_fulltexts": (0, 200),
                "fulltexts_per_work": (1, 100),
                "max_fulltext_downloads": (0, 2000),
                "fulltext_concurrency": (1, 8),
                "fulltext_timeout_s": (1, 600),
                "triage_top_k": (1, 100),
                "max_wall_minutes": (5, 1440),
                "max_llm_calls": (10, 10000),
                "max_llm_tokens": (100_000, 1_000_000_000),
                "max_tool_calls": (10, 20000),
                "max_triage_llm_calls": (0, 2000),
                "max_arxiv_requests": (0, 5000),
            }
            for key, val in defaults_in.items():
                if key not in merged_defaults or val is None:
                    continue
                if key in bounds:
                    try:
                        lo, hi = bounds[key]
                        merged_defaults[key] = max(lo, min(hi, int(val)))
                    except (TypeError, ValueError):
                        continue
                elif isinstance(merged_defaults[key], bool):
                    merged_defaults[key] = bool(val)
                else:
                    merged_defaults[key] = val
            if merged_defaults["year_from"] > merged_defaults["year_to"]:
                merged_defaults["year_from"], merged_defaults["year_to"] = (
                    merged_defaults["year_to"],
                    merged_defaults["year_from"],
                )
            atomic_write_text(
                self._ui_defaults_path(),
                json.dumps(merged_defaults, ensure_ascii=False, indent=2) + "\n",
            )

        return self.get_public_settings()


__all__ = ["MODELS_FILE", "SECRETS_FILE", "SettingsStore", "mask_secret"]
