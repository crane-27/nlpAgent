"""Alternative harnesses reached through the production session entry point."""

from __future__ import annotations

import os
import json
from pathlib import Path
from ..mcp_tools.ids import canonical_paper_id

from .errors import InvalidArgument
from .models import Phase
from .orchestrator import PhaseContext, PhaseOutcome
from .phases import RecordingEvidencePhase, WritingReportPhase, _citation_sort, _render_evidence_csv
from .report_html import render_report_html
from .tool_loop import ToolLoop
from ..mcp_tools.report_rules import validate_report
from ..utils import json_dumps


class GenericEvidencePhase(RecordingEvidencePhase):
    def __init__(self) -> None:
        self.system_prompt = (
            "你是研究助理。用现有研究工具查证候选论文与目标论文的关系，"
            "并在证据表中提交判断、逐字摘录与原文位置。"
            "按照工具说明填写字段，用真实来源哈希。一篇论文可有多个得到原文支持的关系。"
            "全文不可用或现有材料不足以定性时，将用途记为 unknown、空摘录、"
            "metadata_only、needs_review=true，使用候选的 record_sha256。"
            "登记完成后简短总结。"
        )

    def _candidate_prompt(self, ctx: PhaseContext, summary: list[dict], extra_guidance: str) -> str:
        return (
            f"session_id: {ctx.store.session_id}{extra_guidance}\n"
            "调查下列候选。target 是被引用论文，citing 是后续引用论文。"
            "仅处理本批候选，只能读取 fulltext_allowed=true 的论文正文。\n"
            + json_dumps(summary, pretty=True)
        )


class SingleConversationPhase:
    phase = Phase.RESOLVING_SCHOLAR
    allowed_tools: set[str] = set()

    async def run(self, ctx: PhaseContext) -> PhaseOutcome:
        evidence_prompt = RecordingEvidencePhase().system_prompt.replace(
            "10. 完成必要证据后停止调用工具并输出简短总结。\n", ""
        )
        system_prompt = "\n\n".join([
            "你在同一轮持续对话中完成学者引用调查，从身份核验、代表作筛选、"
            "后续引文检索、证据核查到报告写入。先用 search_scholars 核对请求的 ORCID。"
            "身份无法确认时停止。用 list_author_works 按被引量降序检索，遵循输入年份和作者角色规则。" +
            ("Plan C 保留第一作者和非通讯共同作者，排除非首位的通讯作者。"
             if ctx.request.scope.work_author_role_policy == "plan_c" else "纳入所有署名角色，含通讯作者。") +
            "真实代表作按规则自行选择，不超过 max_works。逐篇用 list_citations 检索后续引用，"
            "按指定排序和候选及扫描上限执行，优先检查最相关的候选。先 get_fulltext 获取正文，"
            "再 search_within_paper 定位。全文额度按不同后续引用论文计，遵守每篇及总额度与尝试上限。"
            "除非 scope 已开启，否则不做开源生态。未获得的资料如实说明。"
            "先用 record_evidence 登记证据，接着编写报告，必须成功调用 write_report 才能结束。",
            evidence_prompt,
            WritingReportPhase().system_prompt,
        ])
        loop = ToolLoop(
            llm=ctx.llm, mcp=ctx.mcp, store=ctx.store, budget=ctx.budget,
            config=ctx.config, scholar_homepage=ctx.request.scholar.homepage,
        )
        index_path = os.getenv("CITEAGENT_ARCHIVE_INDEX")
        tools = None
        if index_path:
            index = json.loads(Path(index_path).read_text(encoding="utf8"))
            if hashes := index.get("fulltext_hashes"):
                scope = ctx.request.scope
                if len(hashes) > scope.max_fulltexts or len(index["works"]) > scope.max_works:
                    return PhaseOutcome.fail(InvalidArgument("archive exceeds scope"))
                loop.fulltext_ids = set(hashes)
                loop.fulltext_hashes = hashes
                loop.evidence_pairs = {
                    (target, canonical_paper_id(row["citing_paper"]["paper_id"]))
                    for target, rows in index["citations"].items() for row in rows
                }
                tools = (RecordingEvidencePhase.allowed_tools | WritingReportPhase.allowed_tools |
                         {"search_scholars", "get_scholar", "list_author_works", "get_authors", "list_citations"})
                system_prompt += (
                    "\n本组为归档回放，须覆盖包内全部代表作和相同候选池。仅使用包内记录，"
                    "引用列表建议每页3篇，按 next_cursor 翻页以避免截断，批量调用工具。"
                    "全文已在缓存，直接 search_within_paper 可用，不必逐篇预取。"
                    "按实际核查结果报告，未核查的不得计为已核查。"
                )
        await loop.run(system_prompt=system_prompt, allowed_tools=tools,
                       archive_recovery=ctx.state.get("archive_recovery"), user_prompt=json_dumps({
            "session_id": ctx.store.session_id,
            "request": ctx.request.model_dump(mode="json"),
            "provider_mode": ctx.config.provider_mode,
            "citation_sort": _citation_sort(ctx),
            "max_citation_scan_per_work": min(4 * ctx.request.scope.max_citations_per_work, 200),
        }))
        if not (ctx.store.root / "report.md").is_file():
            return PhaseOutcome.fail(InvalidArgument("single conversation did not write a report"))
        markdown = ctx.store.read_document("report.md")
        ledger = ctx.store.read_document("evidence.json")
        verdict = validate_report(markdown, ledger, session_id=ctx.store.session_id)
        if not verdict.ok:
            return PhaseOutcome.fail(verdict.to_error())
        evidence = ledger["evidence"]
        ctx.store.write_document("evidence.csv", _render_evidence_csv(evidence))
        ctx.store.write_document("report.html", render_report_html(
            markdown=markdown, session_id=ctx.store.session_id,
            scholar_name=ctx.request.scholar.name or "", evidence=evidence,
            manifest={"provider_mode": ctx.config.provider_mode},
            focus=ctx.request.focus, watchlist=ctx.request.watchlist,
        ))
        ctx.status.progress.evidence_count = len(evidence)
        return PhaseOutcome.advance(Phase.COMPLETED, "single-conversation report validated")
