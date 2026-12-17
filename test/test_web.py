"""Tests for the CiteTrace Web UI backend (query parser, settings store, graph, ASGI API)."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest

from src.__main__ import _build_parser
from src.web.query_parser import parse_prompt_heuristic, parse_prompt_to_request
from src.web.runner import build_citation_graph, extract_decisions
from src.web.server import build_web_app
from src.web.settings_store import SECRETS_FILE, SettingsStore, mask_secret


async def asgi_request(
    app: Any,
    method: str,
    url: str,
    *,
    json_body: Any = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    """Invoke a Starlette ASGI app directly without requiring external httpx."""
    parts = urlsplit(url)
    raw_headers: list[tuple[bytes, bytes]] = []
    body = b""
    if json_body is not None:
        body = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
        raw_headers.append((b"content-type", b"application/json"))
    for k, v in (headers or {}).items():
        raw_headers.append((k.lower().encode("latin-1"), v.encode("latin-1")))

    sent = False
    done_event = asyncio.Event()

    async def receive() -> dict[str, Any]:
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        await done_event.wait()
        return {"type": "http.disconnect"}

    status_code = 500
    resp_headers: dict[str, str] = {}
    chunks: list[bytes] = []

    async def send(message: dict[str, Any]) -> None:
        nonlocal status_code
        if message["type"] == "http.response.start":
            status_code = int(message["status"])
            for k, v in message.get("headers") or []:
                resp_headers[k.decode("latin-1").lower()] = v.decode("latin-1")
        elif message["type"] == "http.response.body":
            chunk = message.get("body") or b""
            if chunk:
                chunks.append(chunk)
            if not message.get("more_body", False):
                done_event.set()

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": parts.path,
        "raw_path": parts.path.encode("ascii"),
        "query_string": parts.query.encode("ascii"),
        "headers": raw_headers,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }
    await app(scope, receive, send)
    return status_code, resp_headers, b"".join(chunks)


def test_parse_prompt_heuristic_chinese_with_orcid_and_scope():
    req = parse_prompt_heuristic(
        "调研上海交通大学陈谐老师（0000-0001-7423-617X）2020-2026年的3篇代表作，包含通讯作者，重点关注语音合成、方法采用，开启开源生态"
    )
    assert req["scholar"]["orcid"] == "0000-0001-7423-617X"
    assert req["scholar"]["name"] == "陈谐"
    assert req["scholar"]["affiliation"] == "Shanghai Jiao Tong University"
    assert req["scope"]["year_from"] == 2020
    assert req["scope"]["year_to"] == 2026
    assert req["scope"]["max_works"] == 3
    assert req["scope"]["work_author_role_policy"] == "include_corresponding"
    assert req["scope"]["include_ecosystem"] is True
    assert any("语音合成" in f for f in req["focus"])


@pytest.mark.parametrize("phrase", ["方案D", "方案 D", "只看一作", "仅第一作者", "OpenAlex first"])
def test_first_byline_prompt(phrase):
    req = parse_prompt_heuristic(f"{phrase}，陈露")
    assert req["scholar"]["name"] == "陈露"
    assert req["scope"]["work_author_role_policy"] == "plan_d"


def test_plan_d_defaults_and_explicit_role_override():
    defaults = {"work_author_role_policy": "plan_d"}
    assert parse_prompt_heuristic("陈露")["scope"]["work_author_role_policy"] == "plan_c"
    assert parse_prompt_heuristic("陈露", defaults=defaults)["scope"]["work_author_role_policy"] == "plan_d"
    req = parse_prompt_heuristic("陈露，方案 C", defaults=defaults)
    assert req["scope"]["work_author_role_policy"] == "plan_c"
    req = parse_prompt_heuristic("陈露，方案 D", overrides={"scope": {"work_author_role_policy": "plan_c"}})
    assert req["scope"]["work_author_role_policy"] == "plan_c"


def test_parse_prompt_heuristic_english_and_overrides():
    req = parse_prompt_heuristic(
        "Survey Kaiming He from MIT since 2019, top 4 works, without ecosystem",
        overrides={
            "watchlist": ["Yann LeCun", "Geoffrey Hinton"],
            "scope": {"max_fulltexts": 12},
        },
    )
    assert "Kaiming He" in (req["scholar"]["name"] or "")
    assert req["scope"]["year_from"] == 2019
    assert req["scope"]["max_works"] == 4
    assert req["scope"]["include_ecosystem"] is False
    assert req["watchlist"] == ["Yann LeCun", "Geoffrey Hinton"]
    assert req["scope"]["max_fulltexts"] == 12


@pytest.mark.parametrize(
    "prompt",
    [
        "交大计算机 王瑞",
        "交大 王瑞",
        "上海交通大学计算机 王瑞",
        "上海交大 计算机科学与工程系 王瑞",
        "调研交大计算机学院王瑞老师",
    ],
)
def test_parse_prompt_sjtu_computer_science_name(prompt: str):
    scholar = parse_prompt_heuristic(prompt)["scholar"]
    assert scholar["name"] == "王瑞"
    assert scholar["affiliation"] == "Shanghai Jiao Tong University"


def test_parse_prompt_plain_name_and_sjtu_alias_boundary():
    scholar = parse_prompt_heuristic("王瑞")["scholar"]
    assert scholar["name"] == "王瑞"
    assert scholar.get("affiliation") is None
    assert parse_prompt_heuristic("西安交大 王瑞")["scholar"].get("affiliation") is None


def test_web_app_parses_sjtu_department_query(tmp_path: Path):
    app = build_web_app(base_dir=tmp_path, auto_run=False)
    status, _, raw = asyncio.run(
        asgi_request(
            app, "POST", "/api/sessions",
            json_body={"prompt": "交大计算机 王瑞", "use_llm_parser": True},
        )
    )
    assert status == 201
    scholar = json.loads(raw)["request"]["scholar"]
    assert scholar["name"] == "王瑞"
    assert scholar["affiliation"] == "Shanghai Jiao Tong University"


def test_parse_prompt_async_fallback_without_llm(tmp_path: Path):
    store = SettingsStore(base_dir=tmp_path)
    cfg = store.load_app_config()
    req = asyncio.run(
        parse_prompt_to_request(
            "调研 0000-0001-7423-617X",
            config=cfg,
            use_llm=False,
        )
    )
    assert req.scholar.orcid == "0000-0001-7423-617X"


def test_settings_store_masking_and_persistence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("OPENALEX_MAILTO", raising=False)

    assert mask_secret("sk-1234567890abcd") == "sk-***abcd"
    assert mask_secret("short") == "*****"
    assert mask_secret("") == ""

    store = SettingsStore(base_dir=tmp_path)
    updated = store.save_settings(
        {
            "llm": {
                "base_url": "https://example.local/v1",
                "model": "demo-model",
                "temperature": 0.15,
            },
            "providers": {
                "openalex": {"mailto": "researcher@sjtu.edu.cn"},
                "unpaywall": {"enabled": True, "email": "researcher@sjtu.edu.cn"},
                "prestige": {"enabled": True},
                "ecosystem": {"enabled": True},
            },
            "impact": {"author_h_index": 35, "paper_cited_by_count": 120},
            "defaults": {"max_works": 3, "work_author_role_policy": "include_corresponding"},
            "secrets": {
                "OPENAI_API_KEY": "sk-secret-test-9999",
                "GITHUB_TOKEN": "ghp_abcdefgh1234",
            },
        }
    )

    assert updated["llm"]["base_url"] == "https://example.local/v1"
    assert updated["llm"]["model"] == "demo-model"
    assert updated["llm"]["api_key_configured"] is True
    assert updated["llm"]["api_key_masked"] == "sk-***9999"
    # Raw secret must never appear in public settings response
    serialized = json.dumps(updated)
    assert "sk-secret-test-9999" not in serialized
    assert "ghp_abcdefgh1234" not in serialized
    assert updated["impact"]["author_h_index"] == 35
    assert updated["defaults"]["max_works"] == 3
    assert updated["defaults"]["work_author_role_policy"] == "include_corresponding"

    # Secrets written to gitignored local file and synced into os.environ
    assert (tmp_path / SECRETS_FILE).exists()
    assert os.environ.get("OPENAI_API_KEY") == "sk-secret-test-9999"
    assert os.environ.get("GITHUB_TOKEN") == "ghp_abcdefgh1234"


def test_extract_decisions_and_build_citation_graph():
    events = [
        {"seq": 1, "ts": "2026-12-14T10:00:00Z", "type": "state", "phase": "NEEDS_DISAMBIGUATION", "message": "2 candidates"},
        {
            "seq": 2,
            "ts": "2026-12-14T10:01:00Z",
            "type": "tool_call",
            "tool": "verify_scholar_prestige",
            "ok": True,
            "mcp_request": {"arguments": {"name": "Yoshua Bengio"}},
        },
        {
            "seq": 3,
            "type": "tool_call", "tool": "search_within_paper", "ok": True,
            "mcp_request": {"arguments": {"paper_id": "OA:W99", "query": "F5-TTS", "context_chars": 300}},
        },
        {
            "seq": 4,
            "response_summary": {"snippets": 1},
            "ts": "2026-12-14T10:02:00Z",
            "type": "tool_call",
            "tool": "search_within_paper",
            "ok": True,
            "mcp_request": {"arguments": {"paper_id": "OA:W99", "query": "F5-TTS", "context_chars": 800}},
        },
        {
            "seq": 4,
            "ts": "2026-12-14T10:03:00Z",
            "type": "tool_call",
            "tool": "analyze_open_source_impact",
            "ok": True,
            "mcp_request": {"arguments": {"paper_title": "F5-TTS"}},
        },
        {
            "seq": 5,
            "ts": "2026-12-14T10:04:00Z",
            "type": "tool_call",
            "tool": "write_report",
            "response_summary": {"error_code": "INVALID_ARGUMENT"},
            "ok": False,
            "mcp_request": {"arguments": {}},
        },
    ]
    decisions = extract_decisions(events)
    kinds = [d["kind"] for d in decisions]
    assert kinds == [
        "disambiguation",
        "prestige_verification",
        "context_expansion",
        "ecosystem_analysis",
        "matrix_self_check",
    ]

    graph = build_citation_graph(
        request={"scholar": {"name": "Xie Chen", "affiliation": "SJTU"}},
        status={"selected_scholar": {"name": "Xie Chen", "author_id": "OA:A1", "h_index": 40}},
        citations={
            "works": [
                {
                    "target_paper_id": "OA:W1",
                    "target_title": "F5-TTS",
                    "year": 2024,
                    "citation_count": 150,
                    "returned": 10,
                    "fulltext_checked": 4,
                }
            ]
        },
        evidence=[
            {
                "evidence_id": "E0001",
                "target_paper_id": "OA:W1",
                "citing_paper_id": "OA:W99",
                "citing_title": "Scaling Speech Synthesis",
                "status": "verified",
                "year": 2025,
                "relations": ["positive_evaluation", "extension"],
                "verification": "fulltext",
                "author_assessment": {
                    "is_high_impact_proxy": True,
                    "authors": [
                        {
                            "name": "Yoshua Bengio",
                            "role": "corresponding",
                            "h_index": 200,
                            "verified_honors": ["Turing Award"],
                        }
                    ],
                },
            }
        ],
    )
    assert graph["stats"] == {
        "works": 1,
        "citing_nodes": 1,
        "positive_nodes": 1,
        "high_impact_nodes": 1,
    }
    citing_node = next(n for n in graph["nodes"] if n["type"] == "citing")
    assert citing_node["primary_relation"] == "positive_evaluation"
    assert citing_node["verified_honors"] == []  # unbound author fields are not proof
    assert citing_node["evidence_ids"] == ["E0001"]


def test_web_app_routes_end_to_end(tmp_path: Path):
    app = build_web_app(base_dir=tmp_path, auto_run=False)

    # 1. Index HTML & static assets
    status, headers, body = asyncio.run(asgi_request(app, "GET", "/"))
    assert status == 200
    assert b"CiteTrace" in body
    assert "text/html" in headers.get("content-type", "")

    status, _, js_body = asyncio.run(asgi_request(app, "GET", "/static/app.js"))
    assert status == 200
    assert b"renderCitationGraph" in js_body

    status, _, logo_svg = asyncio.run(
        asgi_request(app, "GET", "/static/assets/citetrace-logo-light.svg")
    )
    assert status == 200
    assert b"<svg" in logo_svg

    status, _, mark_svg = asyncio.run(
        asgi_request(app, "GET", "/static/assets/citetrace-mark.svg")
    )
    assert status == 200
    assert b"<svg" in mark_svg

    # 2. Health endpoint
    status, _, raw = asyncio.run(asgi_request(app, "GET", "/api/health"))
    assert status == 200
    health = json.loads(raw)
    assert health["ok"] is True
    assert health["brand"] == "CiteTrace"

    # 3. Settings GET / PUT
    status, _, raw = asyncio.run(asgi_request(app, "GET", "/api/settings"))
    assert status == 200
    assert json.loads(raw)["ok"] is True

    status, _, raw = asyncio.run(
        asgi_request(
            app,
            "PUT",
            "/api/settings",
            json_body={"defaults": {"max_works": 4, "include_ecosystem": False}},
        )
    )
    assert status == 200
    assert json.loads(raw)["settings"]["defaults"]["max_works"] == 4

    # 4. Create session (direct run parsing, auto_run=False for deterministic test)
    status, _, raw = asyncio.run(
        asgi_request(
            app,
            "POST",
            "/api/sessions",
            json_body={
                "prompt": "调研上海交通大学陈谐老师（0000-0001-7423-617X）2020-2026年2篇代表作",
                "use_llm_parser": False,
            },
        )
    )
    assert status == 201
    created = json.loads(raw)
    assert created["ok"] is True
    sid = created["session_id"]
    assert created["request"]["scholar"]["orcid"] == "0000-0001-7423-617X"

    # 5. List & hydrate sessions
    status, _, raw = asyncio.run(asgi_request(app, "GET", "/api/sessions"))
    assert status == 200
    listed = json.loads(raw)["sessions"]
    assert any(item["session_id"] == sid for item in listed)

    status, _, raw = asyncio.run(asgi_request(app, "GET", f"/api/sessions/{sid}"))
    assert status == 200
    assert json.loads(raw)["session_id"] == sid

    # 6. Export scorecard.md & guard against invalid session id / export kind
    status, _, raw = asyncio.run(asgi_request(app, "GET", f"/api/sessions/{sid}/export/scorecard.md"))
    assert status == 200
    assert b"Session Scorecard" in raw or sid.encode("utf-8") in raw

    status, _, _ = asyncio.run(asgi_request(app, "GET", f"/api/sessions/{sid}/export/invalid.txt"))
    assert status == 400

    status, _, _ = asyncio.run(asgi_request(app, "GET", "/api/sessions/..%2Fsecret"))
    assert status in (400, 404)

    # 7. Archive & unarchive session (Codex-style sidebar archive)
    status, _, raw = asyncio.run(
        asgi_request(app, "POST", f"/api/sessions/{sid}/archive", json_body={"archived": True})
    )
    assert status == 200
    assert json.loads(raw)["archived"] is True

    status, _, raw = asyncio.run(asgi_request(app, "GET", "/api/sessions"))
    archived_item = next(item for item in json.loads(raw)["sessions"] if item["session_id"] == sid)
    assert archived_item["archived"] is True

    status, _, raw = asyncio.run(
        asgi_request(app, "POST", f"/api/sessions/{sid}/archive", json_body={"archived": False})
    )
    assert status == 200
    assert json.loads(raw)["archived"] is False

    # 8. Cancel session
    status, _, raw = asyncio.run(asgi_request(app, "POST", f"/api/sessions/{sid}/cancel"))
    assert status == 200
    assert json.loads(raw)["status"]["phase"] == "CANCELLED"

    # 8. Validation errors
    status, _, _ = asyncio.run(asgi_request(app, "POST", "/api/sessions", json_body={"prompt": ""}))
    assert status == 400

    status, _, _ = asyncio.run(asgi_request(app, "POST", "/api/ecosystem", json_body={"paper_title": ""}))
    assert status == 400


def test_multi_model_profiles_and_reasoning_effort_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    app = build_web_app(base_dir=tmp_path, auto_run=False)

    # Save two distinct model profiles with separate API keys & reasoning effort
    status, _, raw = asyncio.run(
        asgi_request(
            app,
            "PUT",
            "/api/settings",
            json_body={
                "models": {
                    "active_id": "ds_reasoner",
                    "profiles": [
                        {
                            "id": "ds_chat",
                            "name": "DeepSeek Chat",
                            "base_url": "https://api.deepseek.com",
                            "model": "deepseek-chat",
                            "api_key_env": "DEEPSEEK_API_KEY",
                            "temperature": 0.2,
                            "reasoning_effort": None,
                            "api_key_value": "sk-ds-key-1111",
                        },
                        {
                            "id": "ds_reasoner",
                            "name": "DeepSeek Reasoner",
                            "base_url": "https://api.deepseek.com",
                            "model": "deepseek-reasoner",
                            "api_key_env": "DEEPSEEK_API_KEY",
                            "temperature": 0.2,
                            "reasoning_effort": "high",
                        },
                        {
                            "id": "gpt4o",
                            "name": "GPT-4o",
                            "base_url": "https://api.openai.com/v1",
                            "model": "gpt-4o",
                            "api_key_env": "OPENAI_API_KEY",
                            "temperature": 0.1,
                            "reasoning_effort": "medium",
                            "api_key_value": "sk-oa-key-2222",
                        },
                    ],
                }
            },
        )
    )
    assert status == 200
    body = json.loads(raw)
    assert body["settings"]["models"]["active_id"] == "ds_reasoner"
    assert len(body["settings"]["models"]["profiles"]) == 3
    assert body["settings"]["llm"]["model"] == "deepseek-reasoner"
    assert body["settings"]["llm"]["reasoning_effort"] == "high"
    # Raw keys never leaked
    assert "sk-ds-key-1111" not in raw.decode("utf-8")
    assert "sk-oa-key-2222" not in raw.decode("utf-8")

    # Quick switch active model & reasoning effort via /api/models/active
    status, _, raw = asyncio.run(
        asgi_request(
            app,
            "POST",
            "/api/models/active",
            json_body={"profile_id": "gpt4o", "reasoning_effort": "low"},
        )
    )
    assert status == 200
    switched = json.loads(raw)["settings"]
    assert switched["models"]["active_id"] == "gpt4o"
    assert switched["llm"]["model"] == "gpt-4o"
    assert switched["llm"]["reasoning_effort"] == "low"

    # Health reflects active model
    status, _, raw = asyncio.run(asgi_request(app, "GET", "/api/health"))
    assert status == 200
    health = json.loads(raw)
    assert health["active_model"]["model"] == "gpt-4o"
    assert health["active_model"]["reasoning_effort"] == "low"
    assert health["llm_ready"] is True

    # Creating a session with explicit model_id & reasoning_effort records it in ui_meta
    status, _, raw = asyncio.run(
        asgi_request(
            app,
            "POST",
            "/api/sessions",
            json_body={
                "prompt": "调研 0000-0001-7423-617X",
                "use_llm_parser": False,
                "model_id": "ds_reasoner",
                "reasoning_effort": "high",
            },
        )
    )
    assert status == 201
    created = json.loads(raw)
    assert created["ui_meta"]["model"] == "deepseek-reasoner"
    assert created["ui_meta"]["reasoning_effort"] == "high"


def test_multi_model_switch_really_reaches_llm_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Prove that switching model profiles & reasoning effort really changes LLMClient calls."""
    import httpx2 as httpx
    import openai
    from src.core.llm import LLMClient

    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    store = SettingsStore(base_dir=tmp_path)
    store.save_settings(
        {
            "models": {
                "active_id": "ds_chat",
                "profiles": [
                    {
                        "id": "ds_chat",
                        "name": "DeepSeek Chat",
                        "base_url": "https://api.deepseek.com",
                        "model": "deepseek-chat",
                        "api_key_env": "DEEPSEEK_API_KEY",
                        "temperature": 0.2,
                        "reasoning_effort": None,
                        "api_key_value": "sk-ds-real-1111",
                    },
                    {
                        "id": "o3_mini",
                        "name": "OpenAI o3-mini",
                        "base_url": "https://api.openai.com/v1",
                        "model": "o3-mini",
                        "api_key_env": "OPENAI_API_KEY",
                        "temperature": 0.2,
                        "reasoning_effort": "xhigh",
                        "api_key_value": "sk-oa-real-2222",
                    },
                ],
            }
        }
    )

    # Profile A resolves DeepSeek credentials & no reasoning_effort
    cfg_a = store.resolve_app_config(model_id="ds_chat")
    assert cfg_a.llm.base_url == "https://api.deepseek.com"
    assert cfg_a.llm.model == "deepseek-chat"
    assert cfg_a.llm.resolve_api_key() == "sk-ds-real-1111"
    assert cfg_a.llm.reasoning_effort is None

    # Profile B resolves OpenAI credentials & xhigh reasoning_effort
    cfg_b = store.resolve_app_config(model_id="o3_mini")
    assert cfg_b.llm.base_url == "https://api.openai.com/v1"
    assert cfg_b.llm.model == "o3-mini"
    assert cfg_b.llm.resolve_api_key() == "sk-oa-real-2222"
    assert cfg_b.llm.reasoning_effort == "xhigh"

    # Spy AsyncOpenAI verifying actual chat.completions.create kwargs + xhigh->high & temperature fallback
    recorded_calls: list[dict[str, Any]] = []

    class _FakeChoice:
        class message:
            content = "OK"

    class _FakeResp:
        choices = [_FakeChoice()]
        usage = None

    class _FakeCompletions:
        async def create(self, **kwargs: Any) -> Any:
            recorded_calls.append(dict(kwargs))
            req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
            resp = httpx.Response(400, request=req)
            if kwargs.get("reasoning_effort") == "xhigh":
                raise openai.BadRequestError("Invalid value for reasoning_effort: xhigh", response=resp, body=None)
            if "temperature" in kwargs:
                raise openai.BadRequestError("Unsupported parameter: temperature", response=resp, body=None)
            return _FakeResp()

    class _FakeClient:
        class chat:
            completions = _FakeCompletions()

    client_b = LLMClient(cfg_b.llm, client=_FakeClient(), session_id="ses_verify_switch")
    res = asyncio.run(client_b.chat([{"role": "user", "content": "hi"}]))
    assert res.request["model"] == "o3-mini"
    assert res.request["reasoning_effort"] == "high"
    assert res.request["temperature"] is None
    assert [c.get("reasoning_effort") for c in recorded_calls] == ["xhigh", "high", "high"]
    assert "temperature" in recorded_calls[1] and "temperature" not in recorded_calls[2]


