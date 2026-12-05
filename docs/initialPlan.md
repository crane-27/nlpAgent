# 引用调研 Agent 设计 v0.2

> 状态：可执行草案，替代 v0.1。  
> 修订原则：保留 v0.1 的“搜索 / 记录 / 写入”三层职责，但把概念描述收紧为可实现的接口契约；所有工具返回结构化 JSON，所有判断可回链到证据。  
> 技术前提：Python 3.11，使用项目指定的 `nlp` conda 环境；`refs/` 只作阅读参考，不直接引用其代码。

---

## 1. 目标、输入与输出

### 1.1 目标

给定一位目标学者，系统自主完成：

1. 学者身份消歧；
2. 代表性论文筛选；
3. 后续被引论文检索；
4. 被引论文全文获取与引用语境核查；
5. 引用性质判定（采用 / 扩展 / 正面评价 / 仅数据复用 / 背景 / 局限 / 未知）；
6. 生成带证据编号的中文调研报告与 CSV/JSON 证据表。

### 1.2 输入

```json
{
  "scholar": {
    "name": "目标学者姓名",
    "orcid": "0000-0000-0000-0000",
    "affiliation": "所属机构",
    "homepage": "https://...",
    "aliases": ["曾用名", "英文名"]
  },
  "scope": {
    "year_from": 2015,
    "year_to": 2026,
    "max_works": 5,
    "max_citations_per_work": 50,
    "max_fulltexts": 20,
    "triage_top_k": 20
  },
  "budget": {
    "max_wall_minutes": 30,
    "max_llm_calls": 80,
    "max_llm_tokens": 500000,
    "max_tool_calls": 400,
    "max_triage_llm_calls": 30,
    "max_s2_requests": 300,
    "max_openalex_usd": 0.5,
    "max_arxiv_requests": 50
  }
}
```

`name` 与 `orcid` 至少提供一个；只有姓名时，系统必须返回候选并做消歧，不能默认取第一条。

### 1.3 输出

```text
runs/<session_id>/
  report.md          # 中文调研报告
  evidence.json      # 结构化证据账本（Evidence MCP 增量写入）
  evidence.csv       # 扁平证据表（最终化时从 evidence.json 生成），供人工核验
  citations.json     # Orchestrator 聚合的被引候选与覆盖统计
  manifest.json      # 最终化生成的覆盖统计与来源清单
  status.json        # 当前状态
  events.jsonl       # 追加式事件流：每次工具调用、响应、状态与错误
  tool_logs/         # 始终创建；大响应完整 JSON 按 events 的 seq 命名，response_ref 必须可解析
```

### 1.4 非目标

- 不做综合影响力分数，不训练新模型；
- 不复现被引论文实验；
- 不保证覆盖目标学者的全部论文或全部引用；
- v0.2 不做前端界面，只定义后端与前端之间的文件协议。

### 1.5 成功标准

- 报告中的每条实质性判断都能用 `[E####]` 回链到证据；
- 每条非 `metadata_only` 证据的 `quote` 能在对应全文/摘要中做子串校验；`metadata_only` 证据没有 quote，固定标记为 `unknown` / `needs_review`；
- 无法取得全文的引用以 `verification=metadata_only`、`relations=["unknown"]` 标记为“未知”，不写成“不存在”；
- 同一论文的多处引用、不同版本不重复计数；
- Writer 只保证引用结构、E 编号存在与状态矩阵；引用是否语义支持结论由人工抽查；
- 在限流与预算内完成，失败可重试、可复现。

---

## 2. 总体架构

### 2.1 组件

```text
┌─────────────────────────────┐
│ Frontend（暂不实现）         │
│  POST /sessions → session_id │
│  轮询 runs/<id>/status.json  │
└──────────────┬──────────────┘
               │ 文件协议
┌──────────────▼──────────────┐
│ Agent Orchestrator           │
│ 状态机 / 预算 / 重试 / 事件日志 │
└───┬───────────┬───────────┬─┘
    │           │           │
┌───▼────┐ ┌────▼─────┐ ┌───▼────┐
│Search  │ │Evidence  │ │Writer  │
│MCP     │ │MCP       │ │MCP     │
└───┬────┘ └────┬─────┘ └───┬────┘
    │           │           │
┌───▼───────────▼───────────▼────┐
│ 全局缓存 cache/cache.db         │
│ papers / authors / citation_edges / │
│ fulltexts / api_calls           │
└────────────────────────────────┘
```

### 2.2 MCP 的组织方式

v0.1 的“三组 MCP”在**逻辑上保留**，但 v0.2 建议 **物理上先实现一个 MCP server，暴露三组命名空间工具**：

- `search.*`：学者、论文、被引、全文；
- `evidence.*`：记录、查询、校验证据；
- `writer.*`：写报告、读取报告、编辑报告；证据导出由 harness 在最终化阶段完成。

理由：三个独立进程会带来启动、健康检查、共享缓存、日志追踪和超时处理的额外成本；课程项目用一个 server 即可获得同样的职责隔离。若后续需要演示多 MCP，再按命名空间拆分，工具契约不变。

### 2.3 数据流

```text
学者消歧 → 代表作筛选 → 被引检索 → 候选 triage
  → 全文获取 → 摘录 → 证据记录与校验 → 报告写作 → 导出
```

Search MCP 是唯一可以写缓存的组件；Evidence MCP 只读缓存做校验，并把证据写入当前 session 的 `evidence.json`；Writer MCP 只读 `evidence.json`，不直接访问网络。`status.json`、`events.jsonl`、`citations.json` 由 Orchestrator 写，MCP 只返回结果，避免并发写坏文件。`citations.json` 是 Search 结果与覆盖统计的聚合视图，不是模型编辑的文件。事件流直接记录每次工具调用的请求与响应，供人事后分析自主决策；Agent 不写决策链路，也不额外维护模型理由文件。

---

## 3. 全局约定

### 3.1 统一返回包

所有 MCP 工具返回 JSON 文本（MCP content 中标记为 `application/json`），结构固定为：

```json
{
  "ok": true,
  "data": {},
  "meta": {
    "request_id": "req_01J...",
    "provider": "semantic_scholar",
    "cached": true,
    "fetched_at": "2026-12-05T10:00:00Z",
    "cost_usd": 0.0
  }
}
```

失败时：

```json
{
  "ok": false,
  "error": {
    "code": "RATE_LIMITED",
    "message": "Semantic Scholar 返回 429",
    "retryable": true,
    "retry_after_s": 3,
    "details": {}
  },
  "meta": { "request_id": "req_01J..." }
}
```

> 第 5 节各工具的输出示例只展示 `data` 部分；实际返回一律包在 `{ok, data, meta}` 统一返回包中。

**错误码冻结表**：

| code | 含义 | 可重试 |
|---|---|---|
| `INVALID_ARGUMENT` | 参数缺失/越界 | 否 |
| `NOT_FOUND` | 资源不存在 | 否 |
| `RATE_LIMITED` | 上游限流 | 是 |
| `UPSTREAM_ERROR` | 上游 5xx/解析失败 | 是 |
| `TIMEOUT` | 请求超时 | 是 |
| `BUDGET_EXHAUSTED` | 预算/配额耗尽 | 否 |
| `FULLTEXT_UNAVAILABLE` | 所有全文来源/解析器失败 | 条件：`attempts` 含 `TIMEOUT` / `RATE_LIMITED` / `UPSTREAM_ERROR` 时为是 |
| `QUOTE_NOT_FOUND` | 引文无法在来源中定位 | 否 |
| `CITATION_EDGE_NOT_FOUND` | 引用边不存在 | 否 |
| `SOURCE_MISMATCH` | 来源版本/hash 不一致 | 否 |
| `EVIDENCE_CONFLICT` | 同去重键但 claim/relations 不一致 | 否 |
| `PATH_FORBIDDEN` | 写入路径越界 | 否 |
| `INTERNAL` | 未预期错误 | 否 |

### 3.2 ID 规范

内部统一使用带前缀的规范 ID，避免跨库碰撞：

```text
paper_id  := "doi:10.xxxx/..." | "arxiv:1706.03762" | "s2:<paperId>" | "openalex:W..."
author_id := "s2:<authorId>" | "openalex:A..."
```

规则：

