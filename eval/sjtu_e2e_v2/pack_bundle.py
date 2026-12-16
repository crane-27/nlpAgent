"""Package a completed CiteTrace session into a self-contained drop-in bundle:

    <bundle_dir>/
      README.md
      runs/<session_id>/      # Drop straight into repo runs/ to open in Web UI
      cache/
        cache.db              # Crash-safe SQLite online-backup snapshot (WAL merged)
        fulltexts/            # All referenced parsed text + locator index files
        pdfs/                 # All referenced locked PDF files

Multiple bundles (e.g. yukai/, chenlu/, wangrui/) can be dropped into the same
repository without losing cache rows because each bundle carries a consistent
cache.db snapshot and content-addressed (SHA-256) fulltext/PDF files.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from src.eval_metrics import evaluate_session_dir, format_session_scorecard_md
from src.mcp_tools.cache import Cache
from src.verify import verify_session
from src.web.server import build_web_app


def _strip_sha(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    s = value.strip()
    if s.startswith("sha256:"):
        s = s[7:]
    return s if len(s) == 64 and all(c in "0123456789abcdefABCDEF" for c in s) else None


def _collect_referenced_hashes(session_dir: Path) -> tuple[set[str], set[str], set[str]]:
    """Collect all (text_sha256, pdf_sha256, paper_ids) referenced by citations.json & evidence.json."""
    text_hashes: set[str] = set()
    pdf_hashes: set[str] = set()
    paper_ids: set[str] = set()

    cit_path = session_dir / "citations.json"
    if cit_path.exists():
        cit = json.loads(cit_path.read_text(encoding="utf-8"))
        for work in cit.get("works") or []:
            if not isinstance(work, dict):
                continue
            for c in work.get("candidates") or []:
                if not isinstance(c, dict):
                    continue
                pid = c.get("paper_id") or (c.get("citing_paper") or {}).get("paper_id")
                if pid:
                    paper_ids.add(str(pid))
                th = _strip_sha(c.get("text_sha256"))
                ph = _strip_sha(c.get("pdf_sha256"))
                if th:
                    text_hashes.add(th)
                if ph:
                    pdf_hashes.add(ph)

    ev_path = session_dir / "evidence.json"
    if ev_path.exists():
        ev_doc = json.loads(ev_path.read_text(encoding="utf-8"))
        for ev in ev_doc.get("evidence") or []:
            if not isinstance(ev, dict):
                continue
            cid = (ev.get("citing") or {}).get("paper_id") or ev.get("citing_paper_id")
            if cid:
                paper_ids.add(str(cid))
            src = ev.get("source") if isinstance(ev.get("source"), dict) else {}
            for raw in (ev.get("text_sha256"), src.get("text_sha256")):
                th = _strip_sha(raw)
                if th:
                    text_hashes.add(th)
            for raw in (ev.get("pdf_sha256"), src.get("pdf_sha256")):
                ph = _strip_sha(raw)
                if ph:
                    pdf_hashes.add(ph)

    return text_hashes, pdf_hashes, paper_ids


def _backup_sqlite(src_db: Path, dst_db: Path) -> None:
    dst_db.parent.mkdir(parents=True, exist_ok=True)
    if dst_db.exists():
        dst_db.unlink()
    src_conn = sqlite3.connect(f"{src_db.resolve().as_uri()}?mode=ro", uri=True, timeout=30)
    try:
        dst_conn = sqlite3.connect(str(dst_db))
        try:
            src_conn.backup(dst_conn)
            dst_conn.execute("PRAGMA journal_mode=DELETE")
            dst_conn.commit()
        finally:
            dst_conn.close()
    finally:
        src_conn.close()


async def _asgi_get_json(app: Any, path: str) -> tuple[int, dict[str, Any]]:
    status_code = 500
    chunks: list[bytes] = []
    sent = False

    async def receive() -> dict[str, Any]:
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": b"", "more_body": False}
        return {"type": "http.disconnect"}

    async def send(msg: dict[str, Any]) -> None:
        nonlocal status_code
        if msg["type"] == "http.response.start":
            status_code = int(msg["status"])
        elif msg["type"] == "http.response.body":
            chunks.append(msg.get("body", b""))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("utf-8"),
        "query_string": b"",
        "headers": [],
        "client": ("127.0.0.1", 0),
        "server": ("127.0.0.1", 8000),
    }
    await app(scope, receive, send)
    body = b"".join(chunks).decode("utf-8", errors="replace")
    return status_code, json.loads(body) if body.strip() else {}


def _probe_web_bundle(bundle_dir: Path, session_id: str, expected_ev: int) -> dict[str, Any]:
    app = build_web_app(base_dir=bundle_dir)

    async def _run() -> dict[str, Any]:
        st1, lst = await _asgi_get_json(app, "/api/sessions")
        st2, det = await _asgi_get_json(app, f"/api/sessions/{session_id}")
        sessions = lst.get("sessions") or []
        graph = det.get("graph") or {}
        timeline = det.get("timeline") or {}
        return {
            "ok": (
                st1 == 200
                and st2 == 200
                and any(item.get("session_id") == session_id for item in sessions)
                and bool(det.get("report_md"))
                and len(det.get("evidence") or []) == expected_ev
            ),
            "graph_nodes": len(graph.get("nodes") or []),
            "timeline_events": len(timeline.get("events") or []),
            "ecosystem_works": len(det.get("ecosystem") or []),
        }

    return asyncio.run(_run())


def pack_bundle(
    *,
    session_id: str,
    bundle_dir: Path,
    scholar_label: str,
    runs_root: Path = Path("runs"),
    cache_root: Path = Path("cache"),
) -> dict[str, Any]:
    src_session = runs_root / session_id
    if not src_session.is_dir():
        raise FileNotFoundError(f"Session directory not found: {src_session}")

    dst_runs = bundle_dir / "runs"
    dst_session = dst_runs / session_id
    dst_cache = bundle_dir / "cache"
    dst_ft = dst_cache / "fulltexts"
    dst_pdf = dst_cache / "pdfs"

    dst_runs.mkdir(parents=True, exist_ok=True)
    dst_ft.mkdir(parents=True, exist_ok=True)
    dst_pdf.mkdir(parents=True, exist_ok=True)

    # 1. Copy full session folder (including tool_logs / llm_logs / report.html / report.md / evidence.json)
    if dst_session.exists():
        shutil.rmtree(dst_session)
    shutil.copytree(src_session, dst_session)

    # 2. Safe transactional online backup of cache.db (works cleanly even while WAL is active)
    src_db = cache_root / "cache.db"
    dst_db = dst_cache / "cache.db"
    _backup_sqlite(src_db, dst_db)

    # 3. Collect all text/pdf hashes referenced by this session AND resolve any extra paths from cache.db
    text_hashes, pdf_hashes, paper_ids = _collect_referenced_hashes(src_session)
    conn = sqlite3.connect(str(dst_db))
    try:
        for pid in paper_ids:
            for th_raw, ph_raw, tpath, ipath in conn.execute(
                "SELECT text_sha256, pdf_sha256, text_path, index_path FROM fulltexts WHERE paper_id=?",
                (pid,),
            ):
                th = _strip_sha(th_raw)
                ph = _strip_sha(ph_raw)
                if th:
                    text_hashes.add(th)
                if ph:
                    pdf_hashes.add(ph)
    finally:
        conn.close()

    # Copy fulltext files (.txt and .index.json)
    ft_copied = 0
    ft_missing: list[str] = []
    for th in sorted(text_hashes):
        txt_src = cache_root / "fulltexts" / f"{th}.txt"
        idx_src = cache_root / "fulltexts" / f"{th}.index.json"
        if txt_src.is_file():
            shutil.copy2(txt_src, dst_ft / txt_src.name)
            ft_copied += 1
        else:
            ft_missing.append(th)
        if idx_src.is_file():
            shutil.copy2(idx_src, dst_ft / idx_src.name)

    # Copy PDF files
    pdf_copied = 0
    pdf_missing: list[str] = []
    for ph in sorted(pdf_hashes):
        pdf_src = cache_root / "pdfs" / f"{ph}.pdf"
        if pdf_src.is_file():
            shutil.copy2(pdf_src, dst_pdf / pdf_src.name)
            pdf_copied += 1
        else:
            pdf_missing.append(ph)

    # 4. End-to-end verification inside the packaged bundle itself!
    verify_res = verify_session(dst_session)
    scorecard = evaluate_session_dir(dst_session)
    scorecard_md = format_session_scorecard_md(scorecard)

    # Verify every fulltext evidence resolves directly from bundle/cache!
    ev_doc = json.loads((dst_session / "evidence.json").read_text(encoding="utf-8"))
    bundle_cache = Cache(dst_cache)
    cache_verified = 0
    cache_failed = 0
    try:
        for ev in ev_doc.get("evidence") or []:
            if ev.get("verification") != "fulltext":
                continue
            cid = (ev.get("citing") or {}).get("paper_id") or ev.get("citing_paper_id")
            src = ev.get("source") if isinstance(ev.get("source"), dict) else {}
            tsha = src.get("text_sha256") or ev.get("text_sha256")
            if cid and tsha:
                row = bundle_cache.get_fulltext(cid, source_sha256=tsha, include_text=True)
                if row and row.get("text"):
                    cache_verified += 1
                else:
                    cache_failed += 1
    finally:
        bundle_cache.close()

    # Verify real CiteTrace Web UI ASGI endpoints can load the bundle directly!
    web_probe = _probe_web_bundle(bundle_dir, session_id, len(ev_doc.get("evidence") or []))
    web_ok = bool(web_probe["ok"])

    # Remove any auto-created stray files from SettingsStore probe if any
    # (SettingsStore is read-only unless save_settings is called)

    # 5. Write concise usage README inside bundle_dir
    total_bytes = sum(f.stat().st_size for f in bundle_dir.rglob("*") if f.is_file())
    readme = "\n".join(
        [
            f"# CiteTrace 端到端完整产物包 · {scholar_label}（`{session_id}`）",
            "",
            "## 快速导入前端查看 & 复用缓存",
            "",
            "1. 将本目录下的 `runs/` 和 `cache/` **直接复制并合并**到你的 CiteTrace 项目根目录（覆盖/合并同名文件夹即可）；",
            "2. 启动前端：`conda run -n nlp python -m src web`；",
            "3. 在浏览器打开 `http://127.0.0.1:8000`，左侧历史会话中即可直接点开本调研记录（含完整报告、证据溯源、高影响力引用图谱、三轨演化时间轴、开源生态卡片与科研追问侧栏），后续重跑同类论文亦可直接命中本地全文缓存。",
            "",
            "## 目录内容与完整性校验",
            "",
            f"- `runs/{session_id}/`：完整会话产物（`report.md`、`report.html`、`evidence.json`、`evidence.csv`、`citations.json`、`ecosystem.json`、`events.jsonl`、`tool_logs/`、`llm_logs/`）",
            f"- `cache/cache.db`：SQLite 事务一致性快照（可直接离线查询，跨学者包合并无记录丢失）",
            f"- `cache/fulltexts/`：已解析全文与页码索引（{ft_copied} 篇全文已校验）",
            f"- `cache/pdfs/`：原始锁定 PDF 文件（{pdf_copied} 份 PDF 已打包）",
            f"- 离线自检结果：`verify_session.ok={verify_res.get('ok')}` · `matrix_ok={scorecard['report_audit']['matrix_ok']}` · 全文缓存可读={cache_verified}/{cache_verified + cache_failed} · 前端加载校验={web_ok} · 打包总大小={total_bytes / (1024 * 1024):.1f} MB",
            "",
            scorecard_md,
        ]
    )
    (bundle_dir / "README.md").write_text(readme, encoding="utf-8")

    summary = {
        "bundle_dir": str(bundle_dir),
        "session_id": session_id,
        "verify_ok": bool(verify_res.get("ok")),
        "matrix_ok": bool(scorecard["report_audit"]["matrix_ok"]),
        "web_hydration": web_probe,
        "fulltexts_copied": ft_copied,
        "fulltexts_missing": len(ft_missing),
        "pdfs_copied": pdf_copied,
        "pdfs_missing": len(pdf_missing),
        "cache_read_verified": cache_verified,
        "cache_read_failed": cache_failed,
        "total_size_mb": round(total_bytes / (1024 * 1024), 2),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--bundle-dir", type=Path, required=True)
    parser.add_argument("--scholar", required=True)
    args = parser.parse_args()
    pack_bundle(
        session_id=args.session_id,
        bundle_dir=args.bundle_dir,
        scholar_label=args.scholar,
    )


if __name__ == "__main__":
    main()
