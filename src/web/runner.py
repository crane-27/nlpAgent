"""Background session execution, decision extraction, and citation graph builder."""

from __future__ import annotations

import asyncio
from typing import Any, Mapping, Sequence

from ..core.errors import CiteAgentError
from ..core.models import Phase
from ..core.orchestrator import Orchestrator
from ..core.phases import (
    _extract_prestige_honors,
    _notable_citing_author,
    _primary_citing_author,
)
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
    search_counts_by_paper: dict[str, int] = {}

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
        elif ev_type == "warning":
            code = str(ev.get("code") or "")
            if code == "FULLTEXT_FAILED":
                decisions.append(
                    {
                        "seq": seq,
                        "ts": ts,
                        "kind": "fulltext_fallback",
                        "title": "全文受阻记录降级",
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

            if tool == "verify_scholar_prestige":
                name = str(args.get("name") or args.get("author_id") or "引用作者")
                decisions.append(
                    {
                        "seq": seq,
                        "ts": ts,
                        "kind": "prestige_verification",
                        "title": f"主动核验学者头衔：{name}",
                        "detail": "调用 Wikidata / ORCID / Wikipedia 核实诺奖、图灵奖、院士或 Fellow 身份",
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
                        "detail": f"检索 {title} 的 GitHub、HuggingFace 与 Hacker News 影响力",
                    }
                )
            elif tool == "search_within_paper":
                pid = str(args.get("paper_id") or "")
                ctx_chars = int(args.get("context_chars") or 300)
                search_counts_by_paper[pid] = search_counts_by_paper.get(pid, 0) + 1
                if ctx_chars >= 600 or search_counts_by_paper[pid] >= 2:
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
                        "kind": "early_stop",
                        "title": "材料不足及时止损（metadata_only）",
                        "detail": f"{args.get('citing_paper_id') or ''} 缺正文，克制记为 unknown + needs_review",
                    }
                )
            elif tool == "write_report" and not ok:
                decisions.append(
                    {
                        "seq": seq,
                        "ts": ts,
                        "kind": "matrix_self_check",
                        "title": "报告矩阵拦截并触发自修正",
                        "detail": "初稿存在未核查证据越界或引用不规范，已拦截并要求重写",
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
    grouped: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    for item in evidence:
        if not isinstance(item, Mapping):
            continue
        target_block = item.get("target") if isinstance(item.get("target"), Mapping) else {}
        citing_block = item.get("citing") if isinstance(item.get("citing"), Mapping) else {}
        tid = str(item.get("target_paper_id") or target_block.get("paper_id") or "")
        cid = str(item.get("citing_paper_id") or citing_block.get("paper_id") or item.get("evidence_id") or "")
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

        first_item = items[0]
        citing_block = first_item.get("citing") if isinstance(first_item.get("citing"), Mapping) else {}
        citing_title = str(first_item.get("citing_title") or citing_block.get("title") or cid)
        year = first_item.get("year") or citing_block.get("year")

        for ev in items:
            if ev.get("evidence_id"):
                eids.append(str(ev["evidence_id"]))
            for r in ev.get("relations") or []:
                if str(r) not in all_rels:
                    all_rels.append(str(r))
            ver = str(ev.get("verification") or "")
            if ver == "fulltext" or (ver == "abstract" and best_verification == "metadata_only"):
                best_verification = ver
            assess = ev.get("author_assessment")
            if isinstance(assess, Mapping):
                if assess.get("is_high_impact_proxy") or assess.get("is_high_impact"):
                    is_high_impact = True
                h_list, _ = _extract_prestige_honors(dict(assess))
                for h in h_list:
                    if h not in honors:
                        honors.append(h)
                authors = assess.get("authors")
                if isinstance(authors, list):
                    for a in authors:
                        if isinstance(a, Mapping):
                            for h in a.get("verified_honors") or []:
                                hs = str(h).strip()
                                if hs and hs not in honors:
                                    honors.append(hs)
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
            phase_llm_configs = {}
            if report_cfg.llm.model_dump() != research_cfg.llm.model_dump():
                phase_llm_configs[Phase.WRITING_REPORT] = report_cfg.llm
            orchestrator = Orchestrator(
                research_cfg,
                phase_llm_configs=phase_llm_configs,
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


__all__ = [
    "PHASE_LABELS_ZH",
    "SessionRunner",
    "build_citation_graph",
    "compute_session_usage",
    "extract_decisions",
    "lookup_model_pricing",
]
