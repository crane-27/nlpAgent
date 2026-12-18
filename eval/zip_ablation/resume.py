"""Continue an interrupted ZIP experiment without resubmitting complete batches."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import shutil
import sys

from src.config import load_config
from src.core.conversation import Conversation
from src.core.models import Phase
from src.core.orchestrator import Orchestrator
from src.core.session import BlobRef, SessionStore
from src.core.tool_loop import ToolLoop


class ArchiveRecovery:
    def __init__(self, store):
        status = store.read_status()
        if status.phase != Phase.FAILED or not status.last_error or "402" not in status.last_error.message:
            raise ValueError("not a failed 402 session")
        self.events = list(store.read_events())
        phase = status.last_error.phase
        begin = next(e["seq"] for e in self.events if e["type"] == "state" and e.get("phase") == phase)
        self.windows = []
        for e in self.events[begin:]:
            if e["type"] != "llm_call":
                continue
            if e["message_count"] == 2:
                self.windows.append([])
            self.windows[-1].append(e)

    def restore(self, loop, conversation, tools):
        if not self.windows:
            return 0, False
        window = self.windows.pop(0)
        last = window[-1]
        saved = loop.store.read_blob(last["request_ref"])
        req = saved["request"]
        if (req["messages"][:2] != conversation.messages or req["tools"] != tools
                or req["model"] != loop.config.llm.model):
            raise ValueError("checkpoint input, model or tools changed")
        for msg in req["messages"][2:]:
            if msg["role"] == "assistant":
                conversation.add_assistant(msg)
            elif msg["role"] == "tool":
                conversation.add_tool_result(msg["tool_call_id"], msg["content"])
            else:
                raise ValueError("unexpected checkpoint message")
        answer = saved["response"]["choices"][0]["message"]
        conversation.add_assistant(answer)
        calls = answer.get("tool_calls") or []
        if calls and self.windows:
            raise ValueError("incomplete earlier conversation")
        for offset, call in enumerate(calls):
            ev = self.events[last["seq"] + offset]
            if ev["type"] != "tool_call" or ev["tool"] != call["function"]["name"]:
                raise ValueError("interrupted tool transaction")
            ref = ev["response_ref"]
            blob = loop.store.read_blob(ref)
            payload = (loop._payload_for_model(blob["payload"], BlobRef(ref, "", 0))
                       if "payload" in blob else {**blob["error"], "meta": {}})
            conversation.add_tool_result(call["id"], payload)
        conversation.validate()
        return len(window), not calls


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("session")
    parser.add_argument("--source-runs", type=Path, default=Path("runs"))
    parser.add_argument("--destination", type=Path, help="new runs directory for copies, omit to check only")
    args = parser.parse_args()
    src = SessionStore.open(args.source_runs, args.session)
    recovery = ArchiveRecovery(src)
    config = load_config("config.local.json")
    cache = args.source_runs / "wangrui_plan_c" / src.session_id / "cache"
    if not args.destination:
        loop = ToolLoop(llm=None, mcp=None, store=src, budget=None, config=config)
        while recovery.windows:
            req = src.read_blob(recovery.windows[0][0]["request_ref"])["request"]
            conversation = Conversation(req["messages"][0]["content"])
            conversation.add_user(req["messages"][1]["content"])
            n, done = recovery.restore(loop, conversation, req["tools"])
            print(src.session_id, n, "done" if done else "in progress")
        return
    if not (args.archive / "archive-index.json").is_file() or not cache.is_dir():
        raise ValueError("missing archive or cache")
    if src.read_request()["scholar"] != json.loads((args.archive / "request.json").read_text("utf8"))["scholar"]:
        raise ValueError("wrong scholar")
    dest = args.destination.resolve()
    shutil.copytree(src.root, dest / src.session_id)
    config.runs_dir = str(dest)
    target = dest / "wangrui_plan_c" / src.session_id / "cache"
    shutil.copytree(cache, target)
    config.cache_dir = str(target)
    config.mcp.command = sys.executable
    os.environ["CITEAGENT_ARCHIVE_INDEX"] = str((args.archive / "archive-index.json").resolve())
    os.environ["CITEAGENT_FULLTEXT_CACHE_ONLY"] = "1"
    if not config.llm.resolve_api_key():
        key = config.llm.api_key_env
        os.environ[key] = json.loads(Path(".citeagent.secrets.json").read_text("utf-8-sig"))[key]
    status = await Orchestrator(config).run(src.session_id, archive_recovery=recovery)
    print(src.session_id, status.phase)
    return int(status.phase != Phase.COMPLETED)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
