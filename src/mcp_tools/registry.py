"""Register the MCP tools exposed by citeAgent.

The public surface and strict input contracts are stable.  Each tool delegates
to a service assembled by :mod:`mcp_tools.services`, which owns provider,
cache and session access.
"""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any, Awaitable, Callable

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.utilities.func_metadata import ArgModelBase
from pydantic import ConfigDict, create_model
from pydantic_core import PydanticUndefined

from ..core.errors import InvalidArgument, NotFound
from ..core.session import SessionStore
from ..resolve_sjtu import resolve

from .envelope import ToolResult, execute_tool, new_request_id, validate_input
from .services import build_services
from .runtime import Runtime
from .schemas import (
    AnalyzeOpenSourceImpactInput,
    EditReportInput,
    GetAuthorsInput,
    GetEvidenceInput,
    GetFulltextInput,
    GetPaperInput,
    GetScholarInput,
    ListAuthorWorksInput,
    ListCitationsInput,
    ListEvidenceInput,
    ReadReportInput,
    RecordEvidenceInput,
    ResolveFacultyInput,
    ResolvePaperInput,
    SearchScholarsInput,
    SearchWithinPaperInput,
    VerifyScholarPrestigeInput,
    WriteReportInput,
)

ToolImpl = Callable[[Any], Awaitable[ToolResult | dict[str, Any]]]


class _PermissiveArgModel(ArgModelBase):
    """Accept raw JSON-RPC arguments before project-level validation.

    The MCP SDK otherwise validates the typed Python signature with its own
    Pydantic model and returns ``isError`` before our handler can emit the
    project envelope.  Each registered tool gets a generated subclass with the
    real field names but permissive types, so the SDK only routes arguments;
    :func:`validate_input` remains the single source of INVALID_ARGUMENT.
    """

    model_config = ConfigDict(extra="allow", arbitrary_types_allowed=True)

    def pre_parse_json(self, data: dict[str, Any]) -> dict[str, Any]:
        return dict(data)


def _field_default(field: Any) -> Any:
    if field.default is not PydanticUndefined:
        return field.default
    if field.default_factory is not None:
        return field.default_factory()
    return None


def _permissive_arg_model(model_cls: Any) -> type[ArgModelBase]:
    fields = {
        name: (Any, _field_default(field))
        for name, field in model_cls.model_fields.items()
    }
    return create_model(
        f"{model_cls.__name__}Permissive",
        __base__=_PermissiveArgModel,
        **fields,
    )


def _relax_sdk_validation(server: MCPServer, name: str, model_cls: Any) -> None:
    tool = server._tool_manager.get_tool(name)
    if tool is None:  # pragma: no cover - registration is local
        return
    tool.fn_metadata.arg_model = _permissive_arg_model(model_cls)
    # The advertised schema comes from the strict project model, including
    # additionalProperties=false, ge/le, Literal, pattern and maxLength.
    tool.parameters = model_cls.model_json_schema()


async def _dispatch(
    tool_name: str,
    ctx: Context,
    model_cls: Any,
    values: dict[str, Any],
    impl: ToolImpl,
) -> dict[str, Any]:
    request_id = new_request_id()

    async def run() -> ToolResult | dict[str, Any]:
        payload = validate_input(model_cls, ctx, values)
        return await impl(payload)

    return await execute_tool(tool_name, request_id, run)


