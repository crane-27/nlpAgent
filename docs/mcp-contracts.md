# MCP P1–P5 实现契约

> 状态：实现契约（v0.4.0 已扩展至 17 个 MCP 工具，详见 `docs/phase-a-and-bonus-upgrades.md`）。  
> 代码接口以 `src/mcp_tools/contracts.py` 为准；本文件补充数据形状、语义和文件归属。  
> 不在本阶段修改 `docs/history_docs/initialPlan.md` 的冻结契约；如有冲突，以 `initialPlan.md` 为准并先报告。

---

## 1. 分层与调用方向

```text
registry.py（工具名/参数校验）
  → Services（ScholarService / CitationService / FulltextService / EvidenceService / WriterService）
    → ProviderBundle（Semantic Scholar / OpenAlex / arXiv 的 facade）
      → runtime.http + runtime.cache + 限流器
```

- `registry.py` 只做参数校验、request_id、异常转 envelope；领域逻辑在 service。
- Provider 只做上游请求、字段归一化、缓存读写和 `ProviderUsage` 统计；不写 session 文件。
- Evidence/Writer 只读写 session 文件；Evidence 读 cache，不写 cache。
- 所有 service 方法接收 Pydantic 输入模型，返回 `ToolResult`（见 `envelope.py`）。

---

## 2. 统一数据形状

### 2.1 Scholar

```json
{
  "author_id": "openalex:A123",
  "name": "Ada Lovelace",
  "aliases": [],
  "orcid": null,
  "affiliations": [],
  "homepage": null,
  "works_count": 120,
  "cited_by_count": 8000,
  "h_index": 45,
  "summary_stats": {"h_index": 45, "i10_index": 120},
  "sources": ["openalex"],
  "match": {"confidence": "high", "reasons": ["ORCID 精确匹配"]}
}
```

`search_authors` 返回 `{"candidates": [Scholar, ...]}`。
`get_author` 返回 `Scholar`。
`get_authors` 返回 `{"authors": [Scholar, ...], "missing": ["openalex:A404"], "requested": [...]}`；最多 50 个 ID，缺失 ID 不阻塞其余作者。
`confidence` 只能是 `high/medium/low`；只有 ORCID 精确匹配为 `high`。
OpenAlex 不提供作者主页字段，`homepage` 恒为 `null`；homepage 只可能是 S2 候选的展示字段，不参与消歧、合并和 confidence（如需补全个人主页与头衔，请调用 `verify_scholar_prestige`）。

### 2.1.1 Scholar Prestige Verification (`verify_scholar_prestige`, v0.4.0)

输入：`name`（必填）、`author_id` / `orcid` / `affiliation`（可选）。返回：

```json
{
  "name": "Grace Hopper",
  "author_id": "openalex:A100",
  "orcid": "0000-0001-2345-6789",
  "homepage": "https://...",
  "affiliations": ["Stanford University"],
  "openalex_metrics": {"h_index": 82, "cited_by_count": 45000, "works_count": 180},
  "identity_match_confidence": "high",
  "needs_disambiguation": false,
  "prestige_tier": "landmark_award",
  "verified_honors": [{"label": "Turing Award", "category": "landmark_award", "source": "wikidata", "evidence_url": "https://..."}],
  "verified_memberships": [{"label": "National Academy of Engineering", "category": "academy_fellow", "source": "wikidata", "evidence_url": "https://..."}],
  "wikidata_qid": "Q42",
  "wikidata_url": "https://www.wikidata.org/wiki/Q42",
  "wikipedia_url": "https://en.wikipedia.org/wiki/Grace_Hopper",
  "wikipedia_summary": "...",
  "evidence_urls": ["https://..."],
  "verification_sources": ["openalex", "orcid", "wikidata", "wikipedia"],
  "coauthor_caveat": "注意：某位知名学者出现在后续论文的共同作者或通讯作者名单中……",
  "warnings": []
}
```

