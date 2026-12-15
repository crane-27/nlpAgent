"""Built-in reusable prompt skills shipped with CiteTrace."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

SKILLS_DIR = Path(__file__).resolve().parent


@lru_cache(maxsize=16)
def load_skill(name: str) -> str:
    """Load a Markdown skill document from ``src/skills/<name>.md``."""
    stem = name[:-3] if name.endswith(".md") else name
    path = SKILLS_DIR / f"{stem}.md"
    if not path.is_file():
        raise FileNotFoundError(f"Skill not found: {path}")
    return path.read_text(encoding="utf-8").strip()


__all__ = ["SKILLS_DIR", "load_skill"]
