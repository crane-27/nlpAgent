"""Background session execution, decision extraction, and citation graph builder."""

from __future__ import annotations

import asyncio
import math
import re
from typing import Any, Mapping, Sequence

from ..core.errors import CiteAgentError
from ..core.models import Phase
from ..core.orchestrator import Orchestrator
from ..core.phases import (
    _extract_prestige_honors,
    _notable_citing_author,
    _primary_citing_author,
)
from ..mcp_tools.ids import PaperGroups
from ..mcp_tools.report_rules import POSITIVE_RELATIONS
from .settings_store import SettingsStore

PHASE_LABELS_ZH: dict[str, str] = {
    "CREATED": "会话已创建",
    "RESOLVING_SCHOLAR": "学者身份消歧",
    "NEEDS_DISAMBIGUATION": "等待人工确认学者",
    "SELECTING_WORKS": "筛选代表性论文",
    "COLLECTING_CITATIONS": "检索后续被引文献",
    "ENRICHING_IMPACT": "富集作者指标与生态",
    "TRIAGING_CITATIONS": "候选打分与优选",
    "FETCHING_FULLTEXT": "跨版本获取全文 PDF",
    "RECORDING_EVIDENCE": "正文语境核查与头衔核验",
    "WRITING_REPORT": "撰写中文调研报告",
    "FINALIZING": "校验矩阵并导出产物",
    "COMPLETED": "调研完成",
    "FAILED": "执行失败",
    "CANCELLED": "已取消",
    "BUDGET_EXHAUSTED": "达到预算上限",
}


USD_TO_CNY = 7.25

# Approximate API pricing (USD per 1M tokens): (input_cache_miss, input_cache_hit, output)
MODEL_PRICING_TABLE: tuple[tuple[str, str, tuple[float, float, float]], ...] = (
    ("deepseek-reasoner", "DeepSeek Reasoner", (0.55, 0.14, 2.19)),
    ("deepseek-r1", "DeepSeek R1", (0.55, 0.14, 2.19)),
    ("deepseek", "DeepSeek", (0.28, 0.028, 0.42)),
    ("gpt-5", "OpenAI GPT-5", (1.25, 0.125, 10.0)),
    ("gpt-4o-mini", "OpenAI GPT-4o mini", (0.15, 0.075, 0.60)),
    ("gpt-4o", "OpenAI GPT-4o", (2.50, 1.25, 10.0)),
    ("o4-mini", "OpenAI o4-mini", (1.10, 0.55, 4.40)),
    ("o3-mini", "OpenAI o3-mini", (1.10, 0.55, 4.40)),
    ("o3", "OpenAI o3", (2.00, 0.50, 8.00)),
    ("claude-3-7", "Anthropic Claude", (3.00, 0.30, 15.0)),
    ("claude-3.7", "Anthropic Claude", (3.00, 0.30, 15.0)),
    ("claude-sonnet", "Anthropic Claude Sonnet", (3.00, 0.30, 15.0)),
    ("claude-opus", "Anthropic Claude Opus", (15.0, 1.50, 75.0)),
    ("claude-haiku", "Anthropic Claude Haiku", (0.80, 0.08, 4.00)),
    ("qwen-max", "Qwen Max", (1.60, 0.40, 6.40)),
    ("qwen-plus", "Qwen Plus", (0.40, 0.10, 1.20)),
    ("qwen-turbo", "Qwen Turbo", (0.05, 0.015, 0.20)),
    ("qwen", "Qwen", (0.40, 0.10, 1.20)),
    ("gemini-4-neon", "Gemini 4 Neon", (1.25, 0.31, 10.0)),
    ("gemini-2.5-pro", "Gemini 2.5 Pro", (1.25, 0.31, 10.0)),
    ("gemini-2.5-flash", "Gemini 2.5 Flash", (0.15, 0.0375, 0.60)),
    ("gemini", "Gemini", (0.30, 0.075, 1.20)),
)
DEFAULT_MODEL_PRICING = ("OpenAI-compatible", (0.50, 0.10, 1.50))


def lookup_model_pricing(model_name: str | None) -> tuple[str, tuple[float, float, float]]:
    low = (model_name or "").strip().lower()
    if low:
        for prefix, label, rates in MODEL_PRICING_TABLE:
            if prefix in low:
                return label, rates
    return DEFAULT_MODEL_PRICING