- 仅 `identity_match_confidence` 为 `high`（ORCID 匹配）或 `medium`（姓名+机构一致）时，`verified_honors` / `verified_memberships` 才包含已核实头衔；`low` 置信度必须设 `needs_disambiguation=true` 且不得写入已核实头衔。

### 2.1.2 Open-Source & Community Ecosystem (`analyze_open_source_impact`, v0.4.0)

输入：`paper_title`（必填）、`paper_id` / `keywords` / `scholar_name` / `repo_url` / `max_results`（可选）。返回：

```json
{
  "paper_id": "arxiv:2410.06885",
  "paper_title": "F5-TTS: ...",
  "method_name": "F5-TTS",
  "query": "F5-TTS",
  "github": {"primary_repo": {}, "downstream_repos": [], "matched_repo_count": 0, "downstream_repo_count": 0, "total_stars": 0, "total_forks": 0},
  "huggingface": {"models": [], "datasets": [], "spaces": [], "models_count": 0, "datasets_count": 0, "spaces_count": 0, "total_model_downloads": 0, "total_dataset_downloads": 0, "total_space_likes": 0},
  "community_discussions": [],
  "industrial_adoption_signals": [{"category": "workflow_plugin", "count": 2, "evidence_urls": []}],
  "summary_zh": "...",
  "evidence_urls": [],
  "verification_sources": ["github", "huggingface", "hackernews"],
  "retrieved_at": "2026-12-12T00:00:00Z",
  "caveat": "注意：开源项目、模型下载与社区讨论统计基于公开接口……",
  "warnings": []
}
```

### 2.2 Paper

```json
{
  "paper_id": "doi:10.1000/abc",
  "external_ids": {"doi": "...", "arxiv": "...", "s2": "...", "openalex": "...", "pmid": null},
  "title": "...",
  "abstract": "...",
  "abstract_sha256": "sha256:...",
  "record_sha256": "sha256:...",
  "authors": [
    {
      "name": "...",
      "author_id": "openalex:A...",
      "author_position": "first",
      "is_corresponding": true,
      "institutions": ["..."]
    }
  ],
  "year": 2020,
  "venue": "...",
  "publication_date": "2020-01-01",
  "citation_count": 100,
  "cited_by_percentile_year": 95,
  "reference_count": 40,
  "oa_locations": [{"url": "...", "version": "publishedVersion", "pdf_url": "...", "source": "openalex"}],
  "versions": [{"paper_id": "...", "version": "publishedVersion", "source": "openalex", "url": "..."}],
  "source": "openalex",
  "fetched_at": "2026-12-05T10:00:00Z"
}
```

- `paper_id` 用 `ids.canonical_paper_id`；版本后缀不进入规范 ID。
- `abstract_sha256` 为摘要 hash；无摘要为 `null`。
- `record_sha256` 用 `ids.stable_record_sha256`，排除 `fetched_at` / `citation_count`。
- `list_author_works` 返回 `{"author_id": "...", "works": [Paper/Work], "total": 120, "next_cursor": null}`。
- `search_papers` 返回 `{"resolved": true, "paper_id": "...", "match_confidence": "high", "candidates": []}` 或 `{"resolved": false, "candidates": [...]}`。
- `get_paper` 返回 `Paper`。

### 2.3 Citation

```json
{
  "citing_paper": {
    "paper_id": "doi:...",
    "title": "...",
    "year": 2024,
    "venue": "...",
    "authors": [
      {
        "name": "...",
        "author_id": "openalex:A...",
        "author_position": "first",
        "is_corresponding": true,
        "institutions": ["..."]
      }
    ],
    "abstract": "...",
    "abstract_sha256": "sha256:...",
    "abstract_source": "semantic_scholar",
    "tldr": "...",
    "external_ids": {},
    "versions": [],
    "citation_count": 42
  },
  "contexts": ["..."],
  "contexts_available": true,
  "intents": ["methodology"],
  "is_influential": true,
  "is_influential_available": true,
  "source": "semantic_scholar"
}
```

