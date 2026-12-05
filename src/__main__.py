"""Command line entry point for citeAgent."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import anyio

from .config import load_config
from .models import Phase, SessionRequest
from .orchestrator import Orchestrator
from .verify import verify_session


def _default_config(explicit: str | None) -> str | None:
    if explicit:
        return explicit
    local = Path("config.local.json")
    if local.exists():
        return str(local)
    example = Path("config.example.json")
    if example.exists():
        return str(example)
    return None


def _print_json(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _add_config(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--config", default=None, help="path to config JSON")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m src", description="citeAgent CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    run_parser = sub.add_parser("run", help="create and run a session")
    run_parser.add_argument("--request", required=True, help="path to request JSON")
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

    cancel_parser = sub.add_parser("cancel", help="cancel a session")
    cancel_parser.add_argument("--session", required=True)
    _add_config(cancel_parser)
    return parser


async def _run_session(args: argparse.Namespace) -> int:
    config = load_config(_default_config(args.config))
    request_document = json.loads(Path(args.request).read_text(encoding="utf-8"))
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
    _print_json({"session_id": args.session, "status": status.model_dump(mode="json")})
    return 0


async def _cancel(args: argparse.Namespace) -> int:
    config = load_config(_default_config(args.config))
    orchestrator = Orchestrator(config)
    status = await orchestrator.cancel(args.session)
    _print_json({"session_id": args.session, "status": status.model_dump(mode="json")})
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    raw = list(sys.argv[1:]) if argv is None else list(argv)
    # Accept `python -m src -- verify ...` as well as `python -m src verify ...`.
    if raw and raw[0] == "--":
        raw = raw[1:]
    args = parser.parse_args(raw)
    if args.command == "run":
        return anyio.run(_run_session, args)
    if args.command == "verify":
        result = verify_session(args.session)
        _print_json(result)
        return 0 if result["ok"] else 1
    if args.command == "disambiguate":
        return anyio.run(_disambiguate, args)
    if args.command == "cancel":
        return anyio.run(_cancel, args)
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    sys.exit(main())
