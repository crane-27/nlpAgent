"""Verify that a session's evidence stays inside the ZIP discovery corpus."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path

from eval.wangrui_plan_c.summarize import summarize
from src.mcp_tools.ids import canonical_paper_id
from src.mcp_tools.report_rules import validate_report
from src.verify import _verify_grounding


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True, help="prepared directory for this scholar")
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--published", action="store_true", help="Check an archived result without its raw logs")
    args = parser.parse_args()

    index = json.loads((args.archive / "archive-index.json").read_text(encoding="utf-8"))
    pairs = {(target, canonical_paper_id(row["citing_paper"]["paper_id"]))
             for target, rows in index["citations"].items() for row in rows}
    evidence = json.loads((args.session / "evidence.json").read_text(encoding="utf-8"))["evidence"]
    errors = []
    for row in evidence:
        evidence_id = row["evidence_id"]
        pair = (canonical_paper_id(row["target_paper_id"]), canonical_paper_id(row["citing_paper_id"]))
        if pair not in pairs:
            errors.append(f"{evidence_id}: citation pair outside the archive")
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
    result["archive_errors"] = errors
    output = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8")
    else:
        print(output, end="")
    validation = "source_validation_passed" if args.published else "trace_validation_passed"
    if errors or not result[validation] or not result["report_validation_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
