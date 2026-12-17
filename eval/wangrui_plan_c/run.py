"""Launch one comparison condition using the real citation-agent CLI."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("condition", choices=["full", "abstract", "generic", "single"])
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--config", default="config.local.json")
    args = parser.parse_args()

    repo = Path(__file__).resolve().parents[2]
    request = json.loads(Path(__file__).with_name("request.json").read_text(encoding="utf-8"))
    if args.condition == "abstract":
        request["scope"].update(max_fulltexts=0, max_fulltext_downloads=0)
    if args.condition in {"generic", "single"}:
        request["evidence_harness"] = args.condition
    scratch = repo / "runs" / "wangrui_plan_c" / args.session_id
    scratch.mkdir(parents=True, exist_ok=False)
    request_path = scratch / "input.json"
    request_path.write_text(json.dumps(request, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    env = {**os.environ, "CACHE_DIR": str(scratch / "cache")}
    with (scratch / "stdout.log").open("wb") as output, (scratch / "stderr.log").open("wb") as errors:
        return subprocess.run(
            [sys.executable, "-m", "src", "run", "--request", str(request_path),
             "--config", args.config, "--session-id", args.session_id],
            cwd=repo, env=env, stdout=output, stderr=errors, check=False,
        ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