- 有 DOI 用 DOI；否则 arXiv；否则 S2；否则 OpenAlex；
- 所有工具接受上述任意一种，并在输出中返回 `paper_id` 与 `external_ids`；
- 缓存维护 `alias → paper_id` 映射，解析成功后再写缓存；
- 标题匹配只作为 `resolve_paper` 的候选，不自动合并；置信度低于阈值时返回候选列表（`resolved=false`），不返回错误码；
- 规范 `paper_id` 不带版本后缀；`versions` 单独记录 arXiv `vN`、OpenAlex `publishedVersion/acceptedVersion/submittedVersion` 等版本信息。

### 3.3 来源与可追溯性

每个返回 `meta` 至少包含 `provider`、`cached`、`fetched_at`；每条证据必须记录 `source`（provider、URL、版本、`pdf_sha256`、`text_sha256`、`parser`、`parser_version`、retrieved_at）。报告中不出现无法回链的“据研究”“有学者认为”等表述。

### 3.4 路径与写入

- 所有会话产物写入 `runs/<session_id>/`；唯一例外是全局缓存 `cache/cache.db`，仅 Search MCP 可写。Evidence MCP 只写当前 session 的 `evidence.json`，Writer MCP 只写 `report.md`；`session_id` 必须匹配 `^ses_[A-Za-z0-9]+$`；
- 拒绝 `..`、绝对路径、符号链接；
- 使用“临时文件 + `os.replace`”原子写入；
- 报告最大 200 KB；证据 CSV/JSON 最大 5 MB；
- API key 只从环境变量读取，不写入磁盘、不写入日志。

---

## 4. 数据模型

### 4.1 Scholar

```json
{
  "author_id": "openalex:A123456789",
  "name": "目标学者",
  "aliases": ["..."],
  "orcid": "0000-0000-0000-0000",
  "affiliations": ["..."],
  "homepage": "https://...",
  "works_count": 120,
  "cited_by_count": 8000,
  "h_index": 45,
  "sources": ["openalex", "semantic_scholar"],
  "match": {
    "confidence": "high",
    "reasons": ["ORCID 精确匹配", "机构一致"]
  }
}
```

### 4.2 Paper

```json
{
  "paper_id": "doi:10.48550/arXiv.1706.03762",
  "external_ids": {
    "doi": "10.48550/arXiv.1706.03762",
    "arxiv": "1706.03762",
    "s2": "204e307...",
    "openalex": "W2626778328",
    "pmid": null
  },
  "title": "Attention Is All You Need",
  "abstract": "...",
  "abstract_sha256": "sha256:...",
  "record_sha256": "sha256:...",
  "authors": [{"name": "...", "author_id": "..."}],
  "year": 2017,
  "venue": "NeurIPS",
  "publication_date": "2017-06-12",
  "citation_count": 207249,
  "reference_count": 41,
  "oa_locations": [{"url": "...", "version": "..."}],
  "source": "semantic_scholar",
  "fetched_at": "2026-12-05T10:00:00Z"
}
```

### 4.3 Citation

```json
{
  "target_paper_id": "doi:...",
  "citing_paper": {
    "paper_id": "doi:...",
    "title": "...",
    "year": 2024,
    "authors": [{"name": "...", "author_id": "..."}],
    "venue": "...",
    "abstract": "...",
    "abstract_sha256": "sha256:...",
    "abstract_source": "semantic_scholar",
    "tldr": "...",
    "external_ids": {},
    "versions": [
      {"paper_id": "doi:...", "version": "publishedVersion", "source": "openalex", "url": "..."}
    ]
  },
  "contexts": ["...引用原句..."],
  "intents": ["methodology"],
  "is_influential": true,
  "source": "semantic_scholar",
  "fetched_at": "2026-12-05T10:00:00Z"
}
```

### 4.4 Evidence（核心）

```json
{
  "evidence_id": "E0001",
  "session_id": "ses_...",
  "target": {"paper_id": "doi:...", "title": "..."},
  "citing": {"paper_id": "doi:...", "title": "...", "year": 2024},
  "relations": ["method_use", "positive_evaluation"],
  "claim_zh": "该后续工作在模型流程中直接采用了目标方法，并报告了性能提升。",
  "quote": "We adopt the proposed ... and observe a 2.1 point improvement.",
  "quote_hash": "sha256:...",
  "locator": {
    "page": 4,
    "section": "3.1",
    "paragraph": 2,
    "char_start": 1200,
    "char_end": 1320
  },
  "source": {
    "provider": "openalex_pdf",
    "url": "https://...",
    "version": "published",
    "pdf_sha256": "sha256:...",
    "text_sha256": "sha256:...",
    "abstract_sha256": null,
    "record_sha256": null,
    "parser": "pymupdf",
    "parser_version": "1.24.x",
    "retrieved_at": "2026-12-05T10:00:00Z"
  },
  "verification": "fulltext",
  "status": "verified",
  "author_assessment": {
    "author_id": "openalex:A...",
    "name": "...",
    "affiliations": ["..."],
    "is_high_impact": null,
    "signals": [],
    "confidence": null,
    "note": "v0.2 预留，自动流程不填写"
  },
  "created_at": "2026-12-05T10:00:00Z",
  "notes": ""
}
```

`author_assessment` 是 v0.2 的**预留字段**：schema 保留，自动流程不要求填写，当前不参与 `evidence.status`、正向判定或报告结论；`evidence.csv` 中对应列允许为空。后续版本再通过 `get_author_signals` 或人工填写补全。系统当前不自动判断“高影响力”，也不做基于头衔、机构排名的规则校验。

**关系枚举**：

| 值 | 含义 | 最低证据要求 |
|---|---|---|
| `method_use` | 直接采用方法/模型/系统 | 全文 |
| `extension` | 在原文基础上扩展/迁移 | 全文 |
| `positive_evaluation` | 明确的正面评价 | 全文（由模型判断是否构成正面评价；不做关键词规则校验） |
| `data_reuse` | 仅复用数据集/代码/资源 | 全文或摘要 |
| `background` | 背景性提及 | 全文或摘要 |
| `limitation` | 负面评价、局限、失败复现 | 全文 |
| `unknown` | 未能取得全文或语境不足 | 元数据即可，但不得计入正向 |

同一引用可以有多个关系，例如 `["method_use", "positive_evaluation"]`。`unknown` 必须单独记录，不能与正向关系混用。

**校验规则（Evidence MCP 强制执行）**：

1. `target` 与 `citing` 的引用边必须存在于缓存；
2. `quote` 非空时必须能在 `source` 对应全文/摘要中定位（归一化空白、连字符、连字后做子串匹配）；`verification=metadata_only` 且 `relations=["unknown"]` 时允许空 quote；
3. 来源 hash 按 `verification` 匹配：`fulltext` 用 `source.text_sha256`（同时校验 `pdf_sha256`）；`abstract` 用 `source.abstract_sha256`；`metadata_only` 用 `source.record_sha256`；
4. `verification=fulltext` 时不得只依据摘要；
5. `method_use` / `extension` / `limitation` 必须有全文；
6. `unknown` 不得与其他关系同时出现；
7. 同一 `(citing, target, version, quote_hash)` 去重；空 quote 的 metadata-only 证据按 `(citing, target, version, record_sha256)` 去重；
8. 校验失败返回 `QUOTE_NOT_FOUND` / `SOURCE_MISMATCH`，不得静默降级。

`verification=metadata_only` 时 `status` 固定为 `needs_review`，`relations` 只能是 `["unknown"]`，`locator` 可为空对象。`positive_evaluation` 与 `author_assessment` 由模型/人工判断，**不做基于关键词、头衔或机构排名的自动校验**；`author_assessment` 不参与 `status` 判定。若模型无法确认 `positive_evaluation`，不得自动降级为 `background` / `data_reuse`：保留原 `relations`，把 `status` 置为 `needs_review`，报告中只能进入 3.4/5/6，等待人工复核。

`status` 枚举固定为 `verified` / `needs_review`。`needs_review` 表示证据已记录但结论或关系需人工复核，不等于删除，也不允许被自动改写为其他关系。

**报告引用矩阵（Writer 强制）**：

| evidence.status | 3.2 实质性正向 | 3.3 背景/局限/数据复用 | 3.4/5 未核查/限制 | 4 高影响力 | 6 证据表 |
|---|---|---|---|---|---|
| `verified` | 允许 | 允许 | 允许 | 允许 | 允许 |
| `needs_review` | 禁止 | 禁止 | 允许 | 禁止 | 允许，需标注“未验证” |

`unknown` 关系只能出现在 3.4/5；`metadata_only` 证据（其关系固定为 `unknown`）只能进入 3.4/5/6，不能进入 3.2/3.3/4，进入第 6 节时必须在证据表中标注“未验证”。Writer 按 Markdown 章节标题识别；违反矩阵时拒绝写入。第 4 节“高影响力引用者观察”为预留节，可整节省略；若填写，必须有可追溯来源，否则写“未核查”。

