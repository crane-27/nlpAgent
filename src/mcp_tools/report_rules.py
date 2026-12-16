"""Pure Markdown report validation shared by the Writer MCP and FinalizingPhase.

The rules mirror ``docs/initialPlan.md`` 4.4 / 5.11-5.14 and
``docs/mcp-contracts.md`` 4.3:

* sections 1-6 are validated, section 7 is a human appendix and is ignored;
* every ``[E####]`` must exist in the current session's evidence ledger;
* every representative-work subsection (``3.x``) needs at least one evidence
  reference, unless its ``3.x.1`` coverage block states ``returned=0``;
* the evidence status matrix is enforced per subsection role
  (``3.x.2`` substantive-positive, ``3.x.3`` background/limitation,
  ``3.x.4`` unverified, section 4 high-impact, section 5 coverage,
  section 6 evidence table);
* contradictory relation sets (``positive_evaluation`` + ``limitation``,
  ``unknown`` + a concrete relation) are hard errors;
* positive sections require verified fulltext evidence with a positive relation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from ..core.errors import InvalidArgument

EVIDENCE_REF_RE = re.compile(r"\[E(\d+)\]")
_EVIDENCE_GROUP_RE = re.compile(r"\[(E\d+(?:\s*[,，、]\s*E\d+)*)\]")
_EVIDENCE_ITEM_RE = re.compile(r"E(\d+)")
_HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)\s*$")
_NUMBER_RE = re.compile(r"^(\d+(?:[.．]\d+)*)(?:[.．、]|\s|$)")
_RETURNED_ZERO_RE = re.compile(r"returned\s*=\s*0\b", re.IGNORECASE)

VALIDATED_SECTIONS = frozenset({"1", "2", "3", "4", "5", "6"})
# ``needs_review`` / ``metadata_only`` / ``unknown`` may only appear in
# 3.x.1 (coverage/method-hits block) and 3.x.4, plus sections 5 and 6.
UNVERIFIED_ALLOWED = frozenset({"3.1", "3.4", "5", "6"})
# Relations that justify a ``3.x.2`` substantive-positive block.
POSITIVE_RELATIONS = frozenset({"positive_evaluation", "method_use", "extension"})


@dataclass(frozen=True)
class ReportIssue:
    """One structured validation failure.

    ``section`` is the concrete heading (e.g. ``3.1.2``), ``evidence_id`` the
    offending ``[E####]`` (if any) and ``reason`` a stable machine-readable
    code that the writing model can act on.
    """

    reason: str
    section: str | None = None
    evidence_id: str | None = None
    message: str | None = None

    def to_detail(self) -> dict[str, Any]:
        return {
            "section": self.section,
            "evidence_id": self.evidence_id,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class ReportValidation:
    ok: bool
    issues: tuple[ReportIssue, ...] = ()
    cited_evidence_ids: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    def details(self) -> dict[str, Any]:
        return {
            "issues": [issue.to_detail() for issue in self.issues],
            "cited_evidence_ids": list(self.cited_evidence_ids),
            "warnings": list(self.warnings),
        }

    def to_error(self) -> InvalidArgument:
        return InvalidArgument("report validation failed", details=self.details())

    def raise_if_invalid(self) -> None:
        if not self.ok:
            raise self.to_error()


@dataclass
class _Ref:
    evidence_id: str
    path: tuple[int, ...] | None
    section: str | None
    label: str | None
    line: str


@dataclass
class _Block:
    level: int
    path: tuple[int, ...] | None
    title: str
    lines: list[str]


def _iter_blocks(markdown: str) -> list[_Block]:
    blocks: list[_Block] = []
    current: _Block | None = None
    for line in markdown.splitlines():
        match = _HEADING_RE.match(line)
        if match:
            if current is not None:
                blocks.append(current)
            level = len(match.group(1))
            title = match.group(2).strip()
            number = _NUMBER_RE.match(title)
            path: tuple[int, ...] | None = None
            if number:
                path = tuple(int(part) for part in re.split(r"[.．]", number.group(1)))
            current = _Block(level=level, path=path, title=title, lines=[])
        elif current is not None:
            current.lines.append(line)
    if current is not None:
        blocks.append(current)
    return blocks


def _section_of(path: tuple[int, ...] | None, current: str | None) -> str | None:
    if path and path[0] in range(1, 8):
        return str(path[0])
    return current


def _label_of(path: tuple[int, ...] | None, section: str | None) -> str | None:
    if path:
        return ".".join(str(part) for part in path)
    return section


def _work_key(path: tuple[int, ...] | None) -> str | None:
    if path and len(path) >= 2 and path[0] == 3:
        return f"3.{path[1]}"
    return None


def _role_of(ref: _Ref) -> str | None:
    """Return the matrix role for a reference.

    Standard reports use a ``### 3.<work>`` work heading with
    ``#### 3.<work>.<role>`` subsections, so the role is the third path
    component (``3.1.2`` and ``3.1.2.1`` both mean role ``3.2``).  A two-level
    ``3.x`` heading is a work title, not a role, so references directly below it
    fall back to the generic ``3`` role and get no matrix exemption.
    """

    if ref.section == "3":
        if ref.path and len(ref.path) >= 3 and ref.path[0] == 3:
            return f"3.{ref.path[2]}"
        return "3"
    return ref.section


def _scan(
    markdown: str,
) -> tuple[list[_Ref], set[str], set[str], set[str], set[str]]:
    refs: list[_Ref] = []
    work_subsections: set[str] = set()
    returned_zero: set[str] = set()
    coverage_blocks: set[str] = set()
    top_sections: set[str] = set()
    section: str | None = None
    for block in _iter_blocks(markdown):
        section = _section_of(block.path, section)
        label = _label_of(block.path, section)

        if block.path and len(block.path) == 1 and block.path[0] in range(1, 7):
            top_sections.add(str(block.path[0]))

        work = _work_key(block.path)
        if work is not None:
            work_subsections.add(work)

        # ``3.x.1`` coverage block may explain a work with zero citations.
        if block.path and len(block.path) == 3 and block.path[0] == 3 and block.path[2] == 1:
            coverage_blocks.add(f"3.{block.path[1]}")
            if _RETURNED_ZERO_RE.search("\n".join(block.lines)):
                returned_zero.add(f"3.{block.path[1]}")

        for line in block.lines:
            for group_match in _EVIDENCE_GROUP_RE.finditer(line):
                for item_match in _EVIDENCE_ITEM_RE.finditer(group_match.group(1)):
                    refs.append(
                        _Ref(
                            evidence_id="E" + item_match.group(1),
                            path=block.path,
                            section=section,
                            label=label,
                            line=line,
                        )
                    )
    return refs, work_subsections, returned_zero, coverage_blocks, top_sections


def _evidence_items(evidence: Any) -> list[Mapping[str, Any]]:
    if isinstance(evidence, Mapping):
        raw = evidence.get("evidence")
    else:
        raw = evidence
    if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes, bytearray)):
        return [item for item in raw if isinstance(item, Mapping)]
    return []


def _value(record: Mapping[str, Any], key: str) -> Any:
    value = record.get(key)
    return getattr(value, "value", value)


def _status(record: Mapping[str, Any]) -> str | None:
    value = _value(record, "status")
    return str(value).strip().lower() if value is not None else None


def _verification(record: Mapping[str, Any]) -> str | None:
    value = _value(record, "verification")
    return str(value).strip().lower() if value is not None else None


def _relations(record: Mapping[str, Any]) -> list[str]:
    raw = record.get("relations")
    if not isinstance(raw, (list, tuple)):
        return []
    values: list[str] = []
    for item in raw:
        value = getattr(item, "value", item)
        if value is not None:
            values.append(str(value).strip().lower())
    return values


def _evidence_key(evidence_id: str) -> tuple[int, str]:
    digits = evidence_id[1:] if evidence_id[:1] == "E" else evidence_id
    try:
        return (int(digits), evidence_id)
    except ValueError:
        return (0, evidence_id)


def _subsection_key(value: str) -> tuple[int, ...]:
    parts = [part for part in value.split(".") if part.isdigit()]
    return tuple(int(part) for part in parts)


def validate_report(
    markdown: str,
    evidence: Any,
    *,
    session_id: str | None = None,
    empty_search: bool = False,
) -> ReportValidation:
    """Validate ``markdown`` against the evidence ledger.

    ``evidence`` may be the ``evidence.json`` document (with an ``evidence``
    list) or the list itself.  No file or cache access happens here.
    """

    refs, work_subsections, returned_zero, coverage_blocks, top_sections = _scan(
        markdown
    )
    all_refs = [ref for ref in refs if ref.section in VALIDATED_SECTIONS]
    cited_ids = sorted({ref.evidence_id for ref in all_refs}, key=_evidence_key)

    records: dict[str, Mapping[str, Any]] = {}
    evidence_items = _evidence_items(evidence)
    for item in evidence_items:
        evidence_id = item.get("evidence_id")
        if isinstance(evidence_id, str) and evidence_id:
            records[evidence_id] = item

    issues: list[ReportIssue] = []
    warnings: list[str] = []
    seen: set[tuple[str, str | None, str | None]] = set()

    def add(
        reason: str,
        section: str | None,
        evidence_id: str | None = None,
        message: str | None = None,
    ) -> None:
        key = (reason, section, evidence_id)
        if key in seen:
            return
        seen.add(key)
        issues.append(
            ReportIssue(
                reason=reason,
                section=section,
                evidence_id=evidence_id,
                message=message,
            )
        )

    if not all_refs and not (empty_search and not evidence_items and work_subsections and work_subsections == returned_zero):
        add("no_evidence_citations", None, None, "sections 1-6 contain no [E####]")

    for section in sorted({"1", "2", "3", "5", "6"} - top_sections, key=int):
        add(
            "missing_section",
            section,
            None,
            "required report section is missing",
        )
    if "3" in top_sections and not work_subsections:
        add(
            "missing_work_subsections",
            "3",
            None,
            "section 3 must contain at least one 3.x representative-work subsection",
        )
    # A coverage block is only required when it carries the returned=0
    # exception or when the work has no evidence at all.  A work that already
    # cites evidence (even from 3.x.2) does not need a redundant 3.x.1 block.
    for work in sorted(work_subsections, key=_subsection_key):
        has_evidence = any(_work_key(ref.path) == work for ref in all_refs)
        if work not in returned_zero and has_evidence:
            continue
        if work not in coverage_blocks:
            add(
                "missing_coverage_block",
                work,
                None,
                "3.x work subsection without evidence needs a 3.x.1 coverage block",
            )

    # The Writer and FinalizingPhase share one schema; an evidence record
    # without an id/status must fail at write time, not only at finalization.
    for item in evidence_items:
        evidence_id = item.get("evidence_id")
        if not isinstance(evidence_id, str) or not evidence_id:
            add(
                "invalid_evidence_record",
                None,
                None,
                "every evidence item must have evidence_id and status",
            )
        status = _status(item)
        if status not in {"verified", "needs_review"}:
            add(
                "invalid_evidence_status",
                None,
                evidence_id if isinstance(evidence_id, str) else None,
                "evidence status must be verified or needs_review",
            )

    # Obviously contradictory relation sets are hard errors.  The schema
    # already forbids ``unknown`` combinations for new records, but the rules
    # also have to reject older/external ledgers that still carry them.
    for evidence_id in sorted(records, key=_evidence_key):
        relations = set(_relations(records[evidence_id]))
        if {"positive_evaluation", "limitation"} <= relations:
            add(
                "conflicting_relations",
                None,
                evidence_id,
                "evidence cannot be both positive_evaluation and limitation",
            )
        elif relations - {"unknown"} and "unknown" in relations:
            add(
                "conflicting_relations",
                None,
                evidence_id,
                "unknown cannot be combined with concrete relations",
            )

    for ref in all_refs:
        if ref.evidence_id not in records:
            add("unknown_evidence", ref.label, ref.evidence_id)
            continue
        if session_id and records[ref.evidence_id].get("session_id") not in (None, session_id):
            add("wrong_session_evidence", ref.label, ref.evidence_id)

    # Every 3.x work subsection needs at least one citation, unless its
    # 3.x.1 coverage block states returned=0.
    for work in sorted(work_subsections, key=_subsection_key):
        if work in returned_zero:
            continue
        if not any(_work_key(ref.path) == work for ref in all_refs):
            add(
                "section_missing_evidence",
                work,
                None,
                "subsection has no [E####] and no 3.x.1 returned=0 coverage",
            )

    # Evidence status matrix.
    for ref in all_refs:
        record = records.get(ref.evidence_id)
        if record is None:
            continue
        role = _role_of(ref)
        status = _status(record)
        verification = _verification(record)
        relations = _relations(record)

        if status == "needs_review" and role not in UNVERIFIED_ALLOWED:
            add("needs_review_forbidden", ref.label, ref.evidence_id)
        if verification == "metadata_only" and role not in UNVERIFIED_ALLOWED:
            add("metadata_only_forbidden", ref.label, ref.evidence_id)
        if "unknown" in relations and role not in UNVERIFIED_ALLOWED:
            add("unknown_relation_forbidden", ref.label, ref.evidence_id)
        if (
            "unknown" in relations
            and role == "6"
            and verification != "metadata_only"
        ):
            # Section 6 is the evidence table; only metadata_only rows may use
            # the unknown relation there, and they are marked 未验证 below.
            add("unknown_relation_forbidden", ref.label, ref.evidence_id)
        if ref.section == "4" and status != "verified":
            add("section_requires_verified", ref.label, ref.evidence_id)

    for block in _iter_blocks(markdown):
        if not (block.path and len(block.path) >= 3 and block.path[0] == 3 and block.path[2] == 2):
            continue
        body = "\n".join(block.lines).strip()
        if body and not _EVIDENCE_GROUP_RE.search(body) and not re.fullmatch(
            r"(?:本次|本次核查|在本次核查范围内)?(?:无|暂无|未发现|未找到|未见|未获得)"
            r"(?:可核实的|已核实的|经核实的|可验证的|足够的)?(?:实质性)?(?:正向|正面)?(?:引用)?(?:证据)?[。.]?", body
        ):
            add("positive_requires_citation", _label_of(block.path, None))

    # Each substantive-positive block that cites anything must include at
    # least one verified piece of evidence.
    positive_blocks: dict[str, list[_Ref]] = {}
    for ref in all_refs:
        if _role_of(ref) != "3.2" or ref.evidence_id not in records:
            continue
        positive_blocks.setdefault(ref.label or "3.2", []).append(ref)
    for label, block_refs in positive_blocks.items():
        if not any(_status(records[ref.evidence_id]) == "verified" for ref in block_refs):
            add(
                "no_verified_evidence",
                label,
                None,
                "a substantive-positive subsection cites evidence but has no verified entry",
            )

    # Enforce positive evidence per reference, even in mixed blocks.
    for ref in all_refs:
        record = records.get(ref.evidence_id)
        if record and _role_of(ref) == "3.2":
            if (not (set(_relations(record)) & POSITIVE_RELATIONS)
                    or _verification(record) != "fulltext" or _status(record) != "verified"):
                add("positive_requires_verified_fulltext_relation", ref.label, ref.evidence_id)
    block_relations: dict[tuple[str, str], set[str]] = {}
    for ref in all_refs:
        role = _role_of(ref)
        if role not in {"3.2", "3.3"}:
            continue
        record = records.get(ref.evidence_id)
        if record is None:
            continue
        key = (ref.label or role, role)
        block_relations.setdefault(key, set()).update(_relations(record))

    for (label, role), relations in block_relations.items():
        if role == "3.2" and relations and not relations & POSITIVE_RELATIONS:
            warnings.append(
                f"{label} is a substantive-positive block but its evidence "
                "lacks positive_evaluation/method_use/extension and looks "
                "like background/data_reuse only"
            )
        elif (
            role == "3.3"
            and relations
            and not relations & {"background", "limitation", "data_reuse"}
        ):
            warnings.append(
                f"{label} is a background/limitation block but its evidence "
                "has no background/limitation/data_reuse relation"
            )

    # Section 6 may list needs_review rows, but each such row must say 未验证.
    section6_needs_review: dict[str, list[_Ref]] = {}
    for ref in all_refs:
        if ref.section != "6":
            continue
        record = records.get(ref.evidence_id)
        if record is not None and _status(record) == "needs_review":
            section6_needs_review.setdefault(ref.evidence_id, []).append(ref)
    for evidence_id, refs_in_section in section6_needs_review.items():
        if not any("未验证" in ref.line for ref in refs_in_section):
            add("needs_review_not_marked", "6", evidence_id)

    # Honors must use the exact source label and author name, with a same-line citation.
    for block in _iter_blocks(markdown):
        if block.path and block.path[0] == 7:
            continue
        for line in [block.title, *block.lines]:
            remaining = line
            for group in _EVIDENCE_GROUP_RE.finditer(line):
                for num in _EVIDENCE_ITEM_RE.findall(group.group(1)):
                    record = records.get("E" + num, {})
                    assessment = record.get("author_assessment") or {}
                    if not isinstance(assessment, dict) or _status(record) != "verified":
                        continue
                    for entry in assessment.get("prestige_verifications") or []:
                        if (not isinstance(entry, dict) or not entry.get("tool_ref")
                                or entry.get("identity_match_confidence") not in ("high", "medium")
                                or not entry.get("name") or entry["name"] not in line):
                            continue
                        for bucket in ("verified_honors", "verified_memberships"):
                            for honor in entry.get(bucket) or []:
                                if honor.get("label") and honor.get("evidence_url") and honor["evidence_url"] in line:
                                    remaining = remaining.replace(honor["label"], "", 1)
            remaining = re.sub(r"https?://[^\s)）。，\u4e00-\u9fff]+", "", remaining)
            remaining = re.sub(r"(?:未能核实|未核实|未确认|未发现)(?:任何)?(?:院士|会士|Fellow)(?:头衔|身份|资格)", "", remaining)
            if re.search(r"诺贝尔|诺奖|图灵奖|院士|会士|\bfellow\b|\bnobel\b|turing award", remaining, re.I):
                add("unverified_honorific", _label_of(block.path, None), None,
                    "头衔须在同一行附核实姓名、原始头衔、对应链接和已核验证据编号；无来源请删除头衔")

    section4_refs = [ref for ref in all_refs if ref.section == "4"]
    if section4_refs:
        missing_assessment = [
            ref.evidence_id
            for ref in section4_refs
            if not isinstance(records.get(ref.evidence_id, {}).get("author_assessment"), dict)
        ]
        if missing_assessment:
            warnings.append(
                "section 4 cites evidence without author_assessment: "
                + ", ".join(sorted(set(missing_assessment)))
            )

    return ReportValidation(
        ok=not issues,
        issues=tuple(issues),
        cited_evidence_ids=tuple(cited_ids),
        warnings=tuple(warnings),
    )


__all__ = [
    "EVIDENCE_REF_RE",
    "ReportIssue",
    "ReportValidation",
    "VALIDATED_SECTIONS",
    "validate_report",
]