def test_projects_delete_and_token_cost_accounting(tmp_path: Path):
    from src.web.runner import compute_session_usage

    app = build_web_app(base_dir=tmp_path, auto_run=False)

    # 1. Verify raised default token budget (10M)
    status, _, raw = asyncio.run(
        asgi_request(
            app,
            "POST",
            "/api/sessions",
            json_body={"prompt": "调研 0000-0001-7423-617X", "use_llm_parser": False},
        )
    )
    assert status == 201
    created = json.loads(raw)
    sid1 = created["session_id"]
    assert created["request"]["budget"]["max_llm_tokens"] == 100_000_000
    assert created["request"]["budget"]["max_wall_minutes"] == 360.0
    assert created["request"]["budget"]["max_llm_calls"] == 1000
    assert created["request"]["budget"]["max_tool_calls"] == 3000

    # Create a second session
    status, _, raw = asyncio.run(
        asgi_request(
            app,
            "POST",
            "/api/sessions",
            json_body={"prompt": "调研 Kaiming He", "use_llm_parser": False},
        )
    )
    assert status == 201
    sid2 = json.loads(raw)["session_id"]

    # 2. Project folder CRUD: create -> rename -> assign session -> delete (ungroup vs cascade)
    status, _, raw = asyncio.run(
        asgi_request(app, "POST", "/api/projects", json_body={"name": "陈谐老师专题"})
    )
    assert status == 201
    pid = json.loads(raw)["project"]["id"]

    status, _, raw = asyncio.run(
        asgi_request(app, "PATCH", f"/api/projects/{pid}", json_body={"name": "SJTU 语音方向"})
    )
    assert status == 200
    assert json.loads(raw)["project"]["name"] == "SJTU 语音方向"

    status, _, raw = asyncio.run(
        asgi_request(app, "POST", f"/api/sessions/{sid1}/project", json_body={"project_id": pid})
    )
    assert status == 200
    assert json.loads(raw)["project_id"] == pid

    status, _, raw = asyncio.run(asgi_request(app, "GET", "/api/sessions"))
    s1 = next(x for x in json.loads(raw)["sessions"] if x["session_id"] == sid1)
    assert s1["project_id"] == pid

    # Delete project while keeping sessions (ungroup)
    status, _, raw = asyncio.run(asgi_request(app, "DELETE", f"/api/projects/{pid}"))
    assert status == 200
    assert json.loads(raw)["ungrouped_sessions"] == 1

    # 3. Permanently delete session sid1
    status, _, raw = asyncio.run(asgi_request(app, "DELETE", f"/api/sessions/{sid1}"))
    assert status == 200
    assert json.loads(raw)["deleted"] is True

    status, _, _ = asyncio.run(asgi_request(app, "GET", f"/api/sessions/{sid1}"))
    assert status == 404

    # 4. Delete project with delete_sessions=true cascades deletion cleanly
    status, _, raw = asyncio.run(
        asgi_request(app, "POST", "/api/projects", json_body={"name": "临时目录"})
    )
    pid2 = json.loads(raw)["project"]["id"]
    asyncio.run(asgi_request(app, "POST", f"/api/sessions/{sid2}/project", json_body={"project_id": pid2}))
    status, _, raw = asyncio.run(
        asgi_request(app, "DELETE", f"/api/projects/{pid2}?delete_sessions=true")
    )
    assert status == 200
    assert json.loads(raw)["deleted_sessions"] == 1
    status, _, _ = asyncio.run(asgi_request(app, "GET", f"/api/sessions/{sid2}"))
    assert status == 404

    # 5. Token & API cost estimator (including KV cache hit discount)
    usage = compute_session_usage(
        [
            {
                "type": "llm_call",
                "model": "deepseek-flash",
                "usage": {
                    "prompt_tokens": 100_000,
                    "prompt_cache_hit_tokens": 90_000,
                    "prompt_cache_miss_tokens": 10_000,
                    "completion_tokens": 2_000,
                    "total_tokens": 102_000,
                    "completion_tokens_details": {"reasoning_tokens": 800},
                },
            }
        ]
    )
    assert usage["total_tokens"] == 102_000
    assert usage["cache_hit_tokens"] == 90_000
    assert usage["cache_hit_rate"] == 0.9
    assert usage["reasoning_tokens"] == 800
    assert usage["cost_usd"] > 0
    assert usage["cost_cny"] > 0