### 4.5 Status / Event

见第 8 节。

---

## 5. 接口契约

### 5.0 工具总表

> 文档中的 `search.xxx` 表示逻辑分组；实际注册到 MCP 时使用下划线前缀 `search_xxx` / `evidence_xxx` / `writer_xxx`，避免宿主对点号的处理差异。所有工具用 Pydantic 模型定义输入输出，并生成 JSON Schema；默认拒绝未知字段（`extra="forbid"`）。

| 命名空间 | 工具 | 作用 |
|---|---|---|
| `search` | `search_scholars` | 姓名/ORCID 检索学者候选 |
| `search` | `get_scholar` | 取学者详情 |
| `search` | `list_author_works` | 取学者论文列表 |
| `search` | `resolve_paper` | DOI/arXiv/标题解析为规范 paper_id |
| `search` | `get_paper` | 取论文元数据 |
| `search` | `list_citations` | 取“谁引用了该论文”及引用语境 |
| `search` | `get_fulltext` | 取全文摘录（非整篇返回） |
| `search` | `search_within_paper` | 在全文缓存内检索片段 |
| `evidence` | `record_evidence` | 记录并校验一条证据 |
| `evidence` | `list_evidence` | 查询证据列表 |
| `evidence` | `get_evidence` | 取单条证据 |
| `writer` | `write_report` | 写入最终报告并校验引用 |
| `writer` | `read_report` | 读取当前报告内容，供模型自查 |
| `writer` | `edit_report` | 对报告做受控替换 |

### 5.1 `search.search_scholars`

**输入**

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `name` | string | 条件 | 姓名；与 `orcid` 至少一个 |
| `orcid` | string | 条件 | ORCID，精确匹配优先 |
| `affiliation` | string | 否 | 机构，用于消歧 |
| `homepage` | string | 否 | 个人主页 |
| `limit` | int | 否 | 默认 10，最大 20 |

**输出**

```json
{
  "candidates": [
    {
      "author_id": "openalex:A...",
      "name": "...",
      "aliases": [],
      "orcid": "...",
      "affiliations": ["..."],
      "homepage": "...",
      "works_count": 120,
      "cited_by_count": 8000,
      "h_index": 45,
      "sources": ["openalex", "semantic_scholar"],
      "match": {"confidence": "high", "reasons": ["ORCID 精确匹配"]}
    }
  ]
}
```

**行为约定**

- 同时查询 OpenAlex Authors 与 S2 Author Search；
- 仅使用可直接获得的信号合并候选：ORCID、姓名+机构、主页 URL、别名；不默认抓取合作者网络或论文主题；
- 如确需合作者/主题信号，由调用方对候选另行调用 `list_author_works`，不作为 `search_scholars` 的默认消歧依据；
- `match.reasons` 只能列出实际使用的信号，不得声称未计算的合作者重合或主题匹配；
- **不自动选择**；候选为空返回 `NOT_FOUND`，多个候选以 `ok:true, data.candidates` 返回，不返回歧义错误；
- 消歧阈值：强信号（ORCID）直接 high；仅姓名+机构为 medium；只有姓名为 low。

### 5.2 `search.get_scholar`

**输入**：`{"author_id": "..."}`  
**输出**：`Scholar` 对象。  
**错误**：`NOT_FOUND`。

### 5.3 `search.list_author_works`

**输入**

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `author_id` | string | 是 | 规范 author_id |
| `year_from` | int | 否 | 含 |
| `year_to` | int | 否 | 含 |
| `sort` | enum | 否 | `cited_by_count`（默认）/ `year` / `title` |
| `order` | enum | 否 | `desc`（默认）/ `asc` |
| `limit` | int | 否 | 默认 50，最大 100 |
| `cursor` | string | 否 | 游标分页 |

**输出**

```json
{
  "author_id": "openalex:A...",
  "works": [
    {
      "paper_id": "doi:...",
      "title": "...",
      "year": 2020,
      "venue": "...",
      "citation_count": 1200,
      "reference_count": 45,
      "authors": [{"name": "...", "author_id": "..."}],
      "author_position": "first",
      "external_ids": {},
      "versions": [
        {"paper_id": "doi:...", "version": "publishedVersion", "source": "openalex", "url": "..."},
        {"paper_id": "arxiv:1706.03762", "version": "v7", "source": "arxiv", "url": "https://arxiv.org/abs/1706.03762v7"}
      ]
    }
  ],
  "next_cursor": "...",
  "total": 120
}
```

**行为约定**

- 只返回作者身份匹配的论文，不能只按姓名过滤；
- 同一论文的 arXiv/published 版本合并，保留 `versions`；
- `versions` 来自 OpenAlex `locations[].version` 和 arXiv API `<id>` 的 `vN` 后缀；S2/OpenAlex 的 `externalIds.ArXiv` 通常不含 `vN`，不得假设编号自带版本；规范 `paper_id` 不带版本后缀；
- 默认按引用数降序，供代表作筛选。

### 5.4 `search.resolve_paper`

**输入**

```json
{
  "doi": "10.xxxx/...",
  "arxiv_id": "1706.03762",
  "title": "...",
  "year": 2017,
  "authors": ["..."]
}
```

至少提供一个标识；`title` 仅作为候选匹配。

**输出**

```json
{
  "resolved": true,
  "paper_id": "doi:...",
  "external_ids": {},
  "title": "...",
  "year": 2017,
  "match_confidence": "high"
}
```

无法唯一确定时：

```json
{
  "resolved": false,
  "candidates": [
    {"paper_id": "...", "title": "...", "year": 2017, "match_confidence": "medium"}
  ]
}
```

**行为约定**：DOI/arXiv 精确匹配优先；标题匹配低于阈值不自动合并，统一返回 `{resolved:false, candidates:[...]}`，不返回歧义错误。

### 5.5 `search.get_paper`

**输入**：`{"paper_id": "..."}`  
**输出**：`Paper` 对象。  
**说明**：OpenAlex 的 `abstract_inverted_index` 由服务端还原为 `abstract`；返回 `abstract_source`、`abstract_sha256`（摘要版本 hash）与 `record_sha256`（元数据记录 hash），供 `record_evidence` 校验来源。

### 5.6 `search.list_citations`

**输入**

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `paper_id` | string | 是 | 目标论文 |
| `year_from` | int | 否 | 被引论文年份下界 |
| `year_to` | int | 否 | 上界 |
| `limit` | int | 否 | 默认 50，最大 100 |
| `cursor` | string | 否 | 游标 |
| `sort` | enum | 否 | `is_influential`（默认）/ `citation_count` / `year` / `provider` |
| `order` | enum | 否 | `desc`（默认）/ `asc`；`sort=provider` 时忽略 |
| `scan_limit` | int | 否 | 候选池扫描上限，默认 `min(4*limit, 200)`，最大 200 |
| `include_contexts` | bool | 否 | 默认 true |
| `include_intents` | bool | 否 | 默认 true |
| `include_abstract` | bool | 否 | 默认 true；用于摘要级 triage，避免逐篇 `get_paper` |
| `include_tldr` | bool | 否 | 默认 true；无 TLDR 时返回 null |

**输出**

```json
{
  "paper_id": "doi:...",
  "citations": [
    {
      "citing_paper": {
        "paper_id": "doi:...",
        "title": "...",
        "year": 2024,
        "authors": [{"name": "...", "author_id": "..."}],
        "venue": "...",
        "citation_count": 42,
        "abstract": "...",
        "abstract_sha256": "sha256:...",
        "abstract_source": "semantic_scholar",
        "tldr": "...",
        "external_ids": {},
        "versions": [
          {"paper_id": "doi:...", "version": "publishedVersion", "source": "openalex", "url": "..."}
        ]
      },
      "contexts": ["...引用原句..."],
      "contexts_available": true,
      "intents": ["methodology"],
      "is_influential": true,
      "source": "semantic_scholar"
    }
  ],
  "next_cursor": "...",
  "total": 321,
  "scanned": 120,
  "returned": 50,
  "deduped": 3
}
```

**行为约定**

