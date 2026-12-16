"""Self-contained HTML report renderer for finalized sessions.

Converts ``report.md`` plus structured session artifacts (``evidence.json``,
``citations.json``, ``manifest.json``) into a standalone, offline-ready
``report.html`` that supports:

* publication-grade Chinese typography and ``@media print`` PDF export;
* clickable ``[E####]`` evidence chips that open a live provenance drawer with
  verbatim quote, locator, source URL, SHA-256 hashes, author role and verified
  prestige honors;
* top-level coverage KPI cards and an auto-generated table of contents.
"""

from __future__ import annotations

import html
import json
import re
from typing import Any, Mapping, Sequence

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_EVIDENCE_GROUP_RE = re.compile(r"\[(E\d{4,}(?:\s*[,，、]\s*E\d{4,})*)\]")
_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
_BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")
_ITALIC_RE = re.compile(r"(?<!\*)\*([^*]+)\*(?!\*)")
_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-+:?\s*\|)+\s*:?-+:?\s*\|?\s*$")
_UL_RE = re.compile(r"^\s*[-*+]\s+(.+)$")
_OL_RE = re.compile(r"^\s*\d+[.)]\s+(.+)$")


def _safe_json_for_script(value: Any) -> str:
    raw = json.dumps(value, ensure_ascii=False)
    return raw.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def _render_inline(text: str) -> str:
    # Escape HTML first, then expand controlled inline Markdown syntax.
    escaped = html.escape(text, quote=True)

    # Protect inline code spans first
    code_slots: list[str] = []

    def _stash_code(match: re.Match[str]) -> str:
        idx = len(code_slots)
        code_slots.append(f"<code>{match.group(1)}</code>")
        return f"\x00CODE{idx}\x00"

    escaped = _INLINE_CODE_RE.sub(_stash_code, escaped)

    # Links [label](https://...)
    escaped = _LINK_RE.sub(
        r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>', escaped
    )
    # Bold / italic
    escaped = _BOLD_RE.sub(r"<strong>\1</strong>", escaped)
    escaped = _ITALIC_RE.sub(r"<em>\1</em>", escaped)

    # Evidence chips [E0001] or [E0001、E0002]
    def _expand_chips(match: re.Match[str]) -> str:
        eids = [tok.strip() for tok in re.split(r"[,，、]", match.group(1)) if tok.strip()]
        return " ".join(
            f'<button type="button" class="ev-chip" data-eid="{eid}" '
            f'onclick="openEvidence(\'{eid}\')">[{eid}]</button>'
            for eid in eids
        )

    escaped = _EVIDENCE_GROUP_RE.sub(_expand_chips, escaped)

    for idx, snippet in enumerate(code_slots):
        escaped = escaped.replace(f"\x00CODE{idx}\x00", snippet)
    return escaped


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def markdown_to_html(markdown: str) -> tuple[str, list[dict[str, Any]]]:
    """Render report Markdown into clean HTML and collect TOC headings."""
    lines = markdown.splitlines()
    out: list[str] = []
    toc: list[dict[str, Any]] = []
    idx = 0
    total = len(lines)
    heading_counter = 0

    while idx < total:
        line = lines[idx]
        stripped = line.strip()

        if not stripped:
            idx += 1
            continue

        # Horizontal rule
        if stripped in ("---", "***", "___"):
            out.append("<hr />")
            idx += 1
            continue

        # Fenced code block
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines: list[str] = []
            idx += 1
            while idx < total and not lines[idx].strip().startswith("```"):
                code_lines.append(lines[idx])
                idx += 1
            if idx < total:
                idx += 1
            lang_attr = f' class="lang-{html.escape(lang)}"' if lang else ""
            out.append(
                f"<pre><code{lang_attr}>{html.escape(chr(10).join(code_lines))}</code></pre>"
            )
            continue

        # Heading
        heading_match = _HEADING_RE.match(line)
        if heading_match:
            level = len(heading_match.group(1))
            title_text = heading_match.group(2).strip()
            heading_counter += 1
            anchor = f"sec-{heading_counter}"
            if level <= 3:
                toc.append({"id": anchor, "level": level, "title": title_text})
            out.append(f'<h{level} id="{anchor}">{_render_inline(title_text)}</h{level}>')
            idx += 1
            continue

        # Blockquote
        if stripped.startswith(">"):
            quote_lines: list[str] = []
            while idx < total and lines[idx].strip().startswith(">"):
                quote_lines.append(lines[idx].strip().lstrip(">").strip())
                idx += 1
            body = "<br />".join(_render_inline(item) for item in quote_lines)
            out.append(f"<blockquote>{body}</blockquote>")
            continue

        # Markdown table
        if (
            "|" in line
            and idx + 1 < total
            and _TABLE_SEP_RE.match(lines[idx + 1])
        ):
            headers = _split_table_row(line)
            idx += 2
            rows: list[list[str]] = []
            while idx < total and "|" in lines[idx] and lines[idx].strip():
                rows.append(_split_table_row(lines[idx]))
                idx += 1
            th_html = "".join(f"<th>{_render_inline(cell)}</th>" for cell in headers)
            tr_html = []
            for row in rows:
                padded = row + [""] * max(0, len(headers) - len(row))
                tds = "".join(
                    f"<td>{_render_inline(cell)}</td>" for cell in padded[: len(headers)]
                )
                tr_html.append(f"<tr>{tds}</tr>")
            out.append(
                '<div class="table-wrap"><table><thead><tr>'
                + th_html
                + "</tr></thead><tbody>"
                + "".join(tr_html)
                + "</tbody></table></div>"
            )
            continue

        # Unordered list
        if _UL_RE.match(line):
            items: list[str] = []
            while idx < total:
                m = _UL_RE.match(lines[idx])
                if not m:
                    break
                items.append(f"<li>{_render_inline(m.group(1))}</li>")
                idx += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue

        # Ordered list
        if _OL_RE.match(line):
            items = []
            while idx < total:
                m = _OL_RE.match(lines[idx])
                if not m:
                    break
                items.append(f"<li>{_render_inline(m.group(1))}</li>")
                idx += 1
            out.append("<ol>" + "".join(items) + "</ol>")
            continue

        # Paragraph
        para_lines: list[str] = [stripped]
        idx += 1
        while idx < total:
            nxt = lines[idx]
            nxt_stripped = nxt.strip()
            if (
                not nxt_stripped
                or _HEADING_RE.match(nxt)
                or nxt_stripped.startswith((">", "```"))
                or nxt_stripped in ("---", "***", "___")
                or _UL_RE.match(nxt)
                or _OL_RE.match(nxt)
            ):
                break
            if "|" in nxt and idx + 1 < total and _TABLE_SEP_RE.match(lines[idx + 1]):
                break
            para_lines.append(nxt_stripped)
            idx += 1
        out.append("<p>" + " ".join(_render_inline(item) for item in para_lines) + "</p>")

    return "\n".join(out), toc


