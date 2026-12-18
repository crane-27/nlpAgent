"""Launch one comparison condition using the real citation-agent CLI."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("condition", choices=["full", "abstract", "generic", "single"])
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--config", default="config.local.json")
    parser.add_argument("--request", type=Path, default=Path(__file__).with_name("request.json"))
    parser.add_argument("--seed-cache", type=Path, help="Use an independent copy of a supplied fulltext cache")
    parser.add_argument("--archive-index", type=Path, help="Restrict discovery to archived papers and citation pairs")
    args = parser.parse_args()

    repo = Path(__file__).resolve().parents[2]
    request = json.loads(args.request.read_text(encoding="utf-8"))
    if args.seed_cache:
        request["scope"].update(reuse_fulltext_cache=True, max_fulltext_downloads=0)
    if args.condition == "abstract":
        request["scope"].update(max_fulltexts=0, max_fulltext_downloads=0)
    if args.condition in {"generic", "single"}:
        request["evidence_harness"] = args.condition
    scratch = repo / "runs" / "wangrui_plan_c" / args.session_id
    scratch.mkdir(parents=True, exist_ok=False)
    request_path = scratch / "input.json"
    request_path.write_text(json.dumps(request, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    env = {**os.environ, "CACHE_DIR": str(scratch / "cache")}
    if args.seed_cache:
        shutil.copytree(args.seed_cache, scratch / "cache")
        env["CITEAGENT_FULLTEXT_CACHE_ONLY"] = "1"
    if args.archive_index:
        env["CITEAGENT_ARCHIVE_INDEX"] = str(args.archive_index.resolve())
    with (scratch / "stdout.log").open("wb") as output, (scratch / "stderr.log").open("wb") as errors:
        return subprocess.run(
            [sys.executable, "-m", "src", "run", "--request", str(request_path),
             "--config", args.config, "--session-id", args.session_id],
            cwd=repo, env=env, stdout=output, stderr=errors, check=False,
        ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
