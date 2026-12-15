"""Single-conversation citation survey using the production MCP tools."""

from __future__ import annotations

import json

from .errors import InvalidArgument
from .models import Phase
from .orchestrator import PhaseContext, PhaseOutcome
from .phases import (
    RecordingEvidencePhase,
    WritingReportPhase,
    _citation_sort,
    _render_evidence_csv,
)
from .tool_loop import ToolLoop
from ..mcp_tools.report_rules import validate_report
from ..resolve_sjtu import title_key


class SingleLoopSurvey:
    """Use every MCP tool within one model conversation."""

    phase = Phase.RESOLVING_SCHOLAR
    allowed_tools: set[str] = set()

    async def run(self, ctx: PhaseContext) -> PhaseOutcome:
        evidence_prompt = RecordingEvidencePhase().system_prompt.replace(
            "10. 完成必要证据后停止调用工具并输出简短总结。\n", ""
        )
        system_prompt = "\n\n".join([
            "你负责从目标学者开始，完成一份可追溯的引用影响力调查。"
            "identity_mode=directory 或仅有姓名且模式为 auto 时，"
            "先调用 resolve_faculty，query 必须原样使用 request.scholar.name，机构字段也使用原值。"
            "再用返回的 ORCID 调用 search_scholars 确认学术库作者，"
            "用 list_author_works 与名录返回的 DBLP 题名交叉核对作品。"
            "directory 模式下查证失败则停止并报告原因。"
            "先查证作者身份，有 ORCID 时核对精确匹配。同名且不能确认时停止并说明。"
            "在给定年份内，按被引量选择代表作，保留第一作者和非纯通讯共同作者。"
            "找出引用代表作的后续论文，并按输入限制选择和阅读全文。"
            "使用工具记录证据，最后写入报告。全文上限按不同引用论文计，"
            "接口未提供引用语境时应明确说明。模型最终回复前必须写入通过校验的报告。",
            evidence_prompt,
            WritingReportPhase().system_prompt,
        ])
        request = ctx.request.model_dump(mode="json")
        user_prompt = json.dumps({
            "session_id": ctx.store.session_id,
            "request": request,
            "provider_mode": ctx.config.provider_mode,
            "s2_enabled": ctx.config.s2_enabled,
            "citation_sort": _citation_sort(ctx),
            "max_citation_scan_per_work": min(4 * ctx.request.scope.max_citations_per_work, 200),
        }, ensure_ascii=False)
        loop = ToolLoop(llm=ctx.llm, mcp=ctx.mcp, store=ctx.store,
                        budget=ctx.budget, config=ctx.config)
        await loop.run(system_prompt=system_prompt, user_prompt=user_prompt)
        report_path = ctx.store.root / "report.md"
        if not report_path.is_file():
            return PhaseOutcome.fail(InvalidArgument("single-loop agent did not write a report"))
        ledger = ctx.store.read_document("evidence.json")
        if ctx.request.identity_mode == "directory":
            trace = ctx.store.read_document("resolution.json")
            titles = set(trace.get("publication_titles", []))
            evidenced_titles = {title_key(row.get("target_title") or row.get("target", {}).get("title") or "")
                                for row in ledger["evidence"]}
            if not evidenced_titles or not evidenced_titles <= titles:
                return PhaseOutcome.fail(InvalidArgument("report evidence does not match DBLP publication titles"))
        evaluation = validate_report(report_path.read_text(encoding="utf-8"), ledger)
        if not evaluation.ok:
            return PhaseOutcome.fail(evaluation.to_error())
        ctx.store.write_document("evidence.csv", _render_evidence_csv(ledger["evidence"]))
        ctx.status.progress.evidence_count = len(ledger["evidence"])
        return PhaseOutcome.advance(Phase.COMPLETED, "single-loop report validated")
