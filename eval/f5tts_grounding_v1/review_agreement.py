"""Generate blind teammate review sheets and compute Cohen's kappa agreement.

Solves the single-annotator limitation noted in ``eval/f5tts_grounding_v1/README.md``:
1. Export a blind CSV (``--export-blind``) hiding ground-truth verdicts and relations
   so a second team member can independently annotate all 24 claims / 12 papers;
2. Score inter-annotator agreement (``--score-agreement``) computing Cohen's kappa
   for claim verdicts and multi-label relation agreement against the frozen GT.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from src.eval_metrics import compute_cohens_kappa, score_intent_predictions

from .run_ablation import BENCHMARK, read_rows

BLIND_COLUMNS = [
    "sample_id",
    "claim_id",
    "citing_title",
    "pdf_url",
    "claim_text",
    "reviewer_verdict",
    "reviewer_relations",
    "reviewer_pdf_page",
    "reviewer_notes",
]


def export_blind_sheet(out_csv: Path, *, benchmark: Path = BENCHMARK) -> int:
    cases = read_rows(benchmark / "cases.jsonl")
    rows: list[dict[str, Any]] = []
    for sample in cases:
        for claim in sample["claims"]:
            rows.append(
                {
                    "sample_id": sample["sample_id"],
                    "claim_id": claim["claim_id"],
                    "citing_title": sample["citing"]["title"],
                    "pdf_url": sample["citing"]["pdf_url"],
                    "claim_text": claim["text"],
                    "reviewer_verdict": "",
                    "reviewer_relations": "",
                    "reviewer_pdf_page": "",
                    "reviewer_notes": "",
                }
            )
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=BLIND_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def score_blind_agreement(
    review_csv: Path, *, benchmark: Path = BENCHMARK
) -> dict[str, Any]:
    gt_rows = read_rows(benchmark / "ground_truth.jsonl")
    intent_gt = read_rows(benchmark / "intent_ground_truth.jsonl")

    gt_verdicts: dict[str, str] = {}
    for row in gt_rows:
        for claim_id, verdict in (row.get("judgments") or {}).items():
            gt_verdicts[claim_id] = str(verdict)

    with review_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        reviewed = list(csv.DictReader(handle))

    claim_a: list[str] = []
    claim_b: list[str] = []
    claim_ids: list[str] = []
    reviewer_rels_by_sample: dict[str, set[str]] = {}

    for row in reviewed:
        cid = (row.get("claim_id") or "").strip()
        verdict = (row.get("reviewer_verdict") or "").strip().lower()
        if cid in gt_verdicts and verdict:
            claim_ids.append(cid)
            claim_a.append(gt_verdicts[cid])
            claim_b.append(verdict)
        sid = (row.get("sample_id") or "").strip()
        rels_raw = (row.get("reviewer_relations") or "").strip()
        if sid and rels_raw:
            bucket = reviewer_rels_by_sample.setdefault(sid, set())
            for part in rels_raw.replace(",", ";").split(";"):
                cleaned = part.strip().lower()
                if cleaned:
                    bucket.add(cleaned)

    verdict_kappa = compute_cohens_kappa(claim_a, claim_b)
    for item in verdict_kappa["disagreements"]:
        item["claim_id"] = claim_ids[item["index"]]

    relation_agreement: dict[str, Any] | None = None
    if reviewer_rels_by_sample:
        pred_items = [
            {"sample_id": sid, "relations": sorted(rels)}
            for sid, rels in reviewer_rels_by_sample.items()
        ]
        filtered_gold = [
            row for row in intent_gt if row["sample_id"] in reviewer_rels_by_sample
        ]
        relation_agreement = score_intent_predictions(filtered_gold, pred_items)

    return {
        "verdict_agreement": verdict_kappa,
        "relation_agreement": relation_agreement,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Blind review sheet & Cohen's kappa scorer")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--export-blind", type=Path, help="write blind review CSV")
    group.add_argument("--score-agreement", type=Path, help="score completed review CSV")
    parser.add_argument("--benchmark", type=Path, default=BENCHMARK)
    args = parser.parse_args()

    if args.export_blind:
        count = export_blind_sheet(args.export_blind, benchmark=args.benchmark)
        print(json.dumps({"exported_claims": count, "path": str(args.export_blind)}, ensure_ascii=False, indent=2))
    else:
        result = score_blind_agreement(args.score_agreement, benchmark=args.benchmark)
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":  # pragma: no cover
    main()