def compute_session_usage(
    events: Sequence[Mapping[str, Any]],
    *,
    status: Mapping[str, Any] | None = None,
    ui_meta: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Aggregate exact LLM token usage (incl. cache hits/misses) and estimate API cost."""
    prompt_tokens = 0
    cache_hit_tokens = 0
    cache_miss_tokens = 0
    completion_tokens = 0
    reasoning_tokens = 0
    total_tokens = 0
    llm_calls = 0
    cost_usd = 0.0
    last_model = str((ui_meta or {}).get("model") or "")
    models_used: list[str] = []
    pricing_label = ""

    for ev in events:
        if not isinstance(ev, Mapping) or ev.get("type") != "llm_call":
            continue
        llm_calls += 1
        model_name = str(ev.get("model") or last_model or "")
        if model_name:
            last_model = model_name
            if model_name not in models_used:
                models_used.append(model_name)
        usage = ev.get("usage")
        if not isinstance(usage, Mapping):
            continue
        p_tok = int(usage.get("prompt_tokens") or 0)
        c_tok = int(usage.get("completion_tokens") or 0)
        t_tok = int(usage.get("total_tokens") or (p_tok + c_tok))

        p_details = usage.get("prompt_tokens_details")
        c_details = usage.get("completion_tokens_details")
        hit = usage.get("prompt_cache_hit_tokens")
        if hit is None and isinstance(p_details, Mapping):
            hit = p_details.get("cached_tokens")
        hit_tok = max(0, min(p_tok, int(hit or 0)))

        miss = usage.get("prompt_cache_miss_tokens")
        miss_tok = max(0, int(miss)) if miss is not None else max(0, p_tok - hit_tok)
        if hit_tok + miss_tok > p_tok and p_tok > 0:
            miss_tok = max(0, p_tok - hit_tok)

        r_tok = 0
        if isinstance(c_details, Mapping) and c_details.get("reasoning_tokens") is not None:
            r_tok = max(0, int(c_details.get("reasoning_tokens") or 0))

        prompt_tokens += p_tok
        cache_hit_tokens += hit_tok
        cache_miss_tokens += miss_tok
        completion_tokens += c_tok
        reasoning_tokens += r_tok
        total_tokens += t_tok

        label, (in_miss_rate, in_hit_rate, out_rate) = lookup_model_pricing(model_name)
        pricing_label = label
        cost_usd += (
            (miss_tok / 1_000_000.0) * in_miss_rate
            + (hit_tok / 1_000_000.0) * in_hit_rate
            + (c_tok / 1_000_000.0) * out_rate
        )

    # Fallback to status.budget if events haven't recorded per-call usage yet
    budget = (status or {}).get("budget") if isinstance(status, Mapping) else {}
    if not isinstance(budget, Mapping):
        budget = {}
    openalex_usd = float(budget.get("openalex_usd") or 0.0)
    if total_tokens == 0 and int(budget.get("llm_tokens") or 0) > 0:
        total_tokens = int(budget.get("llm_tokens") or 0)
        llm_calls = max(llm_calls, int(budget.get("llm_calls") or 0))
        label, (in_miss_rate, _in_hit_rate, out_rate) = lookup_model_pricing(last_model)
        pricing_label = label
        cost_usd = (total_tokens / 1_000_000.0) * (in_miss_rate * 0.8 + out_rate * 0.2)

    if not pricing_label:
        pricing_label, _ = lookup_model_pricing(last_model)

    total_cost_usd = cost_usd + openalex_usd
    cache_hit_rate = round(cache_hit_tokens / prompt_tokens, 4) if prompt_tokens > 0 else 0.0
    display_model = " + ".join(models_used) if models_used else last_model
    return {
        "model": display_model,
        "models_used": models_used,
        "pricing_label": pricing_label,
        "llm_calls": llm_calls,
        "prompt_tokens": prompt_tokens,
        "cache_hit_tokens": cache_hit_tokens,
        "cache_miss_tokens": cache_miss_tokens,
        "completion_tokens": completion_tokens,
        "reasoning_tokens": reasoning_tokens,
        "total_tokens": total_tokens,
        "cache_hit_rate": cache_hit_rate,
        "llm_cost_usd": round(cost_usd, 6),
        "openalex_cost_usd": round(openalex_usd, 6),
        "cost_usd": round(total_cost_usd, 6),
        "cost_cny": round(total_cost_usd * USD_TO_CNY, 4),
    }


def extract_decisions(events: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Highlight autonomous agent decisions & key transitions from events.jsonl."""
    decisions: list[dict[str, Any]] = []
    search_windows: dict[tuple[str, str], int] = {}

    for ev in events:
        if not isinstance(ev, Mapping):
            continue
        ev_type = ev.get("type")
        seq = ev.get("seq")
        ts = ev.get("ts")

        if ev_type == "state":
            phase = str(ev.get("phase") or "")
            if phase == "NEEDS_DISAMBIGUATION":
                decisions.append(
                    {
                        "seq": seq,
                        "ts": ts,
                        "kind": "disambiguation",
                        "title": "触发同名学者消歧暂停",
                        "detail": str(ev.get("message") or "候选不唯一，等待人工确认身份"),
                    }
                )
            elif phase == "BUDGET_EXHAUSTED":
                decisions.append(
                    {
                        "seq": seq,
                        "ts": ts,
                        "kind": "early_stop",
                        "title": "触发预算保护停止",
                        "detail": str(ev.get("message") or "达到预算上限，安全停止"),
                    }
                )
        elif ev_type == "fulltext_allocation":
            decisions.append({"seq": seq, "ts": ts, "kind": ev_type,
                              "title": "补读后累计" if ev.get("round") == "supplement" else "首轮全文获取",
                              "detail": f"已取得 {ev['acquired']} 篇，缓存 {ev['fulltext_cache_hits']} 篇，"
                                        f"新增尝试 {ev['fulltext_download_attempts']} 篇，失败 {ev['fulltext_failures']} 篇，"
                                        f"未尝试 {ev['fulltext_not_attempted']} 篇"})
        elif ev_type == "fulltext_supplement":
            decisions.append({"seq": seq, "ts": ts, "kind": ev_type,
                              "title": "计划补读" if ev.get("paper_ids") else "结束补读",
                              "detail": ev.get("reason") or ""})
        elif ev_type == "work_selection":
            decisions.append({"seq": seq, "ts": ts, "kind": "work_selection",
                              "title": "代表作筛选" if ev.get("method") == "agent" else "按被引量选取代表作",
                              "detail": ev.get("reason") or "在符合年份与署名条件的候选中按被引量排序"})
        elif ev_type == "independence_audit":
            decisions.append(
                {
                    "seq": seq,
                    "ts": ts,
                    "kind": "independence_audit",
                    "title": "独立外部他引去偏分析",
                    "detail": str(ev.get("message") or ""),
                }
            )
        elif ev_type == "critic_review":
            decisions.append(
                {
                    "seq": seq,
                    "ts": ts,
                    "kind": "critic_review",
                    "title": "红蓝对抗审稿人复核",
                    "detail": str(ev.get("message") or ""),
                }
            )
        elif ev_type == "warning":
            code = str(ev.get("code") or "")
            if code == "FULLTEXT_FAILED":
                decisions.append(
                    {
                        "seq": seq,
                        "ts": ts,
                        "kind": "fulltext_fallback",
                        "title": "本次全文获取失败",
                        "detail": f"{ev.get('paper_id') or ''}: {ev.get('message') or ''}".strip(": "),
                    }
                )
            elif code == "WORK_AUTHOR_ROLE_UNKNOWN":
                decisions.append(
                    {
                        "seq": seq,
                        "ts": ts,
                        "kind": "role_filter",
                        "title": "跳过角色未知的超大合作论文",
                        "detail": str(ev.get("message") or ""),
                    }
                )
        elif ev_type == "tool_call":
            tool = str(ev.get("tool") or "")
            req = ev.get("mcp_request") if isinstance(ev.get("mcp_request"), Mapping) else {}
            args = req.get("arguments") if isinstance(req.get("arguments"), Mapping) else {}
            ok = bool(ev.get("ok"))

            if not ok and tool != "write_report":
                continue
            if tool == "verify_scholar_prestige":
                name = str(args.get("name") or args.get("author_id") or "引用作者")
                decisions.append(
                    {
                        "seq": seq,
                        "ts": ts,
                        "kind": "prestige_verification",
                        "title": f"主动核验学者头衔：{name}",
                        "detail": "已查询身份与荣誉信息，具体匹配结果和来源以核验记录为准",
                    }
                )
            elif tool == "analyze_open_source_impact":
                title = str(args.get("paper_title") or "")[:60]
                decisions.append(
                    {
                        "seq": seq,
                        "ts": ts,
                        "kind": "ecosystem_analysis",
                        "title": "补充开源与社区生态分析",
                        "detail": f"检索 {title} 的公开生态线索，具体来源与覆盖见工具记录",
                    }
                )
            elif tool == "search_within_paper":
                pid = str(args.get("paper_id") or "")
                ctx_chars = int(args.get("context_chars", 300))
                key = (pid, str(args.get("query") or "").strip().lower())
                previous = search_windows.get(key)
                summary = ev.get("response_summary") or {}
                search_windows[key] = max(ctx_chars, previous or 0)
                if previous is not None and ctx_chars > previous and summary.get("snippets", 0):
                    decisions.append(
                        {
                            "seq": seq,
                            "ts": ts,
                            "kind": "context_expansion",
                            "title": "自主扩展正文检索语境",
                            "detail": f"对 {pid} 深入检索 “{args.get('query') or ''}”（窗口 {ctx_chars} 字符）",
                        }
                    )
            elif tool == "record_evidence" and args.get("verification") == "metadata_only":
                decisions.append(
                    {
                        "seq": seq,
                        "ts": ts,
                        "kind": "metadata_only",
                        "title": "仅记录元数据，引用用途待核",
                        "detail": f"{args.get('citing_paper_id') or ''} 未核实正文用途",
                    }
                )
            elif tool == "write_report" and not ok:
                code = (ev.get("response_summary") or {}).get("error_code")
                decisions.append(
                    {
                        "seq": seq,
                        "ts": ts,
                        "kind": "matrix_self_check" if code == "INVALID_ARGUMENT" else "report_failed",
                        "title": "报告写入未通过",
                        "detail": str(code or "详见工具错误记录"),
                    }
                )

    return decisions


def _primary_relation(relations: Sequence[Any]) -> str:
    rels = [str(r) for r in (relations or []) if r]
    priority = (
        "positive_evaluation",
        "extension",
        "method_use",
        "data_reuse",
        "limitation",
        "background",
        "unknown",
    )
    for item in priority:
        if item in rels:
            return item
    return rels[0] if rels else "unknown"


def build_citation_graph(
    *,
    request: Mapping[str, Any],
    status: Mapping[str, Any],
    citations: Mapping[str, Any],
    evidence: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Build a structured Scholar -> Works -> Citing Papers/Notable Scholars graph."""
    selected = status.get("selected_scholar") if isinstance(status.get("selected_scholar"), Mapping) else {}
    req_scholar = request.get("scholar") if isinstance(request.get("scholar"), Mapping) else {}
    scholar_name = str(selected.get("name") or req_scholar.get("name") or req_scholar.get("orcid") or "目标学者")
    scholar_id = str(selected.get("author_id") or "scholar:target")

    nodes: list[dict[str, Any]] = [
        {
            "id": "scholar_root",
            "type": "scholar",
            "label": scholar_name,
            "subtitle": ", ".join((selected.get("affiliations") or [])[:1]) or str(req_scholar.get("affiliation") or ""),
            "author_id": scholar_id,
            "h_index": selected.get("h_index"),
            "cited_by_count": selected.get("cited_by_count"),
        }
    ]
    edges: list[dict[str, Any]] = []
    work_node_ids: dict[str, str] = {}

    works = citations.get("works") if isinstance(citations.get("works"), list) else []
    for idx, work in enumerate(works):
        if not isinstance(work, Mapping):
            continue
        pid = str(work.get("target_paper_id") or f"work:{idx}")
        nid = f"work_{idx}"
        work_node_ids[pid] = nid
        nodes.append(
            {
                "id": nid,
                "type": "work",
                "paper_id": pid,
                "label": str(work.get("target_title") or pid),
                "year": work.get("year"),
                "venue": work.get("venue"),
                "citation_count": work.get("citation_count"),
                "returned": work.get("returned", 0),
                "fulltext_checked": work.get("fulltext_checked", 0),
            }
        )
        edges.append(
            {
                "source": "scholar_root",
                "target": nid,
                "relation": "representative_work",
                "label": "代表作",
            }
        )

    # Group evidence by (target_paper_id, citing_paper_id) so one citing paper is one node per work
    groups = PaperGroups()
    grouped: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    for item in evidence:
        if not isinstance(item, Mapping):
            continue
        target_block = item.get("target") if isinstance(item.get("target"), Mapping) else {}
        citing_block = item.get("citing") if isinstance(item.get("citing"), Mapping) else {}
        tid = str(item.get("target_paper_id") or target_block.get("paper_id") or "")
        cid = str(item.get("citing_paper_id") or citing_block.get("paper_id") or item.get("evidence_id") or "")
        cid = groups.key({**citing_block, "paper_id": cid,
                          "title": item.get("citing_title") or citing_block.get("title"),
                          "year": item.get("year") or citing_block.get("year")})
        grouped.setdefault((tid, cid), []).append(item)

    citing_counter = 0
    for (tid, cid), items in grouped.items():
        if tid not in work_node_ids:
            # Ensure even evidence-only sessions render cleanly
            fallback_nid = f"work_extra_{len(work_node_ids)}"
            work_node_ids[tid] = fallback_nid
            first_target = items[0].get("target") if isinstance(items[0].get("target"), Mapping) else {}
            nodes.append(
                {
                    "id": fallback_nid,
                    "type": "work",
                    "paper_id": tid,
                    "label": str(items[0].get("target_title") or first_target.get("title") or tid or "代表作"),
                }
            )
            edges.append(
                {
                    "source": "scholar_root",
                    "target": fallback_nid,
                    "relation": "representative_work",
                    "label": "代表作",
                }
            )

        citing_counter += 1
        cnid = f"citing_{citing_counter}"
        all_rels: list[str] = []
        eids: list[str] = []
        honors: list[str] = []
        notable_name = ""
        notable_role = ""
        notable_h = None
        is_high_impact = False
        best_verification = "metadata_only"
        independence_info: dict[str, Any] | None = None

        first_item = items[0]
        citing_block = first_item.get("citing") if isinstance(first_item.get("citing"), Mapping) else {}
        citing_title = str(first_item.get("citing_title") or citing_block.get("title") or cid)
        year = first_item.get("year") or citing_block.get("year")

        for ev in items:
            if ev.get("evidence_id"):
                eids.append(str(ev["evidence_id"]))
            for r in ev.get("relations") or []:
                if r in POSITIVE_RELATIONS and (ev.get("status") != "verified" or ev.get("verification") != "fulltext"):
                    continue
                if str(r) not in all_rels:
                    all_rels.append(str(r))
            ver = str(ev.get("verification") or "")
            if ver == "fulltext" or (ver == "abstract" and best_verification == "metadata_only"):
                best_verification = ver
            assess = ev.get("author_assessment")
            if isinstance(assess, Mapping):
                if independence_info is None and isinstance(assess.get("independence"), Mapping):
                    independence_info = dict(assess["independence"])
                if ev.get("status") == "needs_review":
                    continue
                if assess.get("is_high_impact_proxy") or assess.get("is_high_impact"):
                    is_high_impact = True
                h_list, _ = _extract_prestige_honors(dict(assess))
                for h in h_list:
                    if h not in honors:
                        honors.append(h)
                authors = assess.get("authors")
                if isinstance(authors, list):
                    owners = [v for v in assess.get("prestige_verifications") or []
                              if isinstance(v, dict) and v.get("name")
                              and _extract_prestige_honors({"prestige_verification": v})[0]]
                    if owners:
                        notable_name = "、".join(v["name"] for v in owners)
                        notable_role = "、".join(str(v.get("role") or "") for v in owners)
                        notable_h = None
                    if not notable_name:
                        notable = _notable_citing_author(authors) or _primary_citing_author(authors)
                        if notable:
                            notable_name = str(notable.get("name") or "")
                            notable_role = str(notable.get("role") or "")
                            notable_h = notable.get("h_index")

        primary_rel = _primary_relation(all_rels)
        is_positive = bool(set(all_rels) & POSITIVE_RELATIONS)
        if honors:
            is_high_impact = True

        nodes.append(
            {
                "id": cnid,
                "type": "citing",
                "paper_id": cid,
                "label": citing_title,
                "year": year,
                "relations": all_rels,
                "primary_relation": primary_rel,
                "is_positive": is_positive,
                "is_high_impact": is_high_impact,
                "verification": best_verification,
                "notable_author": notable_name,
                "notable_role": notable_role,
                "notable_h_index": notable_h,
                "verified_honors": honors,
                "independence": independence_info,
                "evidence_ids": eids,
            }
        )
        edges.append(
            {
                "source": work_node_ids[tid],
                "target": cnid,
                "relation": primary_rel,
                "relations": all_rels,
                "evidence_ids": eids,
                "is_positive": is_positive,
            }
        )

    return {
        "nodes": nodes,
        "edges": edges,
        "stats": {
            "works": len(work_node_ids),
            "citing_nodes": citing_counter,
            "positive_nodes": sum(1 for n in nodes if n.get("type") == "citing" and n.get("is_positive")),
            "high_impact_nodes": sum(1 for n in nodes if n.get("type") == "citing" and n.get("is_high_impact")),
        },
    }


_YEAR_PREFIX_RE = re.compile(r"\b((?:19|20)\d{2})\b")

_INDUSTRIAL_LABELS_ZH: dict[str, str] = {
    "inference_runtime": "推理加速与运行时部署",
    "deployment_packaging": "服务化与工程封装",
    "workflow_plugin": "工作流与应用插件",
    "edge_or_realtime": "端侧与实时流式应用",
    "fine_tune_or_derivative": "微调与衍生模型生态",
    "live_community_demo": "社区在线交互演示",
}


def _extract_year(value: Any, fallback: int | None = None) -> int | None:
    if isinstance(value, int) and 1950 <= value <= 2100:
        return value
    if isinstance(value, str):
        m = _YEAR_PREFIX_RE.search(value)
        if m:
            y = int(m.group(1))
            if 1950 <= y <= 2100:
                return y
    return fallback


def _short_work_title(title: str, max_len: int = 34) -> str:
    clean = (title or "").strip()
    if not clean:
        return "代表作"
    head = re.split(r"[:：]", clean, maxsplit=1)[0].strip()
    if 3 <= len(head) <= max_len:
        return head
    return clean[: max_len - 1] + "…" if len(clean) > max_len else clean


def build_impact_timeline(
    *,
    request: Mapping[str, Any],
    status: Mapping[str, Any],
    citations: Mapping[str, Any],
    evidence: Sequence[Mapping[str, Any]],
    ecosystem: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Build a three-track Academic -> Open-Source -> Industrial evolution timeline."""
    selected = status.get("selected_scholar") if isinstance(status.get("selected_scholar"), Mapping) else {}
    req_scholar = request.get("scholar") if isinstance(request.get("scholar"), Mapping) else {}
    scholar_name = str(selected.get("name") or req_scholar.get("name") or req_scholar.get("orcid") or "目标学者")

    works_raw = citations.get("works") if isinstance(citations.get("works"), list) else []
    works_meta: list[dict[str, Any]] = []
    work_by_id: dict[str, dict[str, Any]] = {}
    work_by_title_norm: dict[str, dict[str, Any]] = {}
    events: list[dict[str, Any]] = []

    for idx, work in enumerate(works_raw):
        if not isinstance(work, Mapping):
            continue
        pid = str(work.get("target_paper_id") or f"work:{idx}")
        title = str(work.get("target_title") or pid)
        year = _extract_year(work.get("year"))
        w_meta = {
            "paper_id": pid,
            "title": title,
            "short_title": _short_work_title(title),
            "year": year,
            "venue": work.get("venue"),
            "citation_count": work.get("citation_count"),
        }
        works_meta.append(w_meta)
        work_by_id[pid] = w_meta
        work_by_title_norm[title.strip().lower()] = w_meta
        if year is not None:
            events.append(
                {
                    "id": f"tl_work_{idx}",
                    "track": "academic",
                    "kind": "work_published",
                    "year": year,
                    "date_label": str(year),
                    "work_id": pid,
                    "work_label": w_meta["short_title"],
                    "title": title,
                    "subtitle": " · ".join(
                        bit
                        for bit in (
                            str(work.get("venue") or "").strip(),
                            f"总被引 {int(work.get('citation_count') or 0):,}" if work.get("citation_count") is not None else "",
                        )
                        if bit
                    ),
                    "relation": "work_published",
                    "is_positive": True,
                    "is_high_impact": True,
                    "milestone_priority": 100,
                }
            )

    # 1. Academic citing milestones (deduplicated per target_work + citing_paper)
    groups = PaperGroups()
    grouped: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    for item in evidence:
        if not isinstance(item, Mapping):
            continue
        target_block = item.get("target") if isinstance(item.get("target"), Mapping) else {}
        citing_block = item.get("citing") if isinstance(item.get("citing"), Mapping) else {}
        tid = str(item.get("target_paper_id") or target_block.get("paper_id") or "")
        cid = str(item.get("citing_paper_id") or citing_block.get("paper_id") or item.get("evidence_id") or "")
        cid = groups.key({**citing_block, "paper_id": cid,
                          "title": item.get("citing_title") or citing_block.get("title"),
                          "year": item.get("year") or citing_block.get("year")})
        grouped.setdefault((tid, cid), []).append(item)

    ev_idx = 0
    for (tid, cid), items in grouped.items():
        first = items[0]
        citing_block = first.get("citing") if isinstance(first.get("citing"), Mapping) else {}
        target_block = first.get("target") if isinstance(first.get("target"), Mapping) else {}
        if tid not in work_by_id:
            t_title = str(first.get("target_title") or target_block.get("title") or tid or "代表作")
            w_meta = {
                "paper_id": tid or f"work_extra_{len(works_meta)}",
                "title": t_title,
                "short_title": _short_work_title(t_title),
                "year": _extract_year(target_block.get("year")),
                "venue": target_block.get("venue"),
                "citation_count": None,
            }
            works_meta.append(w_meta)
            work_by_id[tid] = w_meta
            work_by_title_norm[t_title.strip().lower()] = w_meta
        w_meta = work_by_id[tid]

        year = _extract_year(first.get("year") or citing_block.get("year"), fallback=w_meta.get("year"))
        if year is None:
            continue

        all_rels: list[str] = []
        eids: list[str] = []
        honors: list[str] = []
        notable_name = ""
        notable_role = ""
        notable_h = None
        is_high_impact = False
        best_verification = "metadata_only"
        independence_info: dict[str, Any] | None = None
        claim_text = ""

        for ev in items:
            if ev.get("evidence_id"):
                eids.append(str(ev["evidence_id"]))
            if not claim_text:
                claim_text = str(ev.get("claim_zh") or ev.get("claim") or "").strip()
            for r in ev.get("relations") or []:
                if r in POSITIVE_RELATIONS and (ev.get("status") != "verified" or ev.get("verification") != "fulltext"):
                    continue
                if str(r) not in all_rels:
                    all_rels.append(str(r))
            ver = str(ev.get("verification") or "")
            if ver == "fulltext" or (ver == "abstract" and best_verification == "metadata_only"):
                best_verification = ver
            assess = ev.get("author_assessment")
            if isinstance(assess, Mapping):
                if independence_info is None and isinstance(assess.get("independence"), Mapping):
                    independence_info = dict(assess["independence"])
                if ev.get("status") == "needs_review":
                    continue
                if assess.get("is_high_impact_proxy") or assess.get("is_high_impact"):
                    is_high_impact = True
                h_list, _ = _extract_prestige_honors(dict(assess))
                for h in h_list:
                    if h not in honors:
                        honors.append(h)
                authors = assess.get("authors")
                if isinstance(authors, list):
                    owners = [v for v in assess.get("prestige_verifications") or []
                              if isinstance(v, dict) and v.get("name")
                              and _extract_prestige_honors({"prestige_verification": v})[0]]
                    if owners:
                        notable_name = "、".join(v["name"] for v in owners)
                        notable_role = "、".join(str(v.get("role") or "") for v in owners)
                        notable_h = None
                    if not notable_name:
                        notable = _notable_citing_author(authors) or _primary_citing_author(authors)
                        if notable:
                            notable_name = str(notable.get("name") or "")
                            notable_role = str(notable.get("role") or "")
                            notable_h = notable.get("h_index")

        primary_rel = _primary_relation(all_rels)
        is_positive = bool(set(all_rels) & POSITIVE_RELATIONS)
        if honors:
            is_high_impact = True

        citing_title = str(first.get("citing_title") or citing_block.get("title") or cid)
        venue = str(citing_block.get("venue") or first.get("venue") or "").strip()
        priority = (
            (50 if is_positive else 15)
            + (25 if honors else (12 if is_high_impact else 0))
            + (10 if best_verification == "fulltext" else 0)
        )
        ev_idx += 1
        events.append(
            {
                "id": f"tl_cit_{ev_idx}",
                "track": "academic",
                "kind": "citation",
                "year": year,
                "date_label": str(year),
                "work_id": w_meta["paper_id"],
                "work_label": w_meta["short_title"],
                "title": citing_title,
                "subtitle": " · ".join(
                    bit
                    for bit in (
                        venue,
                        notable_name,
                        honors[0] if honors else (f"h={notable_h}" if notable_h is not None else ""),
                    )
                    if bit
                ),
                "claim": claim_text,
                "relation": primary_rel,
                "relations": all_rels,
                "verification": best_verification,
                "is_positive": is_positive,
                "is_high_impact": is_high_impact,
                "notable_author": notable_name,
                "notable_role": notable_role,
                "verified_honors": honors,
                "evidence_ids": eids,
                "milestone_priority": priority,
            }
        )

    # 2. Open-Source & Industrial milestones from ecosystem records
    eco_idx = 0
    seen_eco_urls: set[str] = set()
    latest_academic_year = max((e["year"] for e in events if isinstance(e.get("year"), int)), default=None)

    for eco in ecosystem:
        if not isinstance(eco, Mapping):
            continue
        eco_pid = str(eco.get("paper_id") or "")
        eco_title = str(eco.get("paper_title") or eco.get("method_name") or "")
        matched_work = (
            work_by_id.get(eco_pid)
            or work_by_title_norm.get(eco_title.strip().lower())
            or (works_meta[0] if works_meta else None)
        )
        w_id = matched_work["paper_id"] if matched_work else (eco_pid or "work:eco")
        w_label = matched_work["short_title"] if matched_work else _short_work_title(eco_title or "代表作")
        w_year = matched_work.get("year") if matched_work else None
        fallback_year = w_year or latest_academic_year or 2025

        gh = eco.get("github") if isinstance(eco.get("github"), Mapping) else {}
        primary_repo = gh.get("primary_repo") if isinstance(gh.get("primary_repo"), Mapping) else None
        downstream_repos = gh.get("related_repos") or gh.get("downstream_repos") or []

        repo_years: dict[str, int] = {}
        repo_list: list[tuple[Mapping[str, Any], bool]] = []
        if primary_repo and primary_repo.get("full_name"):
            repo_list.append((primary_repo, True))
        for r in downstream_repos[:5]:
            if isinstance(r, Mapping) and r.get("full_name"):
                if primary_repo and r.get("full_name") == primary_repo.get("full_name"):
                    continue
                repo_list.append((r, False))

        for repo, is_primary in repo_list:
            url = str(repo.get("html_url") or "")
            if url and url in seen_eco_urls:
                continue
            if url:
                seen_eco_urls.add(url)
            raw_date = repo.get("created_at") or repo.get("updated_at")
            y = _extract_year(raw_date, fallback=fallback_year)
            if y is None:
                continue
            if w_year and y < w_year:
                y = w_year
            if url:
                repo_years[url] = y
            stars = int(repo.get("stars") or 0)
            forks = int(repo.get("forks") or 0)
            eco_idx += 1
            events.append(
                {
                    "id": f"tl_gh_{eco_idx}",
                    "track": "opensource",
                    "kind": "github_primary" if is_primary else "github_downstream",
                    "year": y,
                    "date_label": str(raw_date)[:7] if isinstance(raw_date, str) and len(raw_date) >= 7 else str(y),
                    "work_id": w_id,
                    "work_label": w_label,
                    "title": str(repo.get("full_name")),
                    "subtitle": f"★ {stars:,} · Forks {forks:,}" + (f" · {repo.get('language')}" if repo.get("language") else ""),
                    "description": str(repo.get("description") or "").strip(),
                    "url": url,
                    "metric_value": stars,
                    "is_positive": True,
                    "is_high_impact": is_primary or stars >= 500,
                    "milestone_priority": 80 if is_primary else min(70, 25 + stars // 200),
                }
            )

        hf = eco.get("huggingface") if isinstance(eco.get("huggingface"), Mapping) else {}
        hf_items: list[tuple[Mapping[str, Any], str]] = []
        for m in (hf.get("models") or [])[:3]:
            if isinstance(m, Mapping):
                hf_items.append((m, "Model"))
        for d in (hf.get("datasets") or [])[:2]:
            if isinstance(d, Mapping):
                hf_items.append((d, "Dataset"))
        for sp in (hf.get("spaces") or [])[:2]:
            if isinstance(sp, Mapping):
                hf_items.append((sp, "Space"))
        for item, asset_kind in hf_items:
            url = str(item.get("url") or "")
            if url and url in seen_eco_urls:
                continue
            if url:
                seen_eco_urls.add(url)
            raw_date = item.get("last_modified") or item.get("created_at")
            y = _extract_year(raw_date, fallback=latest_academic_year or fallback_year)
            if y is None:
                continue
            if w_year and y < w_year:
                y = w_year
            dls = int(item.get("downloads") or 0)
            likes = int(item.get("likes") or 0)
            eco_idx += 1
            events.append(
                {
                    "id": f"tl_hf_{eco_idx}",
                    "track": "opensource",
                    "kind": "hf_asset",
                    "year": y,
                    "date_label": str(raw_date)[:7] if isinstance(raw_date, str) and len(raw_date) >= 7 else str(y),
                    "work_id": w_id,
                    "work_label": w_label,
                    "title": str(item.get("id") or "HuggingFace Asset"),
                    "subtitle": f"HF {asset_kind} · ↓ {dls:,} · ♥ {likes:,}",
                    "url": url,
                    "metric_value": dls or likes,
                    "is_positive": True,
                    "is_high_impact": dls >= 1000 or likes >= 50,
                    "milestone_priority": 45,
                }
            )

        hn_list = eco.get("community_discussions") if isinstance(eco.get("community_discussions"), list) else []
        for h in hn_list[:3]:
            if not isinstance(h, Mapping):
                continue
            url = str(h.get("hn_url") or h.get("url") or "")
            if url and url in seen_eco_urls:
                continue
            if url:
                seen_eco_urls.add(url)
            raw_date = h.get("created_at")
            y = _extract_year(raw_date, fallback=fallback_year)
            if y is None:
                continue
            pts = int(h.get("points") or 0)
            cmts = int(h.get("num_comments") or 0)
            eco_idx += 1
            events.append(
                {
                    "id": f"tl_hn_{eco_idx}",
                    "track": "opensource",
                    "kind": "hn_discussion",
                    "year": y,
                    "date_label": str(raw_date)[:7] if isinstance(raw_date, str) and len(raw_date) >= 7 else str(y),
                    "work_id": w_id,
                    "work_label": w_label,
                    "title": str(h.get("title") or "Hacker News 社区讨论"),
                    "subtitle": f"Hacker News · ▲ {pts} · 💬 {cmts}",
                    "url": url,
                    "metric_value": pts,
                    "is_positive": True,
                    "is_high_impact": pts >= 50,
                    "milestone_priority": 40,
                }
            )

        # 3. Industrial / Engineering adoption signals track
        ind_list = eco.get("industrial_adoption_signals") if isinstance(eco.get("industrial_adoption_signals"), list) else []
        for sig in ind_list:
            if not isinstance(sig, Mapping):
                continue
            cat = str(sig.get("category") or "").strip()
            if not cat:
                continue
            ev_urls = [str(u) for u in (sig.get("evidence_urls") or []) if isinstance(u, str) and u.strip()]
            sig_years = [repo_years[u] for u in ev_urls if u in repo_years]
            y = _extract_year(eco.get("retrieved_at")) or (max(sig_years) if sig_years else None)
            if y is None:
                continue
            if w_year and y < w_year:
                y = w_year
            cnt = int(sig.get("count") or len(ev_urls) or 1)
            eco_idx += 1
            events.append(
                {
                    "id": f"tl_ind_{eco_idx}",
                    "track": "industrial",
                    "kind": "industrial_signal",
                    "category": cat,
                    "year": y,
                    "date_label": str(y),
                    "work_id": w_id,
                    "work_label": w_label,
                    "title": _INDUSTRIAL_LABELS_ZH.get(cat, cat),
                    "subtitle": f"{cnt} 项关键词或演示线索，尚未核实产业应用",
                    "evidence_urls": ev_urls[:4],
                    "url": ev_urls[0] if ev_urls else "",
                    "is_positive": False,
                    "is_high_impact": False,
                    "milestone_priority": 65,
                }
            )

    # Sort chronologically then by track order and milestone importance
    track_order = {"academic": 0, "opensource": 1, "industrial": 2}
    events.sort(
        key=lambda e: (
            int(e.get("year") or 9999),
            track_order.get(str(e.get("track")), 9),
            -int(e.get("milestone_priority") or 0),
            str(e.get("title") or ""),
        )
    )

    years = sorted({int(e["year"]) for e in events if isinstance(e.get("year"), int)})
    year_buckets: list[dict[str, Any]] = []
    for y in years:
        y_evs = [e for e in events if e.get("year") == y]
        year_buckets.append(
            {
                "year": y,
                "work_published": sum(1 for e in y_evs if e.get("kind") == "work_published"),
                "academic_positive": sum(1 for e in y_evs if e.get("kind") == "citation" and e.get("is_positive")),
                "academic_other": sum(1 for e in y_evs if e.get("kind") == "citation" and not e.get("is_positive")),
                "opensource": sum(1 for e in y_evs if e.get("track") == "opensource"),
                "industrial": sum(1 for e in y_evs if e.get("track") == "industrial"),
                "total": len(y_evs),
            }
        )

    has_academic = any(e.get("kind") == "citation" for e in events)
    has_os = any(e.get("track") == "opensource" for e in events)
    has_ind = any(e.get("track") == "industrial" for e in events)
    if has_academic and has_os and has_ind:
        stage_zh = "学术、开源与工程线索"
    elif has_academic and has_os:
        stage_zh = "学术 → 开源社区 跨界扩散"
    elif has_os and has_ind:
        stage_zh = "开源与工程线索"
    elif has_academic:
        stage_zh = "学术同行持续引用演化"
    else:
        stage_zh = "代表作初始发表期"

    return {
        "scholar_name": scholar_name,
        "works": works_meta,
        "years": years,
        "year_min": years[0] if years else None,
        "year_max": years[-1] if years else None,
        "year_buckets": year_buckets,
        "events": events,
        "summary": {
            "total_events": len(events),
            "span_years": (years[-1] - years[0] + 1) if len(years) >= 2 else len(years),
            "academic_milestones": sum(1 for e in events if e.get("kind") == "citation"),
            "positive_milestones": sum(1 for e in events if e.get("kind") == "citation" and e.get("is_positive")),
            "opensource_milestones": sum(1 for e in events if e.get("track") == "opensource"),
            "industrial_signals": sum(1 for e in events if e.get("track") == "industrial"),
            "diffusion_stage_zh": stage_zh,
        },
    }


class SessionRunner:
    """Tracks asynchronous Orchestrator tasks launched from the Web UI."""

    def __init__(self, settings_store: SettingsStore) -> None:
        self.settings_store = settings_store
        self._tasks: dict[str, asyncio.Task[Any]] = {}

    def is_running(self, session_id: str) -> bool:
        task = self._tasks.get(session_id)
        return bool(task is not None and not task.done())

    def start_run(
        self,
        session_id: str,
        *,
        model_id: str | None = None,
        reasoning_effort: str | None = None,
        override_effort: bool = False,
    ) -> None:
        if self.is_running(session_id):
            return

        async def _worker() -> None:
            task_cfgs = self.settings_store.resolve_task_configs(
                model_id=model_id,
                reasoning_effort=reasoning_effort,
                override_effort=override_effort,
            )
            research_cfg = task_cfgs["research"]
            report_cfg = task_cfgs["report"]
            critic_cfg = task_cfgs["critic"]
            phase_llm_configs = {}
            if report_cfg.llm.model_dump() != research_cfg.llm.model_dump():
                phase_llm_configs[Phase.WRITING_REPORT] = report_cfg.llm
            extra_llm_configs = {}
            if critic_cfg.llm.model_dump() != research_cfg.llm.model_dump():
                extra_llm_configs["critic"] = critic_cfg.llm
            orchestrator = Orchestrator(
                research_cfg,
                phase_llm_configs=phase_llm_configs,
                extra_llm_configs=extra_llm_configs,
            )
            try:
                await orchestrator.run(session_id)
            except asyncio.CancelledError:
                try:
                    await orchestrator.cancel(session_id)
                except CiteAgentError:
                    pass
                raise
            except Exception:  # noqa: BLE001 - Orchestrator already writes FAILED status
                pass

        task = asyncio.create_task(_worker(), name=f"citetrace:{session_id}")
        self._tasks[session_id] = task

        def _cleanup(_t: asyncio.Task[Any]) -> None:
            if self._tasks.get(session_id) is _t:
                self._tasks.pop(session_id, None)

        task.add_done_callback(_cleanup)

    async def disambiguate_and_resume(
        self,
        session_id: str,
        author_id: str,
        *,
        model_id: str | None = None,
        reasoning_effort: str | None = None,
        override_effort: bool = False,
    ) -> dict[str, Any]:
        cfg = self.settings_store.resolve_app_config(
            model_id=model_id,
            reasoning_effort=reasoning_effort,
            override_effort=override_effort,
        )
        orchestrator = Orchestrator(cfg)
        status = await orchestrator.disambiguate(session_id, author_id)
        self.start_run(
            session_id,
            model_id=model_id,
            reasoning_effort=reasoning_effort,
            override_effort=override_effort,
        )
        return status.model_dump(mode="json")

    async def cancel(self, session_id: str) -> dict[str, Any]:
        task = self._tasks.get(session_id)
        if task is not None and not task.done():
            task.cancel()
            try:
                await asyncio.wait_for(asyncio.shield(task), timeout=2.0)
            except (asyncio.CancelledError, asyncio.TimeoutError, Exception):
                pass
        cfg = self.settings_store.load_app_config()
        orchestrator = Orchestrator(cfg)
        status = await orchestrator.cancel(session_id)
        return status.model_dump(mode="json")

    async def shutdown(self) -> None:
        for task in list(self._tasks.values()):
            if not task.done():
                task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks.values(), return_exceptions=True)
        self._tasks.clear()


RADAR_AXES: tuple[dict[str, str], ...] = (
    {"key": "positive_strength", "label": "实质正向强度", "desc": "实质正向引用占比与独立论文数"},
    {"key": "method_depth", "label": "方法扩展深度", "desc": "方法采用与核心模块扩展占比"},
    {"key": "peer_prestige", "label": "高影响作者参与", "desc": "有核实头衔或高指标作者参与的引用占比，不代表个人评价"},
    {"key": "fulltext_rigor", "label": "全文核查严谨度", "desc": "正文全文核查率与逐字短引覆盖"},
    {"key": "ecosystem_impact", "label": "开源生态转化", "desc": "GitHub / HuggingFace / 工程线索"},
)


def build_scholar_comparison(sessions: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Compute 5-axis normalized radar scores, relation breakdown, and shared citing papers."""
    entries: list[dict[str, Any]] = []
    # key -> {"title": ..., "year": ..., "venue": ..., "paper_id": ..., "by_session": [...]}
    citing_index: dict[str, dict[str, Any]] = {}

    for sess in sessions:
        sid = str(sess.get("session_id") or "")
        summary = sess.get("summary") if isinstance(sess.get("summary"), Mapping) else {}
        req = sess.get("request") if isinstance(sess.get("request"), Mapping) else {}
        status = sess.get("status") if isinstance(sess.get("status"), Mapping) else {}
        citations = sess.get("citations") if isinstance(sess.get("citations"), Mapping) else {}
        evidence = sess.get("evidence") if isinstance(sess.get("evidence"), list) else []
        ecosystem = sess.get("ecosystem") if isinstance(sess.get("ecosystem"), list) else []

        selected = status.get("selected_scholar") if isinstance(status.get("selected_scholar"), Mapping) else {}
        req_scholar = req.get("scholar") if isinstance(req.get("scholar"), Mapping) else {}
        scholar_name = str(
            selected.get("name")
            or summary.get("scholar_name")
            or req_scholar.get("name")
            or summary.get("title")
            or sid
        )
        affiliation = ", ".join((selected.get("affiliations") or [])[:1]) or str(
            req_scholar.get("affiliation") or ""
        )

        works = citations.get("works") if isinstance(citations.get("works"), list) else []
        total_work_citations = sum(int(w.get("citation_count") or 0) for w in works if isinstance(w, Mapping))

        rel_counts: dict[str, int] = {
            "positive_evaluation": 0,
            "extension": 0,
            "method_use": 0,
            "data_reuse": 0,
            "limitation": 0,
            "background": 0,
            "unknown": 0,
        }
        unique_all: set[str] = set()
        unique_pos: set[str] = set()
        unique_method_ext: set[str] = set()
        groups = PaperGroups()
        unique_high_impact: set[str] = set()
        unique_ind_ext: set[str] = set()
        ind_audited = 0
        fulltext_cnt = 0
        quote_cnt = 0
        honors_set: set[str] = set()
        critic_downgraded = 0

        for ev in evidence:
            if not isinstance(ev, Mapping):
                continue
            citing = ev.get("citing") if isinstance(ev.get("citing"), Mapping) else {}
            cid = str(ev.get("citing_paper_id") or citing.get("paper_id") or "").strip().lower()
            ctitle = str(ev.get("citing_title") or citing.get("title") or cid or "").strip()
            cyear = ev.get("year") or citing.get("year")
            cvenue = str(citing.get("venue") or ev.get("venue") or "").strip()
            dedup_key = cid or re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", ctitle.lower())
            if not dedup_key:
                dedup_key = str(ev.get("evidence_id") or "")

            dedup_key = groups.key({"paper_id": dedup_key, "title": ctitle, "year": cyear})
            unique_all.add(dedup_key)
            rels = [str(r) for r in (ev.get("relations") or []) if r]
            prim_rel = _primary_relation(rels)
            if prim_rel in rel_counts:
                rel_counts[prim_rel] += 1

            is_pos = (bool(set(rels) & POSITIVE_RELATIONS) and ev.get("status") == "verified"
                      and ev.get("verification") == "fulltext")
            if is_pos:
                unique_pos.add(dedup_key)
            if is_pos and set(rels) & {"method_use", "extension"}:
                unique_method_ext.add(dedup_key)
            if str(ev.get("verification") or "") == "fulltext":
                fulltext_cnt += 1
            if str(ev.get("quote") or "").strip():
                quote_cnt += 1
            if isinstance(ev.get("critic_review"), Mapping) and ev["critic_review"].get("verdict") == "downgrade":
                critic_downgraded += 1

            assess = ev.get("author_assessment") if isinstance(ev.get("author_assessment"), Mapping) else {}
            if is_pos and (assess.get("is_high_impact_proxy") or assess.get("is_high_impact")):
                unique_high_impact.add(dedup_key)
            h_list, _ = _extract_prestige_honors(dict(assess))
            for h in h_list if is_pos else []:
                honors_set.add(h)
                unique_high_impact.add(dedup_key)
            ind = assess.get("independence") if isinstance(assess.get("independence"), Mapping) else None
            if ind and ind.get("category") not in (None, "unknown"):
                ind_audited += 1
                if ind.get("category") == "independent_external":
                    unique_ind_ext.add(dedup_key)

            # Index for cross-scholar shared citing papers
            if dedup_key and ctitle:
                bucket = citing_index.setdefault(
                    dedup_key,
                    {
                        "paper_id": cid or dedup_key,
                        "title": ctitle,
                        "year": cyear,
                        "venue": cvenue,
                        "matches": {},
                    },
                )
                if sid not in bucket["matches"]:
                    bucket["matches"][sid] = {
                        "session_id": sid,
                        "scholar_name": scholar_name,
                        "relation": prim_rel,
                        "evidence_id": str(ev.get("evidence_id") or ""),
                    }

        ev_total = len(evidence)
        u_total = len(unique_all)
        pos_rate = (len(unique_pos) / u_total) if u_total else 0.0
        method_ext_rate = (len(unique_method_ext) / u_total) if u_total else 0.0
        hi_rate = (len(unique_high_impact) / u_total) if u_total else 0.0
        ft_rate = (fulltext_cnt / ev_total) if ev_total else 0.0
        q_rate = (quote_cnt / ev_total) if ev_total else 0.0
        ind_rate = (len(unique_ind_ext) / u_total) if (u_total and ind_audited > 0) else None

        gh_stars = 0
        hf_downloads = 0
        hf_available = False
        hn_count = 0
        ind_signals = 0
        for eco in ecosystem:
            if not isinstance(eco, Mapping):
                continue
            gh = eco.get("github") if isinstance(eco.get("github"), Mapping) else {}
            hf = eco.get("huggingface") if isinstance(eco.get("huggingface"), Mapping) else {}
            hn = eco.get("community_discussions") if isinstance(eco.get("community_discussions"), list) else []
            ind_list = eco.get("industrial_adoption_signals") if isinstance(eco.get("industrial_adoption_signals"), list) else []
            gh_stars += int(gh.get("total_stars") or ((gh.get("primary_repo") or {}).get("stars") if isinstance(gh.get("primary_repo"), Mapping) else 0) or 0)
            if hf.get("total_model_downloads") is not None and not any(
                    "HuggingFace models lookup failed" in w for w in eco.get("warnings") or []):
                hf_available = True
                hf_downloads += int(hf["total_model_downloads"])
            hn_count += len(hn)
            ind_signals += len(ind_list)

        scores = {
            "positive_strength": min(100, round(pos_rate * 68 + min(32, len(unique_pos) * 5.5))),
            "method_depth": min(100, round(method_ext_rate * 72 + min(28, len(unique_method_ext) * 5.5))),
            "peer_prestige": min(100, round(hi_rate * 62 + min(38, len(honors_set) * 16 + len(unique_high_impact) * 3))),
            "fulltext_rigor": min(100, round(ft_rate * 82 + q_rate * 18)),
            "ecosystem_impact": min(
                100,
                round(
                    min(45, math.log10(gh_stars + 1) * 10.5)
                    + min(30, math.log10(hf_downloads + 1) * 5.8)
                    + min(25, ind_signals * 7.5 + hn_count * 4.5)
                ),
            ),
        }

        entries.append(
            {
                "session_id": sid,
                "scholar_name": scholar_name,
                "affiliation": affiliation,
                "h_index": selected.get("h_index"),
                "works_count": len(works),
                "total_work_citations": total_work_citations,
                "evidence_count": ev_total,
                "unique_citing_total": u_total,
                "unique_positive": len(unique_pos),
                "positive_rate": round(pos_rate, 4),
                "fulltext_rate": round(ft_rate, 4),
                "high_impact_count": len(unique_high_impact),
                "verified_honors_count": len(honors_set),
                "verified_honors": sorted(honors_set)[:6],
                "independent_external_rate": round(ind_rate, 4) if ind_rate is not None else None,
                "critic_downgraded": critic_downgraded,
                "github_stars": gh_stars,
                "hf_downloads": hf_downloads if hf_available else None,
                "industrial_signals": ind_signals,
                "relations": rel_counts,
                "scores": scores,
                "overall_score": round(sum(scores.values()) / len(scores), 1),
            }
        )

    shared_papers = [
        {
            "paper_id": info["paper_id"],
            "title": info["title"],
            "year": info["year"],
            "venue": info["venue"],
            "scholars": list(info["matches"].values()),
        }
        for info in citing_index.values()
        if len(info["matches"]) >= 2
    ]
    shared_papers.sort(key=lambda item: (-len(item["scholars"]), -(item.get("year") or 0), item["title"]))

    return {
        "axes": list(RADAR_AXES),
        "scholars": entries,
        "shared_citing_papers": shared_papers[:20],
    }


__all__ = [
    "PHASE_LABELS_ZH",
    "RADAR_AXES",
    "SessionRunner",
    "build_citation_graph",
    "build_impact_timeline",
    "build_scholar_comparison",
    "compute_session_usage",
    "extract_decisions",
    "lookup_model_pricing",
]
