"""Prepare the fixed Chen Lu corpus for the existing full-text ablation runner."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
from pathlib import Path

from eval.f5tts_grounding_v1.run_ablation import read_rows
from src.mcp_tools.http import HttpClient


BENCHMARK = Path(__file__).resolve().parent


async def prepare(data_dir: Path, pdf_cache: Path) -> None:
    cases = BENCHMARK / "cases.jsonl"
    sources = {row["sample_id"]: row["citing"]["pdf_url"] for row in read_rows(cases)}
    data_dir.mkdir(parents=True, exist_ok=True)
    http = HttpClient()
    for lock in read_rows(BENCHMARK / "pdf-lock.jsonl"):
        digest = lock["pdf_sha256"]
        dest = data_dir / lock["pdf_file"]
        cached = pdf_cache / f"{digest}.pdf"
        if dest.is_file():
            pdf = dest.read_bytes()
        elif cached.is_file():
            pdf = cached.read_bytes()
        else:
            pdf, _ = await http.get_bytes(sources[lock["sample_id"]], timeout_s=30)
        if hashlib.sha256(pdf).hexdigest() != digest:
            raise ValueError(f"{lock['sample_id']}: PDF differs from the locked version ({digest})")
        if not dest.is_file():
            dest.write_bytes(pdf)
    (data_dir / "abstract_inputs.jsonl").write_bytes(cases.read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("cache/chenlu_fulltext_v1"))
    parser.add_argument("--pdf-cache", type=Path, default=Path("cache/pdfs"))
    args = parser.parse_args()
    asyncio.run(prepare(args.data, args.pdf_cache))