def register_tools(server: MCPServer, runtime: Runtime) -> None:
    """Register all tools on ``server``.

    ``runtime`` is captured so later batches can attach provider clients and
    session locks without changing the public tool signatures.
    """

    services = build_services(runtime)

    async def lookup_faculty(payload: ResolveFacultyInput) -> ToolResult:
        if runtime.config.offline:
            raise NotFound("离线模式无法查询校方名录")
        if not runtime.config.session_id:
            raise InvalidArgument("Faculty lookup requires a bound session")
        store = SessionStore.open(runtime.config.runs_dir, runtime.config.session_id)
        request = store.read_request()["scholar"]
        if payload.query != request.get("name") or payload.affiliation != request.get("affiliation"):
            raise InvalidArgument("Use the exact name and affiliation in the session request")
        directories = json.loads(os.environ.get("CITEAGENT_FACULTY_DIRECTORIES", "null"))
        try:
            scholar, trace = await asyncio.to_thread(resolve, payload.query, directories, payload.affiliation)
        except (OSError, ValueError) as exc:
            store.write_document("resolution.json", {"query": payload.query, "error": str(exc)})
            raise NotFound(str(exc)) from exc
        store.write_document("resolution.json", {**trace, "scholar": scholar})
        return ToolResult(data={
            "scholar": scholar,
            "official_profile": trace["official_profile"],
            "dblp_person": trace["selected_candidate"]["person"],
            "publication_titles": trace["publication_titles"],
        }, provider="faculty_directory")

    @server.tool(description="用请求中原样的学校和姓名查校方名录及 DBLP，返回经论文交叉核对的 ORCID 和出版题名。")
    async def resolve_faculty(ctx: Context, query: str, affiliation: str | None = None) -> dict[str, Any]:
        return await _dispatch("resolve_faculty", ctx, ResolveFacultyInput,
                               {"query": query, "affiliation": affiliation}, lookup_faculty)

    @server.tool(
        description=(
            "检索目标学者的候选身份。至少提供 name 或 orcid；返回 candidates 列表，"
            "不会自动选择第一条。match.confidence 为 high/medium/low。"
        )
    )
    async def search_scholars(
        ctx: Context,
        name: str | None = None,
        orcid: str | None = None,
        affiliation: str | None = None,
        homepage: str | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        values = {
            "name": name,
            "orcid": orcid,
            "affiliation": affiliation,
            "homepage": homepage,
            "limit": limit,
        }
        return await _dispatch(
            "search_scholars", ctx, SearchScholarsInput, values, services.scholar.search_scholars
        )

    @server.tool(description="按规范 author_id 获取学者详情。")
    async def get_scholar(ctx: Context, author_id: str) -> dict[str, Any]:
        return await _dispatch(
            "get_scholar",
            ctx,
            GetScholarInput,
            {"author_id": author_id},
            services.scholar.get_scholar,
        )

    @server.tool(
        description=(
            "批量获取学者指标（OpenAlex author ID，最多 50 个）。"
            "返回 authors、missing 和 requested；缺失 ID 不阻塞其他作者。"
        )
    )
    async def get_authors(ctx: Context, author_ids: list[str]) -> dict[str, Any]:
        return await _dispatch(
            "get_authors",
            ctx,
            GetAuthorsInput,
            {"author_ids": author_ids},
            services.scholar.get_authors,
        )

    @server.tool(
        description=(
            "核验引用作者的学术身份、头衔与荣誉（通过 OpenAlex / ORCID / Wikidata / Wikipedia "
            "公开接口核查诺奖、图灵奖、国内外院士、IEEE/ACM/ACL Fellow 等头衔与个人主页），"
            "并返回可回查的来源链接与身份匹配置信度。"
        )
    )
    async def verify_scholar_prestige(
        ctx: Context,
        name: str,
        author_id: str | None = None,
        orcid: str | None = None,
        affiliation: str | None = None,
    ) -> dict[str, Any]:
        values = {
            "name": name,
            "author_id": author_id,
            "orcid": orcid,
            "affiliation": affiliation,
        }
        return await _dispatch(
            "verify_scholar_prestige",
            ctx,
            VerifyScholarPrestigeInput,
            values,
            services.scholar.verify_scholar_prestige,
        )

    @server.tool(
        description=(
            "调研代表作在论文引用之外的开源生态、模型/数据集衍生生态与技术社区影响力："
            "通过 GitHub REST API、HuggingFace Hub API（Models/Datasets/Spaces）与 "
            "Hacker News 检索开源仓库、Star/Fork、代码复用、模型下载量、在线演示与工程落地信号。"
        )
    )
    async def analyze_open_source_impact(
        ctx: Context,
        paper_title: str,
        paper_id: str | None = None,
        keywords: list[str] | None = None,
        scholar_name: str | None = None,
        repo_url: str | None = None,
        max_results: int = 5,
    ) -> dict[str, Any]:
        values = {
            "paper_title": paper_title,
            "paper_id": paper_id,
            "keywords": list(keywords or []),
            "scholar_name": scholar_name,
            "repo_url": repo_url,
            "max_results": max_results,
        }
        return await _dispatch(
            "analyze_open_source_impact",
            ctx,
            AnalyzeOpenSourceImpactInput,
            values,
            services.scholar.analyze_open_source_impact,
        )

    @server.tool(
        description=(
            "列出目标作者的论文。只返回该作者身份匹配的作品；默认按引用数降序，"
            "支持年份过滤、排序和游标分页。"
        )
    )
    async def list_author_works(
        ctx: Context,
        author_id: str,
        year_from: int | None = None,
        year_to: int | None = None,
        sort: str = "cited_by_count",
        order: str = "desc",
        limit: int = 50,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        values = {
            "author_id": author_id,
            "year_from": year_from,
            "year_to": year_to,
            "sort": sort,
            "order": order,
            "limit": limit,
            "cursor": cursor,
        }
        return await _dispatch(
            "list_author_works",
            ctx,
            ListAuthorWorksInput,
            values,
            services.scholar.list_author_works,
        )

    @server.tool(
        description=(
            "将 DOI、arXiv ID 或标题解析为规范 paper_id。DOI/arXiv 精确匹配优先；"
            "标题只做候选匹配，无法唯一确定时返回 resolved=false 和 candidates。"
        )
    )
    async def resolve_paper(
        ctx: Context,
        doi: str | None = None,
        arxiv_id: str | None = None,
        title: str | None = None,
        year: int | None = None,
        authors: list[str] | None = None,
    ) -> dict[str, Any]:
        values = {
            "doi": doi,
            "arxiv_id": arxiv_id,
            "title": title,
            "year": year,
            "authors": list(authors or []),
        }
        return await _dispatch(
            "resolve_paper", ctx, ResolvePaperInput, values, services.scholar.resolve_paper
        )

    @server.tool(description="按规范 paper_id 获取论文元数据、摘要 hash 和版本信息。")
    async def get_paper(ctx: Context, paper_id: str) -> dict[str, Any]:
        return await _dispatch(
            "get_paper",
            ctx,
            GetPaperInput,
            {"paper_id": paper_id},
            services.scholar.get_paper,
        )

    @server.tool(
        description=(
            "返回“谁引用了该论文”（citing papers），不是该论文的参考文献。"
            "优先使用 Semantic Scholar 的 contexts/intents/isInfluential，"
            "OpenAlex 只作无语境兜底；返回去重后的 total/scanned/returned/deduped。"
        )
    )
    async def list_citations(
        ctx: Context,
        paper_id: str,
        year_from: int | None = None,
        year_to: int | None = None,
        limit: int = 50,
        cursor: str | None = None,
        sort: str = "is_influential",
        order: str = "desc",
        scan_limit: int | None = None,
        include_contexts: bool = True,
        include_intents: bool = True,
        include_abstract: bool = True,
        include_tldr: bool = True,
    ) -> dict[str, Any]:
        values = {
            "paper_id": paper_id,
            "year_from": year_from,
            "year_to": year_to,
            "limit": limit,
            "cursor": cursor,
            "sort": sort,
            "order": order,
            "scan_limit": scan_limit,
            "include_contexts": include_contexts,
            "include_intents": include_intents,
            "include_abstract": include_abstract,
            "include_tldr": include_tldr,
        }
        return await _dispatch(
            "list_citations", ctx, ListCitationsInput, values, services.citations.list_citations
        )

    @server.tool(
        description=(
            "获取论文全文摘录，不返回整篇全文。返回 source/parser/version、"
            "pdf_sha256、text_sha256、available_versions 和 locator；"
            "text_sha256 需原样传给 record_evidence.source_sha256。"
        )
    )
    async def get_fulltext(
        ctx: Context,
        paper_id: str,
        version: str | None = None,
        source_sha256: str | None = None,
        parser: str = "auto",
        query: str | None = None,
        section: str | None = None,
        max_chars: int = 4000,
    ) -> dict[str, Any]:
        values = {
            "paper_id": paper_id,
            "version": version,
            "source_sha256": source_sha256,
            "parser": parser,
            "query": query,
            "section": section,
            "max_chars": max_chars,
        }
        return await _dispatch(
            "get_fulltext", ctx, GetFulltextInput, values, services.fulltext.get_fulltext
        )

    @server.tool(
        description=(
            "在已缓存的全文中检索引用语境。只读缓存，不触发下载；"
            "返回 snippets、locator 和 text_sha256。"
        )
    )
    async def search_within_paper(
        ctx: Context,
        paper_id: str,
        query: str,
        version: str | None = None,
        source_sha256: str | None = None,
        limit: int = 10,
        context_chars: int = 300,
    ) -> dict[str, Any]:
        values = {
            "paper_id": paper_id,
            "query": query,
            "version": version,
            "source_sha256": source_sha256,
            "limit": limit,
            "context_chars": context_chars,
        }
        return await _dispatch(
            "search_within_paper",
            ctx,
            SearchWithinPaperInput,
            values,
            services.fulltext.search_within_paper,
        )

    @server.tool(
        description=(
            "记录并强制校验一条证据。quote 必须能在指定来源中做子串匹配；"
            "metadata_only 只能搭配 unknown 且 status=needs_review；"
            "重复键返回已有 evidence_id，冲突返回 EVIDENCE_CONFLICT。"
        )
    )
    async def record_evidence(
        ctx: Context,
        target_paper_id: str,
        citing_paper_id: str,
        claim_zh: str,
        relations: list[str],
        source_sha256: str,
        verification: str,
        quote: str = "",
        locator: dict[str, Any] | None = None,
        needs_review: bool = False,
        author_assessment: dict[str, Any] | None = None,
        notes: str = "",
    ) -> dict[str, Any]:
        values = {
            "target_paper_id": target_paper_id,
            "citing_paper_id": citing_paper_id,
            "claim_zh": claim_zh,
            "relations": list(relations),
            "source_sha256": source_sha256,
            "verification": verification,
            "quote": quote,
            "locator": dict(locator or {}),
            "needs_review": needs_review,
            "author_assessment": author_assessment,
            "notes": notes,
        }
        return await _dispatch(
            "record_evidence", ctx, RecordEvidenceInput, values, services.evidence.record_evidence
        )

    @server.tool(description="按目标论文、引用论文、关系或状态过滤当前 session 的证据。")
    async def list_evidence(
        ctx: Context,
        target_paper_id: str | None = None,
        citing_paper_id: str | None = None,
        relations_any: list[str] | None = None,
        status: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> dict[str, Any]:
        values = {
            "target_paper_id": target_paper_id,
            "citing_paper_id": citing_paper_id,
            "relations_any": list(relations_any or []),
            "status": status,
            "limit": limit,
            "offset": offset,
        }
        return await _dispatch(
            "list_evidence", ctx, ListEvidenceInput, values, services.evidence.list_evidence
        )

    @server.tool(description="按 evidence_id 获取当前 session 的完整证据对象。")
    async def get_evidence(ctx: Context, evidence_id: str) -> dict[str, Any]:
        return await _dispatch(
            "get_evidence",
            ctx,
            GetEvidenceInput,
            {"evidence_id": evidence_id},
            services.evidence.get_evidence,
        )

    @server.tool(
        description=(
            "写入最终报告并校验 1-6 节的 [E####] 引用、每个 3.x 小节的覆盖说明"
            "和证据状态矩阵。默认不覆盖已有报告。"
        )
    )
    async def write_report(
        ctx: Context,
        session_id: str,
        markdown: str,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        values = {
            "session_id": session_id,
            "markdown": markdown,
            "overwrite": overwrite,
        }
        return await _dispatch(
            "write_report", ctx, WriteReportInput, values, services.writer.write_report
        )

    @server.tool(description="分页读取当前 session 的 report.md，用于写入后自查。")
    async def read_report(
        ctx: Context,
        session_id: str,
        offset: int = 0,
        max_chars: int = 8000,
    ) -> dict[str, Any]:
        values = {
            "session_id": session_id,
            "offset": offset,
            "max_chars": max_chars,
        }
        return await _dispatch(
            "read_report", ctx, ReadReportInput, values, services.writer.read_report
        )

    @server.tool(
        description=(
            "对当前 session 的 report.md 做受控字面替换，替换后重新校验引用与矩阵；"
            "任一步失败保留原文件。"
        )
    )
    async def edit_report(
        ctx: Context,
        session_id: str,
        find: str,
        replace: str = "",
        expected_count: int = 1,
    ) -> dict[str, Any]:
        values = {
            "session_id": session_id,
            "find": find,
            "replace": replace,
            "expected_count": expected_count,
        }
        return await _dispatch(
            "edit_report", ctx, EditReportInput, values, services.writer.edit_report
        )

    # The SDK validates the Python signature before invoking the registered
    # callable.  Replace that internal model and the advertised schema so every
    # argument error goes through the project envelope.
    tool_models = {
        "resolve_faculty": ResolveFacultyInput,
        "search_scholars": SearchScholarsInput,
        "get_scholar": GetScholarInput,
        "get_authors": GetAuthorsInput,
        "verify_scholar_prestige": VerifyScholarPrestigeInput,
        "analyze_open_source_impact": AnalyzeOpenSourceImpactInput,
        "list_author_works": ListAuthorWorksInput,
        "resolve_paper": ResolvePaperInput,
        "get_paper": GetPaperInput,
        "list_citations": ListCitationsInput,
        "get_fulltext": GetFulltextInput,
        "search_within_paper": SearchWithinPaperInput,
        "record_evidence": RecordEvidenceInput,
        "list_evidence": ListEvidenceInput,
        "get_evidence": GetEvidenceInput,
        "write_report": WriteReportInput,
        "read_report": ReadReportInput,
        "edit_report": EditReportInput,
    }
    for tool_name, model_cls in tool_models.items():
        _relax_sdk_validation(server, tool_name, model_cls)