def _render_ecosystem_section(ecosystem: Sequence[Mapping[str, Any]]) -> str:
    if not ecosystem:
        return ""
    cards: list[str] = []
    for item in ecosystem:
        if not isinstance(item, Mapping):
            continue
        label = str(item.get("method_name") or item.get("paper_title") or "代表作")
        summary_zh = str(item.get("summary_zh") or "")
        gh = item.get("github") if isinstance(item.get("github"), Mapping) else {}
        hf = item.get("huggingface") if isinstance(item.get("huggingface"), Mapping) else {}
        hn = item.get("community_discussions") if isinstance(item.get("community_discussions"), list) else []
        ind = item.get("industrial_adoption_signals") if isinstance(item.get("industrial_adoption_signals"), list) else []
        primary = gh.get("primary_repo") if isinstance(gh.get("primary_repo"), Mapping) else None

        metrics_bits: list[str] = []
        if primary and primary.get("full_name"):
            repo_url = html.escape(str(primary.get("html_url") or ""), quote=True)
            repo_name = html.escape(str(primary.get("full_name")))
            metrics_bits.append(
                f'<span><strong>GitHub 主仓库候选:</strong> '
                f'<a href="{repo_url}" target="_blank" rel="noopener noreferrer">{repo_name}</a> '
                f'({int(primary.get("stars") or 0)} ★ / {int(primary.get("forks") or 0)} Forks)</span>'
            )
        if gh.get("downstream_repo_count"):
            metrics_bits.append(
                f'<span><strong>含直接依赖声明的仓库:</strong> {int(gh.get("downstream_repo_count") or 0)}</span>'
            )
        if hf.get("total_model_downloads") is None:
            metrics_bits.append("<span>HuggingFace 模型下载量未知</span>")
        elif hf.get("models_count") or hf.get("datasets_count") or hf.get("spaces_count"):
            metrics_bits.append(
                f'<span><strong>HuggingFace:</strong> {int(hf.get("models_count") or 0)} 模型 '
                f'({int(hf.get("total_model_downloads") or 0)} 下载) · '
                f'{int(hf.get("datasets_count") or 0)} 数据集 · '
                f'{int(hf.get("spaces_count") or 0)} Spaces</span>'
            )
        if hn:
            metrics_bits.append(f"<span><strong>Hacker News 讨论:</strong> {len(hn)} 条</span>")
        cat_labels = {
            "inference_runtime": "🚀 推理加速/运行时",
            "deployment_packaging": "📦 服务化/工程封装",
            "workflow_plugin": "🧩 工作流/应用插件",
            "edge_or_realtime": "⚡ 端侧/实时流式",
            "fine_tune_or_derivative": "🔧 微调/衍生模型",
        }
        tags_html = "".join(
            f'<span class="tag">{html.escape(cat_labels.get(str(sig.get("category") or ""), str(sig.get("category") or "")))} ({int(sig.get("count") or 0)})</span>'
            for sig in ind
            if isinstance(sig, Mapping)
        )
        caveat = str(item.get("caveat") or "")
        if item.get("warnings"):
            caveat += " 部分数据未取得，缺失项不作零值解读。"
        for repo in gh.get("downstream_repos") or []:
            if str(repo.get("dependency_url") or "").startswith("https://"):
                metrics_bits.append(f'<a href="{html.escape(repo["dependency_url"], quote=True)}">依赖声明 · '
                                    f'{html.escape(repo["full_name"])}</a>')
        cards.append(
            '<div class="eco-card">'
            f'<div class="eco-title">{html.escape(label)}</div>'
            f'<p class="eco-summary">{html.escape(summary_zh)}</p>'
            f'<div class="eco-metrics">{" ".join(metrics_bits)}</div>'
            + (f'<div class="eco-tags">{tags_html}</div>' if tags_html else "")
            + (f'<div class="eco-caveat">{html.escape(caveat)}</div>' if caveat else "")
            + "</div>"
        )
    if not cards:
        return ""
    return (
        '<section class="eco-section" aria-label="开源与社区生态影响力">'
        '<div class="eco-heading">补充维度 · 开源与社区生态影响力（GitHub / HuggingFace / 技术社区）</div>'
        + "".join(cards)
        + "</section>"
    )