def test_cli_web_subcommand_parser():
    parser = _build_parser()
    args = parser.parse_args(["web", "--host", "0.0.0.0", "--port", "9000", "--no-browser"])
    assert args.command == "web"
    assert args.host == "0.0.0.0"
    assert args.port == 9000
    assert args.no_browser is True


def test_report_only_pdf_export_and_grouped_citations(tmp_path: Path):
    from src.mcp_tools.report_rules import validate_report
    from src.core.phases import WritingReportPhase

    # 1. WritingReportPhase loads the built-in academic report writer skill
    phase = WritingReportPhase()
    assert "单篇影响力摘要" in phase.system_prompt
    assert "本次结论严格限定于实际核查材料。" in phase.system_prompt
    assert "verified_honors 为空" in phase.system_prompt  # explicit negative rule

    # 2. Grouped Chinese citations [E0004、E0005] and executive summary in 3.1.1 pass validation
    evidence = [
        {"evidence_id": "E0001", "status": "verified", "verification": "fulltext", "relations": ["method_use", "positive_evaluation"]},
        {"evidence_id": "E0002", "status": "verified", "verification": "fulltext", "relations": ["extension"]},
        {"evidence_id": "E0003", "status": "verified", "verification": "fulltext", "relations": ["data_reuse"]},
        {"evidence_id": "E0004", "status": "verified", "verification": "fulltext", "relations": ["limitation"]},
        {"evidence_id": "E0005", "status": "verified", "verification": "fulltext", "relations": ["background"]},
        {"evidence_id": "E0006", "status": "needs_review", "verification": "metadata_only", "relations": ["unknown"]},
    ]
    sample_md = """# 测试学者 学术引用影响力调研报告

## 1 调研范围与方法
本次采用 OpenAlex-only 模式（provider_mode=openalex_only, s2_enabled=false）。

## 2 学者消歧与代表作
入选 1 篇代表作。

## 3 逐篇被引分析
### 3.1 代表作 A
#### 3.1.1 影响力摘要与检索覆盖
> **单篇影响力摘要**
> 该方法获得了明确实质采用与扩展 [E0001] [E0002]。另有 1 篇仅复用数据集 [E0003]。其余 2 篇属于局限讨论与背景提及，已按规则过滤 [E0004、E0005]；1 篇因缺少正文未纳入统计 [E0006]。本次结论严格限定于实际核查材料。

#### 3.1.2 实质性正向引用
直接采用并肯定其简洁高效 [E0001、E0002]。

#### 3.1.3 背景提及、局限性讨论与仅数据复用
数据复用 [E0003]，局限与背景 [E0004、E0005]。

#### 3.1.4 未核查文献与材料边界
缺全文 [E0006]。

## 5 覆盖统计与限制
OpenAlex-only。

## 6 证据表
| 编号 | 状态 | 说明 |
| --- | --- | --- |
| [E0001] | 已验证 | 正向 |
| [E0006] | 未验证（待复核） | 缺全文 |
"""
    val = validate_report(sample_md, evidence)
    assert val.ok, val.details()
    assert set(val.cited_evidence_ids) == {"E0001", "E0002", "E0003", "E0004", "E0005", "E0006"}

    # Ensure needs_review hidden inside a grouped citation in 3.1.2 is still caught!
    bad_md = sample_md.replace("直接采用并肯定其简洁高效 [E0001、E0002]。", "误引用 [E0001、E0006]。")
    bad_val = validate_report(bad_md, evidence)
    assert not bad_val.ok
    assert any(issue.evidence_id == "E0006" for issue in bad_val.issues)

    # 3. Export endpoint renders report.html inline with print hook (not whole web app)
    app = build_web_app(base_dir=tmp_path, auto_run=False)
    status, _, raw = asyncio.run(
        asgi_request(
            app,
            "POST",
            "/api/sessions",
            json_body={"prompt": "调研上海交通大学陈谐老师", "use_llm_parser": False},
        )
    )
    assert status == 201
    sid = json.loads(raw)["session_id"]
    sdir = tmp_path / "runs" / sid
    (sdir / "report.md").write_text(sample_md, encoding="utf-8")
    (sdir / "evidence.json").write_text(
        json.dumps({"evidence": evidence}, ensure_ascii=False), encoding="utf-8"
    )

    status, headers, html_bytes = asyncio.run(
        asgi_request(app, "GET", f"/api/sessions/{sid}/export/report.html?inline=1&print=1")
    )
    assert status == 200
    assert "text/html" in headers.get("content-type", "")
    assert "attachment" not in headers.get("content-disposition", "")
    html_text = html_bytes.decode("utf-8")
    assert "window.print()" in html_text
    assert "单篇影响力摘要" in html_text
    assert 'data-eid="E0004"' in html_text
    assert 'data-eid="E0005"' in html_text


