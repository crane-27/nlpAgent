"""Run one or more SJTU scholar end-to-end surveys sequentially (to avoid arXiv
concurrent throttling) and save full automated scorecards + report snapshots.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
from pathlib import Path

from src.core.models import SessionRequest
from src.core.orchestrator import Orchestrator
from src.eval_metrics import evaluate_session_dir, format_session_scorecard_md
from src.web.settings_store import SettingsStore


BASE = Path(__file__).resolve().parent

JOBS = {
    "yukai": (BASE / "yukai_request.json", "ses_yukai5whv"),
    "chenlu": (BASE / "chenlu_request.json", "ses_chenlu5whv"),
    "wangrui": (BASE / "wangrui_request.json", "ses_wangrui5whv"),
}


async def run_one(key: str) -> dict:
    req_path, session_id = JOBS[key]
    settings = SettingsStore(Path.cwd())
    config = settings.load_app_config()
    req = SessionRequest.model_validate(json.loads(req_path.read_text(encoding="utf-8")))

    # Clean stale session dir if re-running same ID
    session_dir = config.runs_path / session_id
    if session_dir.exists():
        shutil.rmtree(session_dir)

    print(f"\n========== STARTING {key.upper()} ({session_id}) ==========", flush=True)
    orchestrator = Orchestrator(config)
    store = await orchestrator.create(req, session_id=session_id)
    status = await orchestrator.run(store.session_id)

    scorecard = evaluate_session_dir(session_dir)
    md = format_session_scorecard_md(scorecard)

    out_dir = BASE / "results" / key
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "scorecard.json").write_text(
        json.dumps(scorecard, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "scorecard.md").write_text(md, encoding="utf-8")
    for fname in ("report.md", "evidence.csv"):
        src_f = session_dir / fname
        if src_f.exists():
            shutil.copy2(src_f, out_dir / fname)

    print(
        f"========== FINISHED {key.upper()} ({status.phase.value}) ==========\n"
        + json.dumps(scorecard, ensure_ascii=False, indent=2),
        flush=True,
    )
    return scorecard


async def main_async(targets: list[str]) -> None:
    summary = {}
    for key in targets:
        summary[key] = await run_one(key)
    out = BASE / "results" / "summary.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scholars",
        nargs="+",
        choices=list(JOBS.keys()),
        default=["yukai", "chenlu", "wangrui"],
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.scholars))


if __name__ == "__main__":
    main()
