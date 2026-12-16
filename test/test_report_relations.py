"""Relation/subsection fit and relation-conflict checks in ``report_rules``.

Positive sections reject non-positive evidence; D3 (contradictory
relations on one evidence record) is a hard error.
"""

from __future__ import annotations

from src.mcp_tools.report_rules import validate_report

SESSION_ID = "ses_relations"


def _report(positive_ref: str = "[E0001]", background_ref: str = "") -> str:
    background_block = (
        f"{background_ref}\n\n" if background_ref else ""
    )
    return f"""# 1 调研范围与方法

方法 [E0001]

## 2 学者消歧与代表作

Ada

## 3 逐篇代表作的被引分析

### 3.1 Work One

#### 3.1.1 检索与覆盖

scanned=10 returned=2

#### 3.1.2 实质性正向

{positive_ref}

#### 3.1.3 背景/局限

{background_block}## 5 覆盖统计与限制

覆盖说明

## 6 证据表

| evidence | status |
| --- | --- |
| [E0001] | verified |

## 7 人工分析

人工
"""


def _evidence(relations_by_id: dict[str, list[str]]) -> list[dict]:
    return [
        {
            "evidence_id": evidence_id,
            "session_id": SESSION_ID,
            "status": "verified",
            "verification": "fulltext",
            "relations": relations,
            "quote": "quoted sentence",
            "claim_zh": "结论",
        }
        for evidence_id, relations in relations_by_id.items()
    ]


def _positive_warnings(warnings: tuple[str, ...], label: str) -> list[str]:
    return [
        warning
        for warning in warnings
        if label in warning and "positive" in warning
    ]


def test_positive_block_rejects_background_only_evidence() -> None:
    evidence = _evidence({"E0001": ["method_use"], "E0002": ["background"]})

    result = validate_report(
        _report(positive_ref="[E0002]"), evidence, session_id=SESSION_ID
    )

    assert not result.ok
    assert any(i.reason == "positive_requires_verified_fulltext_relation" for i in result.issues)
    assert _positive_warnings(result.warnings, "3.1.2")
    assert all("3.1.3" not in warning for warning in result.warnings)


def test_background_block_with_positive_only_evidence_warns() -> None:
    evidence = _evidence(
        {"E0001": ["method_use"], "E0003": ["positive_evaluation"]}
    )

    result = validate_report(
        _report(background_ref="[E0003]"), evidence, session_id=SESSION_ID
    )

    assert result.ok is True
    assert any(
        "3.1.3" in warning and "background/limitation" in warning
        for warning in result.warnings
    )
    assert all("3.1.2" not in warning for warning in result.warnings)


def test_good_report_adds_no_relation_warnings() -> None:
    evidence = _evidence({"E0001": ["method_use"], "E0003": ["background"]})

    result = validate_report(
        _report(background_ref="[E0003]"), evidence, session_id=SESSION_ID
    )

    assert result.ok is True
    assert result.warnings == ()


def test_positive_and_limitation_conflict_is_error() -> None:
    evidence = _evidence(
        {"E0001": ["positive_evaluation", "limitation"]}
    )

    result = validate_report(_report(), evidence, session_id=SESSION_ID)

    assert result.ok is False
    conflicts = [
        issue for issue in result.issues if issue.reason == "conflicting_relations"
    ]
    assert len(conflicts) == 1
    assert conflicts[0].evidence_id == "E0001"
    assert conflicts[0].section is None


def test_unknown_with_concrete_relation_conflicts() -> None:
    evidence = _evidence({"E0001": ["unknown", "method_use"]})

    result = validate_report(_report(), evidence, session_id=SESSION_ID)

    assert result.ok is False
    assert any(
        issue.reason == "conflicting_relations" and issue.evidence_id == "E0001"
        for issue in result.issues
    )


BASE_TEMPLATE = """# 1 调研范围与方法

方法 [E0001]

## 2 学者消歧与代表作

Ada

## 3 逐篇代表作的被引分析

### 3.1 Work One

{blocks}

## 5 覆盖统计与限制

覆盖说明

## 6 证据表

| evidence | status |
| --- | --- |
| [E0001] | verified |

## 7 人工分析

人工
"""


def _metadata_only(evidence: list[dict], evidence_id: str) -> list[dict]:
    for item in evidence:
        if item["evidence_id"] == evidence_id:
            item["status"] = "needs_review"
            item["verification"] = "metadata_only"
            item["quote"] = ""
    return evidence


