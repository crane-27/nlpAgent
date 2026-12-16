from __future__ import annotations

from pathlib import Path

import pytest

from src.core.errors import InvalidArgument, NotFound
from src.core.session import SessionStore
from src.mcp_tools.report import WriterServiceImpl
from src.mcp_tools.report_rules import validate_report
from src.mcp_tools.runtime import Runtime, RuntimeConfig
from src.mcp_tools.schemas import EditReportInput, ReadReportInput, WriteReportInput
from src.utils import sha256_text

pytestmark = pytest.mark.anyio

SESSION_ID = "ses_writer001"


def _evidence() -> list[dict]:
    return [
        {
            "evidence_id": "E0001",
            "session_id": SESSION_ID,
            "target": {"paper_id": "doi:10.1/x", "title": "X"},
            "citing": {"paper_id": "doi:10.1/y", "title": "Y", "year": 2024},
            "status": "verified",
            "verification": "fulltext",
            "relations": ["method_use"],
            "quote": "we adopt the method",
            "claim_zh": "采用了该方法",
            "author_assessment": {
                "authors": [
                    {
                        "name": "Ada Lovelace",
                        "author_id": "openalex:A1",
                        "h_index": 45,
                        "cited_by_count": 8000,
                    }
                ],
                "paper": {"cited_by_count": 120, "cited_by_percentile_year": 95},
                "signals": ["author_h_index>=30"],
                "is_high_impact_proxy": True,
                "source": "openalex",
            },
            "source": {"url": "https://example.invalid/x", "text_sha256": "sha256:t"},
        },
        {
            "evidence_id": "E0002",
            "session_id": SESSION_ID,
            "target": {"paper_id": "doi:10.1/x", "title": "X"},
            "citing": {"paper_id": "doi:10.1/z", "title": "Z", "year": 2025},
            "status": "needs_review",
            "verification": "metadata_only",
            "relations": ["unknown"],
            "quote": "",
            "claim_zh": "未核查",
        },
        {
            "evidence_id": "E0003",
            "session_id": SESSION_ID,
            "target": {"paper_id": "doi:10.1/x", "title": "X"},
            "citing": {"paper_id": "doi:10.1/w", "title": "W", "year": 2022},
            "status": "verified",
            "verification": "abstract",
            "relations": ["background"],
            "quote": "background context",
            "claim_zh": "背景引用",
            "source": {"url": "https://example.invalid/w", "abstract_sha256": "sha256:a"},
        },
    ]


VALID_REPORT = """# 目标学者引用影响力调研

## 1. 调研范围与方法

方法 [E0001]

## 2. 学者消歧与代表作

Ada

## 3. 逐篇代表作的被引分析

### 3.1 Work One

#### 3.1.1 检索与覆盖

scanned=10 returned=5

#### 3.1.2 实质性正向

采用了方法 [E0001]

#### 3.1.3 背景/局限

背景 [E0003]

#### 3.1.4 未能核查

未核查 [E0002]

### 3.2 Work Two

#### 3.2.1 检索与覆盖

scanned=0 returned=0

## 4. 高影响力引用者观察

high impact [E0001]

## 5. 覆盖统计与限制

限制 [E0002]

## 6. 证据表

| evidence | status |
| --- | --- |
| [E0001] | verified |
| [E0002] | needs_review 未验证 |

## 7. 关键决策复盘

人工 [E9999]
"""


def _setup(tmp_path: Path) -> tuple[SessionStore, WriterServiceImpl]:
    runs = tmp_path / "runs"
    store = SessionStore.create(runs, SESSION_ID)
    store.write_document(
        "evidence.json", {"session_id": SESSION_ID, "evidence": _evidence()}
    )
    runtime = Runtime(RuntimeConfig(runs_dir=runs, cache_dir=tmp_path / "cache"))
    return store, WriterServiceImpl(runtime, session_id=SESSION_ID)


def _write(markdown: str, *, overwrite: bool = False) -> WriteReportInput:
    return WriteReportInput(
        session_id=SESSION_ID, markdown=markdown, overwrite=overwrite
    )


def _reason_set(exc) -> set[str]:
    error = exc.value if hasattr(exc, "value") else exc
    return {item["reason"] for item in error.details.get("issues", [])}


