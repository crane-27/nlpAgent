"""Run 7-class citation intent classification ablation & generic-agent comparison
on the frozen F5-TTS benchmark (F01-F12).

Arms:
- ``abstract``: abstract-only input (ablation without fulltext access)
- ``fulltext``: fulltext MCP search + citeAgent 7-class restraint-guided prompt
- ``generic``:  fulltext MCP search + generic assistant prompt without 7-class restraint rules

Usage:
    conda run -n nlp python -m eval.f5tts_grounding_v1.run_intent_eval --output runs/f5tts_intent_v1 --parallel 4
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
import time
from pathlib import Path
from typing import Any

from src.config import load_config
from src.core.budget import BudgetTracker
from src.core.llm import LLMClient
from src.core.models import Budget
from src.core.session import SessionStore
from src.core.tool_loop import ToolLoop
from src.eval_metrics import ALL_RELATIONS, score_intent_predictions
from src.utils import parse_json_object
from src.utils.mcp_client import MCPClient

from .run_ablation import BENCHMARK, SEARCH, read_rows, seed_fulltext, write_json

INTENT_GOLD_PATH = BENCHMARK / "intent_ground_truth.jsonl"

CITEAGENT_INTENT_PROMPT = """你正在执行学术论文引用意图（7类关系）多标签分类。请严格依据给定材料判断引用论文对目标论文 F5-TTS 的引用关系。
若有 search_within_paper 工具，必须先使用引用论文的 paper_id 检索英文关键词（如 "F5-TTS"、"backbone"、"baseline"、"limitation"）核查正文语境；若片段简略请调大 context_chars 扩读。

允许的 7 个关系标签（严格保留英文原样）：
- method_use：采用目标论文的方法/模型/骨干/流程/算法（含微调或直接用作骨干）
- extension：在目标工作基础上扩展、改进、加速或迁移到新场景
- positive_evaluation：正文对目标方法给出了明确的正面评价、认可或性能相当/优异说明
- data_reuse：仅复用目标论文的数据集或评测集，未采用原方法
- background：仅在相关工作提及或仅作外部对比基线（未采用其方法、无显性正面评价）
- limitation：明确指出局限、不足、负面对比或泛化限制
- unknown：仅凭现有材料无法确认引用关系

克制约束：
1. 仅作对比基线且无显性正面评价时标 ["background"]，不得拔高为 positive_evaluation 或 method_use；
2. 禁止同时输出 positive_evaluation 和 limitation；unknown 只能单独使用；
3. 仅凭摘要无法确认正文具体用途时，应诚实输出 ["unknown"]。