- **方向必须是“谁引用了目标论文”**，不是目标论文的参考文献；
- S2 为首选，取 `contexts` / `intents` / `isInfluential` / `abstract` / `tldr`；
- S2 不可用时可用 OpenAlex `cites:` 兜底：`contexts` 为空，但可用 `abstract_inverted_index` 还原摘要，必须标记 `contexts_available=false` 与 `abstract_source="openalex"`；
- `abstract` / `tldr` 缺失时返回 null，不为了补全而逐篇调用 `get_paper`；仅在 triage 后的少量候选上补取；
- 按 `citing_paper.paper_id` 去重，合并同一论文的不同版本；`versions` 按 5.3 的规则聚合；
- **排序在去重之后执行**：先按 `scan_limit` 抓取候选池 → 规范化并去重（以 `paper_id` 为单位）→ 按 `sort`/`order` 排序 → 截断到 `limit`；
- 排序主键为 `sort`，并列时按 `year desc`、`paper_id asc` 作稳定 tie-breaker；`sort=provider` 保留上游顺序，仅在页内去重；
- `next_cursor` 是扫描完 `scan_limit` 后的上游游标；`scanned` 为实际扫描数，`returned` 为去重排序后返回数，`deduped` 为扫描池内被去掉的重复数；
- 返回 `total` 是上游估计值，报告中说明覆盖数量与实际核查数量。

### 5.7 `search.get_fulltext`

**输入**

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `paper_id` | string | 是 | 目标论文 |
| `version` | string | 否 | `published` / `accepted` / `submitted` / `arxiv:vN`；默认 `published > accepted > submitted > 最新 arXiv` |
| `source_sha256` | string | 否 | 指定已缓存的文本版本；优先于 `version`，用于证据复现 |
| `parser` | enum | 否 | `auto`（默认）/ `pymupdf` / `grobid`；`grobid` 需要可用的 PDF |
| `query` | string | 否 | 检索词；省略时返回正文开头 |
| `section` | string | 否 | 章节标题/编号 |
| `max_chars` | int | 否 | 默认 4000，最大 12000 |

**输出**

```json
{
  "paper_id": "doi:...",
  "source": "openalex_pdf",
  "parser": "pymupdf",
  "parser_version": "1.24.x",
  "version": "published",
  "selected_version": "published",
  "available_versions": ["published", "arxiv:v7"],
  "pdf_sha256": "sha256:...",
  "text_sha256": "sha256:...",
  "url": "https://...",
  "excerpt": "...",
  "locator": {"page": 4, "section": "3.1", "paragraph": 2},
  "sections": [{"title": "Introduction", "start": 0, "end": 1800}],
  "truncated": false
}
```

**行为约定**

- 不返回整篇全文；按 `query` / `section` 返回摘录；两者都省略时返回正文开头 `max_chars` 字符与章节列表；
- **来源链与解析链分离**：来源为 `local_pdf` → `openalex_pdf` → `arxiv_pdf` → `s2_full_document`；解析器为 `pymupdf`（默认）、`grobid`（可选增强）或 `s2_native`（S2 已解析文本，没有 PDF）；GROBID 不是全文来源；
- `version` 选择顺序：`source_sha256` 精确匹配 > 显式 `version` > `published > accepted > submitted > 最新 arXiv`；指定版本不可用时返回 `NOT_FOUND`，并在 `details.available_versions` 中列出可用版本；
- `parser=grobid` 时必须已有可用 PDF；没有 PDF 时返回 `INVALID_ARGUMENT`，不得把 GROBID 当作独立全文来源；
- 本地 PDF 目录由服务端启动配置 `LOCAL_PDF_DIR` 指定，Agent 不能传入任意路径；
- `pdf_sha256` 标识原始 PDF 字节；`text_sha256` 标识当前解析器抽取的正文文本；quote 校验使用 `text_sha256`，来源追溯同时记录 `pdf_sha256`、`parser`、`parser_version`；`source=s2_full_document` 时没有 PDF，`pdf_sha256` 为 null、`parser` 为 `s2_native`；
- 全部来源失败时返回 `FULLTEXT_UNAVAILABLE`，`details.attempts` 为数组，每项含 `{source, parser?, code, retryable, message}`；只要存在 `TIMEOUT` / `RATE_LIMITED` / `UPSTREAM_ERROR`，返回 `retryable=true` 与 `retry_after_s`；只有确认无 OA 版本、PDF 损坏或解析永久失败时才返回不可重试；
- 全文缓存按 `(paper_id, version, parser, parser_version, text_sha256)` 存储，并保存 `pdf_sha256`；Evidence 校验使用同一 `text_sha256`；
- 下载限制：仅 http/https，最大 50 MB，超时 60 秒，拒绝内网地址。

### 5.8 `search.search_within_paper`

**输入**

```json
{
  "paper_id": "doi:...",
  "version": "published",
  "source_sha256": "sha256:...",
  "query": "adopt the proposed method",
  "limit": 10,
  "context_chars": 300
}
```

`version` 与 `source_sha256` 均可选，规则与 `get_fulltext` 相同；指定 `source_sha256` 时只在该文本版本内检索。

**输出**

```json
{
  "paper_id": "doi:...",
  "version": "published",
  "parser": "pymupdf",
  "parser_version": "1.24.x",
  "pdf_sha256": "sha256:...",
  "text_sha256": "sha256:...",
  "snippets": [
    {
      "quote": "...",
      "locator": {"page": 4, "section": "3.1", "paragraph": 2},
      "score": 0.82
    }
  ]
}
```

**说明**：用于在已缓存全文中定位引用语境，避免把整篇全文塞进上下文。`text_sha256` 必须原样传给 `record_evidence.source_sha256`。

**说明**：用于在已缓存全文中定位引用语境，避免把整篇全文塞进上下文。

### 5.9 `evidence.record_evidence`

**输入**

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `target_paper_id` | string | 是 | 目标论文 |
| `citing_paper_id` | string | 是 | 引用论文 |
| `quote` | string | 条件 | 原文短引，保留原语言；仅 `relations=["unknown"]` 且 `verification=metadata_only` 时可为空 |
| `locator` | object | 是 | 页码/章节/段落/字符偏移；元数据未知时可为空对象 |
| `claim_zh` | string | 是 | 该证据支持的中文结论 |
| `relations` | string[] | 是 | 见 4.4 枚举 |
| `source_sha256` | string | 是 | 全文用 `get_fulltext.text_sha256`；摘要用 `abstract_sha256`；纯元数据用 `record_sha256` |
| `verification` | enum | 是 | `fulltext` / `abstract` / `metadata_only` |
| `author_assessment` | object | 否 | v0.2 预留字段，自动流程不要求填写；不做自动影响力校验 |
| `notes` | string | 否 | 备注 |

**输出**

```json
{
  "evidence_id": "E0001",
  "status": "verified",
  "quote_hash": "sha256:...",
  "duplicate": false,
  "warnings": []
}
```

**强制校验**

- 引用边存在；
- quote 非空时子串匹配；`metadata_only` + `unknown` 允许空 quote，但 `status` 必须为 `needs_review`；
- `source.text_sha256` 与缓存文本一致；`metadata_only` 使用 `record_sha256`；
- 关系与证据等级匹配；`metadata_only` 只能与 `unknown` 组合；
- 完全重复（同一去重键 + 相同 `claim_zh` + 相同 `relations`）返回已有 `evidence_id`，`duplicate=true`；
- 同一去重键但 `claim_zh` 或 `relations` 不一致时返回 `EVIDENCE_CONFLICT`，不覆盖已有记录；仅 source hash 不一致时返回 `SOURCE_MISMATCH`；
- 失败返回明确错误码，不创建证据。

### 5.10 `evidence.list_evidence` / `get_evidence`

```json
// list_evidence 输入
{"target_paper_id": "doi:...", "citing_paper_id": "doi:...", "relations_any": ["method_use"], "status": "verified"}

// 输出
{"evidence": [{"evidence_id": "E0001", "claim_zh": "...", "relations": ["method_use"], "status": "verified"}]}
```

`get_evidence` 返回 4.4 的完整对象。`list_evidence` / `get_evidence` 只读当前 session 的 `evidence.json`。

### 5.11 `writer.write_report`

**输入**

```json
{
  "session_id": "ses_...",
  "markdown": "# 标题\n... [E0001] ...",
  "overwrite": false
}
```

**输出**

```json
{
  "path": "runs/ses_.../report.md",
  "bytes": 12345,
  "cited_evidence_ids": ["E0001", "E0002"],
  "warnings": []
}
```

**强制校验**