def _issue_sections(exc, reason: str) -> set[str]:
    error = exc.value if hasattr(exc, "value") else exc
    return {
        item["section"]
        for item in error.details.get("issues", [])
        if item["reason"] == reason
    }


async def test_write_report_rejects_other_session(tmp_path: Path) -> None:
    store, _writer = _setup(tmp_path)
    other = SessionStore.create(tmp_path / "runs", "ses_writer002")
    writer = WriterServiceImpl(
        _writer.runtime, session_id=SESSION_ID
    )

    with pytest.raises(InvalidArgument) as exc:
        await writer.write_report(
            WriteReportInput(
                session_id=other.session_id,
                markdown=VALID_REPORT,
            )
        )

    assert exc.value.details["reason"] == "session_mismatch"
    assert not (other.root / "report.md").exists()
    assert not (store.root / "report.md").exists()


async def test_write_report_requires_required_sections(tmp_path: Path) -> None:
    _store, writer = _setup(tmp_path)
    markdown = "## 1. 调研范围与方法\n\n方法 [E0001]\n"

    with pytest.raises(InvalidArgument) as exc:
        await writer.write_report(_write(markdown))

    reasons = _reason_set(exc.value)
    assert "missing_section" in reasons
    assert {"2", "3", "5", "6"} == _issue_sections(exc.value, "missing_section")


async def test_write_report_rejects_short_evidence_id(tmp_path: Path) -> None:
    _store, writer = _setup(tmp_path)
    markdown = VALID_REPORT.replace("[E0001]", "[E1]", 1)

    with pytest.raises(InvalidArgument) as exc:
        await writer.write_report(_write(markdown))

    unknown = [
        item
        for item in exc.value.details["issues"]
        if item["reason"] == "unknown_evidence"
    ]
    assert unknown == [
        {"section": "1", "evidence_id": "E1", "reason": "unknown_evidence"}
    ]


async def test_write_report_accepts_full_matrix(tmp_path: Path) -> None:
    store, writer = _setup(tmp_path)

    result = await writer.write_report(_write(VALID_REPORT))

    assert set(result.data["cited_evidence_ids"]) == {"E0001", "E0002", "E0003"}
    assert result.data["warnings"] == []
    assert result.data["bytes"] == len(VALID_REPORT.encode("utf-8"))
    assert (store.root / "report.md").read_text(encoding="utf-8") == VALID_REPORT


@pytest.mark.parametrize(
    ("find", "replace", "expected_reasons"),
    [
        (
            "采用了方法 [E0001]",
            "采用了方法 [E0002]",
            {
                "needs_review_forbidden",
                "metadata_only_forbidden",
                "unknown_relation_forbidden",
                "no_verified_evidence",
            },
        ),
        (
            "背景 [E0003]",
            "背景 [E0002]",
            {
                "needs_review_forbidden",
                "metadata_only_forbidden",
                "unknown_relation_forbidden",
            },
        ),
        (
            "high impact [E0001]",
            "high impact [E0002]",
            {
                "needs_review_forbidden",
                "metadata_only_forbidden",
                "unknown_relation_forbidden",
                "section_requires_verified",
            },
        ),
        (
            "| [E0002] | needs_review 未验证 |",
            "| [E0002] | needs_review |",
            {"needs_review_not_marked"},
        ),
        (
            "## 1. 调研范围与方法\n\n方法 [E0001]",
            "## 1. 调研范围与方法\n\n方法 [E0002]",
            {
                "needs_review_forbidden",
                "metadata_only_forbidden",
                "unknown_relation_forbidden",
            },
        ),
    ],
)
async def test_write_report_rejects_matrix_violations(
    tmp_path: Path,
    find: str,
    replace: str,
    expected_reasons: set[str],
) -> None:
    _store, writer = _setup(tmp_path)
    assert find in VALID_REPORT
    markdown = VALID_REPORT.replace(find, replace, 1)

    with pytest.raises(InvalidArgument) as exc:
        await writer.write_report(_write(markdown))

    assert expected_reasons <= _reason_set(exc.value)


