"""Automated evaluation metrics for citation intent classification, inter-annotator
agreement (Cohen's kappa), and end-to-end session quality auditing.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any, Mapping, Sequence

from .core.models import EvidenceStatus, Relation
from .core.phases import _extract_prestige_honors, _unique_citing_stats
from .mcp_tools.report_rules import POSITIVE_RELATIONS, validate_report
from .verify import verify_session

ALL_RELATIONS: tuple[str, ...] = tuple(r.value for r in Relation)


def _norm_rel_set(values: Sequence[Any] | None) -> set[str]:
    result: set[str] = set()
    for item in values or []:
        val = getattr(item, "value", item)
        text = str(val or "").strip().lower()
        if text:
            result.add(text)
    return result


def score_intent_predictions(
    gold_items: Sequence[Mapping[str, Any]],
    pred_items: Sequence[Mapping[str, Any]],
    *,
    id_key: str = "sample_id",
    gold_key: str = "relations",
    pred_key: str = "relations",
) -> dict[str, Any]:
    """Compute multi-label 7-class citation intent metrics and restraint diagnostics."""
    gold_by_id = {
        str(item[id_key]): _norm_rel_set(item.get(gold_key))
        for item in gold_items
        if isinstance(item, Mapping) and item.get(id_key) is not None
    }
    pred_by_id = {
        str(item[id_key]): _norm_rel_set(item.get(pred_key))
        for item in pred_items
        if isinstance(item, Mapping) and item.get(id_key) is not None
    }
    sample_ids = list(gold_by_id.keys())
    if not sample_ids:
        return {
            "samples": 0,
            "exact_match_accuracy": 0.0,
            "mean_jaccard": 0.0,
            "micro": {"precision": 0.0, "recall": 0.0, "f1": 0.0},
            "macro_present": {"precision": 0.0, "recall": 0.0, "f1": 0.0},
            "positive_binary": {"precision": 0.0, "recall": 0.0, "f1": 0.0},
            "per_class": {},
            "restraint": {
                "background_inflated_to_positive": 0,
                "data_reuse_confused_as_method_use": 0,
                "contradictory_predictions": 0,
                "invalid_relation_predictions": 0,
            },
        }

    exact_matches = 0
    jaccard_sum = 0.0
    tp_c: Counter[str] = Counter()
    fp_c: Counter[str] = Counter()
    fn_c: Counter[str] = Counter()
    support_c: Counter[str] = Counter()

    pos_tp = pos_fp = pos_fn = 0
    bg_inflated = 0
    data_confused = 0
    contradictory = 0
    invalid_rel_preds = 0
    valid_vocab = set(ALL_RELATIONS)

    for sid in sample_ids:
        gold = gold_by_id[sid]
        pred = pred_by_id.get(sid, set())
        if pred - valid_vocab:
            invalid_rel_preds += 1
        if gold == pred:
            exact_matches += 1
        union = gold | pred
        jaccard_sum += (len(gold & pred) / len(union)) if union else 1.0

        for rel in ALL_RELATIONS:
            in_gold = rel in gold
            in_pred = rel in pred
            if in_gold:
                support_c[rel] += 1
            if in_gold and in_pred:
                tp_c[rel] += 1
            elif not in_gold and in_pred:
                fp_c[rel] += 1
            elif in_gold and not in_pred:
                fn_c[rel] += 1

        gold_pos = bool(gold & POSITIVE_RELATIONS)
        pred_pos = bool(pred & POSITIVE_RELATIONS)
        if gold_pos and pred_pos:
            pos_tp += 1
        elif not gold_pos and pred_pos:
            pos_fp += 1
        elif gold_pos and not pred_pos:
            pos_fn += 1

        # Restraint violation diagnostics
        if not gold_pos and gold <= {"background", "data_reuse"} and "positive_evaluation" in pred:
            bg_inflated += 1
        if gold == {"data_reuse"} and "method_use" in pred:
            data_confused += 1
        if ("positive_evaluation" in pred and "limitation" in pred) or (
            "unknown" in pred and len(pred) > 1
        ):
            contradictory += 1

    def _prf(tp: int, fp: int, fn: int) -> dict[str, float]:
        p = tp / (tp + fp) if (tp + fp) else 0.0
        r = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * p * r / (p + r)) if (p + r) else 0.0
        return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4)}

    per_class: dict[str, dict[str, Any]] = {}
    present_classes: list[str] = []
    for rel in ALL_RELATIONS:
        metrics = _prf(tp_c[rel], fp_c[rel], fn_c[rel])
        per_class[rel] = {
            "tp": tp_c[rel],
            "fp": fp_c[rel],
            "fn": fn_c[rel],
            "support": support_c[rel],
            **metrics,
        }
        if support_c[rel] > 0:
            present_classes.append(rel)

    total_tp = sum(tp_c.values())
    total_fp = sum(fp_c.values())
    total_fn = sum(fn_c.values())
    micro = _prf(total_tp, total_fp, total_fn)

    if present_classes:
        macro_present = {
            metric: round(
                sum(per_class[rel][metric] for rel in present_classes)
                / len(present_classes),
                4,
            )
            for metric in ("precision", "recall", "f1")
        }
    else:
        macro_present = {"precision": 0.0, "recall": 0.0, "f1": 0.0}

    return {
        "samples": len(sample_ids),
        "exact_match_accuracy": round(exact_matches / len(sample_ids), 4),
        "mean_jaccard": round(jaccard_sum / len(sample_ids), 4),
        "micro": micro,
        "macro_present": macro_present,
        "positive_binary": _prf(pos_tp, pos_fp, pos_fn),
        "per_class": per_class,
        "restraint": {
            "background_inflated_to_positive": bg_inflated,
            "data_reuse_confused_as_method_use": data_confused,
            "contradictory_predictions": contradictory,
            "invalid_relation_predictions": invalid_rel_preds,
        },
    }


def compute_cohens_kappa(
    labels_a: Sequence[str], labels_b: Sequence[str]
) -> dict[str, Any]:
    """Compute Cohen's kappa and observed agreement between two annotators."""
    if len(labels_a) != len(labels_b):
        raise ValueError("annotator label sequences must have equal length")
    n = len(labels_a)
    if n == 0:
        return {
            "n": 0,
            "observed_agreement": 0.0,
            "expected_agreement": 0.0,
            "kappa": 0.0,
            "disagreements": [],
        }

    norm_a = [str(x).strip() for x in labels_a]
    norm_b = [str(x).strip() for x in labels_b]
    categories = sorted(set(norm_a) | set(norm_b))
    count_a = Counter(norm_a)
    count_b = Counter(norm_b)

    agree = sum(1 for a, b in zip(norm_a, norm_b) if a == b)
    p_o = agree / n
    p_e = sum((count_a[c] / n) * (count_b[c] / n) for c in categories)
    if abs(1.0 - p_e) < 1e-12:
        kappa = 1.0 if abs(p_o - 1.0) < 1e-12 else 0.0
    else:
        kappa = (p_o - p_e) / (1.0 - p_e)

    disagreements = [
        {"index": idx, "annotator_a": a, "annotator_b": b}
        for idx, (a, b) in enumerate(zip(norm_a, norm_b))
        if a != b
    ]
    return {
        "n": n,
        "observed_agreement": round(p_o, 4),
        "expected_agreement": round(p_e, 4),
        "kappa": round(kappa, 4),
        "disagreements": disagreements,
    }


