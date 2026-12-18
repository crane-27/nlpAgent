"""Compare the artifacts emitted by four real Plan C sessions."""

import argparse
from collections import Counter
import json
from pathlib import Path

from src.core.phases import _work_matches_role_policy
from src.mcp_tools.ids import canonical_paper_id
from src.mcp_tools.report_rules import POSITIVE_RELATIONS, validate_report
from src.verify import verify_session


CONDITIONS = ("full", "abstract", "generic", "single")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def summarize(root: Path, cache: Path) -> dict:
    events = [json.loads(line) for line in (root / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    calls = [event for event in events if event["type"] == "tool_call"]
    status = read_json(root / "status.json")
    request = read_json(root / "request.json")
    evidence_path = root / "evidence.json"
    evidence = read_json(evidence_path)["evidence"] if evidence_path.is_file() else []
    citations_path = root / "citations.json"
    citations = read_json(citations_path) if citations_path.is_file() else {}
    works = {work["target_paper_id"]: work["target_title"] for work in citations.get("works", [])}
    works_from_tools = {}
    citation_targets = set()
    read_fulltexts = set()
    for call in calls:
        if not call["ok"] or call["tool"] not in {"list_author_works", "list_citations", "get_fulltext"}:
            continue
        arguments = call["mcp_request"]["arguments"]
        if call["tool"] == "get_fulltext":
            read_fulltexts.add(canonical_paper_id(arguments["paper_id"]))
        elif call["tool"] == "list_citations":
            citation_targets.add(canonical_paper_id(arguments["paper_id"]))
        else:
            data = read_json(root / call["response_ref"])["payload"]["data"]
            works_from_tools.update({canonical_paper_id(work["paper_id"]): work for work in data["works"]})
    if not works:
        works = {pid: works_from_tools.get(pid, {}).get("title", pid) for pid in sorted(citation_targets)}
    policy = request["scope"]["work_author_role_policy"]
    role_ok = {
        pid: _work_matches_role_policy(work.get("author_position"), work.get("is_corresponding"), policy)
        if (work := works_from_tools.get(canonical_paper_id(pid))) is not None else None
        for pid in works
    }
    fulltext = [row for row in evidence if row["verification"] == "fulltext" and row["status"] == "verified"]
    positive = [row for row in fulltext if POSITIVE_RELATIONS.intersection(row["relations"])]
    per_work = {}
    for pid, title in works.items():
        key = canonical_paper_id(pid)
        target_evidence = [row for row in evidence if canonical_paper_id(row["target_paper_id"]) == key]
        per_work[pid] = {
            "title": title,
            "evidence": len(target_evidence),
            "verified_fulltext": sum(row in fulltext for row in target_evidence),
            "positive_citing_papers": len({row["citing_paper_id"] for row in target_evidence if row in positive}),
        }
    report_path = root / "report.md"
    report = report_path.read_text(encoding="utf-8") if report_path.is_file() else None
    report_verdict = validate_report(report, evidence) if report is not None else None
    trace = verify_session(root, cache_dir=cache)
    counts = Counter(tuple(canonical_paper_id(row[key]) for key in ("target_paper_id", "citing_paper_id"))
                     for row in positive)
    return {
        "session": root.name,
        "phase": status["phase"],
        "error": status["last_error"],
        "models": sorted({event["model"] for event in events if event["type"] == "llm_call"}),
        "elapsed_seconds": status["budget"]["elapsed_s"],
        "llm_calls": trace["stats"]["llm_calls"],
        "llm_tokens": trace["stats"]["llm_tokens"],
        "tool_calls": len(calls),
        "max_tools_visible_in_one_llm_call": max((event.get("tool_count", 0) for event in events), default=0),
        "fulltext_tool_calls": sum(call["tool"] in {"get_fulltext", "search_within_paper"} for call in calls),
        "successful_get_fulltext_papers": sorted(read_fulltexts),
        "prestige_calls": sum(call["tool"] == "verify_scholar_prestige" for call in calls),
        "representative_works": works,
        "role_policy_verified": role_ok,
        "per_work": per_work,
        "evidence_count": len(evidence),
        "evidence_by_verification": Counter(row["verification"] for row in evidence),
        "verified_fulltext_count": len(fulltext),
        "positive_pairs": len(counts),
        "positive_papers": len({pid for _, pid in counts}),
        "positive_evidence": [{key: row.get(key) for key in (
            "evidence_id", "target_title", "citing_title", "relations", "claim_zh", "quote", "locator",
        )} for row in positive],
        "report_validation_passed": report_verdict.ok if report_verdict else False,
        "source_quote_total": trace["stats"].get("fulltext_quotes", 0),
        "source_quote_relocated": trace["stats"].get("quotes_rechecked", 0),
        "source_quote_unavailable": trace["stats"].get("quotes_unavailable", 0),
        "trace_validation_passed": trace["ok"],
        "trace_error_codes": Counter(error["code"] for error in trace["errors"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session_prefix", help="session IDs with the condition name removed")
    parser.add_argument("--runs", type=Path, default=Path("runs"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    results = {}
    for condition in CONDITIONS:
        sid = args.session_prefix + condition
        results[condition] = summarize(args.runs / sid, args.runs / "wangrui_plan_c" / sid / "cache")
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
