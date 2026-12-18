"""Offline paired comparison. A missing judgement is never counted as a negative."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path

from eval.wangrui_plan_c.summarize import CONDITIONS, read_json
from eval.zip_ablation.prepare import SCHOLARS
from eval.zip_ablation.verify import check_rows
from src.mcp_tools.ids import canonical_paper_id as pid
from src.mcp_tools.report_rules import POSITIVE_RELATIONS, validate_report
from src.verify import verify_session


def paired_counts(rows, left, right):
    """Separate missing, inconclusive and fulltext-supported decisions."""
    common = [r for r in rows if "missing" not in (r[left], r[right])]
    verified = [r for r in common if "no_verified_fulltext" not in (r[left], r[right])]
    result = {}
    for label, sample in (("registered", common), ("both_verified", verified)):
        a, b = [{i for i, r in enumerate(sample) if POSITIVE_RELATIONS.intersection(r[g].split("|"))}
                for g in (left, right)]
        result[label] = {"n": len(sample), "positive_both": len(a & b),
                         "positive_left_only": len(a - b), "positive_right_only": len(b - a),
                         "positive_neither": len(sample) - len(a | b)}
    return result


def compare(archive, folder, runs, tag, resumed=None):
    metrics, records, matched = [], [], []
    for scholar in SCHOLARS:
        base = archive / scholar
        idx = read_json(base / "archive-index.json")
        pairs = {(pid(t), pid(r["citing_paper"]["paper_id"])) for t, rows in idx["citations"].items() for r in rows}
        data = {}
        for group in ("old", *CONDITIONS):
            root = (base / "old" / f"ses_{scholar}5whv" if group == "old"
                    else runs / f"ses_{scholar}{tag}{group}")
            if group != "old" and resumed and (resumed / root.name).is_dir():
                root = resumed / root.name
            verdict = verify_session(root, cache_dir=base / "cache")
            stats = verdict["stats"]
            status = read_json(root / "status.json")
            events = list(map(json.loads, (root / "events.jsonl").read_text(encoding="utf8").splitlines()))
            evidence = read_json(root / "evidence.json")["evidence"] if (root / "evidence.json").exists() else []
            buckets = defaultdict(list)
            for r in evidence:
                key = pid(r["target_paper_id"]), pid(r["citing_paper_id"])
                buckets[key].append(r)
            outside = set(buckets) - pairs
            rows = [r for key in pairs for r in buckets.get(key, [])]
            issues = check_rows(idx, rows)
            if outside and (group != "old" or any(r["verification"] != "metadata_only"
                                                  for key in outside for r in buckets[key])):
                issues.append("out-of-pool evidence")
            if not verdict["ok"] or stats.get("quotes_unavailable") or stats["fulltext_quotes"] != stats["quotes_rechecked"]:
                issues.append(str(verdict["errors"][:2]) or "missing quotes")
            tools = [o for o in events if o["type"] == "tool_call"]
            ft = [o for o in tools if o["tool"] in ("get_fulltext", "search_within_paper")]
            accessed = {pid(o["mcp_request"]["arguments"]["paper_id"]) for o in ft if o["ok"]}
            queried = {pid(o["mcp_request"]["arguments"]["paper_id"]) for o in tools
                       if o["ok"] and o["tool"] == "list_citations"}
            if group == "abstract" and (ft or any(r["verification"] == "fulltext" for r in evidence)):
                issues.append("abstract condition leaked fulltext")
            if group != "old":
                req = read_json(root / "request.json")
                expected = read_json(base / "request.json")
                scope = dict(expected["scope"], max_fulltext_downloads=0)
                if group == "abstract":
                    scope["max_fulltexts"] = 0
                if req["scope"] != scope or req["budget"] != expected["budget"]:
                    issues.append("unexpected scope or budget")
                if (req["evidence_harness"] != ("staged" if group == "full" else group)
                        or any(req.get(k) != v for k, v in expected.items()
                               if k not in {"scope", "received_at", "evidence_harness"})):
                    issues.append("unexpected condition or request")
                if accessed - set(idx["fulltext_hashes"]) or queried - set(idx["citations"]):
                    issues.append("successful retrieval outside the frozen archive")
                if group != "single":
                    works = read_json(root / "citations.json")["works"]
                    selected = {(pid(w["target_paper_id"]), pid(r["paper_id"]))
                                for w in works for r in w["candidates"] if r.get("selected")}
                    if selected != pairs:
                        issues.append("candidate pool mismatch")
            if issues:
                raise ValueError((root, issues))
            labels = {}
            for key, items in buckets.items():
                labels[key] = {v for r in items if r["verification"] == "fulltext" and r["status"] == "verified"
                               for v in r["relations"]}
                for r in items:
                    independence = (r.get("author_assessment") or {}).get("independence") or {}
                    records.append(dict(scholar=scholar, group=group, target=key[0], citing=key[1],
                                        in_pool=int(key in pairs), evidence_id=r["evidence_id"], title=r["citing_title"],
                                        relations="|".join(r["relations"]), verification=r["verification"],
                                        status=r["status"], quote=r.get("quote"), claim=r.get("claim_zh"),
                                        independence=independence.get("label_zh") or "未标注"))
            data[group] = labels
            positive = {key for key, values in labels.items() if values & POSITIVE_RELATIONS}
            report = root / "report.md"
            valid_report = report.is_file() and validate_report(report.read_text("utf8"), evidence).ok
            row = dict(scholar=scholar, group=group, session=root.name, phase=status["phase"],
                       stop=(status.get("last_error") or {}).get("phase"), report_valid=valid_report,
                       model="|".join(sorted({o["model"] for o in events if o["type"] == "llm_call"})),
                       pool=len(pairs), covered=len(pairs & set(labels)), outside=len(outside),
                       verified_pairs=sum(bool(v) for v in labels.values()), positive_pairs=len(positive),
                       positive_papers=len({b for _, b in positive}), quotes=stats["quotes_rechecked"],
                       abstract_rows=sum(r["verification"] == "abstract" for r in evidence),
                       trace_ok=verdict["ok"], warnings=len(verdict["warnings"]), llm_calls=stats["llm_calls"],
                       tokens=stats["llm_tokens"],
                       cached_input_tokens=sum((o.get("usage") or {}).get("prompt_cache_hit_tokens") or 0
                                               for o in events if o["type"] == "llm_call"),
                       tools=len(tools), fulltext_tools=len(ft), fulltext_papers_accessed=len(accessed),
                       targets_queried=len(queried))
            metrics.append(row)
            print(root.name, row["phase"], row["covered"], row["positive_papers"], flush=True)
        for t, c in sorted(pairs):
            record = {"scholar": scholar, "target": t, "citing": c}
            for group, labels in data.items():
                if (t,c) not in labels:
                    record[group] = "missing"
                else:
                    record[group] = "|".join(sorted(labels[t,c])) or "no_verified_fulltext"
            matched.append(record)
    folder.mkdir(parents=True, exist_ok=True)
    for name, rows in [("metrics", metrics), ("pairs", matched), ("evidence", records)]:
        with (folder / (name + ".csv")).open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    result = {}
    for groups in [("old", *CONDITIONS), ("old", "full", "generic", "abstract"), ("old", "single"), ("old", "abstract")]:
        common = [r for r in matched if all(r[g] != "missing" for g in groups)]
        sets = {g: {i for i,r in enumerate(common) if POSITIVE_RELATIONS.intersection(r[g].split("|"))} for g in groups}
        result["+".join(groups)] = {
            "n": len(common),
            "by_scholar": {s: sum(r["scholar"] == s for r in common) for s in SCHOLARS},
            "verified_fulltext_pairs": {g: sum(r[g] != "no_verified_fulltext" for r in common) for g in groups},
            "positive_pairs": {g: len(ids) for g,ids in sets.items()},
            "positive_overlap_with_old": {g: len(ids & sets["old"]) for g,ids in sets.items()},
        }
    result["pairwise"] = {f"{left}_vs_{right}": paired_counts(matched, left, right)
                          for left, right in [("old", "full"), ("full", "generic"),
                                              ("full", "single"), ("full", "abstract")]}
    (folder / "paired.json").write_text(json.dumps(result, indent=2), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--runs", type=Path, default=Path("runs"))
    parser.add_argument("--resumed", type=Path, help="Prefer the resumed copies for a subset of sessions")
    parser.add_argument("--tag", required=True)
    args = parser.parse_args()
    compare(args.archive, args.output, args.runs, args.tag, args.resumed)