def test_per_task_multi_model_routing_and_orchestrator_switch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from src.core.models import Phase, ScholarInput, SessionRequest
    from src.core.orchestrator import Orchestrator, PhaseContext, PhaseOutcome

    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    store = SettingsStore(base_dir=tmp_path)
    updated = store.save_settings(
        {
            "models": {
                "active_id": "ds_chat",
                "profiles": [
                    {
                        "id": "ds_chat",
                        "name": "DeepSeek Chat",
                        "base_url": "https://api.deepseek.com",
                        "model": "deepseek-chat",
                        "api_key_env": "DEEPSEEK_API_KEY",
                        "temperature": 0.2,
                        "api_key_value": "sk-ds-test-1234",
                    },
                    {
                        "id": "gemini_pro",
                        "name": "Gemini 2.5 Pro",
                        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
                        "model": "gemini-2.5-pro",
                        "api_key_env": "GEMINI_API_KEY",
                        "temperature": 0.3,
                        "api_key_value": "gm-test-key-5678",
                    },
                ],
                "task_models": {
                    "research": "ds_chat",
                    "report": "gemini_pro",
                    "parser": "ds_chat",
                },
            }
        }
    )
    assert updated["models"]["task_models"]["report"] == "gemini_pro"

    task_cfgs = store.resolve_task_configs()
    assert task_cfgs["research"].llm.model == "deepseek-chat"
    assert task_cfgs["report"].llm.model == "gemini-2.5-pro"
    assert task_cfgs["report"].llm.api_key_env == "GEMINI_API_KEY"
    assert task_cfgs["parser"].llm.model == "deepseek-chat"

    # Verify Orchestrator dynamically routes WRITING_REPORT to the report LLM client
    seen_models: dict[Phase, str] = {}

    class StubLLM:
        def __init__(self, model: str) -> None:
            self.config = type("Cfg", (), {"model": model})()

    class StubMCP:
        async def start(self) -> None:
            return None

        async def close(self) -> None:
            return None

    class SpyHandler:
        allowed_tools: set[str] = set()

        def __init__(self, phase: Phase, next_phase: Phase) -> None:
            self.phase = phase
            self._next = next_phase

        async def run(self, ctx: PhaseContext) -> PhaseOutcome:
            seen_models[self.phase] = ctx.llm.config.model
            return PhaseOutcome.advance(self._next)

    orch = Orchestrator(
        task_cfgs["research"],
        llm=StubLLM("deepseek-chat"),  # type: ignore[arg-type]
        mcp=StubMCP(),  # type: ignore[arg-type]
        phase_llms={Phase.WRITING_REPORT: StubLLM("gemini-2.5-pro")},  # type: ignore[dict-item]
    )
    orch.register(SpyHandler(Phase.RESOLVING_SCHOLAR, Phase.WRITING_REPORT))
    orch.register(SpyHandler(Phase.WRITING_REPORT, Phase.FINALIZING))
    orch.register(SpyHandler(Phase.FINALIZING, Phase.COMPLETED))

    async def _run_orch():
        s = await orch.create(SessionRequest(scholar=ScholarInput(name="Test Scholar")))
        return await orch.run(s.session_id)

    final_status = asyncio.run(_run_orch())
    assert final_status.phase == Phase.COMPLETED
    assert seen_models == {
        Phase.RESOLVING_SCHOLAR: "deepseek-chat",
        Phase.WRITING_REPORT: "gemini-2.5-pro",
        Phase.FINALIZING: "deepseek-chat",
    }

    # Multi-model usage aggregator tracks both models and prices each independently
    from src.web.runner import compute_session_usage

    usage = compute_session_usage(
        [
            {
                "type": "llm_call",
                "model": "deepseek-chat",
                "usage": {"prompt_tokens": 50_000, "completion_tokens": 2_000, "total_tokens": 52_000},
            },
            {
                "type": "llm_call",
                "model": "gemini-2.5-pro",
                "usage": {"prompt_tokens": 20_000, "completion_tokens": 4_000, "total_tokens": 24_000},
            },
        ]
    )
    assert usage["models_used"] == ["deepseek-chat", "gemini-2.5-pro"]
    assert "deepseek-chat + gemini-2.5-pro" == usage["model"]
    assert usage["total_tokens"] == 76_000


