"""D1/D4/D5: relation semantics and quote rules in the recording prompt.

These tests only inspect ``RecordingEvidencePhase.system_prompt`` text.  They
guard against a future prompt edit silently dropping the relation definitions
or the source/hash rules that ``record_evidence`` relies on.
"""

from __future__ import annotations

import pytest

from src.core.models import Relation
from src.core.phases import RecordingEvidencePhase

RELATION_NAMES = [relation.value for relation in Relation]

# relation -> keywords that must appear in that relation's definition line.
RELATION_KEYWORDS = {
    "method_use": ("方法", "算法"),
    "extension": ("扩展", "改进"),
    "positive_evaluation": ("正面评价",),
    "data_reuse": ("数据集",),
    "background": ("背景", "相关工作"),
    "limitation": ("局限",),
    "unknown": ("无法",),
}

DEFINITIONS_HEADER = "relation 语义定义"
CONSTRAINTS_HEADER = "relation 选择约束"


@pytest.fixture(scope="module")
def prompt() -> str:
    return RecordingEvidencePhase().system_prompt


def _relation_definitions(prompt: str) -> dict[str, str]:
    """Map each relation name to its definition line."""

    start = prompt.index(DEFINITIONS_HEADER)
    end = prompt.index(CONSTRAINTS_HEADER, start)
    block = prompt[start:end]
    definitions: dict[str, str] = {}
    for line in block.splitlines():
        stripped = line.lstrip("- ").strip()
        for name in RELATION_NAMES:
            if stripped.startswith(f"{name}："):
                definitions[name] = stripped
    return definitions


def test_all_seven_relations_named_in_prompt(prompt: str) -> None:
    missing = [name for name in RELATION_NAMES if name not in prompt]
    assert missing == []
    assert len(RELATION_NAMES) == 7


def test_relation_definition_lines_complete(prompt: str) -> None:
    definitions = _relation_definitions(prompt)
    assert sorted(definitions) == sorted(RELATION_NAMES)
    for name, keywords in RELATION_KEYWORDS.items():
        line = definitions[name]
        for keyword in keywords:
            assert keyword in line, f"{name} definition lacks {keyword!r}: {line}"


@pytest.mark.parametrize(
    "phrase",
    [
        "一条证据只选一个主 relation",
        "只有确实同时成立才可多选",
        "禁止 positive_evaluation + limitation",
        "unknown 只能单独使用",
        "metadata_only",
        "method_use 不等于正面评价",
        "background 不能写成正面",
        "is_influential=true 不是“正向”证据",
        "OpenAlex-only",
        "不能凭标题猜测",
        "摘要证据（abstract）不能标",
        "positive_evaluation 必须有 fulltext quote",
        "quote 必须直接支持 claim_zh",
        "不能从全文随便截一句无关的话",
        "优先选择包含引用陈述、评价、方法使用、局限说明的句子",
    ],
)
def test_constraint_phrases_present(prompt: str, phrase: str) -> None:
    assert phrase in prompt


def test_abstract_cannot_carry_fulltext_only_relations(prompt: str) -> None:
    line = next(
        line for line in prompt.splitlines() if "摘要证据" in line
    )
    for name in ("positive_evaluation", "method_use", "extension", "limitation"):
        assert name in line
    assert "fulltext" in line


def test_original_source_and_hash_rules_survive(prompt: str) -> None:
    expected = [
        "quote 必须逐字来自工具返回，不得改写",
        "record_sha256",
        "abstract_sha256",
        "text_sha256",
        "metadata_only 证据只能使用 relations=['unknown']",
        "needs_review=true",
        "quote 必须为空字符串",
        "search_within_paper",
        "get_fulltext",
        "author_assessment 必须原样传入",
        "诺贝尔奖",
        "图灵奖",
        "院士",
        "Fellow",
        "不要编造 paper_id、hash 或引文",
    ]
    missing = [phrase for phrase in expected if phrase not in prompt]
    assert missing == []


def test_prompt_mentions_allowed_relation_vocabulary_only(prompt: str) -> None:
    """No stray relation labels (e.g. ``cites``) leak into the definitions."""

    definitions = _relation_definitions(prompt)
    for name in definitions:
        assert name in RELATION_NAMES