def _safe_rate(num: int, den: int) -> float:
    return round(num / den, 4) if den > 0 else 0.0


def evaluate_session_dir(session_dir: str | Path) -> dict[str, Any]:
    """Run an offline multi-dimensional automatic evaluation on one session directory."""
    root = Path(session_dir)
    verify_result = verify_session(root)

    def _load_json(name: str) -> dict[str, Any]:
        path = root / name
        if not path.exists():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    status = _load_json("status.json")
    citations = _load_json("citations.json")
    evidence_doc = _load_json("evidence.json")
    manifest = _load_json("manifest.json")
    ecosystem_doc = _load_json("ecosystem.json")

    evidence = [
        item for item in (evidence_doc.get("evidence") or []) if isinstance(item, dict)
    ]
    report_path = root / "report.md"
    report_text = report_path.read_text(encoding="utf-8") if report_path.exists() else ""
    report_html_exists = (root / "report.html").exists()

    report_validation = (
        validate_report(report_text, evidence, session_id=root.name)
        if report_text.strip()
        else None
    )

    total_ev = len(evidence)
    verified_ev = sum(
        1 for item in evidence if item.get("status") == EvidenceStatus.VERIFIED.value
    )
    fulltext_ev = [item for item in evidence if item.get("verification") == "fulltext"]
    non_meta_ev = [
        item for item in evidence if item.get("verification") != "metadata_only"
    ]
    quote_present = sum(1 for item in non_meta_ev if str(item.get("quote") or "").strip())
    locator_complete = sum(
        1
        for item in fulltext_ev
        if isinstance(item.get("locator"), dict)
        and (
            item["locator"].get("page") is not None
            or str(item["locator"].get("section") or "").strip()
        )
    )
    hash_bound = sum(
        1
        for item in evidence
        if item.get("source_sha256")
        or (
            isinstance(item.get("source"), dict)
            and any(
                item["source"].get(k)
                for k in ("text_sha256", "abstract_sha256", "record_sha256", "source_sha256")
            )
        )
    )

    contradictory_ev = 0
    positive_without_fulltext = 0
    corresponding_captured = 0
    prestige_verified = 0
    caveat_present = 0
    assessed_ev = 0

    for item in evidence:
        rels = _norm_rel_set(item.get("relations"))
        if ("positive_evaluation" in rels and "limitation" in rels) or (
            "unknown" in rels and len(rels) > 1
        ):
            contradictory_ev += 1
        if "positive_evaluation" in rels and item.get("verification") != "fulltext":
            positive_without_fulltext += 1
        assess = item.get("author_assessment")
        if isinstance(assess, dict) and assess:
            assessed_ev += 1
            if assess.get("coauthor_caveat"):
                caveat_present += 1
            honors, _ = _extract_prestige_honors(assess)
            if honors:
                prestige_verified += 1
            authors = assess.get("authors") or []
            if any(
                isinstance(a, dict)
                and (
                    a.get("role") in {"corresponding", "first_and_corresponding"}
                    or a.get("is_corresponding") is True
                )
                for a in authors
            ):
                corresponding_captured += 1

    dedup = _unique_citing_stats(evidence)
    works = [w for w in (citations.get("works") or []) if isinstance(w, dict)]
    ecosystem_works = [
        w["ecosystem"] for w in works if isinstance(w.get("ecosystem"), dict)
    ]
    if not ecosystem_works and isinstance(ecosystem_doc.get("works"), list):
        ecosystem_works = [w for w in ecosystem_doc["works"] if isinstance(w, dict)]

    budget = status.get("budget") if isinstance(status.get("budget"), dict) else {}

    return {
        "session_id": root.name,
        "phase": status.get("phase"),
        "state": status.get("state"),
        "provider_mode": manifest.get("provider_mode") or status.get("provider_mode"),
        "trajectory_audit": {
            "ok": bool(verify_result.get("ok")),
            "error_count": len(verify_result.get("errors") or []),
            "warning_count": len(verify_result.get("warnings") or []),
        },
        "report_audit": {
            "report_md_exists": report_path.exists(),
            "report_html_exists": report_html_exists,
            "matrix_ok": bool(report_validation.ok) if report_validation else False,
            "cited_evidence_count": (
                len(report_validation.cited_evidence_ids) if report_validation else 0
            ),
            "issue_count": len(report_validation.issues) if report_validation else 0,
            "warning_count": len(report_validation.warnings) if report_validation else 0,
        },
        "grounding_faithfulness": {
            "total_evidence": total_ev,
            "verified_evidence": verified_ev,
            "verified_rate": _safe_rate(verified_ev, total_ev),
            "fulltext_evidence": len(fulltext_ev),
            "fulltext_rate": _safe_rate(len(fulltext_ev), total_ev),
            "quote_present_rate": _safe_rate(quote_present, len(non_meta_ev)),
            "locator_completeness_rate": _safe_rate(locator_complete, len(fulltext_ev)),
            "hash_bound_rate": _safe_rate(hash_bound, total_ev),
        },
        "restraint_and_dedup": {
            "unique_citing_papers_total": dedup["unique_citing_papers_total"],
            "unique_citing_papers_verified": dedup["unique_citing_papers_verified"],
            "unique_citing_papers_positive": dedup["unique_citing_papers_positive"],
            "contradictory_relation_count": contradictory_ev,
            "positive_without_fulltext_count": positive_without_fulltext,
        },
        "prestige_and_roles": {
            "assessed_evidence_count": assessed_ev,
            "corresponding_author_captured_count": corresponding_captured,
            "prestige_verified_count": prestige_verified,
            "coauthor_caveat_coverage_rate": _safe_rate(caveat_present, assessed_ev),
        },
        "ecosystem": {
            "works_analyzed": len(ecosystem_works),
            "github_total_stars": sum(
                int((w.get("github") or {}).get("total_stars") or 0)
                for w in ecosystem_works
            ),
            "hf_total_model_downloads": sum(
                int((w.get("huggingface") or {}).get("total_model_downloads") or 0)
                for w in ecosystem_works
            ),
            "community_discussion_count": sum(
                len(w.get("community_discussions") or []) for w in ecosystem_works
            ),
        },
        "efficiency": {
            "llm_calls": int(budget.get("llm_calls") or 0),
            "llm_tokens": int(budget.get("llm_tokens") or 0),
            "tool_calls": int(budget.get("tool_calls") or 0),
            "elapsed_s": float(budget.get("elapsed_s") or 0.0),
        },
    }