async def test_write_report_requires_bound_session(tmp_path: Path) -> None:
    store, _writer = _setup(tmp_path)
    unbound = WriterServiceImpl(
        Runtime(
            RuntimeConfig(
                runs_dir=store.runs_dir, cache_dir=tmp_path / "cache"
            )
        )
    )

    with pytest.raises(InvalidArgument) as exc:
        await unbound.write_report(_write(VALID_REPORT))

    assert exc.value.details["reason"] == "session_id_required"
    assert not (store.root / "report.md").exists()


async def test_write_report_allows_evidence_without_coverage_block(tmp_path: Path) -> None:
    _store, writer = _setup(tmp_path)
    markdown = VALID_REPORT.replace(
        "#### 3.1.1 检索与覆盖\n\nscanned=10 returned=5\n\n", "", 1
    )

    await writer.write_report(_write(markdown))


async def test_write_report_rejects_missing_work_evidence(tmp_path: Path) -> None:
    _store, writer = _setup(tmp_path)
    extra = """### 3.3 Work Three

#### 3.3.1 检索与覆盖

scanned=3 returned=2

"""
    markdown = VALID_REPORT.replace(
        "## 4. 高影响力引用者观察", extra + "## 4. 高影响力引用者观察", 1
    )

    with pytest.raises(InvalidArgument) as exc:
        await writer.write_report(_write(markdown))

    assert "section_missing_evidence" in _reason_set(exc.value)
    assert "3.3" in _issue_sections(exc.value, "section_missing_evidence")


async def test_write_report_unknown_evidence_id(tmp_path: Path) -> None:
    _store, writer = _setup(tmp_path)
    markdown = VALID_REPORT.replace(
        "| [E0001] | verified |", "| [E9999] | verified |", 1
    )

    with pytest.raises(InvalidArgument) as exc:
        await writer.write_report(_write(markdown))

    assert "unknown_evidence" in _reason_set(exc.value)
    unknown = [
        item
        for item in exc.value.details["issues"]
        if item["reason"] == "unknown_evidence"
    ]
    assert unknown == [
        {"section": "6", "evidence_id": "E9999", "reason": "unknown_evidence"}
    ]


async def test_write_report_refuses_overwrite_and_preserves_original(
    tmp_path: Path,
) -> None:
    store, writer = _setup(tmp_path)
    await writer.write_report(_write(VALID_REPORT))

    with pytest.raises(InvalidArgument):
        await writer.write_report(_write("# replaced\n\n[E0001]\n"))

    assert (store.root / "report.md").read_text(encoding="utf-8") == VALID_REPORT


async def test_write_report_invalid_overwrite_preserves_original(tmp_path: Path) -> None:
    store, writer = _setup(tmp_path)
    await writer.write_report(_write(VALID_REPORT))
    invalid = VALID_REPORT.replace("采用了方法 [E0001]", "采用了方法 [E0002]", 1)

    with pytest.raises(InvalidArgument):
        await writer.write_report(_write(invalid, overwrite=True))

    assert (store.root / "report.md").read_text(encoding="utf-8") == VALID_REPORT


async def test_write_report_enforces_200kb(tmp_path: Path) -> None:
    store, writer = _setup(tmp_path)
    await writer.write_report(_write(VALID_REPORT))
    oversized = "测" * 100_000  # 300 KB of UTF-8, under Pydantic's char limit

    with pytest.raises(InvalidArgument) as exc:
        await writer.write_report(_write(oversized, overwrite=True))

    assert exc.value.details["max_bytes"] == 200 * 1024
    assert exc.value.details["bytes"] > 200 * 1024
    assert (store.root / "report.md").read_text(encoding="utf-8") == VALID_REPORT


async def test_read_report_paginates(tmp_path: Path) -> None:
    _store, writer = _setup(tmp_path)
    await writer.write_report(_write(VALID_REPORT))

    chunks: list[str] = []
    offset = 0
    pages = 0
    while True:
        result = await writer.read_report(
            ReadReportInput(session_id=SESSION_ID, offset=offset, max_chars=37)
        )
        chunks.append(result.data["content"])
        assert result.data["bytes"] == len(VALID_REPORT.encode("utf-8"))
        assert result.data["sha256"] == sha256_text(VALID_REPORT)
        pages += 1
        if not result.data["truncated"]:
            assert result.data["next_offset"] is None
            break
        assert result.data["next_offset"] == offset + 37
        offset = result.data["next_offset"]

    assert pages > 1
    assert "".join(chunks) == VALID_REPORT