- 报告中 1–6 节的所有 `[E####]` 必须存在且属于当前 session；第 7 节为人工分析，不参与自动校验；
- `cited_evidence_ids` 必须非空；报告正文没有任何 `[E####]` 时直接拒绝；
- 每个 `### 3.x` 代表作小节至少包含一个 `[E####]`；若该代表作确实返回 0 条被引候选，允许在 `3.x.1` 写 `returned=0` 的覆盖统计并省略 E；
- 含 `3.2` 正向结论的小节至少有一个 `verified` 证据；`3.2` 不得出现 `needs_review` / `metadata_only` / `unknown`；
- 按 4.4 的“报告引用矩阵”校验证据状态：`needs_review` 不得进入 3.2/3.3/4，只允许 3.4/5/6；`unknown` 只能出现在 3.4/5；`metadata_only` 只能进入 3.4/5/6；
- 以上只是章节级/结构级校验；引用是否语义支持 claim 仍需人工抽查，Writer 不做语义判定；
- 路径必须在 session 目录内；
- 原子写入；默认不覆盖已有最终报告，覆盖需 `overwrite=true`；
- 报告超过 200 KB 拒绝。

### 5.12 `writer.read_report`

**输入**

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `session_id` | string | 是 | 会话 ID |
| `offset` | int | 否 | 字符偏移，默认 0 |
| `max_chars` | int | 否 | 默认 8000，最大 20000 |

**输出**

```json
{
  "path": "runs/ses_.../report.md",
  "content": "# 标题\n...",
  "bytes": 12345,
  "sha256": "sha256:...",
  "truncated": false,
  "next_offset": null
}
```

**行为约定**

- 只读当前 session 的 `report.md`，不接受任意路径；
- 报告不存在返回 `NOT_FOUND`；
- 超过 `max_chars` 时 `truncated=true`，`next_offset` 给出下一次读取位置；
- 供模型在 `write_report` / `edit_report` 后自查措辞、结构和 `[E####]` 引用是否完整；
- 不触发最终化，不修改文件。

### 5.13 `writer.edit_report`

**输入**

```json
{"session_id": "ses_...", "find": "旧表述", "replace": "新表述", "expected_count": 1}
```

**输出**：`{"path": "...", "replacements": 1}`。  
仅做受控文本替换，不执行任意 patch。替换流程：写临时文件 → 重新校验 `[E####]` 与报告引用矩阵 → 检查不超过 200 KB → `os.replace` 原子替换；任一步失败则保留原文件并返回 `INVALID_ARGUMENT`（超限）或相应引用错误。

### 5.14 会话最终化（harness 内部，不是 MCP 工具）

证据导出不再是模型可调用工具。证据账本固定为 `runs/<session_id>/evidence.json`，由 Evidence MCP 在每次 `record_evidence` 时串行、原子写入（顶层结构 `{session_id, evidence: [...]}`）；最终化只读该文件，不创建新证据。会话停留在 `WRITING_REPORT`，模型可以 `write_report` → `read_report` → `edit_report` 反复自查；当 Agent 结束写作、不再调用工具时，Orchestrator 将状态切到 `FINALIZING` 并自动执行：

```text
finalize_session(session_id)
  1. 重新校验 report.md 中 1–6 节的全部 [E####]（第 7 节为人工分析，不参与）
  2. 校验并读取 evidence.json
  3. 从 evidence.json 生成扁平 evidence.csv
  4. 更新 citations.json 的最终覆盖统计，生成 manifest.json（覆盖统计 + 来源清单）
  5. 将 state 置为 completed、phase 置为 COMPLETED
```

`evidence.csv` 列固定为：

```text
evidence_id,target_paper_id,target_title,citing_paper_id,citing_title,year,venue,
relations,claim_zh,quote,page,section,verification,status,source_url,source_version,
pdf_sha256,text_sha256,source_sha256,parser,parser_version,retrieved_at,
author_name,author_is_high_impact,author_signals,notes
```

`source_sha256` 是实际参与校验的 hash：`verification=fulltext` 时等于 `text_sha256`，`abstract` 时等于摘要 hash，`metadata_only` 时等于 `record_sha256`；`retrieved_at` 是来源抓取时间。`author_is_high_impact` / `author_signals` 为预留列，v0.2 允许为空；`pdf_sha256` 在 `s2_native` 来源下为空；二者均不作为证据 `status` 或正向结论的判定依据。

最终化是幂等的：同一 `session_id` 重复执行时，若输入未变化则覆盖同名产物并保持内容一致；不得由模型决定是否导出或选择导出格式。若 `report.md` 不存在或引用校验失败，状态置为 `FAILED`，不生成最终 `evidence.csv`。

---

## 6. 关键流程与自主决策

### 6.1 生命周期与状态机

`state` 表示生命周期（`created` / `running` / `paused` / `completed` / `failed` / `cancelled`），`phase` 表示工作流阶段（大写枚举）。两者分开记录，不能混用。

```text
CREATED
  → RESOLVING_SCHOLAR
  → NEEDS_DISAMBIGUATION（候选不唯一时暂停）
  → SELECTING_WORKS
  → COLLECTING_CITATIONS
  → TRIAGING_CITATIONS
  → FETCHING_FULLTEXT
  → RECORDING_EVIDENCE
  → WRITING_REPORT
  → FINALIZING
  → COMPLETED

任一阶段 → FAILED / CANCELLED / BUDGET_EXHAUSTED
```

`phase` 的终止值 `FAILED` / `CANCELLED` / `BUDGET_EXHAUSTED` 分别映射到 `state="failed"` / `"cancelled"` / `"failed"`。`NEEDS_DISAMBIGUATION` 只能通过 8.1 的消歧接口恢复；此时 `state="paused"`、`phase="NEEDS_DISAMBIGUATION"`，暂停期间不得进入 `FINALIZING`。每次 phase 变化写 `status.json` 与 `events.jsonl`；事件流记录每次搜索/工具调用的请求、响应摘要与结果，不额外写入模型理由。Agent 不写决策链路；是否存在“由证据触发的自主决策”由人事后从事件流分析。

### 6.2 学者消歧

1. `search_scholars` 返回候选；
2. 计算匹配分：ORCID（强）+ 机构 + 主页 + 别名；不默认抓取合作者网络或论文主题；
3. 若最高分 ≥ 阈值且领先第二名 ≥ 阈值，继续；
4. 否则进入 `NEEDS_DISAMBIGUATION`，把候选写入 `status.json.candidates`，停止自动流程；前端/用户通过 `POST /sessions/{session_id}/disambiguate` 选择候选或补充 ORCID，成功后转 `SELECTING_WORKS`；
5. 暂停期间不得触发 `FINALIZING`；任何情况下不得把“同名”直接当作同一人。

### 6.3 代表作筛选

规则由配置给出，默认：

- 必须属于目标 `author_id`；
- 年份在 `scope.year_from`–`year_to`；
- 按 `citation_count` 降序；
- 取前 `max_works` 篇；
- 合并同一论文的 arXiv/published 版本；
- 记录每篇的筛选理由（引用数、年份、venue、作者位置）。

不把“高被引”直接等同于“高影响力”；代表作只是调查入口。

### 6.4 被引检索与 triage

1. 对每篇代表作调用 `list_citations`（`include_abstract=true`、`include_tldr=true`），按 5.6 的 `scan_limit` 扫描候选池，按 `sort` 排序后取前 `max_citations_per_work` 条；
2. **先用确定性规则做 triage**，不逐条调用 LLM：
   - `is_influential=true` 优先；
   - `intents` 含 methodology/result 优先；
   - `contexts` 含 adopt/use/extend/improve 等动词优先；
   - 有 `tldr`/`abstract` 且命中方法、采用、扩展等语义优先；
   - 年份较新、venue 相关；
   - 引用者身份信号为 v0.2 预留，可留空，不参与自动判定。
3. 每篇代表作取 triage 分数最高的 `scope.triage_top_k`（默认 20）条进入全文核查，受全局 `max_fulltexts` 限制；只有语境含糊的少量候选才允许调用 LLM 判定，且受 `max_triage_llm_calls` 限制；
4. 摘要缺失的候选只在进入 top-k 后逐篇 `get_paper` 补取，不对全部 250 条逐篇补摘要；
5. 不能因为“摘要看起来是背景引用”就完全跳过；至少保留覆盖统计。

### 6.5 全文获取链

```text
PDF 来源链：
  本地 PDF（若用户提供）
    → OpenAlex OA PDF
    → arXiv PDF
    → S2 full-document
    → 失败：FULLTEXT_UNAVAILABLE

解析链：
  PyMuPDF（默认，CPU）
    → GROBID（可选增强，需要已取得的 PDF）
    → s2_native（S2 已解析文本，无 PDF）
```