def test_deep_positive_heading_maps_to_second_level_role() -> None:
    evidence = _evidence({"E0001": ["method_use"], "E0002": ["background"]})
    report = BASE_TEMPLATE.format(
        blocks="#### 3.1.2.1 实质性正向\n\n[E0002]"
    )

    result = validate_report(report, evidence, session_id=SESSION_ID)

    assert not result.ok
    assert any(i.reason == "positive_requires_verified_fulltext_relation" for i in result.issues)
    assert _positive_warnings(result.warnings, "3.1.2")


def test_deep_background_heading_maps_to_second_level_role() -> None:
    evidence = _evidence(
        {"E0001": ["method_use"], "E0003": ["positive_evaluation"]}
    )
    report = BASE_TEMPLATE.format(blocks="#### 3.1.3.1 背景/局限\n\n[E0003]")

    result = validate_report(report, evidence, session_id=SESSION_ID)

    assert result.ok is True
    assert any(
        "3.1.3" in warning and "background/limitation" in warning
        for warning in result.warnings
    )


def test_deep_unverified_heading_allows_metadata_only() -> None:
    evidence = _metadata_only(
        _evidence({"E0001": ["method_use"], "E0002": ["unknown"]}), "E0002"
    )
    report = BASE_TEMPLATE.format(blocks="#### 3.1.4.1 未能核查\n\n[E0002]")

    result = validate_report(report, evidence, session_id=SESSION_ID)

    assert result.ok is True
    assert result.issues == ()


def test_two_level_work_heading_does_not_exempt_metadata_only() -> None:
    evidence = _metadata_only(
        _evidence({"E0001": ["method_use"], "E0002": ["unknown"]}), "E0002"
    )
    blocks = """#### 3.1.2 实质性正向

[E0001]

### 3.4 Work Four

[E0002]"""
    report = BASE_TEMPLATE.format(blocks=blocks)

    result = validate_report(report, evidence, session_id=SESSION_ID)

    assert result.ok is False
    assert any(
        issue.reason == "metadata_only_forbidden"
        and issue.section == "3.4"
        and issue.evidence_id == "E0002"
        for issue in result.issues
    )


def test_coverage_block_allows_unverified_evidence() -> None:
    evidence = _metadata_only(
        _evidence({"E0001": ["method_use"], "E0002": ["unknown"]}), "E0002"
    )
    report = BASE_TEMPLATE.format(
        blocks="#### 3.1.1 检索与覆盖\n\nscanned=10 returned=1 [E0002]"
    )

    result = validate_report(report, evidence, session_id=SESSION_ID)

    assert result.ok is True
    assert result.issues == ()


def test_background_block_with_method_use_only_warns() -> None:
    evidence = _evidence({"E0001": ["method_use"], "E0003": ["method_use"]})
    blocks = """#### 3.1.2 实质性正向

[E0001]

#### 3.1.3 背景/局限

[E0003]"""
    report = BASE_TEMPLATE.format(blocks=blocks)

    result = validate_report(report, evidence, session_id=SESSION_ID)

    assert result.ok is True
    assert any(
        "3.1.3" in warning and "background/limitation" in warning
        for warning in result.warnings
    )


def test_background_block_accepts_mixed_relations() -> None:
    evidence = _evidence(
        {
            "E0001": ["method_use"],
            "E0003": ["background"],
            "E0004": ["positive_evaluation"],
        }
    )
    blocks = """#### 3.1.2 实质性正向

[E0001]

#### 3.1.3 背景/局限

[E0003][E0004]"""
    report = BASE_TEMPLATE.format(blocks=blocks)

    result = validate_report(report, evidence, session_id=SESSION_ID)

    assert result.ok is True
    assert all("3.1.3" not in warning for warning in result.warnings)


def test_positive_block_rejects_empty_relations() -> None:
    evidence = _evidence({"E0001": ["method_use"], "E0002": []})
    blocks = """#### 3.1.2 实质性正向

[E0001]

### 3.2 Work Two

#### 3.2.2 实质性正向

[E0002]"""
    report = BASE_TEMPLATE.format(blocks=blocks)

    result = validate_report(report, evidence, session_id=SESSION_ID)

    assert not result.ok
    assert any(i.reason == "positive_requires_verified_fulltext_relation" for i in result.issues)
    assert all(
        "background/data_reuse only" not in warning for warning in result.warnings
    )
    assert result.warnings == ()