`list_citations` provider 返回：

```json
{
  "paper_id": "doi:...",
  "citations": [Citation, ...],
  "total": 321,
  "next": "200",
  "contexts_available": true
}
```

- 方向必须是 `citations`（谁引用了目标论文），不是 `references`。
- OpenAlex 兜底时 `contexts=[]`、`contexts_available=false`、`abstract_source="openalex"`。
- `next` 是本页之后的上游 cursor/offset；service 负责 scan_limit、去重、排序、截断。

### 2.4 Fulltext source

`fulltext_sources` provider 返回：

```json
{
  "paper_id": "doi:...",
  "sources": [
    {"source": "openalex_pdf", "url": "https://...pdf", "version": "published", "pdf": true},
    {"source": "arxiv_pdf", "url": "https://...pdf", "version": "arxiv:v7", "pdf": true},
    {"source": "s2_full_document", "url": "https://...", "version": "s2", "pdf": false}
  ],
  "available_versions": ["published", "arxiv:v7"]
}
```

`source` 允许为 `acl_anthology_pdf` / `openreview_pdf` / `openalex_pdf` / `unpaywall_pdf` / `arxiv_pdf` / `core_pdf` / `s2_full_document`；本地 PDF（`local_pdf`）由 `FulltextService` 自己加，不出现在 provider 返回中。未指定 `version` 时，`FulltextService` 按版本优先级跨版本自动降级，主来源全部失败时触发 `fallback_fulltext_sources`（arXiv 标题反查 + Unpaywall + 可选 CORE）。

### 2.5 ToolResult

```python
ToolResult(
    data={...},
    provider="semantic_scholar+openalex",
    cached=False,
    cost_usd=0.0001,
    api_usage=[{"provider": "openalex", "count": 1, "cost_usd": 0.0001}],
)
```

- `api_usage` 必须覆盖失败的上游请求；缓存命中不产生 usage。
- `cached=True` 只表示本次工具调用没有上游请求。
- 预算只通过 `meta.api_usage` 传达，service 不直接改 BudgetTracker。

---

## 3. Search 语义

### 3.1 `search_scholars`

- S2 开启时同时查 OpenAlex / S2；S2 关闭（无 key 或显式关闭）时只查 OpenAlex，不构造 S2 请求。
- 合并只用 ORCID、姓名+机构、别名；`match.reasons` 不写未使用信号。homepage 不参与合并。
- OpenAlex-only 时在本地按 ORCID / 机构 / 姓名重排；OpenAlex 不提供作者主页字段，homepage 不参与 OpenAlex 消歧、合并和 confidence。
- `homepage` 只作为 S2 候选的展示字段原样透传（OpenAlex 恒为 `null`）；相同 homepage 既不触发 union 合并，也不提升 `match.confidence`。
- 不自动选第一条；候选为空返回 `NOT_FOUND`。

### 3.2 `get_authors`

- 输入最多 50 个 author ID；OpenAlex ID 走 `/authors?filter=ids.openalex:A...|A...` 批量查询。
- 批量请求失败时逐个 `get_author` 回退；缺失 ID 写入 `missing`，不阻塞其余作者。
- 缓存命中的作者不产生网络请求；`summary_stats`、`h_index`、`cited_by_count`、`works_count` 原样返回。

### 3.3 `list_author_works`

- 只返回目标 author_id 的作品。
- 年份过滤、排序、游标分页；`next_cursor` 优先由 `meta.page` / `meta.per_page` / `meta.count`
  计算，`count` 缺失时整页续页、短页停止。