def test_prestige_verifier_extracts_orcid_bio_zhwiki_and_homepage(tmp_path: Path):
    from src.mcp_tools.http import HttpClient, HttpResponse
    from src.mcp_tools.providers.bundle import DefaultProviderBundle
    from src.mcp_tools.runtime import Runtime, RuntimeConfig
    from src.mcp_tools.schemas import VerifyScholarPrestigeInput
    from src.mcp_tools.search.prestige import ScholarPrestigeVerifier

    class Scripted:
        async def request(self, method, url, *, params=None, headers=None, timeout_s=30.0, max_bytes=10_000_000):
            params = dict(params or {})
            if "api.openalex.org/authors/A999" in url:
                return HttpResponse(
                    url=url,
                    status_code=200,
                    headers={"content-type": "application/json"},
                    content=json.dumps(
                        {
                            "id": "https://openalex.org/A999",
                            "orcid": "https://orcid.org/0000-0002-1111-2222",
                            "display_name": "Kai Yu",
                            "works_count": 300,
                            "cited_by_count": 15000,
                            "summary_stats": {"h_index": 66},
                            "affiliations": [{"institution": {"display_name": "Shanghai Jiao Tong University"}}],
                            "ids": {"openalex": "https://openalex.org/A999"},
                        }
                    ).encode("utf-8"),
                )
            if "pub.orcid.org/v3.0/0000-0002-1111-2222/record" in url:
                return HttpResponse(
                    url=url,
                    status_code=200,
                    headers={"content-type": "application/json"},
                    content=json.dumps(
                        {
                            "person": {
                                "biography": {"content": "Professor at Shanghai Jiao Tong University."},
                                "researcher-urls": {
                                    "researcher-url": [
                                        {"url": {"value": "https://cs.sjtu.edu.cn/~kaiyu"}}
                                    ]
                                },
                            },
                            "activities-summary": {
                                "employments": {
                                    "affiliation-group": [
                                        {
                                            "summaries": [
                                                {
                                                    "employment-summary": {
                                                        "role-title": "Chair Professor",
                                                        "organization": {"name": "Shanghai Jiao Tong University"},
                                                    }
                                                }
                                            ]
                                        }
                                    ]
                                }
                            },
                        }
                    ).encode("utf-8"),
                )
            if "wikidata.org/w/api.php" in url:
                if params.get("action") == "query":
                    return HttpResponse(
                        url=url,
                        status_code=200,
                        headers={"content-type": "application/json"},
                        content=json.dumps({"query": {"search": [{"title": "Q101227589"}]}}).encode("utf-8"),
                    )
                if params.get("action") == "wbgetentities":
                    return HttpResponse(
                        url=url,
                        status_code=200,
                        headers={"content-type": "application/json"},
                        content=json.dumps(
                            {
                                "entities": {
                                    "Q101227589": {
                                        "labels": {"en": {"value": "Kai Yu"}},
                                        "descriptions": {"en": {"value": "Chinese computer scientist"}},
                                        "claims": {
                                            "P31": [{"mainsnak": {"datavalue": {"value": {"id": "Q5"}}}}],
                                            "P496": [{"mainsnak": {"datavalue": {"value": "0000-0002-1111-2222"}}}],
                                        },
                                        "sitelinks": {"zhwiki": {"title": "俞凯"}},
                                    }
                                }
                            }
                        ).encode("utf-8"),
                    )
            if "zh.wikipedia.org/api/rest_v1/page/summary/" in url:
                return HttpResponse(
                    url=url,
                    status_code=200,
                    headers={"content-type": "application/json"},
                    content=json.dumps(
                        {
                            "extract": "俞凯，上海交通大学特聘教授，国家杰出青年科学基金获得者。",
                            "content_urls": {"desktop": {"page": "https://zh.wikipedia.org/wiki/俞凯"}},
                        }
                    ).encode("utf-8"),
                )
            if "cs.sjtu.edu.cn/~kaiyu" in url:
                return HttpResponse(
                    url=url,
                    status_code=200,
                    headers={"content-type": "text/html; charset=utf-8"},
                    content=(
                        "<html><body><h1>Kai Yu</h1>"
                        "<p>Kai Yu is a Chair Professor at Shanghai Jiao Tong University. "
                        "He is an IEEE Fellow and ISCA Fellow.</p></body></html>"
                    ).encode("utf-8"),
                )
            return HttpResponse(url=url, status_code=404, headers={}, content=b"{}")

    cfg = RuntimeConfig(runs_dir=tmp_path / "runs", cache_dir=tmp_path / "cache", s2_enabled=False)
    runtime = Runtime(cfg, http=HttpClient(Scripted()))
    try:
        verifier = ScholarPrestigeVerifier(runtime, DefaultProviderBundle(runtime))
        res = asyncio.run(
            verifier.verify(
                VerifyScholarPrestigeInput(
                    name="Kai Yu",
                    author_id="openalex:A999",
                    affiliation="Shanghai Jiao Tong University",
                )
            )
        )
        labels = {h["label"] for h in res.data["verified_honors"]}
        assert "IEEE Fellow" in labels
        assert "ISCA Fellow" in labels
        assert "国家杰出青年科学基金获得者" in labels
        assert res.data["prestige_tier"] == "society_fellow"
        assert "homepage" in res.data["verification_sources"]
        assert any("Chair Professor" in p for p in res.data["academic_positions"])
        assert "IEEE Fellow" in res.data["verification_summary_zh"]
    finally:
        runtime.close()


