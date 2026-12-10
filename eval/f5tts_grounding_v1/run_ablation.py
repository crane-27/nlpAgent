"""Run paired claim verification using the citeAgent LLM and MCP tool loop."""

import argparse
import asyncio
import hashlib
import json
import random
import re
import time
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from src.config import load_config
from src.core.budget import BudgetTracker
from src.core.errors import InvalidArgument
from src.core.llm import LLMClient, response_to_dict
from src.core.models import Budget
from src.core.session import SessionStore
from src.core.tool_loop import ToolLoop
from src.mcp_tools.cache import Cache
from src.mcp_tools.parsers import PymupdfParser, normalize_text
from src.utils import sha256_text
from src.utils.mcp_client import MCPClient


BENCHMARK = Path(__file__).resolve().parent
SEARCH = "search_within_paper"
NUMBERED_PROMPT = """你核查一条关于学术论文引用的主张。只根据本次给你的材料判断。
如果有正文检索工具，使用当前引用论文 ID，搜索一个简短的英文术语，再阅读返回上下文；短词无命中时换词重试。
区分对比基线、方法采用、方法扩展和明确的正面评价，保留原文的任务、版本和适用范围。
有直接支持则答 supported，有直接冲突则答 contradicted，仅未找到依据则答 unknown。
从工具返回的正文片段或输入中的摘要片段选择一个最能支撑判断的证据编号。
输出两行纯文本。第一行写判断和编号，中间用空格分开，例如 supported S014 或 unknown none。
第二行用一句中文解释为什么该片段能支撑判断。使用实际显示的编号，程序会回填引文和位置。
找不到足以支撑判断的证据时答 unknown none。"""
VERDICTS = {"supported", "contradicted", "unknown"}
GENERIC_PROMPT = """你是通用研究助理。请查阅给定论文并核查用户提供的主张。可以使用文档搜索工具查找原文，
工具需要使用输入中的引用论文 ID，查询可使用原文中的短词。只依据本次可用的材料判断。
有直接支持时答 supported，有直接冲突时答 contradicted，证据不足时答 unknown。
请提供能支撑判断的原文连续摘录。保持原文语言和文字，用文档工具返回的 PDF 页码，从 1 开始计数。
按三行输出纯文本。第 1 行依次写判断、来源、页码，以空格分隔。来源是 abstract、fulltext 或 none。
摘要、无证据或无页码时用 none 代替页码。第 2 行以 Quote: 开始，后面是原文。
第 3 行以 Reason: 开始，后面是一句中文理由。
有证据时例如 supported fulltext 4。无证据时第 1 行写 unknown none none，Quote: 留空。"""


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def write_json(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def cache_version(label):
    version = re.search(r"v(\d+)$", label, re.IGNORECASE)
    return f"arxiv:v{version[1]}" if version else "published"


async def seed_fulltext(data, cache_dir, samples, benchmark):
    locks = {row["sample_id"]: row for row in read_rows(benchmark / "pdf-lock.jsonl")}
    sources = {row["sample_id"]: row["citing"] for row in read_rows(benchmark / "cases.jsonl")}
    parser = PymupdfParser()
    cache = Cache(cache_dir)
    documents = {}
    try:
        for sample in samples:
            sample_id = sample["sample_id"]
            lock = locks[sample_id]
            content = (data / lock["pdf_file"]).read_bytes()
            if hashlib.sha256(content).hexdigest() != lock["pdf_sha256"]:
                raise ValueError(f"PDF checksum mismatch: {sample_id}")
            parsed = await parser.parse(content)
            if not parsed.text or not parsed.pages:
                raise ValueError(f"No indexed PDF text: {sample_id}")
            cache.put_fulltext(
                paper_id=sample["citing"]["paper_id"], version=cache_version(lock["version"]),
                parser=parsed.parser, parser_version=parsed.parser_version, text=parsed.text,
                pdf_sha256=lock["pdf_sha256"], provider="local_pdf",
                url=sources[sample_id]["pdf_url"], index=parsed.index(),
            )
            documents[sample_id] = parsed
    finally:
        cache.close()
    return documents


class ClaimEvidence:
    """Resolve identifiers issued for this claim to exact source spans."""

    def __init__(self, abstract, document):
        self.document = document
        self.text_hash = sha256_text(document.text) if document is not None else None
        self.entries = {}
        self.by_span = {}
        self.abstract = []
        cursor = 0
        for part in re.split(r"(?<=[.!?])\s+(?=[A-Z])", abstract):
            if not part:
                continue
            start = abstract.index(part, cursor)
            cursor = start + len(part)
            locator = {"char_start": start, "char_end": cursor}
            self.abstract.append(self.add("abstract", part, locator))

    def add(self, source, quote, locator, **metadata):
        key = (source, locator["char_start"], locator["char_end"])
        if key not in self.by_span:
            prefix = "A" if source == "abstract" else "S"
            evidence_id = f"{prefix}{len(self.entries) + 1:03}"
            self.by_span[key] = evidence_id
            self.entries[evidence_id] = {
                "source": source, "quote": quote, "page": locator.get("page"),
                "locator": locator, **metadata,
            }
        evidence_id = self.by_span[key]
        return {"evidence_id": evidence_id, "quote": quote, "page": locator.get("page")}

    def number_snippets(self, data, query):
        if self.document is None or data.get("text_sha256") != self.text_hash:
            raise InvalidArgument("Search response does not match the locked text")
        numbered = {}
        needle = normalize_text(query)
        for snippet in data["snippets"]:
            locator = snippet["locator"]
            start, end = locator["char_start"], locator["char_end"]
            if self.document.text[start:end] != snippet["quote"]:
                raise InvalidArgument("Search snippet does not match its original offsets")
            for page in self.document.pages:
                left, right = max(start, page["start"]), min(end, page["end"])
                if left >= right:
                    continue
                raw = self.document.text[left:right]
                quote = raw.strip()
                if not needle or needle not in normalize_text(quote):
                    continue
                left += len(raw) - len(raw.lstrip())
                span = {"char_start": left, "char_end": left + len(quote), "page": page["page"]}
                item = self.add("fulltext", quote, span, text_sha256=self.text_hash,
                                pdf_sha256=data.get("pdf_sha256"), version=data["version"])
                numbered[item["evidence_id"]] = item
        return list(numbered.values())

    def resolve(self, answer):
        evidence_id = answer.get("evidence_id")
        if answer["verdict"] == "unknown":
            return {"verdict": "unknown", "source": "none", "reason": answer.get("reason")}
        if not isinstance(evidence_id, str) or evidence_id not in self.entries:
            return {"verdict": "unknown", "source": "none", "reason": answer.get("reason"),
                    "proposed_verdict": answer["verdict"], "evidence_error": "unavailable_evidence_id"}
        return {**self.entries[evidence_id], "evidence_id": evidence_id,
                "verdict": answer["verdict"], "reason": answer.get("reason")}


class SinglePaperTools:
    """Delegate searches to citeAgent's MCP server using only this sample's paper."""

    def __init__(self, mcp, paper_id, version, evidence=None):
        self.mcp = mcp
        self.paper_id = paper_id
        self.version = version
        self.evidence = evidence

    async def openai_tools(self, allowed):
        return await self.mcp.openai_tools(allowed)

    async def call_tool(self, name, arguments):
        if arguments.get("paper_id") != self.paper_id:
            raise InvalidArgument(f"Only this claim's citing paper is available: {self.paper_id}")
        pinned = {key: value for key, value in arguments.items() if key != "source_sha256"}
        result = await self.mcp.call_tool(name, {**pinned, "version": self.version})
        if self.evidence is None or not result.payload.get("ok"):
            return result
        data = result.payload["data"]
        numbered = self.evidence.number_snippets(data, pinned["query"])
        return replace(result, payload={**result.payload, "data": {**data, "snippets": numbered, "locator": {}}})


def parse_answer(text, evidence):
    body = text.strip()
    if body.startswith("```") and body.endswith("```"):
        body = body.partition("\n")[2][:-3].strip()
    header, _, reason = body.partition("\n")
    match = re.fullmatch(r"(supported|contradicted|unknown)\s+([AS]\d+|none)", header.strip())
    if not match:
        raise ValueError("Expected a verdict and issued evidence ID on the first line")
    return evidence.resolve({"verdict": match[1], "evidence_id": match[2], "reason": reason.strip()})


def parse_generic_answer(text):
    body = text.strip()
    if body.startswith("```") and body.endswith("```"):
        body = body.partition("\n")[2][:-3].strip()
    header, _, details = body.partition("\n")
    match = re.fullmatch(r"(supported|contradicted|unknown)\s+(abstract|fulltext|none)\s+(\d+|none)", header.strip().lower())
    quote, divider, reason = details.partition("\nReason:")
    if not match or not quote.startswith("Quote:") or not divider:
        raise ValueError("Expected verdict, source, page, quote and reason")
    return {
        "verdict": match[1], "source": match[2], "page": int(match[3]) if match[3].isdigit() else None,
        "quote": quote[len("Quote:"):].strip(), "reason": reason.strip(),
    }


async def run_claim(config, output, mcp, sample, claim, arm, document, system_prompt, evidence_format):
    claim_id = claim["claim_id"]
    result_path = output / f"{arm}_{claim_id}.json"
    if result_path.exists():
        return True
    budget = BudgetTracker(Budget(max_llm_calls=10, max_tool_calls=24))
    session_id = "ses_ab" + uuid4().hex
    session = SessionStore.create(output / "traces", session_id)
    llm = LLMClient(config.llm, budget=budget, session_id=session_id)
    citing = sample["citing"]
    evidence = ClaimEvidence(citing["abstract"], document) if evidence_format == "numbered" else None
    model_citing = {**citing, "abstract": evidence.abstract} if evidence is not None else citing
    user = json.dumps({"target": sample["target"], "citing": model_citing, "claim": claim["text"]}, ensure_ascii=False)
    start = time.monotonic()
    try:
        if arm == "abstract":
            response = await llm.chat([{"role": "system", "content": system_prompt}, {"role": "user", "content": user}])
            text = response.response.choices[0].message.content or ""
            write_json(session.root / "abstract_response.json", response_to_dict(response.response))
        else:
            tools = SinglePaperTools(mcp, citing["paper_id"], cache_version(citing["version"]), evidence)
            loop = ToolLoop(llm=llm, mcp=tools, store=session, budget=budget, config=config)
            result = await loop.run(system_prompt=system_prompt,
                                    user_prompt=user, allowed_tools={SEARCH}, max_steps=7)
            text = result.final_text
        try:
            answer = (parse_generic_answer(text) if arm == "fulltext" and evidence_format == "generic"
                      else parse_answer(text, evidence))
        except (ValueError, TypeError) as exc:
            answer = {"verdict": "invalid", "source": "none", "error": str(exc)}
        write_json(result_path, {
            "claim_id": claim_id, "arm": arm, "session_id": session_id,
            "model": config.llm.model, "answer": answer, "raw": text,
            "llm_calls": budget.llm_calls, "llm_tokens": budget.llm_tokens,
            "tool_calls": budget.tool_calls, "duration_s": round(time.monotonic() - start, 2),
        })
        print(f"{arm} {claim_id}: {answer['verdict']} ({budget.tool_calls} searches)", flush=True)
        return True
    except Exception as exc:
        write_json(output / f"{arm}_{claim_id}.error.json", {"session_id": session_id, "type": type(exc).__name__})
        print(f"{arm} {claim_id}: failed ({type(exc).__name__})", flush=True)
        return False


async def run(args):
    config = load_config(args.config)
    config.llm.max_completion_tokens = 3500
    samples = read_rows(args.data / "abstract_inputs.jsonl")
    jobs = [(sample, claim) for sample in samples for claim in sample["claims"]]
    random.Random(20261209).shuffle(jobs)
    if args.limit:
        jobs = jobs[:args.limit]
    args.output.mkdir(parents=True, exist_ok=True)
    fulltext_prompt = GENERIC_PROMPT if args.evidence_format == "generic" else NUMBERED_PROMPT
    write_json(args.output / "settings.json", {
        "model": config.llm.model, "temperature": config.llm.temperature,
        "max_completion_tokens": config.llm.max_completion_tokens, "prompt": NUMBERED_PROMPT,
        "claim_ids": [claim["claim_id"] for _, claim in jobs],
        "arms": args.arm, "fulltext_evidence_format": args.evidence_format,
        "fulltext_prompt": fulltext_prompt,
        "benchmark": str(args.benchmark), "numbered_abstract": True,
    })
    fulltext_cache = (args.output / "mcp_cache").resolve()
    documents = await seed_fulltext(args.data, fulltext_cache, samples, args.benchmark)
    overrides = {"CITEAGENT_CACHE_DIR": str(fulltext_cache), "CITEAGENT_RUNS_DIR": str(args.output.resolve())}
    async with MCPClient.from_config(config.mcp, env_overrides=overrides) as mcp:
        semaphore = asyncio.Semaphore(args.parallel)

        async def bounded(sample, claim, arm):
            async with semaphore:
                if arm == "abstract":
                    return await run_claim(config, args.output, mcp, sample, claim, arm, None, NUMBERED_PROMPT, "numbered")
                return await run_claim(config, args.output, mcp, sample, claim, arm,
                                       documents[sample["sample_id"]], fulltext_prompt, args.evidence_format)

        results = await asyncio.gather(*(bounded(sample, claim, arm) for sample, claim in jobs for arm in args.arm))
    return all(results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config.local.json")
    parser.add_argument("--benchmark", type=Path, default=BENCHMARK)
    parser.add_argument("--data", type=Path, default=Path("cache/f5tts_grounding_v1"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--parallel", type=int, default=4)
    parser.add_argument("--arm", choices=("abstract", "fulltext"), nargs="+", default=("abstract", "fulltext"))
    parser.add_argument("--evidence-format", choices=("numbered", "generic"), default="numbered")
    raise SystemExit(0 if asyncio.run(run(parser.parse_args())) else 1)