- 合并 arXiv/published 版本；规范 ID 不带 `vN`。
- 每篇 work 保留**目标作者**在该论文中的角色字段：
  - `author_position`：`first` / `middle` / `last`（缺失为 `null`）；
  - `is_corresponding`：`true` / `false` / `null`。解析接受 bool、整数 `0/1` 或字符串
    `true/false/1/0/yes/no`，非法值归一为 `null`，不使用 `bool(...)` 真值强转。
  - `authors_truncated`：OpenAlex list 端点的 `is_authors_truncated`，表示 authorships
    被上游截断。
- **mega-author 补全**：当 `authors_truncated=true` 且目标作者角色缺失时，provider 回源
  单作品端点（`/works/{id}`）补全角色；补全失败保留 `authors_truncated=true` 且
  `author_position=null`，由上层跳过（`WORK_AUTHOR_ROLE_UNKNOWN`），不猜角色。
- 上层 `SelectingWorksPhase` 用角色字段做方案 C **逐作者**过滤：first 永远重要；非 first
  且 `is_corresponding=true` 的纯通讯作者排除；middle/last/未知位置且非通讯作者算共同作者。
  方案 D（`plan_d`）只接受目标学者的 `author_position=first`，包括一作兼通讯及共同一作中排首位的作者。两种方案均在 `max_works` 截断之前过滤。

### 3.4 `resolve_paper` / `get_paper`

- DOI/arXiv 精确匹配优先；标题只做候选，低于阈值返回 `resolved=false`。
- `record_sha256` 必须稳定；同一论文重复查询 hash 不变。

### 3.5 `list_citations`

- S2 开启时 S2 首选，OpenAlex `cites:` 兜底；S2 关闭时直接走 OpenAlex `cites:`，`contexts_available=false`。
- OpenAlex 不提供 `isInfluential`：保持 `is_influential=null`，并写 `is_influential_available=false`；不得把未知写成 `false`。
- 编排层在 S2 关闭时使用 `sort=citation_count`；`is_influential` 只在 S2 开启时可用。
- `scan_limit` 默认 `min(4*limit, 200)`，最大 200。
- 先去重（按 citing paper_id），再排序，再截断到 `limit`。
- 排序 tie-breaker：`year desc`、`paper_id asc`；`sort=provider` 保留上游顺序。
- 返回 `scanned/returned/deduped` 与 `citations.json` 一致。
- 每次返回的 citation 写入 `cache.put_citation_edge`。

---

## 4. Fulltext / Evidence / Writer 语义

### 4.1 Fulltext

- 来源链：local_pdf → openalex_pdf → arxiv_pdf → s2_full_document。
- 解析链：pymupdf（可用时）→ pdftotext（系统可用）→ grobid（可选）→ s2_native。
- 每个候选来源的下载/解析超时 60s（`RuntimeConfig.pdf_timeout_s`），多来源会累加。
- `pdf_sha256` 哈希原始字节；`text_sha256` 哈希解析文本；quote 校验用 `text_sha256`。
- 版本选择：`source_sha256` > 显式 version > published > accepted > submitted > 最新 arXiv。
- 失败返回 `FULLTEXT_UNAVAILABLE`，`details.attempts` 记录每个来源/解析器。
- `search_within_paper` 只读缓存，不触发下载。

### 4.2 Evidence

- `record_evidence` 强制：引用边存在、quote 子串匹配、source hash 匹配、关系/证据等级匹配。
- `metadata_only` + `unknown` + 空 quote；status 固定 `needs_review`。
- `needs_review=true` 允许 fulltext 证据标记待复核。
- 去重键 `(citing,target,version,quote_hash)`；冲突返回 `EVIDENCE_CONFLICT`；同键 hash 不同返回 `SOURCE_MISMATCH`。
- `evidence.json` 顶层 `{session_id, evidence:[...]}`；原子写；session 锁；最大 5MB。
- 证据对象统一使用 `target` / `citing` / `source`，同时保留顶层 `target_paper_id` / `citing_paper_id` 便于现有 finalizer 兼容。

### 4.3 Writer

