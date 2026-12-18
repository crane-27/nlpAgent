"""Launch paired CLI sessions with a fresh ID and cache for each cell."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Event

from eval.zip_ablation.prepare import SCHOLARS
from eval.wangrui_plan_c.summarize import CONDITIONS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--resume-to", type=Path, help="Resume 402 checkpoints in an unused runs directory")
    parser.add_argument("--source-runs", type=Path, help="Source checkpoint directory for --resume-to")
    parser.add_argument("--conditions", nargs="+", choices=CONDITIONS, default=CONDITIONS)
    parser.add_argument("--scholars", nargs="+", choices=SCHOLARS, default=SCHOLARS)
    args = parser.parse_args()
    if args.source_runs and not args.resume_to:
        parser.error("--source-runs requires --resume-to")
    if not args.tag.isalnum() or args.jobs < 1:
        parser.error("use an alphanumeric tag and a positive job count")
    env = {**os.environ, "MCP_COMMAND": sys.executable, "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONUTF8": "1", "CITEAGENT_S2_ENABLED": "0"}
    config = json.loads(Path("config.local.json").read_text(encoding="utf-8-sig"))
    key = config["llm"]["api_key_env"]
    if not env.get(key):
        secrets = json.loads(Path(".citeagent.secrets.json").read_text(encoding="utf-8-sig"))
        env[key] = secrets[key]

    stopped = Event()

    def launch(cell):
        scholar, condition = cell
        src = args.inputs / scholar
        sid = f"ses_{scholar}{args.tag}{condition}"
        if stopped.is_set():
            print("skipped after HTTP 402", sid, flush=True)
            return 1
        command = [sys.executable, "-B", "eval/wangrui_plan_c/run.py", condition,
                   "--session-id", sid, "--request", str(src / "request.json"),
                   "--seed-cache", str(src / "cache"), "--archive-index", str(src / "archive-index.json")]
        if args.resume_to:
            command = [sys.executable, "-B", "-m", "eval.zip_ablation.resume", str(src), sid,
                       "--destination", str(args.resume_to)]
            if args.source_runs:
                command.extend(["--source-runs", str(args.source_runs)])
        print("start", sid, flush=True)
        result = subprocess.run(command, env=env, check=False)
        code = result.returncode
        root = (args.resume_to or Path("runs")) / sid
        if (root / "status.json").is_file():
            status = json.loads((root / "status.json").read_text(encoding="utf8"))
            if "402" in (status.get("last_error") or {}).get("message", ""):
                stopped.set()
        if not code:
            code = subprocess.run([sys.executable, "-B", "-m", "eval.zip_ablation.verify",
                                   "--archive", str(src), "--session", str(root),
                                   "--output", str(root / "archive-check.json")], env=env, check=False).returncode
        print("exit", sid, code, flush=True)
        return code

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        codes = list(pool.map(launch, [(s, c) for c in args.conditions for s in args.scholars]))
    return int(any(codes))


if __name__ == "__main__":
    raise SystemExit(main())