- **GROBID 是解析器，不是全文来源**；没有 PDF 输入时不能单独使用 GROBID；
- GROBID 未部署时用 PyMuPDF 提取文本；GROBID 作为增强，不作为单点依赖；
- 解析后统一为纯文本 + 章节 + 页码/段落定位；保留原始 PDF/URL、`pdf_sha256`、`text_sha256`、`parser`、`parser_version`；
- 引用核查只看被引论文正文，不用目标论文的参考文献代替；
- 全文缺失时记录 `verification=metadata_only`、`relations=["unknown"]`，报告中单列“未核查”。

### 6.6 证据记录

- Agent 先 `search_within_paper` 找到候选句，再 `record_evidence`；
- quote 必须来自缓存全文，不能由模型改写；
- 每条证据只支持一个 `claim_zh`；一个 claim 可以有多条证据；
- 记录后立即校验；失败则换片段或标记 unknown；
- 报告写作只能引用已验证证据。

### 6.7 报告结构

```text
# 目标学者引用影响力调研
## 1. 调研范围与方法
## 2. 学者消歧与代表作筛选
## 3. 逐篇代表作的被引分析
### 3.x 代表作标题
#### 3.x.1 检索与覆盖
#### 3.x.2 实质性正向引用
#### 3.x.3 背景/局限/仅数据复用
#### 3.x.4 未能核查
## 4. 高影响力引用者观察（预留，可省略）
## 5. 覆盖统计与限制
## 6. 证据表
## 7. 关键决策复盘（人工附录，非 Agent 生成）
```

每条实质性判断使用 `[E0001]`；`unknown` 只能出现在“未能核查/限制”部分，不能进入正向总结。第 7 节是人工分析附录：Agent 不生成、不写入决策链路；由人根据 `events.jsonl` 在 `COMPLETED` 后追加到 `report.md` 第 7 节，选取“中间证据 → 下一步动作 → 结果”的案例，不参与 `[E####]` 自动校验。

### 6.8 预算与停止

硬上限（可由输入覆盖，但不得超过系统上限）：

```json
{
  "max_wall_minutes": 30,
  "max_llm_calls": 80,
  "max_llm_tokens": 500000,
  "max_tool_calls": 400,
  "max_triage_llm_calls": 30,
  "max_s2_requests": 300,
  "max_openalex_usd": 0.5,
  "max_arxiv_requests": 50,
  "max_fulltexts": 20,
  "max_citations_per_work": 50,
  "max_works": 5
}
```

**计数口径**：

- `llm_call`：一次模型调用（生成或工具选择），按 LLM provider 的响应计；
- `tool_call`：一次 MCP 工具调用；一个 tool call 内部可能产生 0–n 次上游请求；
- `api_request`：一次上游 HTTP 请求，按 provider 分别计入 `max_s2_requests`、`max_arxiv_requests` 或 OpenAlex 预算；
- `triage_top_k` 属于 `scope`，不是预算；`max_triage_llm_calls` 是 `max_llm_calls` 的子集。

达到任一上限：停止新请求，写 `BUDGET_EXHAUSTED`，报告中说明覆盖缺口；不得用模型猜测补齐。

---

## 7. 缓存、限流与重试

### 7.1 缓存

全局 SQLite：`cache/cache.db`（gitignore），表结构：

| 表 | 主键 | 内容 |
|---|---|---|
| `authors` | `author_id` | 学者 JSON、来源、fetched_at、ttl |
| `papers` | `paper_id` | 论文 JSON、来源、fetched_at、ttl |
| `aliases` | `alias` | `alias → paper_id` |
| `citation_edges` | `(target_id, citing_id)` | 引用语境、intents、来源 |
| `fulltexts` | `(paper_id, version, parser, parser_version, text_sha256)` | 本地路径、provider、`pdf_sha256`、locator 索引 |
| `api_calls` | `id` | provider、endpoint、params_hash、status、cost_usd、ts |
| `negative_cache` | `key` | 失败原因、expires_at |

TTL 默认：

- 学者/论文元数据：30 天；
- 被引列表：7 天；
- 全文：按版本永久缓存（内容 hash 不变）；
- 负缓存：10 分钟（429/404）。

所有缓存写入由 Search MCP 负责；Evidence MCP 只读缓存做校验，并写当前 session 的 `evidence.json`；Writer MCP 不访问缓存。证据账本为 session 目录下的 `evidence.json`，不属于 `cache/`。

### 7.2 限流

| 来源 | 限制 | 实现 |
|---|---|---|
| Semantic Scholar | 有 key 默认 1 RPS；匿名共享池易 429 | 令牌桶 + 串行队列；429/5xx 指数退避 + jitter |
| OpenAlex | 无 key 10 RPS / $0.10 每天；key 30 RPS / $1 每天 | 令牌桶 + 预算账本；优先单条查询 |
| arXiv | 1 请求 / 3 秒，单连接 | 全局最小间隔 3s |
| GROBID | 本地 CPU/内存受限 | 信号量并发 ≤2；503 等 5–10s 重试 |
| LLM | 由 provider 决定 | 超时、重试、token 预算 |

### 7.3 重试与熔断

- 仅对 `RATE_LIMITED` / `UPSTREAM_ERROR` / `TIMEOUT` 重试；
- `get_fulltext` 内部对每个来源/解析器分别重试；聚合返回 `FULLTEXT_UNAVAILABLE` 时，`details.attempts` 记录每项错误及 `retryable`，只要存在可重试项就允许 Orchestrator 延迟重试；
- 只有确认无 OA 版本、PDF 损坏或解析永久失败时，才标记不可重试；
- 最多 3 次，指数退避 + 随机 jitter；
- 连续失败触发熔断，切换到备用来源（如 S2 → OpenAlex）；
- 每个请求记录 `api_calls`，便于复现与成本核算。

### 7.4 预算账本

- OpenAlex：读取响应头 `x-ratelimit-*`，记录每次请求成本；配置预算是上限，实际可用额度以 provider 当前返回为准（匿名额度可能低于配置值）；
- S2：按请求数计；arXiv：按请求数计；
- 每次工具调用前检查剩余预算，耗尽返回 `BUDGET_EXHAUSTED`。

---

## 8. 前端协议

### 8.1 HTTP 接口（最小）

```http
POST /sessions
Content-Type: application/json

{
  "scholar": {"name": "...", "orcid": "...", "affiliation": "..."},
  "scope": {"year_from": 2015, "year_to": 2026, "max_works": 5},
  "budget": {"max_wall_minutes": 30, "max_openalex_usd": 0.5}
}
```

响应：

```json
{"session_id": "ses_...", "status_path": "runs/ses_.../status.json"}
```

受理后，Orchestrator 立即创建 `runs/<session_id>/`，先写 `request.json`（原始请求 + `received_at` + `schema_version`），再写 `status.json`（`state="created"`、`phase="CREATED"`）。`request.json` 是只读输入快照；消歧后的选择写入 `status.json`，不改写原始请求。

进入 `NEEDS_DISAMBIGUATION` 后，必须调用：

```http
POST /sessions/{session_id}/disambiguate
Content-Type: application/json

{
  "author_id": "openalex:A..."
}
```

`author_id` 必须来自 `status.json.candidates`；也可改为提供 `orcid` 重新消歧。成功后返回：

```json
{"session_id": "ses_...", "state": "running", "phase": "SELECTING_WORKS"}
```

选择无效时保留 `NEEDS_DISAMBIGUATION`，更新 `candidates` 并返回 `INVALID_ARGUMENT`/`NOT_FOUND`。

可选：

```http
POST /sessions/{session_id}/cancel
GET  /health
```

除此之外，后端不主动推送事件；前端轮询文件。

### 8.2 文件布局

```text
runs/<session_id>/
  request.json       # Orchestrator 受理时写入的只读输入快照
  status.json        # 当前状态（原子替换）
  events.jsonl       # 追加式事件：工具调用、响应、状态、错误
  tool_logs/         # 始终创建；大响应完整 JSON 按 seq 命名，response_ref 必须可解析
  citations.json     # Orchestrator 聚合的候选与覆盖统计
  evidence.json      # 证据账本（Evidence MCP 增量写入）
  evidence.csv       # 扁平证据表（最终化时从 evidence.json 生成）
  report.md          # Agent 报告（1–6 节；第 7 节人工追加）
  manifest.json      # 最终化生成的覆盖统计与来源清单
```