- `report_rules.py` 提供共享校验：章节解析、`[E####]`、3.x 覆盖、状态矩阵。
- **role 解析**：role 只认 `3.x.y` 的第三段（`3.1.2` 与 `3.1.2.1` 都是 role `3.2`）；
  2 级 `3.x` 标题是 work 标题而非 role，直接挂在其下的引用回退到 generic `3`，
  **不享受** `3.x.1`/`3.x.4`/第 5/6 节的未核查豁免。
- 1–6 节所有 E 必须存在；3.2/3.3 禁止 `needs_review`/`metadata_only`/`unknown`；
  `3.x.1` 允许 `metadata_only`/`needs_review`/`unknown`（`UNVERIFIED_ALLOWED`）；
  3.4/5 允许；4 只允许 `verified`；6 允许但 `needs_review` 需标“未验证”。
- 每个 3.x 至少一个 E，或 `3.x.1` 有 `returned=0`；只有无证据的 3.x 才额外要求 `3.x.1` 覆盖说明。
- **relation 与章节匹配（warning）**：`3.x.2` 只引用 `background`/`data_reuse` → warning；
  `3.x.3` 不含 `background`/`limitation`/`data_reuse`（如只写 `method_use`）→ warning；
  `3.x.2` relations 为空不给误导 warning。
- **冲突 relation**：`record_evidence` 在 `schemas.py` 与 `evidence.py` 两层都拒绝
  `positive_evaluation + limitation`（`unknown` + 其他同样拒绝）；旧账本若仍含此类组合，
  `report_rules` 报 `conflicting_relations` **error** 阻断最终化。
- `write_report` / `read_report` / `edit_report` 要求服务端绑定 session（`runtime.session_id` 或 `CITEAGENT_SESSION_ID`）；未绑定返回 `session_id_required`，参数与绑定 session 不一致返回 `session_mismatch`。
- `write_report` 默认不覆盖；`edit_report` 字面替换 + 重新校验 + 原子替换。
- 报告最大 200 KB；失败保留原文件。
- FinalizingPhase 必须复用 `report_rules.py`，不要保留第二套判断。

---

## 5. 错误、预算与缓存

- 只使用 `src/core/errors.py` 冻结错误码；不要新增错误码。
- Provider 429 → `RateLimited`；5xx/解析失败 → `UpstreamError`；超时 → `RequestTimeout`；404 → `NotFound`。
- 只对 `RATE_LIMITED` / `UPSTREAM_ERROR` / `TIMEOUT` 重试，最多 3 次，指数退避 + jitter。
- 缓存只由 Search/Provider 写；Evidence 只读；Writer 不访问 cache。
- `api_calls` 每次上游请求写一条；不记录 API key。
- API key 只从环境变量读取：`S2_API_KEY`、`OPENALEX_API_KEY`、`OPENALEX_MAILTO`。

---

## 6. 本阶段文件归属

| Lane | 任务 | 允许写 |
|---|---|---|
| A | P1+P2：providers + 学者/作品/论文/被引 | `src/mcp_tools/providers/*`、`src/mcp_tools/search/{scholars,works,papers,citations}.py`、`src/mcp_tools/search/__init__.py`、对应测试 |
| B | P3+P4：全文 + 证据 | `src/mcp_tools/search/fulltext.py`、`src/mcp_tools/parsers.py`、`src/mcp_tools/evidence.py`、对应测试 |
| C | P5：Writer + Finalizing | `src/mcp_tools/report.py`、`src/mcp_tools/report_rules.py`、`src/core/phases.py`、对应测试 |
| Integration | 装配 Services、替换 registry stub、e2e | `src/mcp_tools/services.py`、`src/mcp_tools/registry.py`、`test/test_mcp_integration.py` |

禁止修改：`src/mcp_tools/contracts.py`、`schemas.py`、`cache.py`、`runtime.py`、`http.py`、`paths.py`、`ids.py`、`envelope.py`，除非先报告并由 Integration 统一改。