def test_resolving_scholar_surfaces_openalex_rate_limit_instead_of_no_candidates(tmp_path: Path):
    from src.core.budget import BudgetTracker
    from src.core.models import Budget, LifecycleState, Phase, ScholarInput, SessionRequest, SessionStatus
    from src.core.orchestrator import PhaseContext
    from src.core.phases import ResolvingScholarPhase
    from src.core.session import SessionStore
    from src.core.tool_loop import ToolLoopResult
    from src.config import AppConfig

    store = SessionStore.create(tmp_path / "runs")
    req = SessionRequest(scholar=ScholarInput(name="王瑞", orcid="0000-0001-8007-2503"))
    status = SessionStatus(session_id=store.session_id, state=LifecycleState.RUNNING, phase=Phase.RESOLVING_SCHOLAR)
    ctx = PhaseContext(
        store=store,
        request=req,
        status=status,
        budget=BudgetTracker(Budget()),
        llm=None,  # type: ignore[arg-type]
        mcp=None,  # type: ignore[arg-type]
        config=AppConfig(),
    )
    tool_res = ToolLoopResult(
        final_text="",
        final_message={},
        steps=1,
        tool_results=[
            {
                "tool": "search_scholars",
                "payload": {
                    "ok": False,
                    "error": {
                        "code": "RATE_LIMITED",
                        "message": "upstream rate limit exceeded",
                        "retry_after_s": 48000.0,
                        "details": {"status": 429},
                    },
                },
            }
        ],
    )
    outcome = ResolvingScholarPhase()._decide(ctx, tool_res)
    assert outcome.error is not None
    assert outcome.error.code.value == "RATE_LIMITED"
    assert "OpenAlex 触发限流" in outcome.error.message
    assert "OpenAlex API Key" in outcome.error.message


def test_build_impact_timeline_three_tracks_and_session_hydration(tmp_path: Path):
    from src.web.runner import build_impact_timeline

    tl = build_impact_timeline(
        request={"scholar": {"name": "Xie Chen"}},
        status={"selected_scholar": {"name": "Xie Chen"}},
        citations={
            "works": [
                {
                    "target_paper_id": "doi:10.18653/v1/2025.acl-long.313",
                    "target_title": "F5-TTS: A Fairytaler that Fakes Fluent and Faithful Speech",
                    "year": 2024,
                    "venue": "ACL 2025",
                    "citation_count": 320,
                }
            ]
        },
        evidence=[
            {
                "evidence_id": "E0001",
                "target_paper_id": "doi:10.18653/v1/2025.acl-long.313",
                "citing_paper_id": "doi:10.1000/follow1",
                "citing_title": "DiTAR: Diffusion Transformer Autoregressive TTS",
                "status": "verified",
                "year": 2025,
                "relations": ["method_use", "positive_evaluation"],
                "verification": "fulltext",
                "author_assessment": {
                    "is_high_impact_proxy": True,
                    "authors": [{"name": "Kai Yu", "role": "corresponding", "h_index": 66, "verified_honors": ["IEEE Fellow"]}],
                },
            }
        ],
        ecosystem=[
            {
                "paper_id": "doi:10.18653/v1/2025.acl-long.313",
                "paper_title": "F5-TTS: A Fairytaler that Fakes Fluent and Faithful Speech",
                "method_name": "F5-TTS",
                "github": {
                    "primary_repo": {
                        "full_name": "SWivid/F5-TTS",
                        "html_url": "https://github.com/SWivid/F5-TTS",
                        "stars": 15757,
                        "forks": 2312,
                        "created_at": "2024-10-08T00:00:00Z",
                    },
                    "downstream_repos": [
                        {
                            "full_name": "abus-aikorea/voice-pro",
                            "html_url": "https://github.com/abus-aikorea/voice-pro",
                            "stars": 13551,
                            "forks": 1933,
                            "created_at": "2025-02-15T00:00:00Z",
                        }
                    ],
                },
                "huggingface": {
                    "models": [
                        {
                            "id": "SWivid/F5-TTS",
                            "url": "https://huggingface.co/SWivid/F5-TTS",
                            "downloads": 50000,
                            "likes": 820,
                            "last_modified": "2025-06-01T00:00:00Z",
                        }
                    ]
                },
                "industrial_adoption_signals": [
                    {
                        "category": "edge_or_realtime",
                        "count": 1,
                        "evidence_urls": ["https://github.com/abus-aikorea/voice-pro"],
                    }
                ],
            }
        ],
    )
    assert tl["years"] == [2024, 2025]
    tracks = {e["track"] for e in tl["events"]}
    assert tracks == {"academic", "opensource", "industrial"}
    assert tl["summary"]["diffusion_stage_zh"] == "学术、开源与工程线索"
    assert tl["summary"]["positive_milestones"] == 1
    assert tl["summary"]["opensource_milestones"] == 3
    assert tl["summary"]["industrial_signals"] == 1

    # Verify /api/sessions/{id} includes timeline payload cleanly
    app = build_web_app(base_dir=tmp_path, auto_run=False)
    status, _, raw = asyncio.run(
        asgi_request(
            app,
            "POST",
            "/api/sessions",
            json_body={"prompt": "调研上海交通大学陈谐老师", "use_llm_parser": False},
        )
    )
    assert status == 201
    created = json.loads(raw)
    assert "timeline" in created
    assert isinstance(created["timeline"]["events"], list)