async def test_read_report_missing_is_not_found(tmp_path: Path) -> None:
    _store, writer = _setup(tmp_path)

    with pytest.raises(NotFound):
        await writer.read_report(ReadReportInput(session_id=SESSION_ID))


async def test_edit_report_literal_replacement(tmp_path: Path) -> None:
    store, writer = _setup(tmp_path)
    await writer.write_report(_write(VALID_REPORT))

    result = await writer.edit_report(
        EditReportInput(
            session_id=SESSION_ID,
            find="returned=5",
            replace="returned=6",
            expected_count=1,
        )
    )

    assert result.data["replacements"] == 1
    text = (store.root / "report.md").read_text(encoding="utf-8")
    assert "returned=5" not in text
    assert "returned=6" in text


async def test_edit_report_rolls_back_when_invalid(tmp_path: Path) -> None:
    store, writer = _setup(tmp_path)
    await writer.write_report(_write(VALID_REPORT))
    find = "## 4. 高影响力引用者观察\n\nhigh impact [E0001]"
    replace = "## 4. 高影响力引用者观察\n\nhigh impact [E0002]"

    with pytest.raises(InvalidArgument) as exc:
        await writer.edit_report(
            EditReportInput(
                session_id=SESSION_ID,
                find=find,
                replace=replace,
                expected_count=1,
            )
        )

    assert "section_requires_verified" in _reason_set(exc.value)
    assert (store.root / "report.md").read_text(encoding="utf-8") == VALID_REPORT
    assert list(store.root.glob(".report.md.*.tmp")) == []


async def test_edit_report_count_mismatch_preserves_original(tmp_path: Path) -> None:
    store, writer = _setup(tmp_path)
    await writer.write_report(_write(VALID_REPORT))

    with pytest.raises(InvalidArgument) as exc:
        await writer.edit_report(
            EditReportInput(
                session_id=SESSION_ID,
                find="returned=5",
                replace="returned=6",
                expected_count=2,
            )
        )

    assert exc.value.details["actual_count"] == 1
    assert (store.root / "report.md").read_text(encoding="utf-8") == VALID_REPORT


async def test_edit_report_missing_is_not_found(tmp_path: Path) -> None:
    _store, writer = _setup(tmp_path)

    with pytest.raises(NotFound):
        await writer.edit_report(
            EditReportInput(session_id=SESSION_ID, find="x", replace="y")
        )


def test_unknown_relation_in_section_6_requires_metadata_only() -> None:
    evidence = _evidence() + [
        {
            "evidence_id": "E0004",
            "session_id": SESSION_ID,
            "status": "verified",
            "verification": "fulltext",
            "relations": ["unknown"],
        }
    ]
    markdown = VALID_REPORT.replace("| [E0001] | verified |", "| [E0004] | verified |", 1)

    validation = validate_report(markdown, evidence, session_id=SESSION_ID)

    assert not validation.ok
    assert any(
        issue.reason == "unknown_relation_forbidden"
        and issue.section == "6"
        and issue.evidence_id == "E0004"
        for issue in validation.issues
    )


def test_writer_and_finalizer_reject_missing_evidence_status() -> None:
    evidence = [{"evidence_id": "E0001", "relations": ["background"], "verification": "abstract"}]

    validation = validate_report(VALID_REPORT, evidence, session_id=SESSION_ID)

    assert not validation.ok
    assert any(
        issue.reason == "invalid_evidence_status"
        and issue.evidence_id == "E0001"
        for issue in validation.issues
    )


def test_section4_honorific_claims_require_verified_source() -> None:
    report = VALID_REPORT.replace(
        "high impact [E0001]",
        "该引用者是诺贝尔奖得主、Fellow [E0001]",
    )
    result = validate_report(report, _evidence(), session_id=SESSION_ID)
    assert not result.ok
    assert any(i.reason == "unverified_honorific" for i in result.issues)