def format_session_scorecard_md(scorecard: Mapping[str, Any]) -> str:
    """Format an automatic session evaluation scorecard as a concise Markdown table."""
    traj = scorecard.get("trajectory_audit") or {}
    rep = scorecard.get("report_audit") or {}
    gf = scorecard.get("grounding_faithfulness") or {}
    rd = scorecard.get("restraint_and_dedup") or {}
    pr = scorecard.get("prestige_and_roles") or {}
    eco = scorecard.get("ecosystem") or {}
    eff = scorecard.get("efficiency") or {}

    lines = [
        f"# 自动评测记分卡 · `{scorecard.get('session_id', '')}`",
        "",
        "| 维度 | 指标 | 数值 |",
        "| --- | --- | ---: |",
        f"| 轨迹与报告合规 | `verify_session` 通过 / 报告矩阵通过 / HTML 已导出 | {traj.get('ok')} / {rep.get('matrix_ok')} / {rep.get('report_html_exists')} |",
        f"| 原文回查忠实度 | 已核实证据 / 全文证据占比 | {gf.get('verified_evidence')}/{gf.get('total_evidence')} ({gf.get('verified_rate', 0):.1%}) · 全文 {gf.get('fulltext_rate', 0):.1%} |",
        f"| 原文锚定完备度 | 短引完整率 / 页码章节定位率 / 哈希绑定率 | {gf.get('quote_present_rate', 0):.1%} / {gf.get('locator_completeness_rate', 0):.1%} / {gf.get('hash_bound_rate', 0):.1%} |",
        f"| 去重与表述克制 | 独立正向支持论文数 / 矛盾关系数 / 无全文正面数 | {rd.get('unique_citing_papers_positive')} / {rd.get('contradictory_relation_count')} / {rd.get('positive_without_fulltext_count')} |",
        f"| 高声望与角色审校 | 含通讯作者证据 / 已核验头衔数 / 共著边界提示覆盖 | {pr.get('corresponding_author_captured_count')} / {pr.get('prestige_verified_count')} / {pr.get('coauthor_caveat_coverage_rate', 0):.1%} |",
        f"| 开源与社区生态 | 分析代表作 / GitHub 总 Stars / HF 总下载 / 社区讨论 | {eco.get('works_analyzed')} / {eco.get('github_total_stars')} / {eco.get('hf_total_model_downloads')} / {eco.get('community_discussion_count')} |",
        f"| 运行成本 | LLM 调用 / 总 Token / 工具调用 / 耗时(s) | {eff.get('llm_calls')} / {eff.get('llm_tokens')} / {eff.get('tool_calls')} / {eff.get('elapsed_s'):.1f} |",
        "",
    ]
    return "\n".join(lines)


__all__ = [
    "ALL_RELATIONS",
    "compute_cohens_kappa",
    "evaluate_session_dir",
    "format_session_scorecard_md",
    "score_intent_predictions",
]