def test_optional_independence_audit_and_skeptic_critic_agent(tmp_path: Path):
    from src.config import AppConfig
    from src.core.budget import BudgetTracker
    from src.core.llm import LLMResult
    from src.core.models import Budget, LifecycleState, Phase, ScholarCandidate, ScholarInput, Scope, SessionRequest, SessionStatus
    from src.core.orchestrator import PhaseContext
    from src.core.phases import RecordingEvidencePhase, _enrich_independence_if_enabled
    from src.core.session import SessionStore

    store = SessionStore.create(tmp_path / "runs")
    req = SessionRequest(
        scholar=ScholarInput(name="Xie Chen", affiliation="Shanghai Jiao Tong University"),
        scope=Scope(enable_independence_audit=True, enable_critic_review=True),
    )
    status = SessionStatus(session_id=store.session_id, state=LifecycleState.RUNNING, phase=Phase.ENRICHING_IMPACT)
    selected = ScholarCandidate(
        author_id="openalex:A100",
        name="Xie Chen",
        affiliations=["Shanghai Jiao Tong University"],
    )

    class StubCriticLLM:
        def __init__(self) -> None:
            self.config = type("Cfg", (), {"model": "gemini-4-neon"})()

        async def chat(self, messages, tools=None, **kwargs):
            content = json.dumps(
                {
                    "reviews": [
                        {
                            "evidence_id": "E0001",
                            "verdict": "uphold",
                            "suggested_relations": ["method_use", "positive_evaluation"],
                            "reason_zh": "原文明确采用并给出正面评价。",
                        },
                        {
                            "evidence_id": "E0002",
                            "verdict": "downgrade",
                            "suggested_relations": ["background"],
                            "reason_zh": "原文仅在相关工作中顺带列举，未实质采用该方法。",
                        },
                    ]
                },
                ensure_ascii=False,
            )
            usage_dict = {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}
            usage = type("Usage", (), {**usage_dict, "model_dump": lambda self, mode="json": dict(usage_dict)})()
            msg = type("Msg", (), {"content": content, "tool_calls": None})()
            choice = type("Choice", (), {"message": msg, "finish_reason": "stop"})()
            response_dict = {
                "choices": [
                    {"message": {"role": "assistant", "content": content}, "finish_reason": "stop"}
                ],
                "usage": dict(usage_dict),
            }
            resp = type(
                "Resp",
                (),
                {
                    "choices": [choice],
                    "usage": usage,
                    "model_dump": lambda self, mode="json": response_dict,
                },
            )()
            return LLMResult(
                response=resp,
                duration_ms=120,
                request={"model": "gemini-4-neon"},
                headers={
                    "user-agent": "citeAgent/0.1.0",
                    "x-opencode-session": store.session_id,
                },
                reasoning_mode="tool_loop",
            )

    ctx = PhaseContext(
        store=store,
        request=req,
        status=status,
        budget=BudgetTracker(Budget()),
        llm=StubCriticLLM(),  # type: ignore[arg-type]
        mcp=None,  # type: ignore[arg-type]
        config=AppConfig(),
        selected_scholar=selected,
        citations={
            "works": [
                {
                    "target_paper_id": "doi:10.1000/target",
                    "target_title": "F5-TTS",
                    "target_authors": [
                        {"author_id": "openalex:A100", "name": "Xie Chen", "institutions": ["Shanghai Jiao Tong University"]},
                        {"author_id": "openalex:A200", "name": "Kai Yu", "institutions": ["Shanghai Jiao Tong University"]},
                    ],
                }
            ]
        },
        extra_llms={"critic": StubCriticLLM()},  # type: ignore[dict-item]
    )

    # 1. Independence debiasing classifies self / coauthor / independent_external
    pool = [
        {
            "citing_paper": {"authors": [{"author_id": "openalex:A100", "name": "Xie Chen"}]},
            "importance": {},
        },
        {
            "citing_paper": {"authors": [{"author_id": "openalex:A200", "name": "Kai Yu"}]},
            "importance": {},
        },
        {
            "citing_paper": {"authors": [{"author_id": "openalex:A999", "name": "Jane Doe", "institutions": ["MIT"]}]},
            "importance": {},
        },
    ]
    _enrich_independence_if_enabled(ctx, pool)
    assert pool[0]["importance"]["independence"]["category"] == "self_citation"
    assert pool[1]["importance"]["independence"]["category"] == "coauthor_or_same_inst"
    assert pool[2]["importance"]["independence"]["category"] == "independent_external"
    assert ctx.citations["coverage"]["independence_summary"] == {
        "independent_external": 1,
        "coauthor_or_same_inst": 1,
        "self_citation": 1,
    }

    # 2. Skeptic Critic Agent upholds E0001 and conservatively downgrades E0002 to background
    store.write_document(
        "evidence.json",
        {
            "evidence": [
                {
                    "evidence_id": "E0001",
                    "status": "verified",
                    "verification": "fulltext",
                    "relations": ["method_use", "positive_evaluation"],
                    "claim_zh": "采用 F5-TTS 并肯定其高效",
                    "quote": "We adopt F5-TTS and find it remarkably fast and natural.",
                },
                {
                    "evidence_id": "E0002",
                    "status": "verified",
                    "verification": "fulltext",
                    "relations": ["positive_evaluation"],
                    "claim_zh": "正面评价 F5-TTS",
                    "quote": "Recent TTS models include VALL-E, MaskGCT, and F5-TTS.",
                },
            ]
        },
    )
    asyncio.run(RecordingEvidencePhase()._run_skeptic_critic(ctx))
    updated_doc = store.read_document("evidence.json")
    ev_by_id = {e["evidence_id"]: e for e in updated_doc["evidence"]}
    assert ev_by_id["E0001"]["relations"] == ["method_use", "positive_evaluation"]
    assert ev_by_id["E0001"]["critic_review"]["verdict"] == "uphold"
    assert ev_by_id["E0002"]["relations"] == ["background"]
    assert ev_by_id["E0002"]["critic_review"]["verdict"] == "downgrade"
    assert updated_doc["critic_summary"]["downgraded_count"] == 1
    assert updated_doc["critic_summary"]["downgraded_ids"] == ["E0002"]
    llm_events = [e for e in store.read_events() if e.get("type") == "llm_call"]
    assert len(llm_events) == 1
    critic_event = llm_events[0]
    expected_ref = f"llm_logs/{critic_event['seq']}.json"
    assert critic_event["role"] == "skeptic_critic"
    assert critic_event["request_ref"] == expected_ref
    assert critic_event["response_ref"] == expected_ref
    assert critic_event["usage"]["total_tokens"] == 150
    assert store.read_blob(expected_ref)["session_id"] == store.session_id


def test_compare_scholars_api_radar_and_shared_citing_papers(tmp_path: Path):
    app = build_web_app(base_dir=tmp_path, auto_run=False)

    # Create two sessions with a shared citing paper
    _, _, raw1 = asyncio.run(
        asgi_request(app, "POST", "/api/sessions", json_body={"prompt": "调研上海交通大学陈谐老师", "use_llm_parser": False})
    )
    _, _, raw2 = asyncio.run(
        asgi_request(app, "POST", "/api/sessions", json_body={"prompt": "调研上海交通大学俞凯老师", "use_llm_parser": False})
    )
    sid1 = json.loads(raw1)["session_id"]
    sid2 = json.loads(raw2)["session_id"]

    shared_ev = {
        "evidence_id": "E0001",
        "citing_paper_id": "doi:10.1109/tpami.2025.3643619",
        "citing_title": "Recent Advances in Discrete Speech Tokens",
        "year": 2025,
        "relations": ["method_use", "positive_evaluation"],
        "verification": "fulltext",
        "status": "verified",
        "quote": "We adopt the method directly.",
        "author_assessment": {
            "is_high_impact_proxy": True,
            "independence": {"category": "independent_external", "label_zh": "独立外部他引"},
        },
    }
    (tmp_path / "runs" / sid1 / "evidence.json").write_text(
        json.dumps({"evidence": [shared_ev]}, ensure_ascii=False), encoding="utf-8"
    )
    (tmp_path / "runs" / sid2 / "evidence.json").write_text(
        json.dumps({"evidence": [{**shared_ev, "relations": ["extension"]}]}, ensure_ascii=False),
        encoding="utf-8",
    )

    status, _, raw_cmp = asyncio.run(
        asgi_request(app, "POST", "/api/compare", json_body={"session_ids": [sid1, sid2]})
    )
    assert status == 200
    comp = json.loads(raw_cmp)["comparison"]
    assert len(comp["axes"]) == 5
    assert len(comp["scholars"]) == 2
    assert all(0 <= v <= 100 for sc in comp["scholars"] for v in sc["scores"].values())
    assert len(comp["shared_citing_papers"]) == 1
    assert comp["shared_citing_papers"][0]["paper_id"] == "doi:10.1109/tpami.2025.3643619"
    assert len(comp["shared_citing_papers"][0]["scholars"]) == 2