### 8.2.1 `citations.json` 契约

由 Orchestrator 在每次 `list_citations` 返回后更新，最终化时写最终版；模型不编辑该文件。

```json
{
  "schema_version": "1.0",
  "session_id": "ses_...",
  "updated_at": "2026-12-05T10:00:00Z",
  "works": [
    {
      "target_paper_id": "doi:...",
      "target_title": "...",
      "total": 321,
      "scanned": 200,
      "returned": 50,
      "deduped": 4,
      "contexts_available": true,
      "fulltext_checked": 12,
      "unknown": 3,
      "candidates": [
        {
          "paper_id": "doi:...",
          "title": "...",
          "year": 2024,
          "venue": "...",
          "is_influential": true,
          "intents": ["methodology"],
          "has_abstract": true,
          "contexts_count": 2,
          "fulltext_checked": true,
          "evidence_ids": ["E0001"]
        }
      ]
    }
  ],
  "coverage": {
    "works_total": 5,
    "works_done": 5,
    "citations_scanned": 1000,
    "citations_returned": 250,
    "fulltext_checked": 60,
    "unknown": 10
  }
}
```

`total`/`scanned`/`returned`/`deduped` 来自 `list_citations` 的覆盖字段；`fulltext_checked`、`unknown`、`evidence_ids` 由 Orchestrator 在全文/证据阶段回填。

### 8.2.2 `manifest.json` 契约

由 Orchestrator 在最终化时生成，用于把报告、证据表与来源版本绑定起来；模型不编辑。

```json
{
  "schema_version": "1.0",
  "session_id": "ses_...",
  "generated_at": "2026-12-05T10:30:00Z",
  "report_sha256": "sha256:...",
  "coverage": {
    "works_total": 5,
    "works_done": 5,
    "citations_scanned": 1000,
    "citations_returned": 250,
    "fulltext_checked": 60,
    "evidence_verified": 24,
    "evidence_needs_review": 6,
    "unknown": 10
  },
  "sources": [
    {
      "target_paper_id": "doi:...",
      "provider": "openalex_pdf",
      "url": "https://...",
      "version": "published",
      "pdf_sha256": "sha256:...",
      "text_sha256": "sha256:...",
      "parser": "pymupdf",
      "parser_version": "1.24.x",
      "retrieved_at": "2026-12-05T10:00:00Z"
    }
  ]
}
```

`coverage` 与 `citations.json.coverage` 一致；`sources` 至少覆盖所有被引用全文，去重后按 `text_sha256` 排序。

### 8.3 `status.json` 契约

`state` 取 lifecycle 枚举（`created` / `running` / `paused` / `completed` / `failed` / `cancelled`），`phase` 取工作流枚举（大写）；不能把 `RESOLVING_SCHOLAR` 之类的 phase 填进 `state`。

```json
{
  "schema_version": "1.0",
  "session_id": "ses_...",
  "state": "running",
  "phase": "FETCHING_FULLTEXT",
  "progress": {
    "works_done": 2,
    "works_total": 5,
    "current_work": {
      "paper_id": "doi:...",
      "citations_done": 30,
      "citations_total": 50
    },
    "citations_scanned": 120,
    "citations_returned": 50,
    "fulltexts_done": 6,
    "fulltexts_total": 20,
    "evidence_count": 7
  },
  "budget": {
    "elapsed_s": 420,
    "llm_calls": 18,
    "llm_tokens": 120000,
    "tool_calls": 120,
    "triage_llm_calls": 8,
    "s2_requests": 45,
    "arxiv_requests": 3,
    "openalex_usd": 0.02
  },
  "last_error": null,
  "candidates": [],
  "heartbeat_at": "2026-12-05T10:07:00Z",
  "seq": 12
}
```

`state` 只取 lifecycle 枚举；`phase` 只取工作流枚举。`progress.works_done/works_total`、`citations_scanned/citations_returned` 是全局计数；`progress.current_work.citations_done/total` 只描述当前代表作，避免把“当前 50 条”误读为“全局 250 条”。

`candidates` 仅在 `phase="NEEDS_DISAMBIGUATION"` 时非空，元素至少包含 `author_id`、`name`、`affiliations`、`orcid`、`match`；其他阶段为空数组。

`last_error` 结构：

```json
{
  "code": "RATE_LIMITED",
  "message": "Semantic Scholar 429",
  "retryable": true,
  "phase": "COLLECTING_CITATIONS",
  "at": "2026-12-05T10:06:30Z"
}
```

**要求**：所有错误（不只 LLM 错误）都写入 `last_error` 和 `events.jsonl`；前端可根据 `retryable` 决定是否提示等待。

### 8.4 `events.jsonl` 契约

每行一个 JSON，`seq` 单调递增。**每次工具调用完成后写一条 `tool_call` 事件**，包含请求参数、响应摘要和完整响应的引用：

```json
{"seq":1,"ts":"...","type":"state","state":"running","phase":"RESOLVING_SCHOLAR","message":"开始学者消歧"}
{"seq":2,"ts":"...","type":"tool_call","tool":"search_scholars","args":{"name":"...","affiliation":"..."},"ok":true,"duration_ms":320,"response_summary":{"candidates":3,"cached":false},"response_ref":"tool_logs/2.json"}
{"seq":3,"ts":"...","type":"tool_call","tool":"list_citations","args":{"paper_id":"doi:...","limit":50},"ok":true,"duration_ms":850,"response_summary":{"returned":50,"cached":true,"contexts_available":true},"response_ref":"tool_logs/3.json"}
{"seq":4,"ts":"...","type":"error","code":"RATE_LIMITED","retryable":true,"message":"..."}
{"seq":5,"ts":"...","type":"evidence","evidence_id":"E0001","status":"verified"}
{"seq":6,"ts":"...","type":"report","path":"report.md","bytes":12345,"sha256":"sha256:..."}
```

**记录规则**

- `args` 必须是脱敏后的实际工具参数，不记录 API key/请求头；`write_report` / `edit_report` 只记录 `session_id`、字节数、hash 或替换摘要，不记录完整 Markdown；
- 响应 JSON ≤ 2000 字符时可直接放 `response` 字段；否则写 `response_summary` + `response_ref`，完整响应存 `tool_logs/<seq>.json`（保存完整 MCP 响应包）；写 `response_ref` 前必须确认文件已落盘，禁止悬空引用；
- 搜索类工具（`search_*`、`list_*`）必须记录返回数量、是否命中缓存、是否含 `contexts`；
- 超时/失败也要写 `tool_call`，`ok=false`，并带 `error`；
- `events.jsonl` 是过程记录的主索引，`tool_logs/` 是其响应附件；不另行维护独立决策文件，自主决策由人根据“请求 → 响应 → 下一步请求”分析；
- 事件流不记录模型隐藏思维链，只记录可观测的工具行为与结果。

### 8.5 原子性与安全

- `status.json`：写临时文件 → `flush`/`fsync` → `os.replace`；
- `events.jsonl`：单进程追加，写入后 flush；前端按 `seq` 增量读取；
- 前端不得读 `cache/`；只读 `runs/<session_id>/`；
- 路径参数必须经过 `resolve()` + 前缀校验，拒绝符号链接；
- 日志脱敏：不记录 API key、完整请求头、PDF 全文。

---

## 9. 安全、合规与可复现

- **只使用公开元数据与合法获取的全文**；不绕过付费墙，不批量 redistributing PDF；
- 报告只引用短句，不粘贴大段原文；
- 保存来源 URL、版本、retrieved_at、`pdf_sha256`、`text_sha256`、`parser`、`parser_version`，保证可复现；
- 所有网络请求带 User-Agent 与超时；下载限制大小与域名；
- 离线复现：提供 fixture 缓存，允许 `--offline` 模式只读缓存运行；
- 依赖安装遵守项目规范：使用 `nlp` 环境，未经许可不新增依赖。

---

## 10. 实施顺序与验收

### 10.1 先做纵向切片

不要先搭三个 MCP 进程。先跑通：

```text
1 位学者 → 1 篇代表作 → 5 篇被引 → 2 篇全文 → 3 条证据 → 1 份报告
```

验证：消歧、引用方向、全文摘录、quote 校验、报告引用完整性。

### 10.2 里程碑

