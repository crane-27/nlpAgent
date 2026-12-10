"""Score frozen claim verdicts and verify submitted evidence locations."""

import argparse
import csv
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

import pymupdf

from .run_ablation import BENCHMARK, VERDICTS, parse_generic_answer, read_rows, write_json


ARMS = ("abstract", "fulltext")


def normalize(text):
    folded = unicodedata.normalize("NFKC", text).casefold().replace("’", "'").replace("‘", "'")
    return re.sub(r"[\s\u00ad\u2010-\u2014-]", "", folded)


def quote_matches(arm, answer, abstract, pages):
    quote = answer.get("quote")
    if not isinstance(quote, str) or not normalize(quote):
        return None
    if answer.get("source") == "abstract":
        return normalize(quote) in abstract
    page = answer.get("page")
    if arm == "fulltext" and answer.get("source") == "fulltext" and type(page) is int:
        return 1 <= page <= len(pages) and normalize(quote) in pages[page - 1]
    return False


def score(data, output, benchmark=BENCHMARK):
    gold = {row["sample_id"]: row for row in read_rows(benchmark / "ground_truth.jsonl")}
    settings_path = output / "settings.json"
    settings = json.loads(settings_path.read_text(encoding="utf-8")) if settings_path.exists() else {}
    generic = settings.get("fulltext_evidence_format") == "generic"
    arms = settings.get("arms", ARMS)
    records = []
    for sample in read_rows(data / "abstract_inputs.jsonl"):
        sample_id = sample["sample_id"]
        abstract = normalize(sample["citing"]["abstract"])
        with pymupdf.open(data / f"{sample_id}.pdf") as pdf:
            pages = [normalize(page.get_text()) for page in pdf]
        for claim in sample["claims"]:
            claim_id = claim["claim_id"]
            expected = gold[sample_id]["judgments"][claim_id]
            for arm in arms:
                source = output / f"{arm}_{claim_id}.json"
                result = json.loads(source.read_text(encoding="utf-8")) if source.exists() else {}
                answer = result.get("answer", {})
                if generic and arm == "fulltext" and answer.get("verdict") == "invalid":
                    try:
                        answer = parse_generic_answer(result["raw"])
                    except ValueError:
                        pass
                verdict = answer.get("verdict", "missing")
                status = "correct" if verdict == expected else (
                    "wrong" if verdict in VERDICTS and verdict != "unknown" else verdict
                )
                records.append({
                    "arm": arm, "sample_id": sample_id, "claim_id": claim_id,
                    "claim": claim["text"], "expected": expected, "verdict": verdict, "status": status,
                    "quote_matches": quote_matches(arm, answer, abstract, pages),
                    "source": answer.get("source"), "page": answer.get("page"),
                    "evidence_id": answer.get("evidence_id"), "evidence_error": answer.get("evidence_error"),
                    "quote": answer.get("quote"), "reason": answer.get("reason"),
                    "llm_calls": result.get("llm_calls", 0), "llm_tokens": result.get("llm_tokens", 0),
                    "tool_calls": result.get("tool_calls", 0), "duration_s": result.get("duration_s", 0),
                })
    return records


def summarize(records):
    summary = {}
    for arm in dict.fromkeys(row["arm"] for row in records):
        rows = [row for row in records if row["arm"] == arm]
        statuses = Counter(row["status"] for row in rows)
        pairs = Counter(row["sample_id"] for row in rows if row["status"] == "correct")
        summary[arm] = {
            "claims": len(rows), "pairs": len({row["sample_id"] for row in rows}),
            "statuses": dict(statuses), "both_correct": sum(count == 2 for count in pairs.values()),
            "quotes_submitted": sum(row["quote_matches"] is not None for row in rows),
            "quotes_locatable": sum(row["quote_matches"] is True for row in rows),
            "correct_with_locatable_quote": sum(row["status"] == "correct" and row["quote_matches"] is True for row in rows),
            **{field: round(sum(row[field] for row in rows), 2) for field in ("llm_calls", "llm_tokens", "tool_calls", "duration_s")},
        }
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path("cache/f5tts_grounding_v1"))
    parser.add_argument("--benchmark", type=Path, default=BENCHMARK)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = score(args.data, args.output, args.benchmark)
    with (args.output / "scores.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = summarize(rows)
    write_json(args.output / "metrics.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
