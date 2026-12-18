"""Build a frozen discovery index from existing CiteTrace ZIP bundles."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path, PurePosixPath
import shutil
from zipfile import ZipFile

from src.mcp_tools.cache import cached_fulltext_hashes
from src.mcp_tools.ids import canonical_paper_id

SCHOLARS = ("chenlu", "wangrui", "yukai")
CITATION_FIELDS = ("citing_paper", "contexts", "intents", "is_influential", "source", "fetched_at")
WORK_FIELDS = ("year", "venue", "citation_count", "author_position", "is_corresponding")


def prepare(name: str, zip_dir: Path, output: Path, base: dict, expected: str) -> None:
    bundle = zip_dir / f"{name}.zip"
    with bundle.open("rb") as handle:
        if file_digest(handle, "sha256").hexdigest() != expected:
            raise ValueError(f"{name}: ZIP checksum differs from the experiment input")

    out = output / name
    out.mkdir(parents=True, exist_ok=False)
    with ZipFile(bundle) as archive:
        session = f"{name}/runs/ses_{name}5whv"
        request = json.loads(archive.read(f"{session}/request.json"))
        prior = json.loads(archive.read(f"{session}/citations.json"))
        scholar = json.loads(archive.read(f"{session}/status.json"))["selected_scholar"]
        for member in archive.infolist():
            path = PurePosixPath(member.filename)
            if path.parts[:2] != (name, "cache") or member.is_dir():
                continue
            if any(part in {".", ".."} or chr(92) in part or ":" in part for part in path.parts):
                raise ValueError(f"unsafe archive path: {member.filename}")
            destination = out.joinpath(*path.parts[1:]).resolve()
            if not destination.is_relative_to(out.resolve()):
                raise ValueError(f"unsafe archive path: {member.filename}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, destination.open("wb") as target:
                shutil.copyfileobj(source, target)

    works, citations = [], {}
    for work in prior["works"]:
        paper_id = canonical_paper_id(work["target_paper_id"])
        candidates = [row for row in work["candidates"] if (row.get("citing_paper") or {}).get("paper_id")]
        cache_hits = cached_fulltext_hashes(
            out / "cache", (canonical_paper_id(row["citing_paper"]["paper_id"]) for row in candidates)
        )
        rows = [
            {key: row[key] for key in CITATION_FIELDS if key in row}
            for row in candidates if canonical_paper_id(row["citing_paper"]["paper_id"]) in cache_hits
        ]
        if rows:
            works.append({
                **{key: work[key] for key in WORK_FIELDS}, "paper_id": paper_id,
                "title": work["target_title"], "authors": work.get("target_authors") or [],
            })
            citations[paper_id] = rows
    (out / "request.json").write_text(
        json.dumps({**base, "scholar": request["scholar"]}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (out / "archive-index.json").write_text(
        json.dumps({"scholar": scholar, "works": works, "citations": citations}, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"{name}: {len(works)} archived works, {sum(map(len, citations.values()))} citation pairs")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    directory = Path(__file__).resolve().parent
    checksums = json.loads((directory / "zip-sha256.json").read_text(encoding="utf-8"))
    base = json.loads((directory.parent / "wangrui_plan_c/request.json").read_text(encoding="utf-8"))
    for name in SCHOLARS:
        prepare(name, args.zip_dir, args.output, base, checksums[f"{name}.zip"])


if __name__ == "__main__":
    main()