| 阶段 | 内容 | 完成标志 |
|---|---|---|
| M0 | 数据模型、统一返回包、缓存、限流器 | 单元测试通过；fixture 可读写 |
| M1 | Search MCP：学者/论文/被引 + abstract/tldr triage | 能对 1 位学者取到候选、代表作、被引语境与摘要 |
| M2 | 全文链：来源/解析分离、版本选择、双 hash | 同一论文可定位指定版本；quote 可用 text_sha256 校验 |
| M3 | Evidence MCP：记录 + 校验 + 去重 | 伪造 quote 被拒绝；真实 quote 通过 |
| M4 | Writer MCP + 最终化：报告、read_report、自动导出、citations.json | 报告 E 编号可回链；完成后生成 evidence.csv 与覆盖统计 |
| M5 | 前端文件协议与状态机 | 轮询可看到状态、事件、错误 |
| M6 | 端到端与离线复现 | 验收用例通过 |

### 10.3 验收用例

1. **学者消歧**：同名候选 ≥2 时返回候选并进入 `NEEDS_DISAMBIGUATION`；调用 `disambiguate` 选择候选后进入 `SELECTING_WORKS`，不自动选错。
2. **引用方向**：对目标论文返回的是 citing papers，不是 references。
3. **全文缺失**：某被引论文无 OA 全文时，以 `verification=metadata_only`、`relations=["unknown"]` 记录证据，报告单列“未核查”，不计入正向。
4. **quote 校验**：把证据 quote 改一个词，`record_evidence` 返回 `QUOTE_NOT_FOUND`。
5. **版本去重**：同一论文 arXiv v1/v2 + published 版本只计一次，且 `versions` 能列出各版本。
6. **报告引用**：报告中写不存在的 `[E9999]` 时，`write_report` 拒绝。
7. **路径安全**：`../../etc/passwd` 被 `PATH_FORBIDDEN` 拒绝。
8. **限流**：模拟 429 后自动退避重试，最终成功或返回可重试错误。
9. **预算**：超过 `max_openalex_usd` 后停止并标记 `BUDGET_EXHAUSTED`。
10. **离线复现**：断网后使用 fixture 缓存完成同一报告。
11. **报告自查**：`write_report` 后调用 `read_report` 能读到完整内容与正确 hash；分页读取不丢字符。
12. **最终化**：会话进入 `COMPLETED` 后 `evidence.csv` 自动存在；模型工具列表中不存在 `export_evidence`。
13. **摘要 triage**：`list_citations` 返回 `abstract`/`tldr`；triage 不逐篇调用 `get_paper`，只有 top-k 候选补取摘要。
14. **版本选择**：同一论文有 published 与 arXiv 版本时，`get_fulltext` 默认选 published；指定 `version`/`source_sha256` 后返回对应 `text_sha256`；证据只能匹配该文本 hash。
15. **双 hash**：同一 PDF 经 PyMuPDF 与 GROBID 解析，`pdf_sha256` 相同、`text_sha256` 不同；证据记录 parser/parser_version，quote 校验使用 `text_sha256`。
16. **citations.json**：`list_citations` 后 Orchestrator 生成该文件；`scanned/returned/deduped` 与工具返回一致，`fulltext_checked/unknown` 能回填。
17. **报告覆盖**：无任何 `[E]` 的报告被拒绝；某个 `### 3.x` 既无 E 又无 `returned=0` 覆盖说明时被拒绝。
18. **全文错误聚合**：全部 attempts 为 TIMEOUT/RATE_LIMITED 时返回可重试；全部为 404/无 OA 时返回不可重试。
19. **来源/解析分离**：`source` 不出现 `grobid_tei`；`parser=grobid` 且无 PDF 时返回 `INVALID_ARGUMENT`。
20. **state/phase**：正常运行 `state="running"`；消歧等待 `state="paused"`、`phase="NEEDS_DISAMBIGUATION"`；完成时 `state="completed"`、`phase="COMPLETED"`。
21. **manifest/CSV**：最终化生成 `manifest.json`，其 coverage 与 `citations.json` 一致；`evidence.csv` 含 `source_sha256`、`retrieved_at`。
22. **request.json**：POST /sessions 返回前已写 `request.json`；其内容与原始请求一致，后续消歧不改写该文件。

---

## 11. 风险与降级

| 风险 | 影响 | 降级策略 |
|---|---|---|
| S2 无 key/429 | 被引检索不可用 | 申请 key；串行队列；OpenAlex `cites:` 兜底（无语境） |
| OpenAlex 预算耗尽 | 元数据补全失败 | 单条查询、`select` 裁剪、缓存优先 |
| 全文不可得 | 无法判定引用性质 | 标记 `metadata_only` / `unknown`，不猜 |
| GROBID 部署失败 | 无法结构化 PDF | PyMuPDF 提取纯文本；GROBID 仅作增强 |
| PDF 解析错位 | quote 定位失败 | 多解析器回退；记录页码/段落；人工可核验 |
| 学者同名 | 调研对象错误 | 候选 + ORCID/机构/主页；低置信度暂停 |
| 高影响力身份无结构化数据 | 头衔误判 | 不作为证据状态依据；报告如提及必须注明来源，否则不写 |
| LLM 编造引用 | 报告不可信 | 证据账本 + quote 子串校验 + Writer 拒绝未知 E 编号 |
| 前端读到半文件 | 展示异常 | 原子替换 + `seq` + `schema_version` |
| MCP 进程过多 | 调试成本高 | 逻辑三组、物理一个 server |

---

## 12. 与 v0.1 的差异摘要

1. 三组 MCP 逻辑保留，物理上先合并为一个 server，降低实现风险。
2. 记录 MCP 从“自由记录”改为“结构化证据账本”，增加 quote 子串校验、来源 hash、关系枚举、去重。
3. 搜索接口从“按姓名返回个人信息”改为“返回候选 + 消歧”，并补充代表作、引用方向、全文摘录、文内检索。
4. 全文接口明确分层获取链与 `unknown` 状态，GROBID 降为可选增强。
5. 前端协议补充 `status.json`、`events.jsonl`、原子写入、全类型错误和 session 隔离。
6. 取消独立 `decisions.jsonl`，`events.jsonl` 直接记录每次工具调用的请求与响应，自主决策由人事后分析。
7. 新增 `writer.read_report` 供模型自查；移除 `writer.export_evidence`，证据账本落盘为 `evidence.json`，最终化时生成 `evidence.csv`。
8. `author_assessment` 保持预留；`search_scholars` 收缩为 ORCID/机构/主页/别名消歧；`list_citations` 增加排序与 `scan_limit`；移除 `scope.venues`、`scope.topics`。
9. `list_citations` 增加 abstract/tldr 与规则化 triage；补充 `triage_top_k` 及 LLM/tool/API 计数口径。
10. `get_fulltext`/`search_within_paper` 增加版本选择、`pdf_sha256`/`text_sha256`、parser 信息；来源链与解析链分离；全文错误按 attempts 聚合可重试性。
11. 明确 `citations.json` 由 Orchestrator 聚合；`write_report` 增加非空引用与 3.x 小节覆盖校验。
12. 增加限流、预算、缓存、重试、熔断、验收用例与实施顺序。

## 附录 A：枚举与阈值

```text
state: created | running | paused | completed | failed | cancelled
phase: CREATED | RESOLVING_SCHOLAR | NEEDS_DISAMBIGUATION |
       SELECTING_WORKS | COLLECTING_CITATIONS | TRIAGING_CITATIONS |
       FETCHING_FULLTEXT | RECORDING_EVIDENCE | WRITING_REPORT |
       FINALIZING | COMPLETED | FAILED | CANCELLED | BUDGET_EXHAUSTED

relation: method_use | extension | positive_evaluation | data_reuse |
          background | limitation | unknown

verification: fulltext | abstract | metadata_only

evidence.status: verified | needs_review

match.confidence: high | medium | low
```

## 附录 B：默认配置

```yaml
scope:
  max_works: 5
  max_citations_per_work: 50
  max_fulltexts: 20
  triage_top_k: 20
  year_from: 2015
  year_to: 2026

budget:
  max_wall_minutes: 30
  max_llm_calls: 80
  max_llm_tokens: 500000
  max_tool_calls: 400
  max_triage_llm_calls: 30
  max_s2_requests: 300
  max_openalex_usd: 0.5
  max_arxiv_requests: 50

cache:
  metadata_ttl_days: 30
  citations_ttl_days: 7
  negative_ttl_minutes: 10

rate_limit:
  s2_rps: 1
  arxiv_min_interval_s: 3
  openalex_rps_anonymous: 10
  openalex_rps_keyed: 30
  grobid_concurrency: 2

local_pdf_dir: ""   # 可选；仅服务端启动时配置，Agent 不可传入任意路径
```

---


