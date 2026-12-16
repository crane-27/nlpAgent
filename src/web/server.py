"""Starlette ASGI server powering the CiteTrace ChatGPT-style web frontend."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import json
import secrets
import shutil
import threading
import webbrowser
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    Response,
    StreamingResponse,
)
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from ..core.errors import CiteAgentError, InvalidArgument, NotFound
from ..core.llm import LLMClient
from ..core.models import SessionRequest
from ..core.orchestrator import Orchestrator
from ..core.report_html import render_report_html
from ..core.session import SESSION_ID_RE, SessionStore, atomic_write_text
from ..eval_metrics import evaluate_session_dir, format_session_scorecard_md
from ..mcp_tools.runtime import Runtime, RuntimeConfig
from ..mcp_tools.schemas import AnalyzeOpenSourceImpactInput
from ..mcp_tools.search.ecosystem import EcosystemImpactAnalyzer
from .copilot import clear_copilot_history, read_copilot_history, run_session_copilot
from .query_parser import parse_prompt_to_request
from .runner import (
    PHASE_LABELS_ZH,
    SessionRunner,
    build_citation_graph,
    build_impact_timeline,
    build_scholar_comparison,
    compute_session_usage,
    extract_decisions,
)
from .settings_store import SettingsStore
from ..utils import utc_now

STATIC_DIR = Path(__file__).resolve().parent / "static"
PROJECTS_FILE = ".citeagent.projects.json"
TERMINAL_PHASES = {"COMPLETED", "FAILED", "CANCELLED", "BUDGET_EXHAUSTED"}


def _read_json_safe(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _read_events_safe(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    events: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    item = json.loads(stripped)
                except json.JSONDecodeError:
                    continue
                if isinstance(item, dict):
                    events.append(item)
    except OSError:
        return []
    return events


def _session_summary(session_dir: Path, runner: SessionRunner) -> dict[str, Any] | None:
    sid = session_dir.name
    if not SESSION_ID_RE.fullmatch(sid):
        return None
    req = _read_json_safe(session_dir / "request.json")
    status = _read_json_safe(session_dir / "status.json")
    manifest = _read_json_safe(session_dir / "manifest.json")
    meta = _read_json_safe(session_dir / "ui_meta.json")
    if not req and not status:
        return None
    scholar = req.get("scholar") if isinstance(req.get("scholar"), dict) else {}
    selected = status.get("selected_scholar") if isinstance(status.get("selected_scholar"), dict) else {}
    coverage = manifest.get("coverage") if isinstance(manifest.get("coverage"), dict) else {}
    progress = status.get("progress") if isinstance(status.get("progress"), dict) else {}

    scholar_name = str(
        selected.get("name") or scholar.get("name") or scholar.get("orcid") or sid
    )
    phase = str(status.get("phase") or "CREATED")
    state = str(status.get("state") or "created")
    prompt = str(meta.get("prompt") or "")
    title = str(meta.get("title") or scholar_name)
    updated_at = str(
        status.get("heartbeat_at")
        or manifest.get("generated_at")
        or req.get("received_at")
        or ""
    )
    return {
        "session_id": sid,
        "title": title,
        "scholar_name": scholar_name,
        "prompt": prompt,
        "state": state,
        "phase": phase,
        "phase_label": PHASE_LABELS_ZH.get(phase, phase),
        "running": runner.is_running(sid),
        "provider_mode": status.get("provider_mode") or manifest.get("provider_mode") or "openalex_only",
        "evidence_count": progress.get("evidence_count", coverage.get("evidence_verified", 0)),
        "positive_papers": coverage.get("unique_citing_papers_positive", 0),
        "has_report": (session_dir / "report.md").exists(),
        "has_html": (session_dir / "report.html").exists(),
        "has_ecosystem": (session_dir / "ecosystem.json").exists(),
        "archived": bool(meta.get("archived", False)),
        "project_id": meta.get("project_id") or None,
        "updated_at": updated_at,
        "received_at": str(req.get("received_at") or ""),
    }


def _hydrate_session(session_dir: Path, runner: SessionRunner) -> dict[str, Any]:
    sid = session_dir.name
    req = _read_json_safe(session_dir / "request.json")
    status = _read_json_safe(session_dir / "status.json")
    citations = _read_json_safe(session_dir / "citations.json")
    evidence_doc = _read_json_safe(session_dir / "evidence.json")
    manifest = _read_json_safe(session_dir / "manifest.json")
    ecosystem_doc = _read_json_safe(session_dir / "ecosystem.json")
    meta = _read_json_safe(session_dir / "ui_meta.json")
    events = _read_events_safe(session_dir / "events.jsonl")

    report_path = session_dir / "report.md"
    report_md = report_path.read_text(encoding="utf-8") if report_path.exists() else ""

    evidence = [
        item for item in (evidence_doc.get("evidence") or []) if isinstance(item, dict)
    ]
    ecosystem_works = [
        w for w in (ecosystem_doc.get("works") or []) if isinstance(w, dict)
    ]
    if not ecosystem_works:
        for work in citations.get("works") or []:
            if isinstance(work, dict) and isinstance(work.get("ecosystem"), dict):
                ecosystem_works.append(work["ecosystem"])

    decisions = extract_decisions(events)
    usage_summary = compute_session_usage(events, status=status, ui_meta=meta)
    graph = build_citation_graph(
        request=req, status=status, citations=citations, evidence=evidence
    )
    timeline = build_impact_timeline(
        request=req,
        status=status,
        citations=citations,
        evidence=evidence,
        ecosystem=ecosystem_works,
    )
    phase = str(status.get("phase") or "CREATED")
    scorecard = (
        evaluate_session_dir(session_dir)
        if phase in TERMINAL_PHASES or report_path.exists()
        else None
    )

    return {
        "session_id": sid,
        "summary": _session_summary(session_dir, runner),
        "prompt": str(meta.get("prompt") or ""),
        "ui_meta": meta,
        "request": req,
        "status": status,
        "phase_label": PHASE_LABELS_ZH.get(phase, phase),
        "running": runner.is_running(sid),
        "citations": citations,
        "evidence": evidence,
        "report_md": report_md,
        "manifest": manifest,
        "ecosystem": ecosystem_works,
        "events": events[-200:],
        "decisions": decisions,
        "usage_summary": usage_summary,
        "graph": graph,
        "timeline": timeline,
        "scorecard": scorecard,
        "copilot_messages": read_copilot_history(session_dir),
    }


def build_web_app(
    *,
    base_dir: Path | str | None = None,
    config_path: str | None = None,
    auto_run: bool = True,
) -> Starlette:
    """Construct the Starlette ASGI application for CiteTrace."""
    settings_store = SettingsStore(base_dir=base_dir, config_path=config_path)
    runner = SessionRunner(settings_store)

    def _projects_path() -> Path:
        return settings_store.base_dir / PROJECTS_FILE

    def _load_projects() -> list[dict[str, Any]]:
        path = _projects_path()
        if not path.exists():
            return []
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        items = raw.get("projects") if isinstance(raw, dict) else raw
        if not isinstance(items, list):
            return []
        out: list[dict[str, Any]] = []
        for item in items:
            if isinstance(item, dict) and item.get("id") and item.get("name"):
                out.append(
                    {
                        "id": str(item["id"]),
                        "name": str(item["name"]),
                        "created_at": str(item.get("created_at") or ""),
                    }
                )
        return out

    def _save_projects(projects: list[dict[str, Any]]) -> None:
        atomic_write_text(
            _projects_path(),
            json.dumps({"projects": projects}, ensure_ascii=False, indent=2) + "\n",
        )

    def _runs_dir() -> Path:
        cfg = settings_store.load_app_config()
        path = cfg.runs_path
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _resolve_session_dir(session_id: str) -> Path:
        if not SESSION_ID_RE.fullmatch(session_id):
            raise InvalidArgument(f"invalid session_id: {session_id!r}")
        runs = _runs_dir().resolve()
        candidate = (runs / session_id).resolve()
        try:
            candidate.relative_to(runs)
        except ValueError as exc:
            raise InvalidArgument("session path escapes runs_dir") from exc
        if not candidate.is_dir():
            raise NotFound(f"session not found: {session_id}")
        return candidate

    async def index(_request: Request) -> Response:
        return FileResponse(STATIC_DIR / "index.html")

    async def api_health(_request: Request) -> JSONResponse:
        pub = settings_store.get_public_settings()
        active_model = (pub.get("models") or {}).get("active") or {}
        return JSONResponse(
            {
                "ok": True,
                "brand": "CiteTrace",
                "version": "0.5.0",
                "provider_mode": pub["runtime"]["provider_mode"],
                "active_model": active_model,
                "llm_ready": bool(
                    pub["llm"]["base_url"]
                    and pub["llm"]["model"]
                    and pub["llm"]["api_key_configured"]
                ),
            }
        )

    async def api_list_sessions(_request: Request) -> JSONResponse:
        runs = _runs_dir()
        items: list[dict[str, Any]] = []
        if runs.is_dir():
            for entry in runs.iterdir():
                if not entry.is_dir():
                    continue
                summary = _session_summary(entry, runner)
                if summary is not None:
                    items.append(summary)
        items.sort(
            key=lambda x: (x.get("updated_at") or x.get("received_at") or "", x["session_id"]),
            reverse=True,
        )
        return JSONResponse({"ok": True, "sessions": items})

    async def api_create_session(request: Request) -> JSONResponse:
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": "请求体必须为合法 JSON"}, status_code=400)
        if not isinstance(body, dict):
            return JSONResponse({"ok": False, "error": "请求体必须为 JSON 对象"}, status_code=400)

        model_id = str(body.get("model_id") or "").strip() or None
        override_effort = "reasoning_effort" in body
        reasoning_effort = body.get("reasoning_effort") if override_effort else None
        try:
            task_cfgs = settings_store.resolve_task_configs(
                model_id=model_id,
                reasoning_effort=reasoning_effort,
                override_effort=override_effort,
            )
            cfg = task_cfgs["research"]
            parser_cfg = task_cfgs["parser"]
            report_cfg = task_cfgs["report"]
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": f"模型或推理参数无效: {exc}"}, status_code=400)
        defaults = settings_store.get_public_settings()["defaults"]
        prompt = str(body.get("prompt") or "").strip()
        explicit_request = body.get("request")
        overrides = body.get("overrides") if isinstance(body.get("overrides"), dict) else {}
        use_llm_parser = bool(body.get("use_llm_parser", True))

        try:
            if isinstance(explicit_request, dict):
                session_req = SessionRequest.model_validate(explicit_request)
            else:
                if not prompt and not (
                    isinstance(overrides.get("scholar"), dict)
                    and (overrides["scholar"].get("name") or overrides["scholar"].get("orcid"))
                ):
                    return JSONResponse(
                        {"ok": False, "error": "请输入目标学者姓名、ORCID 或调研需求"},
                        status_code=400,
                    )
                session_req = await parse_prompt_to_request(
                    prompt,
                    config=parser_cfg,
                    defaults=defaults,
                    overrides=overrides,
                    use_llm=use_llm_parser,
                )
        except (ValidationError, ValueError) as exc:
            return JSONResponse({"ok": False, "error": f"输入参数无效: {exc}"}, status_code=400)

        orchestrator = Orchestrator(cfg)
        store = await orchestrator.create(session_req, session_id=body.get("session_id"))
        scholar_title = session_req.scholar.name or session_req.scholar.orcid or store.session_id
        ui_meta = {
            "prompt": prompt or f"调研学者 {scholar_title} 的代表作与引用影响力",
            "title": scholar_title,
            "model_id": model_id,
            "model": cfg.llm.model,
            "report_model": report_cfg.llm.model,
            "reasoning_effort": cfg.llm.reasoning_effort,
        }
        atomic_write_text(
            store.root / "ui_meta.json",
            json.dumps(ui_meta, ensure_ascii=False, indent=2) + "\n",
        )

        if auto_run:
            runner.start_run(
                store.session_id,
                model_id=model_id,
                reasoning_effort=cfg.llm.reasoning_effort,
                override_effort=True,
            )

        hydrated = _hydrate_session(store.root, runner)
        return JSONResponse({"ok": True, **hydrated}, status_code=201)

    async def api_get_session(request: Request) -> JSONResponse:
        sid = request.path_params["session_id"]
        try:
            session_dir = _resolve_session_dir(sid)
        except NotFound as exc:
            return JSONResponse({"ok": False, "error": exc.message}, status_code=404)
        except InvalidArgument as exc:
            return JSONResponse({"ok": False, "error": exc.message}, status_code=400)
        return JSONResponse({"ok": True, **_hydrate_session(session_dir, runner)})

    async def api_stream_events(request: Request) -> Response:
        sid = request.path_params["session_id"]
        try:
            session_dir = _resolve_session_dir(sid)
        except NotFound as exc:
            return JSONResponse({"ok": False, "error": exc.message}, status_code=404)
        except InvalidArgument as exc:
            return JSONResponse({"ok": False, "error": exc.message}, status_code=400)

        async def _gen():
            last_seq = 0
            last_status_key = ""
            idle_ticks = 0
            while True:
                if await request.is_disconnected():
                    break
                events = _read_events_safe(session_dir / "events.jsonl")
                new_events = [e for e in events if int(e.get("seq") or 0) > last_seq]
                for ev in new_events:
                    last_seq = max(last_seq, int(ev.get("seq") or 0))
                    yield f"event: trace\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"

                status = _read_json_safe(session_dir / "status.json")
                phase = str(status.get("phase") or "CREATED")
                status_key = json.dumps(
                    {
                        "phase": phase,
                        "state": status.get("state"),
                        "seq": status.get("seq"),
                        "progress": status.get("progress"),
                        "budget": status.get("budget"),
                        "candidates": len(status.get("candidates") or []),
                        "running": runner.is_running(sid),
                    },
                    sort_keys=True,
                )
                if status_key != last_status_key or new_events:
                    last_status_key = status_key
                    idle_ticks = 0
                    meta = _read_json_safe(session_dir / "ui_meta.json")
                    payload = {
                        "status": status,
                        "phase_label": PHASE_LABELS_ZH.get(phase, phase),
                        "running": runner.is_running(sid),
                        "decisions": extract_decisions(events),
                        "usage_summary": compute_session_usage(events, status=status, ui_meta=meta),
                    }
                    yield f"event: status\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                else:
                    idle_ticks += 1
                    if idle_ticks % 10 == 0:
                        yield ": keepalive\n\n"

                if phase in TERMINAL_PHASES or (
                    phase == "NEEDS_DISAMBIGUATION" and not runner.is_running(sid)
                ):
                    yield f"event: done\ndata: {json.dumps({'phase': phase, 'state': status.get('state')}, ensure_ascii=False)}\n\n"
                    break
                if not runner.is_running(sid) and idle_ticks >= 4:
                    yield f"event: done\ndata: {json.dumps({'phase': phase, 'state': status.get('state')}, ensure_ascii=False)}\n\n"
                    break
                await asyncio.sleep(0.8)

        return StreamingResponse(
            _gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    async def api_disambiguate(request: Request) -> JSONResponse:
        sid = request.path_params["session_id"]
        try:
            session_dir = _resolve_session_dir(sid)
            body = await request.json()
        except NotFound as exc:
            return JSONResponse({"ok": False, "error": exc.message}, status_code=404)
        except Exception as exc:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        author_id = str((body or {}).get("author_id") or "").strip()
        if not author_id:
            return JSONResponse({"ok": False, "error": "author_id 不能为空"}, status_code=400)
        meta = _read_json_safe(session_dir / "ui_meta.json")
        try:
            status = await runner.disambiguate_and_resume(
                sid,
                author_id,
                model_id=meta.get("model_id"),
                reasoning_effort=meta.get("reasoning_effort"),
                override_effort="reasoning_effort" in meta,
            )
        except CiteAgentError as exc:
            return JSONResponse({"ok": False, "error": exc.message}, status_code=400)
        return JSONResponse({"ok": True, "status": status, "session": _hydrate_session(session_dir, runner)})

    async def api_cancel(request: Request) -> JSONResponse:
        sid = request.path_params["session_id"]
        try:
            _resolve_session_dir(sid)
            status = await runner.cancel(sid)
        except NotFound as exc:
            return JSONResponse({"ok": False, "error": exc.message}, status_code=404)
        except CiteAgentError as exc:
            return JSONResponse({"ok": False, "error": exc.message}, status_code=400)
        return JSONResponse({"ok": True, "status": status})

    async def api_archive_session(request: Request) -> JSONResponse:
        sid = request.path_params["session_id"]
        try:
            session_dir = _resolve_session_dir(sid)
            body = await request.json()
        except NotFound as exc:
            return JSONResponse({"ok": False, "error": exc.message}, status_code=404)
        except Exception as exc:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        archived = bool((body or {}).get("archived", True))
        meta = _read_json_safe(session_dir / "ui_meta.json")
        meta["archived"] = archived
        atomic_write_text(
            session_dir / "ui_meta.json",
            json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
        )
        return JSONResponse(
            {
                "ok": True,
                "session_id": sid,
                "archived": archived,
                "summary": _session_summary(session_dir, runner),
            }
        )

    async def api_delete_session(request: Request) -> JSONResponse:
        sid = request.path_params["session_id"]
        try:
            session_dir = _resolve_session_dir(sid)
        except NotFound as exc:
            return JSONResponse({"ok": False, "error": exc.message}, status_code=404)
        except InvalidArgument as exc:
            return JSONResponse({"ok": False, "error": exc.message}, status_code=400)
        if runner.is_running(sid):
            try:
                await runner.cancel(sid)
            except Exception:  # noqa: BLE001
                pass
        try:
            shutil.rmtree(session_dir)
        except OSError as exc:
            return JSONResponse({"ok": False, "error": f"删除会话目录失败: {exc}"}, status_code=500)
        return JSONResponse({"ok": True, "session_id": sid, "deleted": True})

    async def api_assign_session_project(request: Request) -> JSONResponse:
        sid = request.path_params["session_id"]
        try:
            session_dir = _resolve_session_dir(sid)
            body = await request.json()
        except NotFound as exc:
            return JSONResponse({"ok": False, "error": exc.message}, status_code=404)
        except Exception as exc:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        raw_pid = (body or {}).get("project_id")
        pid = str(raw_pid).strip() if raw_pid not in (None, "") else None
        if pid is not None:
            projects = _load_projects()
            if not any(p["id"] == pid for p in projects):
                return JSONResponse({"ok": False, "error": f"项目不存在: {pid}"}, status_code=404)
        meta = _read_json_safe(session_dir / "ui_meta.json")
        meta["project_id"] = pid
        if pid is not None:
            meta["archived"] = False
        atomic_write_text(
            session_dir / "ui_meta.json",
            json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
        )
        return JSONResponse(
            {
                "ok": True,
                "session_id": sid,
                "project_id": pid,
                "summary": _session_summary(session_dir, runner),
            }
        )

    async def api_list_projects(_request: Request) -> JSONResponse:
        return JSONResponse({"ok": True, "projects": _load_projects()})

    async def api_create_project(request: Request) -> JSONResponse:
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": "请求体必须为合法 JSON"}, status_code=400)
        name = str((body or {}).get("name") or "").strip()
        if not name:
            return JSONResponse({"ok": False, "error": "项目名称不能为空"}, status_code=400)
        projects = _load_projects()
        proj = {
            "id": f"proj_{secrets.token_hex(4)}",
            "name": name[:60],
            "created_at": utc_now(),
        }
        projects.insert(0, proj)
        _save_projects(projects)
        return JSONResponse({"ok": True, "project": proj, "projects": projects}, status_code=201)

    async def api_rename_project(request: Request) -> JSONResponse:
        pid = request.path_params["project_id"]
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": "请求体必须为合法 JSON"}, status_code=400)
        name = str((body or {}).get("name") or "").strip()
        if not name:
            return JSONResponse({"ok": False, "error": "项目名称不能为空"}, status_code=400)
        projects = _load_projects()
        target = next((p for p in projects if p["id"] == pid), None)
        if target is None:
            return JSONResponse({"ok": False, "error": f"项目不存在: {pid}"}, status_code=404)
        target["name"] = name[:60]
        _save_projects(projects)
        return JSONResponse({"ok": True, "project": target, "projects": projects})

    async def api_delete_project(request: Request) -> JSONResponse:
        pid = request.path_params["project_id"]
        delete_sessions = request.query_params.get("delete_sessions", "").lower() in ("1", "true", "yes")
        projects = _load_projects()
        if not any(p["id"] == pid for p in projects):
            return JSONResponse({"ok": False, "error": f"项目不存在: {pid}"}, status_code=404)
        remaining = [p for p in projects if p["id"] != pid]
        _save_projects(remaining)

        runs = _runs_dir()
        deleted_count = 0
        ungrouped_count = 0
        if runs.is_dir():
            for entry in list(runs.iterdir()):
                if not entry.is_dir() or not SESSION_ID_RE.fullmatch(entry.name):
                    continue
                meta = _read_json_safe(entry / "ui_meta.json")
                if meta.get("project_id") != pid:
                    continue
                if delete_sessions:
                    if runner.is_running(entry.name):
                        try:
                            await runner.cancel(entry.name)
                        except Exception:  # noqa: BLE001
                            pass
                    try:
                        shutil.rmtree(entry)
                        deleted_count += 1
                    except OSError:
                        pass
                else:
                    meta["project_id"] = None
                    atomic_write_text(
                        entry / "ui_meta.json",
                        json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
                    )
                    ungrouped_count += 1
        return JSONResponse(
            {
                "ok": True,
                "project_id": pid,
                "deleted_sessions": deleted_count,
                "ungrouped_sessions": ungrouped_count,
                "projects": remaining,
            }
        )

    async def api_export(request: Request) -> Response:
        sid = request.path_params["session_id"]
        kind = request.path_params["kind"]
        try:
            session_dir = _resolve_session_dir(sid)
        except NotFound as exc:
            return JSONResponse({"ok": False, "error": exc.message}, status_code=404)
        except InvalidArgument as exc:
            return JSONResponse({"ok": False, "error": exc.message}, status_code=400)

        if kind == "scorecard.md":
            scorecard = evaluate_session_dir(session_dir)
            md = format_session_scorecard_md(scorecard)
            return PlainTextResponse(
                md,
                media_type="text/markdown; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="{sid}_scorecard.md"'},
            )
        allowed = {
            "report.html": "text/html; charset=utf-8",
            "report.md": "text/markdown; charset=utf-8",
            "evidence.csv": "text/csv; charset=utf-8",
            "evidence.json": "application/json; charset=utf-8",
            "manifest.json": "application/json; charset=utf-8",
            "ecosystem.json": "application/json; charset=utf-8",
        }
        if kind not in allowed:
            return JSONResponse({"ok": False, "error": f"不支持的导出类型: {kind}"}, status_code=400)
        target = session_dir / kind
        if kind == "report.html":
            report_md_path = session_dir / "report.md"
            needs_render = (
                report_md_path.exists()
                and (
                    not target.exists()
                    or report_md_path.stat().st_mtime > target.stat().st_mtime
                )
            )
            if needs_render:
                req = _read_json_safe(session_dir / "request.json")
                st = _read_json_safe(session_dir / "status.json")
                man = _read_json_safe(session_dir / "manifest.json")
                ev_doc = _read_json_safe(session_dir / "evidence.json")
                cit_doc = _read_json_safe(session_dir / "citations.json")
                selected = st.get("selected_scholar") if isinstance(st.get("selected_scholar"), dict) else {}
                req_scholar = req.get("scholar") if isinstance(req.get("scholar"), dict) else {}
                scholar_name = str(
                    selected.get("name") or req_scholar.get("name") or req_scholar.get("orcid") or ""
                )
                eco_items = [
                    w["ecosystem"]
                    for w in (cit_doc.get("works") or [])
                    if isinstance(w, dict) and isinstance(w.get("ecosystem"), dict)
                ]
                html_doc = render_report_html(
                    markdown=report_md_path.read_text(encoding="utf-8"),
                    session_id=sid,
                    scholar_name=scholar_name,
                    manifest=man,
                    evidence=ev_doc.get("evidence") or [],
                    focus=req.get("focus") or [],
                    watchlist=req.get("watchlist") or [],
                    ecosystem=eco_items,
                )
                atomic_write_text(target, html_doc)

            if not target.exists():
                return JSONResponse({"ok": False, "error": "调研报告尚未生成，无法导出 PDF/HTML"}, status_code=404)

            want_inline = request.query_params.get("inline", "").lower() in ("1", "true", "yes")
            want_print = request.query_params.get("print", "").lower() in ("1", "true", "yes")
            if want_inline or want_print:
                html_text = target.read_text(encoding="utf-8")
                if want_print:
                    print_hook = (
                        "<script>window.addEventListener('load', () => "
                        "setTimeout(() => window.print(), 280));</script>"
                    )
                    if "</body>" in html_text:
                        html_text = html_text.replace("</body>", f"{print_hook}\n</body>", 1)
                    else:
                        html_text += print_hook
                return HTMLResponse(html_text)

        if not target.exists():
            return JSONResponse({"ok": False, "error": f"文件尚未生成: {kind}"}, status_code=404)
        return FileResponse(target, media_type=allowed[kind], filename=f"{sid}_{kind}")

    async def api_ecosystem(request: Request) -> JSONResponse:
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": "请求体必须为合法 JSON"}, status_code=400)
        title = str((body or {}).get("paper_title") or (body or {}).get("title") or "").strip()
        if not title:
            return JSONResponse({"ok": False, "error": "paper_title 不能为空"}, status_code=400)
        cfg = settings_store.load_app_config()
        rt_env = RuntimeConfig.from_env()
        rt_cfg = RuntimeConfig(
            runs_dir=cfg.runs_path,
            cache_dir=cfg.cache_path,
            ecosystem_enabled=cfg.ecosystem_enabled,
            github_token=cfg.github_token or rt_env.github_token,
            hf_token=cfg.hf_token or rt_env.hf_token,
            github_api_base=rt_env.github_api_base,
            hf_api_base=rt_env.hf_api_base,
            hn_api_base=rt_env.hn_api_base,
            allow_loopback=rt_env.allow_loopback,
        )
        runtime = Runtime(rt_cfg)
        try:
            payload = AnalyzeOpenSourceImpactInput(
                paper_title=title,
                paper_id=(body or {}).get("paper_id"),
                keywords=list((body or {}).get("keywords") or []),
                scholar_name=(body or {}).get("scholar_name"),
                repo_url=(body or {}).get("repo_url"),
                max_results=int((body or {}).get("max_results") or 5),
            )
            result = await EcosystemImpactAnalyzer(runtime).analyze(payload)
            return JSONResponse({"ok": True, "data": result.data})
        except (ValidationError, CiteAgentError, ValueError) as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        finally:
            runtime.close()

    async def api_activate_model(request: Request) -> JSONResponse:
        try:
            body = await request.json()
            if not isinstance(body, dict):
                raise ValueError("body must be a JSON object")
            profile_id = body.get("profile_id")
            effort = body["reasoning_effort"] if "reasoning_effort" in body else "__KEEP__"
            updated = settings_store.activate_model(
                profile_id=profile_id,
                reasoning_effort=effort,
            )
        except (ValidationError, ValueError) as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        return JSONResponse({"ok": True, "settings": updated})

    async def api_test_model(request: Request) -> JSONResponse:
        try:
            body = await request.json()
            if not isinstance(body, dict):
                raise ValueError("body must be a JSON object")
        except Exception as exc:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

        profile_id = str(body.get("profile_id") or "").strip() or None
        override_effort = "reasoning_effort" in body
        reasoning_effort = body.get("reasoning_effort") if override_effort else None
        try:
            cfg = settings_store.resolve_app_config(
                model_id=profile_id,
                reasoning_effort=reasoning_effort,
                override_effort=override_effort,
            )
            llm_cfg = cfg.llm
            if body.get("base_url"):
                llm_cfg.base_url = str(body["base_url"]).strip()
            if body.get("model"):
                llm_cfg.model = str(body["model"]).strip()
            if body.get("api_key_env"):
                llm_cfg.api_key_env = str(body["api_key_env"]).strip()
            temp_key = str(body.get("api_key_value") or "").strip()
            if temp_key:
                from openai import AsyncOpenAI

                test_client = LLMClient(
                    llm_cfg,
                    client=AsyncOpenAI(
                        api_key=temp_key,
                        base_url=llm_cfg.base_url,
                        timeout=20.0,
                        max_retries=0,
                    ),
                    session_id="ses_model_ping",
                )
            else:
                test_client = LLMClient(llm_cfg, session_id="ses_model_ping")
            res = await test_client.chat(
                [{"role": "user", "content": "Reply with OK only."}],
                tools=None,
                timeout_s=20.0,
            )
            msg = ""
            if res.response and getattr(res.response, "choices", None):
                msg = str(res.response.choices[0].message.content or "").strip()
            return JSONResponse(
                {
                    "ok": True,
                    "model": llm_cfg.model,
                    "base_url": llm_cfg.base_url,
                    "reasoning_effort": res.request.get("reasoning_effort"),
                    "duration_ms": res.duration_ms,
                    "reply": msg[:80],
                }
            )
        except Exception as exc:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    async def api_session_copilot(request: Request) -> JSONResponse:
        sid = request.path_params["session_id"]
        try:
            session_dir = _resolve_session_dir(sid)
        except NotFound as exc:
            return JSONResponse({"ok": False, "error": exc.message}, status_code=404)
        except InvalidArgument as exc:
            return JSONResponse({"ok": False, "error": exc.message}, status_code=400)

        if request.method == "DELETE":
            clear_copilot_history(session_dir)
            return JSONResponse({"ok": True, "session_id": sid, "messages": []})

        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": "请求体必须为合法 JSON"}, status_code=400)
        if not isinstance(body, dict):
            return JSONResponse({"ok": False, "error": "请求体必须为 JSON 对象"}, status_code=400)

        question = str(body.get("question") or "").strip()
        quoted_text = str(body.get("quoted_text") or "").strip() or None
        preset = str(body.get("preset") or "").strip() or None
        model_id = str(body.get("model_id") or "").strip() or None
        override_effort = "reasoning_effort" in body
        reasoning_effort = body.get("reasoning_effort") if override_effort else None

        hydrated = _hydrate_session(session_dir, runner)
        try:
            if model_id or override_effort:
                target_id = model_id
                if not target_id:
                    tm = settings_store.get_public_models().get("task_models") or {}
                    target_id = tm.get("report") or None
                copilot_cfg = settings_store.resolve_app_config(
                    model_id=target_id,
                    reasoning_effort=reasoning_effort,
                    override_effort=override_effort,
                )
            else:
                task_cfgs = settings_store.resolve_task_configs()
                copilot_cfg = task_cfgs["report"]
            result = await run_session_copilot(
                session_dir=session_dir,
                session_id=sid,
                config=copilot_cfg,
                question=question,
                quoted_text=quoted_text,
                preset=preset,
                request=hydrated.get("request") or {},
                status=hydrated.get("status") or {},
                citations=hydrated.get("citations") or {},
                evidence=hydrated.get("evidence") or [],
                ecosystem=hydrated.get("ecosystem") or [],
                report_md=str(hydrated.get("report_md") or ""),
            )
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        except Exception as exc:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": f"科研追问调用失败: {exc}"}, status_code=500)

        return JSONResponse({"ok": True, "session_id": sid, **result})

    async def api_compare_sessions(request: Request) -> JSONResponse:
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": "请求体必须为合法 JSON"}, status_code=400)
        raw_ids = (body or {}).get("session_ids") if isinstance(body, dict) else None
        if not isinstance(raw_ids, list) or len(raw_ids) < 2:
            return JSONResponse(
                {"ok": False, "error": "请至少选择 2 条历史调研记录进行横向对比"},
                status_code=400,
            )
        dedup_ids = list(dict.fromkeys(str(x).strip() for x in raw_ids if str(x).strip()))[:4]
        if len(dedup_ids) < 2:
            return JSONResponse(
                {"ok": False, "error": "请至少选择 2 条不同的历史调研记录"},
                status_code=400,
            )
        hydrated_list: list[dict[str, Any]] = []
        for sid in dedup_ids:
            try:
                sdir = _resolve_session_dir(sid)
            except (NotFound, InvalidArgument) as exc:
                return JSONResponse({"ok": False, "error": exc.message}, status_code=404)
            hydrated_list.append(_hydrate_session(sdir, runner))
        comparison = build_scholar_comparison(hydrated_list)
        return JSONResponse({"ok": True, "comparison": comparison})

    async def api_get_settings(_request: Request) -> JSONResponse:
        return JSONResponse({"ok": True, "settings": settings_store.get_public_settings()})

    async def api_put_settings(request: Request) -> JSONResponse:
        try:
            body = await request.json()
            if not isinstance(body, dict):
                raise ValueError("settings body must be an object")
            updated = settings_store.save_settings(body)
        except (ValidationError, ValueError) as exc:
            return JSONResponse({"ok": False, "error": f"设置校验失败: {exc}"}, status_code=400)
        return JSONResponse({"ok": True, "settings": updated})

    routes = [
        Route("/", index, methods=["GET"]),
        Route("/api/health", api_health, methods=["GET"]),
        Route("/api/sessions", api_list_sessions, methods=["GET"]),
        Route("/api/sessions", api_create_session, methods=["POST"]),
        Route("/api/sessions/{session_id}", api_get_session, methods=["GET"]),
        Route("/api/sessions/{session_id}", api_delete_session, methods=["DELETE"]),
        Route("/api/sessions/{session_id}/events", api_stream_events, methods=["GET"]),
        Route("/api/sessions/{session_id}/disambiguate", api_disambiguate, methods=["POST"]),
        Route("/api/sessions/{session_id}/cancel", api_cancel, methods=["POST"]),
        Route("/api/sessions/{session_id}/archive", api_archive_session, methods=["POST"]),
        Route("/api/sessions/{session_id}/project", api_assign_session_project, methods=["POST"]),
        Route("/api/sessions/{session_id}/export/{kind}", api_export, methods=["GET"]),
        Route("/api/sessions/{session_id}/copilot", api_session_copilot, methods=["POST", "DELETE"]),
        Route("/api/projects", api_list_projects, methods=["GET"]),
        Route("/api/projects", api_create_project, methods=["POST"]),
        Route("/api/projects/{project_id}", api_rename_project, methods=["PATCH"]),
        Route("/api/projects/{project_id}", api_delete_project, methods=["DELETE"]),
        Route("/api/compare", api_compare_sessions, methods=["POST"]),
        Route("/api/ecosystem", api_ecosystem, methods=["POST"]),
        Route("/api/models/active", api_activate_model, methods=["POST"]),
        Route("/api/models/test", api_test_model, methods=["POST"]),
        Route("/api/settings", api_get_settings, methods=["GET"]),
        Route("/api/settings", api_put_settings, methods=["PUT"]),
        Mount("/static", app=StaticFiles(directory=str(STATIC_DIR)), name="static"),
    ]

    @asynccontextmanager
    async def lifespan(_app: Starlette):
        yield
        await runner.shutdown()

    app = Starlette(routes=routes, lifespan=lifespan)
    app.state.settings_store = settings_store
    app.state.runner = runner
    return app


def run_web_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8000,
    config_path: str | None = None,
    open_browser: bool = True,
) -> int:
    import uvicorn

    app = build_web_app(config_path=config_path)
    url = f"http://{host}:{port}"
    print(f"CiteTrace Web UI running at {url}")
    if open_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host=host, port=port, log_level="info")
    return 0


__all__ = ["STATIC_DIR", "build_web_app", "run_web_server"]