def test_grounded_research_copilot_presets_quote_and_history(tmp_path: Path):
    from src.config import AppConfig
    from src.core.llm import LLMResult
    from src.web.copilot import clear_copilot_history, read_copilot_history, run_session_copilot

    sdir = tmp_path / "runs" / "ses_copilot_test"
    sdir.mkdir(parents=True, exist_ok=True)

    captured_messages: list[list[dict[str, str]]] = []

    class StubCopilotLLM:
        def __init__(self) -> None:
            self.config = type("Cfg", (), {"model": "gemini-4-neon"})()

        async def chat(self, messages, tools=None, **kwargs):
            captured_messages.append(messages)
            reply = (
                "该方法在后续顶会工作中获得了实质采用与明确肯定 [E0001]，"
                "另有文献仅指出高噪局限 [E0002]。此外未核查项如 [E9999] 不应编造。"
            )
            msg = type("Msg", (), {"content": reply})()
            choice = type("Choice", (), {"message": msg})()
            usage = type("Usage", (), {"prompt_tokens": 300, "completion_tokens": 80, "total_tokens": 380})()
            resp = type("Resp", (), {"choices": [choice], "usage": usage})()
            return LLMResult(
                response=resp,
                duration_ms=210,
                request={"model": "gemini-4-neon"},
                headers={},
                reasoning_mode="tool_loop",
            )

    evidence = [
        {
            "evidence_id": "E0001",
            "citing_title": "DiTAR",
            "year": 2025,
            "relations": ["method_use", "positive_evaluation"],
            "verification": "fulltext",
            "status": "verified",
            "claim": "采用 F5-TTS 并肯定其高效",
            "quote": "We adopt F5-TTS directly and observe strong naturalness.",
        },
        {
            "evidence_id": "E0002",
            "citing_title": "NoisySpeech",
            "year": 2025,
            "relations": ["limitation"],
            "verification": "fulltext",
            "status": "verified",
            "claim": "指出高噪环境下的性能下降",
            "quote": "Performance degrades under heavy background noise.",
        },
    ]

    res = asyncio.run(
        run_session_copilot(
            session_dir=sdir,
            session_id="ses_copilot_test",
            config=AppConfig(),
            question="请结合引用片段展开说说具体性能提升",
            quoted_text="直接采用了该方法并报告性能提升",
            preset=None,
            request={"scholar": {"name": "Xie Chen"}},
            status={"selected_scholar": {"name": "Xie Chen"}},
            citations={"works": [{"target_paper_id": "doi:10.1/t", "target_title": "F5-TTS", "year": 2024}]},
            evidence=evidence,
            ecosystem=[],
            report_md="# 报告正文",
            llm_client=StubCopilotLLM(),  # type: ignore[arg-type]
        )
    )
    assert res["model"] == "gemini-4-neon"
    assert res["reply"]["cited_eids"] == ["E0001", "E0002"]
    assert res["reply"]["unknown_eids"] == ["E9999"]
    assert res["reply"]["usage"] == {"total_tokens": 380}
    assert "直接采用了该方法并报告性能提升" in captured_messages[0][-1]["content"]
    assert len(read_copilot_history(sdir)) == 2

    # Second turn via one-click preset retains multi-turn history
    res2 = asyncio.run(
        run_session_copilot(
            session_dir=sdir,
            session_id="ses_copilot_test",
            config=AppConfig(),
            question="",
            preset="grant_summary",
            request={"scholar": {"name": "Xie Chen"}},
            status={"selected_scholar": {"name": "Xie Chen"}},
            citations={"works": []},
            evidence=evidence,
            ecosystem=[],
            report_md="# 报告正文",
            llm_client=StubCopilotLLM(),  # type: ignore[arg-type]
        )
    )
    assert len(res2["messages"]) == 4
    assert len(captured_messages[1]) == 4  # system + prior user + prior assistant + new user

    clear_copilot_history(sdir)
    assert read_copilot_history(sdir) == []


def test_dual_fulltext_limits_parser_and_triage_auto_lift() -> None:
    # Empty/None overrides must gracefully fall back to defaults without ValidationError
    parsed_blank = parse_prompt_heuristic(
        "陈谐",
        defaults={"max_fulltexts": 30, "fulltexts_per_work": 6, "triage_top_k": 10},
        overrides={
            "scope": {
                "fulltexts_per_work": "",
                "max_fulltext_downloads": None,
                "fulltext_concurrency": "",
                "fulltext_timeout_s": None,
            }
        },
    )
    sc = parsed_blank["scope"]
    assert sc["max_fulltexts"] == 30
    assert sc["fulltexts_per_work"] == 6
    assert sc["max_fulltext_downloads"] == 60
    # Auto-lifted from 10 -> 12 (6 * 2 with backfill) so per-work quota isn't throttled
    assert sc["triage_top_k"] == 12

    # Explicitly raising fulltexts_per_work to 25 lifts both triage_top_k & max_citations_per_work
    parsed_high = parse_prompt_heuristic(
        "俞凯",
        defaults={"triage_top_k": 10, "max_citations_per_work": 20},
        overrides={"scope": {"fulltexts_per_work": 25, "max_fulltexts": 80}},
    )
    assert parsed_high["scope"]["fulltexts_per_work"] == 25
    assert parsed_high["scope"]["max_fulltexts"] == 80
    assert parsed_high["scope"]["triage_top_k"] == 50
    assert parsed_high["scope"]["max_citations_per_work"] == 50

    # Explicit triage_top_k override is still honored verbatim
    parsed_pinned = parse_prompt_heuristic(
        "俞凯",
        overrides={"scope": {"fulltexts_per_work": 10, "triage_top_k": 8}},
    )
    assert parsed_pinned["scope"]["triage_top_k"] == 8


def test_dual_fulltext_settings_persistence_and_frontend_controls(tmp_path: Path) -> None:
    store = SettingsStore(base_dir=tmp_path)
    saved = store.save_settings(
        {
            "defaults": {
                "max_fulltexts": 999,  # clamped to 200
                "fulltexts_per_work": 12,
                "max_fulltext_downloads": 120,
                "triage_top_k": 30,
                "fulltext_concurrency": 16,  # clamped to 8
                "fulltext_timeout_s": 90,
                "reuse_fulltext_cache": False,
                "fulltext_backfill": True,
            }
        }
    )
    defs = saved["defaults"]
    assert defs["max_fulltexts"] == 200
    assert defs["fulltexts_per_work"] == 12
    assert defs["max_fulltext_downloads"] == 120
    assert defs["triage_top_k"] == 30
    assert defs["fulltext_concurrency"] == 8
    assert defs["fulltext_timeout_s"] == 90
    assert defs["reuse_fulltext_cache"] is False
    assert defs["fulltext_backfill"] is True

    app = build_web_app(base_dir=tmp_path)
    status_code, _, raw = asyncio.run(asgi_request(app, "GET", "/"))
    assert status_code == 200
    html = raw.decode("utf-8")
    for elem_id in (
        "optFtPerWork",
        "optMaxFulltexts",
        "optFtDownloads",
        "optFtConcurrency",
        "optFtTimeout",
        "optFtCache",
        "optFtBackfill",
        "optFtHint",
        "setDefFtPerWork",
        "setDefMaxFt",
        "setDefFtDownloads",
        "setDefTriageTopK",
        "setDefFtHint",
    ):
        assert f'id="{elem_id}"' in html

