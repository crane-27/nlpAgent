"""Verify that a session's evidence stays inside the ZIP discovery corpus."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path

from eval.wangrui_plan_c.summarize import summarize
from src.mcp_tools.ids import canonical_paper_id
from src.mcp_tools.parsers import normalize_text
from src.mcp_tools.report_rules import validate_report
from src.verify import _verify_grounding
from src.utils import sha256_text


def check_rows(index, evidence):
    papers = {(canonical_paper_id(target), canonical_paper_id(row["citing_paper"]["paper_id"])):
              row["citing_paper"] for target, rows in index["citations"].items() for row in rows}
    errors = []
    for row in evidence:
        eid = row["evidence_id"]
        pair = tuple(canonical_paper_id(row[k]) for k in ("target_paper_id", "citing_paper_id"))
        paper = papers.get(pair)
        if paper is None:
            errors.append(f"{eid}: citation pair outside the archive")
            continue
        source = row.get("source") or {}
        if row["verification"] == "fulltext":
            if "fulltext_hashes" in index and source.get("text_sha256") != index["fulltext_hashes"].get(pair[1]):
                errors.append(f"{eid}: source belongs to a different paper or version")
        elif row["verification"] == "abstract":
            quote = normalize_text(row["quote"])
            if (not quote or quote not in normalize_text(paper.get("abstract") or "")
                    or source.get("abstract_sha256") != paper.get("abstract_sha256")
                    or row.get("quote_hash") != sha256_text(quote)):
                errors.append(f"{eid}: abstract mismatch")
        elif (row.get("quote") or row.get("relations") != ["unknown"] or row.get("status") != "needs_review"
              or source.get("record_sha256") != paper.get("record_sha256")):
            errors.append(f"{eid}: ungrounded metadata")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True, help="prepared directory for this scholar")
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--published", action="store_true", help="Check an archived result without its raw logs")
    args = parser.parse_args()

    index = json.loads((args.archive / "archive-index.json").read_text(encoding="utf-8"))
    evidence = json.loads((args.session / "evidence.json").read_text(encoding="utf-8"))["evidence"]
    errors = check_rows(index, evidence)
    for row in evidence:
        evidence_id = row["evidence_id"]
        if row["verification"] == "fulltext":
            digest = row["source"]["text_sha256"].split(":")[-1]
            path = args.archive / "cache" / "fulltexts" / f"{digest}.txt"
            if not path.is_file():
                errors.append(f"{evidence_id}: source text missing in original ZIP cache")
                continue
            with path.open("rb") as handle:
                if file_digest(handle, "sha256").hexdigest() != digest:
                    errors.append(f"{evidence_id}: source text hash differs from the original ZIP cache")
    cache = args.session.parent / "wangrui_plan_c" / args.session.name / "cache"
    if args.published:
        errors_in_source, warnings, stats = [], [], {}
        _verify_grounding(args.session, errors_in_source, warnings, stats, args.archive / "cache")
        report = (args.session / "report.md").read_text(encoding="utf-8")
        result = {
            "report_validation_passed": validate_report(report, evidence).ok,
            "source_validation_passed": not errors_in_source and stats.get("quotes_unavailable", 0) == 0,
            "source_checks": stats,
            "source_errors": errors_in_source,
            "source_warnings": warnings,
        }
    else:
        result = summarize(args.session, cache)
    status = json.loads((args.session / "status.json").read_text(encoding="utf-8"))
    result["completed"] = status["phase"] == "COMPLETED"
    if not args.published:
        if result["source_quote_unavailable"] or result["source_quote_relocated"] != result["source_quote_total"]:
            errors.append("incomplete source checks")
        if result["fulltext_tool_calls"] and json.loads((args.session / "request.json").read_text(
                encoding="utf-8"))["scope"]["max_fulltexts"] == 0:
            errors.append("abstract condition called a fulltext tool")
    result["archive_errors"] = errors
    output = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8")
    else:
        print(output, end="")
    validation = "source_validation_passed" if args.published else "trace_validation_passed"
    if errors or not result[validation] or not result["report_validation_passed"] or not result["completed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