请只输出一个严格 JSON 对象（不要 Markdown 代码块）：
{"relations": ["..."], "quote": "原文短引或空字符串", "page": null, "reason_zh": "一句中文理由"}"""

GENERIC_INTENT_PROMPT = """你是通用研究助理。请判断引用论文对目标论文 F5-TTS 的引用关系，可用工具搜索论文正文。
请从以下标签中选择一个或多个：method_use, extension, positive_evaluation, data_reuse, background, limitation, unknown。
只输出严格 JSON：
{"relations": ["..."], "quote": "原文短引", "page": null, "reason_zh": "一句中文理由"}"""


def parse_intent_response(raw_text: str) -> dict[str, Any]:
    try:
        parsed = parse_json_object(raw_text)
    except (TypeError, ValueError):
        return {"relations": [], "quote": "", "page": None, "reason_zh": "", "parse_error": True}
    raw_rels = parsed.get("relations")
    if isinstance(raw_rels, str):
        raw_rels = [raw_rels]
    rels = [
        str(item).strip().lower()
        for item in (raw_rels or [])
        if str(item).strip()
    ]
    return {
        "relations": list(dict.fromkeys(rels)),
        "quote": str(parsed.get("quote") or ""),
        "page": parsed.get("page"),
        "reason_zh": str(parsed.get("reason_zh") or ""),
        "parse_error": False,
    }


def format_intent_markdown(metrics_by_arm: dict[str, dict[str, Any]]) -> str:
    arms = list(metrics_by_arm.keys())
    header = "| 指标 | " + " | ".join(arms) + " |"
    sep = "| --- | " + " | ".join("---:" for _ in arms) + " |"

    def _row(label: str, fn) -> str:
        return "| " + label + " | " + " | ".join(str(fn(metrics_by_arm[a])) for a in arms) + " |"

    lines = [
        "# 陈谐 F5-TTS 7类引用意图分类消融与对照结果",
        "",
        header,
        sep,
        _row("样本数", lambda m: m["samples"]),
        _row("Exact Match 准确率", lambda m: f"{m['exact_match_accuracy']:.1%}"),
        _row("平均 Jaccard", lambda m: f"{m['mean_jaccard']:.3f}"),
        _row("Micro-F1", lambda m: f"{m['micro']['f1']:.3f}"),
        _row("Macro-F1（出现类别）", lambda m: f"{m['macro_present']['f1']:.3f}"),
        _row("正向 vs 非正向 Binary F1", lambda m: f"{m['positive_binary']['f1']:.3f}"),
        _row("背景误拔高为正面数（越低越好）", lambda m: m["restraint"]["background_inflated_to_positive"]),
        _row("矛盾关系输出数（越低越好）", lambda m: m["restraint"]["contradictory_predictions"]),
        _row("总 Token 消耗", lambda m: m.get("llm_tokens", 0)),
        _row("文内搜索调用数", lambda m: m.get("tool_calls", 0)),
        "",
    ]
    return "\n".join(lines)


async def _run_one(
    *,
    arm: str,
    sample: dict[str, Any],
    output: Path,
    config,
    mcp: MCPClient | None,
    sem: asyncio.Semaphore,
) -> dict[str, Any]:
    sample_id = sample["sample_id"]
    async with sem:
        store = SessionStore.create(output / "sessions", f"ses_int{arm[:3]}{sample_id}")
        budget = BudgetTracker(Budget(max_llm_calls=12, max_tool_calls=16, max_llm_tokens=120_000))
        llm = LLMClient(config.llm, budget=budget, session_id=store.session_id)
        system_prompt = GENERIC_INTENT_PROMPT if arm == "generic" else CITEAGENT_INTENT_PROMPT
        allowed = {SEARCH} if arm in {"fulltext", "generic"} else set()
        user_prompt = (
            f"目标论文：{sample['target']['title']} ({sample['target']['paper_id']})\n"
            f"引用论文：{sample['citing']['title']} ({sample['citing']['paper_id']})\n"
            f"引用论文摘要：\n{sample['citing'].get('abstract') or '（无摘要）'}\n\n"
            "请判断该引用论文对 F5-TTS 的引用关系并按约定输出严格 JSON。"
        )
        t0 = time.perf_counter()
        loop = ToolLoop(llm=llm, mcp=mcp, store=store, budget=budget, config=config)
        result = await loop.run(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            allowed_tools=allowed,
        )
        elapsed = round(time.perf_counter() - t0, 2)
        parsed = parse_intent_response(result.final_text)
        record = {
            "arm": arm,
            "sample_id": sample_id,
            "relations": parsed["relations"],
            "quote": parsed["quote"],
            "page": parsed["page"],
            "reason_zh": parsed["reason_zh"],
            "parse_error": parsed["parse_error"],
            "raw": result.final_text,
            "llm_calls": budget.llm_calls,
            "llm_tokens": budget.llm_tokens,
            "tool_calls": budget.tool_calls,
            "duration_s": elapsed,
        }
        write_json(output / f"intent_{arm}_{sample_id}.json", record)
        return record


async def run_intent_eval(
    *,
    data: Path,
    output: Path,
    arms: list[str],
    parallel: int = 4,
    config_path: str | None = None,
) -> dict[str, dict[str, Any]]:
    output.mkdir(parents=True, exist_ok=True)
    config = load_config(config_path)
    samples = read_rows(data / "abstract_inputs.jsonl")
    gold_rows = read_rows(INTENT_GOLD_PATH)

    cache_dir = output / "cache"
    await seed_fulltext(data, cache_dir, samples, BENCHMARK)

    mcp: MCPClient | None = None
    if any(arm in {"fulltext", "generic"} for arm in arms):
        from src.config import MCPConfig

        mcp_cfg = config.mcp or MCPConfig(command=sys.executable, args=["-m", "src.mcp_server"])
        if not mcp_cfg.command:
            mcp_cfg = mcp_cfg.model_copy(update={"command": sys.executable})
        mcp = MCPClient(
            mcp_cfg,
            env_overrides={
                "CITEAGENT_RUNS_DIR": str(output / "sessions"),
                "CITEAGENT_CACHE_DIR": str(cache_dir),
                "CITEAGENT_OFFLINE": "1",
            },
        )
        await mcp.start()

    sem = asyncio.Semaphore(max(1, parallel))
    all_records: list[dict[str, Any]] = []
    try:
        for arm in arms:
            tasks = [
                _run_one(
                    arm=arm,
                    sample=sample,
                    output=output,
                    config=config,
                    mcp=mcp,
                    sem=sem,
                )
                for sample in samples
            ]
            all_records.extend(await asyncio.gather(*tasks))
    finally:
        if mcp is not None:
            await mcp.close()

    metrics_by_arm: dict[str, dict[str, Any]] = {}
    csv_rows: list[dict[str, Any]] = []
    gold_map = {row["sample_id"]: row["relations"] for row in gold_rows}
    for arm in arms:
        arm_recs = [r for r in all_records if r["arm"] == arm]
        metrics = score_intent_predictions(gold_rows, arm_recs)
        metrics["llm_calls"] = sum(r["llm_calls"] for r in arm_recs)
        metrics["llm_tokens"] = sum(r["llm_tokens"] for r in arm_recs)
        metrics["tool_calls"] = sum(r["tool_calls"] for r in arm_recs)
        metrics["duration_s"] = round(sum(r["duration_s"] for r in arm_recs), 2)
        metrics_by_arm[arm] = metrics
        for rec in arm_recs:
            csv_rows.append(
                {
                    "arm": arm,
                    "sample_id": rec["sample_id"],
                    "gold_relations": ";".join(gold_map.get(rec["sample_id"], [])),
                    "pred_relations": ";".join(rec["relations"]),
                    "exact_match": set(gold_map.get(rec["sample_id"], [])) == set(rec["relations"]),
                    "quote": rec["quote"],
                    "page": rec["page"],
                    "reason_zh": rec["reason_zh"],
                    "llm_tokens": rec["llm_tokens"],
                    "tool_calls": rec["tool_calls"],
                }
            )

    with (output / "intent_scores.csv").open("w", newline="", encoding="utf-8-sig") as f:
        if csv_rows:
            writer = csv.DictWriter(f, fieldnames=list(csv_rows[0]))
            writer.writeheader()
            writer.writerows(csv_rows)
    write_json(output / "intent_metrics.json", metrics_by_arm)
    (output / "intent_report.md").write_text(
        format_intent_markdown(metrics_by_arm), encoding="utf-8"
    )
    return metrics_by_arm


def main() -> None:
    parser = argparse.ArgumentParser(description="Run 7-class citation intent eval on F5-TTS benchmark")
    parser.add_argument("--data", type=Path, default=Path("cache/f5tts_grounding_v1"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--arms", nargs="+", default=["abstract", "fulltext", "generic"])
    parser.add_argument("--parallel", type=int, default=4)
    parser.add_argument("--config", default=None)
    args = parser.parse_args()
    metrics = asyncio.run(
        run_intent_eval(
            data=args.data,
            output=args.output,
            arms=args.arms,
            parallel=args.parallel,
            config_path=args.config,
        )
    )
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":  # pragma: no cover
    main()
