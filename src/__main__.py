"""Command line entry point for citeAgent."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import anyio

from .config import load_config
from .core.models import Phase, SessionRequest
from .core.orchestrator import Orchestrator
from .eval_metrics import evaluate_session_dir, format_session_scorecard_md
from .mcp_tools.runtime import Runtime, RuntimeConfig
from .mcp_tools.schemas import AnalyzeOpenSourceImpactInput
from .mcp_tools.search.ecosystem import EcosystemImpactAnalyzer
from .verify import verify_session


def _default_config(explicit: str | None) -> str | None:
    # `load_config` owns the local -> example -> defaults fallback.
    return explicit


def _print_json(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _add_config(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--config", default=None, help="path to config JSON")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m src", description="citeAgent CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    run_parser = sub.add_parser("run", help="create and run a session")
    run_parser.add_argument("--request", help="request JSON or scope/budget template with --query")
    run_parser.add_argument("--query", help="scholar name, optionally prefixed with institution")
    run_parser.add_argument("--identity-mode", choices=("auto", "direct", "directory"))
    run_parser.add_argument("--harness", choices=("staged", "single"), help="survey orchestration mode")
    _add_config(run_parser)
    run_parser.add_argument("--session-id", default=None)
    run_parser.add_argument("--stop-after", default=None, choices=[phase.value for phase in Phase])

    verify_parser = sub.add_parser("verify", help="verify a session directory")
    verify_parser.add_argument("--session", required=True, help="path to runs/<session_id>")
    _add_config(verify_parser)

    disambiguate_parser = sub.add_parser("disambiguate", help="resume a paused session")
    disambiguate_parser.add_argument("--session", required=True)
    _add_config(disambiguate_parser)
    disambiguate_parser.add_argument("--author-id", required=True)
    disambiguate_parser.add_argument(
        "--resume",
        action="store_true",
        help="immediately continue executing the session after disambiguation",
    )
    disambiguate_parser.add_argument(
        "--stop-after", default=None, choices=[phase.value for phase in Phase]
    )

    cancel_parser = sub.add_parser("cancel", help="cancel a session")
    cancel_parser.add_argument("--session", required=True)
    _add_config(cancel_parser)

    eco_parser = sub.add_parser(
        "ecosystem", help="analyze open-source, HuggingFace and community impact for a paper"
    )
    eco_parser.add_argument("--title", required=True, help="paper title or method name")
    eco_parser.add_argument("--paper-id", default=None)
    eco_parser.add_argument("--scholar", default=None, help="target scholar name")
    eco_parser.add_argument("--keywords", nargs="*", default=[])
    eco_parser.add_argument("--repo-url", default=None)
    eco_parser.add_argument("--max-results", type=int, default=5)
    eco_parser.add_argument("--output", default=None, help="optional JSON output file path")
    _add_config(eco_parser)

    eval_parser = sub.add_parser(
        "evaluate", help="run offline automatic evaluation scorecard on a session directory"
    )
    eval_parser.add_argument("--session", required=True, help="path to runs/<session_id>")
    eval_parser.add_argument("--markdown", default=None, help="optional Markdown scorecard output path")
    return parser


async def _run_session(args: argparse.Namespace) -> int:
    config = load_config(_default_config(args.config))
    request_document = json.loads(Path(args.request).read_text(encoding="utf-8")) if args.request else {}
    if args.query:
        request_document["scholar"] = {"name": args.query.strip()}
    if args.identity_mode:
        request_document["identity_mode"] = args.identity_mode
    if args.harness:
        request_document["harness"] = args.harness
    request = SessionRequest.model_validate(request_document)
    stop_after = Phase(args.stop_after) if args.stop_after else None
    orchestrator = Orchestrator(config)
    store = await orchestrator.create(request, session_id=args.session_id)
    status = await orchestrator.run(store.session_id, stop_after=stop_after)
    _print_json(
        {
            "session_id": store.session_id,
            "status_path": str(store.status_path),
            "status": status.model_dump(mode="json"),
        }
    )
    return 0


async def _disambiguate(args: argparse.Namespace) -> int:
    config = load_config(_default_config(args.config))
    orchestrator = Orchestrator(config)
    status = await orchestrator.disambiguate(args.session, args.author_id)
    if getattr(args, "resume", False):
        stop_after = Phase(args.stop_after) if getattr(args, "stop_after", None) else None
        status = await orchestrator.run(args.session, stop_after=stop_after)
    _print_json({"session_id": args.session, "status": status.model_dump(mode="json")})
    return 0


async def _cancel(args: argparse.Namespace) -> int:
    config = load_config(_default_config(args.config))
    orchestrator = Orchestrator(config)
    status = await orchestrator.cancel(args.session)
    _print_json({"session_id": args.session, "status": status.model_dump(mode="json")})
    return 0


async def _ecosystem(args: argparse.Namespace) -> int:
    config = load_config(_default_config(args.config))
    rt_config = RuntimeConfig.from_env()
    rt_config = RuntimeConfig(
        runs_dir=config.runs_path,
        cache_dir=config.cache_path,
        ecosystem_enabled=config.ecosystem_enabled,
        github_token=config.github_token or rt_config.github_token,
        hf_token=config.hf_token or rt_config.hf_token,
        github_api_base=rt_config.github_api_base,
        hf_api_base=rt_config.hf_api_base,
        hn_api_base=rt_config.hn_api_base,
        allow_loopback=rt_config.allow_loopback,
    )
    runtime = Runtime(rt_config)
    try:
        payload = AnalyzeOpenSourceImpactInput(
            paper_title=args.title,
            paper_id=args.paper_id,
            keywords=list(args.keywords or []),
            scholar_name=args.scholar,
            repo_url=args.repo_url,
            max_results=args.max_results,
        )
        result = await EcosystemImpactAnalyzer(runtime).analyze(payload)
        data = result.data
        if args.output:
            Path(args.output).write_text(
                json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        _print_json(data)
        return 0
    finally:
        runtime.close()


def _evaluate(args: argparse.Namespace) -> int:
    scorecard = evaluate_session_dir(args.session)
    if args.markdown:
        Path(args.markdown).write_text(
            format_session_scorecard_md(scorecard), encoding="utf-8"
        )
    _print_json(scorecard)
    return 0 if scorecard["trajectory_audit"]["ok"] else 1


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    raw = list(sys.argv[1:]) if argv is None else list(argv)
    # Accept `python -m src -- verify ...` as well as `python -m src verify ...`.
    if raw and raw[0] == "--":
        raw = raw[1:]
    args = parser.parse_args(raw)
    if args.command == "run":
        if not args.request and not (args.query or "").strip():
            parser.error("run requires --request or --query")
        if args.query is not None and not args.query.strip():
            parser.error("--query requires a non-empty scholar name")
        return anyio.run(_run_session, args)
    if args.command == "verify":
        result = verify_session(args.session)
        _print_json(result)
        return 0 if result["ok"] else 1
    if args.command == "disambiguate":
        return anyio.run(_disambiguate, args)
    if args.command == "cancel":
        return anyio.run(_cancel, args)
    if args.command == "ecosystem":
        return anyio.run(_ecosystem, args)
    if args.command == "evaluate":
        return _evaluate(args)
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    sys.exit(main())