def render_report_html(
    *,
    markdown: str,
    session_id: str,
    scholar_name: str,
    manifest: Mapping[str, Any],
    evidence: Sequence[Mapping[str, Any]],
    focus: Sequence[str] = (),
    watchlist: Sequence[str] = (),
    ecosystem: Sequence[Mapping[str, Any]] = (),
) -> str:
    """Render a standalone, printable HTML research report with evidence drawer."""
    body_html, toc = markdown_to_html(markdown)
    coverage = manifest.get("coverage") if isinstance(manifest.get("coverage"), Mapping) else {}
    provider_mode = str(manifest.get("provider_mode") or "openalex_only")
    generated_at = str(manifest.get("generated_at") or "")

    toc_html = "\n".join(
        f'<a class="toc-item toc-l{item["level"]}" href="#{item["id"]}">'
        f'{html.escape(item["title"])}</a>'
        for item in toc
    )

    evidence_map = {
        str(item.get("evidence_id")): dict(item)
        for item in evidence
        if isinstance(item, Mapping) and item.get("evidence_id")
    }

    kpis = [
        ("代表作数", coverage.get("works_done", coverage.get("works_total", 0))),
        ("检索引用", coverage.get("citations_returned", 0)),
        ("取得全文（去重）", coverage.get("unique_fulltexts_acquired", coverage.get("fulltext_checked", 0))),
        ("全文引文已核实（去重）", coverage.get("unique_fulltexts_with_verified_quotes", "—")),
        ("正向论文（去重）", coverage.get("unique_citing_papers_positive", 0)),
        ("核实证据", coverage.get("evidence_verified", 0)),
        ("未知/待复核", coverage.get("evidence_needs_review", 0)),
    ]
    if "fulltext_download_attempts" in coverage:
        kpis.extend([("复用缓存", coverage["fulltext_cache_hits"]),
                     ("新增尝试", coverage["fulltext_download_attempts"]),
                     ("新增成功", coverage["fulltext_downloaded"]),
                     ("获取失败", coverage["fulltext_failures"]),
                     ("未尝试", coverage["fulltext_not_attempted"])])
    kpi_html = "".join(
        '<div class="kpi-card">'
        f'<div class="kpi-val">{html.escape(str(val))}</div>'
        f'<div class="kpi-label">{html.escape(label)}</div>'
        "</div>"
        for label, val in kpis
    )

    meta_badges = [
        f"会话: {session_id}",
        f"数据源模式: {provider_mode}",
    ]
    if generated_at:
        meta_badges.append(f"生成时间: {generated_at}")
    if focus:
        meta_badges.append("关注方向: " + " / ".join(str(x) for x in focus))
    if watchlist:
        meta_badges.append("关注名单: " + ", ".join(str(x) for x in watchlist))
    badges_html = "".join(
        f'<span class="meta-badge">{html.escape(text)}</span>' for text in meta_badges
    )

    title = f"{scholar_name} — 学者引用影响力调研报告" if scholar_name else "学者引用影响力调研报告"
    evidence_json = _safe_json_for_script(evidence_map)
    ecosystem_html = _render_ecosystem_section(ecosystem)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(title)}</title>
  <style>
    :root {{
      --bg: #f6f8fb;
      --surface: #ffffff;
      --text: #1c2434;
      --muted: #5b677d;
      --border: #dfe5f0;
      --accent: #1d4ed8;
      --accent-soft: #eff4ff;
      --ok: #15803d;
      --warn: #b45309;
      --shadow: 0 6px 24px rgba(15, 23, 42, 0.06);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.72;
    }}
    .topbar {{
      background: linear-gradient(125deg, #0f172a, #1e3a8a);
      color: #fff;
      padding: 26px 32px;
      border-bottom: 1px solid rgba(255,255,255,0.12);
    }}
    .topbar-inner {{
      max-width: 1240px;
      margin: 0 auto;
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 20px;
      flex-wrap: wrap;
    }}
    .topbar h1 {{
      margin: 0 0 10px 0;
      font-size: 24px;
      font-weight: 700;
      letter-spacing: 0.2px;
    }}
    .meta-row {{ display: flex; flex-wrap: wrap; gap: 8px; }}
    .meta-badge {{
      font-size: 12px;
      background: rgba(255,255,255,0.14);
      padding: 3px 10px;
      border-radius: 999px;
    }}
    .print-btn {{
      background: #fff;
      color: #1e3a8a;
      border: none;
      border-radius: 8px;
      padding: 9px 16px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      box-shadow: 0 2px 10px rgba(0,0,0,0.15);
    }}
    .print-btn:hover {{ background: #eff6ff; }}
    .kpi-grid {{
      max-width: 1240px;
      margin: -14px auto 18px;
      padding: 0 24px;
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
      gap: 12px;
    }}
    .kpi-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px 16px;
      box-shadow: var(--shadow);
    }}
    .kpi-val {{ font-size: 22px; font-weight: 700; color: var(--accent); }}
    .kpi-label {{ font-size: 12px; color: var(--muted); margin-top: 2px; }}
    .layout {{
      max-width: 1240px;
      margin: 0 auto 48px;
      padding: 0 24px;
      display: grid;
      grid-template-columns: 240px minmax(0, 1fr);
      gap: 24px;
      align-items: start;
    }}
    .toc {{
      position: sticky;
      top: 16px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px;
      box-shadow: var(--shadow);
      max-height: calc(100vh - 36px);
      overflow-y: auto;
    }}
    .toc-title {{
      font-size: 13px;
      font-weight: 700;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.6px;
      margin-bottom: 10px;
    }}
    .toc-item {{
      display: block;
      color: var(--text);
      text-decoration: none;
      font-size: 13px;
      padding: 4px 6px;
      border-radius: 6px;
    }}
    .toc-item:hover {{ background: var(--accent-soft); color: var(--accent); }}
    .toc-l2 {{ padding-left: 14px; font-size: 12.5px; color: #334155; }}
    .toc-l3 {{ padding-left: 24px; font-size: 12px; color: var(--muted); }}
    .article {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 32px 38px;
      box-shadow: var(--shadow);
      min-width: 0;
    }}
    .article h1, .article h2, .article h3, .article h4 {{
      color: #0f172a;
      margin-top: 1.5em;
      margin-bottom: 0.6em;
      line-height: 1.35;
    }}
    .article h1 {{ font-size: 22px; border-bottom: 2px solid var(--border); padding-bottom: 8px; }}
    .article h2 {{ font-size: 19px; border-bottom: 1px solid var(--border); padding-bottom: 6px; }}
    .article h3 {{ font-size: 16px; }}
    .article h4 {{ font-size: 14.5px; color: #1e3a8a; }}
    .article blockquote {{
      margin: 14px 0;
      padding: 12px 16px;
      background: #f8fafc;
      border-left: 4px solid var(--accent);
      border-radius: 0 8px 8px 0;
      color: #334155;
    }}
    .article code {{
      background: #f1f5f9;
      padding: 1px 5px;
      border-radius: 4px;
      font-size: 0.9em;
    }}
    .article pre {{
      background: #0f172a;
      color: #e2e8f0;
      padding: 14px 16px;
      border-radius: 8px;
      overflow-x: auto;
    }}
    .table-wrap {{ overflow-x: auto; margin: 14px 0; }}
    table {{ border-collapse: collapse; width: 100%; font-size: 13px; }}
    th, td {{ border: 1px solid var(--border); padding: 8px 10px; text-align: left; vertical-align: top; }}
    th {{ background: #f1f5f9; font-weight: 600; }}
    .ev-chip {{
      display: inline-block;
      border: 1px solid #bfdbfe;
      background: var(--accent-soft);
      color: var(--accent);
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 12px;
      font-weight: 600;
      padding: 0 6px;
      margin: 0 1px;
      border-radius: 5px;
      cursor: pointer;
      vertical-align: baseline;
    }}
    .ev-chip:hover {{ background: var(--accent); color: #fff; }}
    .drawer-backdrop {{
      position: fixed;
      inset: 0;
      background: rgba(15, 23, 42, 0.35);
      display: none;
      z-index: 90;
    }}
    .drawer {{
      position: fixed;
      top: 0;
      right: 0;
      width: min(480px, 94vw);
      height: 100vh;
      background: #fff;
      box-shadow: -8px 0 32px rgba(15, 23, 42, 0.16);
      padding: 22px 24px;
      overflow-y: auto;
      display: none;
      z-index: 100;
    }}
    .drawer.open, .drawer-backdrop.open {{ display: block; }}
    .drawer-header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-bottom: 1px solid var(--border);
      padding-bottom: 10px;
      margin-bottom: 14px;
    }}
    .drawer-close {{
      border: 1px solid var(--border);
      background: #fff;
      border-radius: 6px;
      padding: 4px 10px;
      cursor: pointer;
    }}
    .ev-quote {{
      background: #fefce8;
      border-left: 4px solid #eab308;
      padding: 10px 12px;
      border-radius: 0 8px 8px 0;
      font-size: 13px;
      white-space: pre-wrap;
      margin: 10px 0;
    }}
    .ev-field {{ margin: 8px 0; font-size: 13px; }}
    .ev-field strong {{ color: var(--muted); display: inline-block; min-width: 84px; }}
    .tag {{
      display: inline-block;
      background: #e0f2fe;
      color: #0369a1;
      border-radius: 999px;
      padding: 2px 8px;
      font-size: 11.5px;
      margin-right: 4px;
    }}
    .caveat {{
      background: #fff7ed;
      border: 1px solid #fed7aa;
      color: #9a3412;
      padding: 8px 10px;
      border-radius: 8px;
      font-size: 12px;
      margin-top: 10px;
    }}
    .eco-section {{
      max-width: 1240px;
      margin: 0 auto 20px;
      padding: 0 24px;
    }}
    .eco-heading {{
      font-size: 13px;
      font-weight: 700;
      color: var(--muted);
      margin-bottom: 10px;
      letter-spacing: 0.4px;
    }}
    .eco-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-left: 4px solid #0284c7;
      border-radius: 12px;
      padding: 16px 20px;
      margin-bottom: 12px;
      box-shadow: var(--shadow);
    }}
    .eco-title {{ font-size: 15px; font-weight: 700; color: #0f172a; margin-bottom: 6px; }}
    .eco-summary {{ margin: 0 0 8px 0; font-size: 13.5px; color: #334155; }}
    .eco-metrics {{ display: flex; flex-wrap: wrap; gap: 14px; font-size: 12.5px; color: var(--text); margin-bottom: 8px; }}
    .eco-tags {{ margin-bottom: 6px; }}
    .eco-caveat {{ font-size: 11.5px; color: var(--muted); }}
    @media (max-width: 900px) {{
      .layout {{ grid-template-columns: 1fr; }}
      .toc {{ position: static; max-height: none; }}
      .article {{ padding: 20px; }}
    }}
    @media print {{
      @page {{ margin: 14mm 14mm 16mm; size: A4; }}
      body {{ background: #fff; font-size: 10.5pt; line-height: 1.65; color: #111827; }}
      .toc, .print-btn, .drawer, .drawer-backdrop {{ display: none !important; }}
      .layout {{ display: block; padding: 0; margin: 0; max-width: none; }}
      .article {{ border: none; box-shadow: none; padding: 0; }}
      .article h1, .article h2, .article h3, .article h4 {{ break-after: avoid; page-break-after: avoid; }}
      .article blockquote, .article tr, .kpi-card, .eco-card {{ break-inside: avoid; page-break-inside: avoid; }}
      .kpi-grid {{ margin: 10px 0 14px; padding: 0; max-width: none; gap: 8px; }}
      .kpi-card {{ box-shadow: none; padding: 8px 10px; }}
      .eco-section {{ padding: 0; margin: 10px 0 14px; max-width: none; }}
      .eco-card {{ box-shadow: none; padding: 10px 14px; }}
      .topbar {{ background: #1e3a8a !important; padding: 16px 20px; border-radius: 8px; margin-bottom: 12px; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
      .ev-chip {{ border-color: #93c5fd; background: #eff6ff !important; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
      a {{ color: #1d4ed8; text-decoration: none; }}
    }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <div>
        <h1>{html.escape(title)}</h1>
        <div class="meta-row">{badges_html}</div>
      </div>
      <button type="button" class="print-btn" onclick="window.print()">打印 / 导出 PDF</button>
    </div>
  </header>

  <section class="kpi-grid">{kpi_html}</section>

  {ecosystem_html}

  <div class="layout">
    <aside class="toc">
      <div class="toc-title">目录导航</div>
      {toc_html}
    </aside>
    <main class="article">
      {body_html}
    </main>
  </div>

  <div id="backdrop" class="drawer-backdrop" onclick="closeEvidence()"></div>
  <aside id="drawer" class="drawer" aria-label="证据溯源详情">
    <div class="drawer-header">
      <strong id="drawer-title">证据溯源</strong>
      <button type="button" class="drawer-close" onclick="closeEvidence()">关闭</button>
    </div>
    <div id="drawer-body"></div>
  </aside>

  <script>
    const EVIDENCE_MAP = {evidence_json};
    function esc(v) {{
      return String(v ?? "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
    }}
    function openEvidence(eid) {{
      const item = EVIDENCE_MAP[eid];
      const title = document.getElementById("drawer-title");
      const body = document.getElementById("drawer-body");
      title.textContent = "证据溯源 · " + eid;
      if (!item) {{
        body.innerHTML = "<p>未在当前证据账本中找到该条目。</p>";
      }} else {{
        const src = item.source || {{}};
        const loc = item.locator || {{}};
        const rels = (item.relations || []).map(r => `<span class="tag">${{esc(r)}}</span>`).join("");
        const assess = item.author_assessment || {{}};
        const prestige = assess.prestige_verifications || assess.prestige_verification || [];
        const prestigeList = Array.isArray(prestige) ? prestige : (prestige ? [prestige] : []);
        const honorsHtml = prestigeList.filter(p => p && p.tool_ref &&
          ["high", "medium"].includes(p.identity_match_confidence)).map(p => {{
          const hs = (p.verified_honors || []).concat(p.verified_memberships || [])
            .filter(h => h.label && /^https?:[/][/]/i.test(h.evidence_url || ""))
            .map(h => '<a target="_blank" rel="noopener noreferrer" href="' + esc(h.evidence_url) +
              '">' + esc(h.label) + '</a>');
          return '<div class="ev-field"><strong>身份核验</strong>' + esc(p.name || "") +
            '（' + esc(p.identity_match_confidence) + '）' + hs.join(" / ") + '</div>';
        }}).join("");
        const access = ({{acquired:"已取得", failed:"尝试失败", not_attempted:"未尝试"}})[item.fulltext_access];
        const caveat = assess.coauthor_caveat ? `<div class="caveat">${{esc(assess.coauthor_caveat)}}</div>` : "";
        const sourceUrl = item.source_url || src.url || "";
        const linkHtml = /^https?:[/][/]/i.test(sourceUrl) ? `<a href="${{esc(sourceUrl)}}" target="_blank" rel="noopener noreferrer">${{esc(sourceUrl)}}</a>` : "无";
        body.innerHTML = `
          <div class="ev-field"><strong>结论主张</strong>${{esc(item.claim_zh || "")}}</div>
          <div class="ev-field"><strong>引用关系</strong>${{rels || "无"}}</div>
          <div class="ev-field"><strong>核查状态</strong>${{esc(item.verification || "")}} / ${{esc(item.status || "")}}</div>
          ${{access ? '<div class="ev-field"><strong>全文获取</strong>' + esc(access) + '</div>' : ""}}
          <div class="ev-field"><strong>引用论文</strong>${{esc(item.citing_title || (item.citing && item.citing.title) || item.citing_paper_id || "")}} (${{esc(item.year || (item.citing && item.citing.year) || "")}})</div>
          <div class="ev-field"><strong>位置信息</strong>页码: ${{esc(loc.page ?? "-")}} · 章节: ${{esc(loc.section ?? "-")}}</div>
          <div class="ev-quote">${{item.quote ? esc(item.quote) : "（无原文短引，metadata_only）"}}</div>
          ${{honorsHtml}}
          <div class="ev-field"><strong>来源版本</strong>${{esc(src.version || item.source_version || "-")}} (${{esc(src.parser || item.parser || "-")}})</div>
          <div class="ev-field"><strong>来源链接</strong>${{linkHtml}}</div>
          <div class="ev-field"><strong>内容哈希</strong><code>${{esc(src.text_sha256 || src.abstract_sha256 || src.record_sha256 || item.source_sha256 || "-")}}</code></div>
          ${{caveat}}
        `;
      }}
      document.getElementById("drawer").classList.add("open");
      document.getElementById("backdrop").classList.add("open");
    }}
    function closeEvidence() {{
      document.getElementById("drawer").classList.remove("open");
      document.getElementById("backdrop").classList.remove("open");
    }}
    document.addEventListener("keydown", (e) => {{ if (e.key === "Escape") closeEvidence(); }});
  </script>
</body>
</html>
"""


__all__ = ["markdown_to_html", "render_report_html"]
