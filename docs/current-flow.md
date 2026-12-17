# citeAgent 当前完整流程（实现快照）

> 快照日期：2026-12-12（v0.4.0 增量同步；完整 0.4.0 升级清单见 `docs/phase-a-and-bonus-upgrades.md`）  
> 测试结果：`conda run -n nlp python -m pytest test eval/f5tts_grounding_v1/test_evidence_ids.py -q` → **303 passed**（2 项旧 Windows 非管理员 `os.symlink` 用例除外）  
> **v0.4.0 关键增量摘要**（详见 `docs/phase-a-and-bonus-upgrades.md`）：
> 1. **MCP 工具数 15 → 17**：新增 `verify_scholar_prestige`（OpenAlex/ORCID/Wikidata/Wikipedia 免费头衔核验）与 `analyze_open_source_impact`（GitHub/HuggingFace/Hacker News 开源生态分析）；
> 2. **作者角色双轨制**：代表作保留方案 C 默认且支持 `scope.work_author_role_policy` 可配；引用论文高影响力核验**纳入通讯作者**，标注 `role` 与 `coauthor_caveat`，`evidence.csv` 扩至 34 列；
> 3. **全文与召回增强**：OpenAlex `list_citations` 启用服务端排序；`get_fulltext` 支持跨版本自动降级 + ACL Anthology/OpenReview 直链推导 + arXiv 标题反查 + Unpaywall/CORE 兜底；
> 4. **输入、去重、产物与评测**：新增可选 `focus`/`watchlist` 与 `scope.include_ecosystem`；新增唯一引用论文去重计数；`FINALIZING` 自动导出离线交互 `report.html`（支持打印 PDF）；CLI 新增 `disambiguate --resume`、`ecosystem` 与 `evaluate`。
>
> 说明：`docs/history_docs/openalex-grobid-plan.md` 是历史目标方案，部分内容已与代码不一致，不能直接当作当前流程文档。行号基于历史快照，请优先按函数名和文件定位。

---

## 0. 总览

```text
RESOLVING_SCHOLAR        LLM 工具循环：定位学者
        │
        ▼
SELECTING_WORKS          规则：分页拉代表作，按作者角色过滤
        │
        ▼
COLLECTING_CITATIONS     规则：逐篇拉引用，扫描/去重/排序/截断
        │
        ▼
ENRICHING_IMPACT         规则：triage 前对候选池批量取作者/论文指标
        │
        ▼
TRIAGING_CITATIONS       规则：按 profile 打分，每篇取 top_k
        │
        ▼
FETCHING_FULLTEXT        规则：全局排序 + 按 citing paper 去重，取唯一论文尝试名额
        │
        ▼
RECORDING_EVIDENCE       LLM 工具循环：从 selected 中挑证据
        │
        ▼
WRITING_REPORT           LLM 工具循环：写报告并自检
        │
        ▼
FINALIZING               规则：evidence.csv、manifest、coverage、完成
```

当前工作区实际阶段顺序：

```text
COLLECTING_CITATIONS
→ ENRICHING_IMPACT
→ TRIAGING_CITATIONS
→ FETCHING_FULLTEXT
→ RECORDING_EVIDENCE
→ WRITING_REPORT
```

注意：`README.md` 和 `docs/implementation.md` 已同步为本轮顺序；
`docs/history_docs/openalex-grobid-plan.md` 是历史目标方案，仍写
`TRIAGING_CITATIONS → ENRICHING_IMPACT` 且只富集 selected，不能当作当前流程。

---

## 1. 会话生命周期与编排

代码：`src/core/orchestrator.py`、`src/core/models.py`。

### 1.1 创建

`Orchestrator.create()`：

1. 创建 `runs/<session_id>/`；
2. 写 `request.json`；
3. 写初始 `status.json`：
   - `state=created`
   - `phase=CREATED`
   - `provider_mode=openalex_only | s2_enabled`
   - `seq=0`
4. 追加 `events.jsonl` 的 `state` 事件。

### 1.2 运行

`Orchestrator.run()`：

1. 读取 `request.json`、`status.json`；
2. 将 `status.provider_mode` 重新同步为当前配置；
3. 已处于 `COMPLETED / CANCELLED / FAILED / BUDGET_EXHAUSTED` 时直接返回；
4. 已处于 `NEEDS_DISAMBIGUATION` 时直接返回，等待人工消歧；
5. 初始化 LLM、MCP、Budget、PhaseContext；
6. 按 `_DEFAULT_PHASE_ORDER` 逐阶段执行；
7. 每个阶段返回 `PhaseOutcome`：
   - `advance(next_phase)`：进入下一阶段；
   - `pause(candidates)`：暂停到 `NEEDS_DISAMBIGUATION`；
   - `fail(error)`：失败；
   - `COMPLETED`：完成。

### 1.3 S2 开关

- 无 `S2_API_KEY`：强制 `s2_enabled=false`；
- 有 key 且 `providers.s2.enabled=true`：可开启；
- 编排层启动 MCP 子进程时注入：
  - `CITEAGENT_S2_ENABLED`
  - `CITEAGENT_GROBID_URL`

S2 关闭时，provider bundle 不构造任何 S2 请求。

### 1.4 暂停与恢复

`NEEDS_DISAMBIGUATION` 时：

- `status.candidates` 保存候选；
- 人工通过 `disambiguate --author-id ...` 选择；
- 恢复后从 `SELECTING_WORKS` 继续。

### 1.5 产物

每个 session 目录通常包含：

```text
request.json
status.json
events.jsonl
citations.json
evidence.json
report.md
evidence.csv
manifest.json
tool_logs/
llm_logs/
```

全局缓存通常在 `cache/` 下（SQLite），保存论文、作者、引文边、全文等。

---

## 2. RESOLVING_SCHOLAR：学者消歧

代码：`ResolvingScholarPhase`，`src/core/phases.py:192`。

### 2.1 行为

LLM 工具循环，可用工具：

- `search_scholars`
- `get_scholar`

流程：

1. 强制先调用 `search_scholars`；
2. 可调用 `get_scholar` 补充候选；
3. 最终只输出严格 JSON：
   - `{"action":"select","author_id":"..."}`
   - `{"action":"disambiguate","reason":"..."}`

### 2.2 选择规则

- 只有 **high confidence** 候选才允许直接选择；
- high confidence 必须唯一；
- 多个 high、或没有强信号：暂停，人工消歧；
- 唯一候选但不是 high：暂停确认；
- 没有候选：`NOT_FOUND` 失败。

OpenAlex-only 时，本地重排主要使用：

- ORCID 精确匹配；
- 姓名 + 机构；
- 姓名；
- 引用数作为最终 tie-break。

OpenAlex 作者对象不提供主页字段，`homepage` 恒为 `null`，且不参与
`_compute_match`、候选合并和 confidence；只有 S2 候选可能带 homepage，作为展示字段透传。

---

## 3. SELECTING_WORKS：代表作筛选

代码：`SelectingWorksPhase`，`src/core/phases.py:513`。

### 3.1 分页拉取

每页调用：

```python
list_author_works(
    author_id=...,
    year_from=scope.year_from,
    year_to=scope.year_to,
    sort="cited_by_count",
    order="desc",
    limit=100,
    cursor=cursor,
)
```

- 最多 5 页 / 500 篇；
- `next_cursor` 为空、或与当前/已见 cursor 相同（上游不前进）时停止；
- **分页失败策略**：第 1 页失败仍直接 fail；第 2 页起失败写 `WORK_PAGE_FAILED` warning 后 `break`，保留已扫描到的 works；
- provider 的 `next_cursor` 优先由 `meta.page` / `meta.per_page` / `meta.count` 计算；`count` 缺失时整页续页、短页（或空页）停止；
- 页内作品先累积，角色过滤在 `max_works` 截断前完成。

默认 scope：

- `year_from=2015`
- `year_to=2026`
- `max_works=5`

### 3.2 代表作作者角色过滤

`scope.work_author_role_policy` 默认为方案 C（`plan_c`）。方案 D（`plan_d`）仅收录目标学者的 OpenAlex 署名位置为 `first` 的记录，包括一作兼通讯。共同一作中仅署名首位者符合条件，位置未知时跳过。两种方案都在代表作排序和截断前过滤，不改变引用论文的作者核验范围。

**方案 C 的判定规则**

`_author_is_important(author_position, is_corresponding)`：

- `first` → 重要，即使 `is_corresponding=true`；
- 非 first 且 `is_corresponding=true` → 纯通讯作者，排除；
- `middle` / `last` / 未知位置且非通讯作者 → 共同作者，重要。

`is_corresponding` 用 `_as_bool` 归一：`bool`、`int(0/1)`、字符串
`true/false/1/0/yes/no` 都可解析；非法值按 `unknown`（`None`）处理，provider 不再
`bool(...)` 强转。

**逐作者判定**：`_important_authors()` 对列表中每个作者独立调用
`_author_is_important`，未知位置且非通讯作者按共同作者保留。**不再**采用“只要有一个
作者带位置信息，就丢弃所有未知位置作者”的整批规则。

**mega-author 截断**：OpenAlex list 端点的 `_WORK_SELECT` 含 `is_authors_truncated`。
当 authorships 被截断、且目标作者角色缺失时，provider 会回源单作品端点
（`/works/{id}`）补全角色。补全失败时保留 `authors_truncated=True` 且
`author_position=None`；`SelectingWorksPhase` 跳过该 work 并写
`WORK_AUTHOR_ROLE_UNKNOWN` warning，不猜角色。

OpenAlex provider 在 work 记录上写入目标作者的：

- `author_position`（first/middle/last）
- `is_corresponding`
- `authors_truncated`（是否被上游截断）

过滤发生在截断**之前**，因此高被引 middle-author 论文不会把 first-author 论文挤出 `max_works`。

### 3.3 排序与截断

过滤后依次：

1. 年份过滤（`year_from <= year <= year_to`）；**`year` 缺失的 work 不再被误杀**，
   phase 层保留缺失 year（`filter_and_sort_works` 同样不丢弃无 year 的 work）；
2. 排序：`citation_count` 降序、`year` 降序、`paper_id` 升序；
3. 按 canonical `paper_id` 去重；
4. 截取 `chosen = deduped[: scope.max_works]`。

**版本合并**：多个版本记录合并时，`author_position` 与 `is_corresponding` 作为一对
（同一条 authorship）合并，`first` 优先，不把不同记录的位置和通讯标志混用。

**canonical id**：`_canonical_paper_id` 复用 `mcp_tools.ids.canonical_paper_id`，
统一 DOI 大小写 / DOI URL / arXiv `vN` / OpenAlex id 大小写；跨阶段查找、
去重和排序末维都使用同一规范形式。

写出的 work 骨架保留：

```text
target_paper_id / target_title / year / venue / citation_count /
author_position / is_corresponding
```

另有 `total` / `scanned` / `returned` / `deduped` / `contexts_available` /
`fulltext_checked` / `unknown` / `candidates` 等运行字段。

### 3.4 实际含义

> 年份范围内分页扫描最多 500 篇，按所选角色策略过滤，再按被引量排序、去重并选取最多 `max_works` 篇，默认 5 篇。

没有主题过滤、相关性模型或 LLM 参与。

潜在问题：

- 扫描上限 500 篇，第 501 篇之后即使符合角色和年份也不会进入；
- 同一论文的 arXiv/DOI 版本在缺少 `external_ids` 关联时，跨命名空间仍可能不合并，重复版本可能占用 `max_works` 名额（canonical id 已统一同一命名空间内的大小写/URL/`vN`）；
- 上游分页在扫描期间发生漂移（新论文插入/排序变动）时，可能漏掉或重复某些 work；
- 只按被引数，不代表与调研主题最相关。

---

## 4. COLLECTING_CITATIONS：引用收集

代码：`CollectingCitationsPhase`，`src/core/phases.py:551`。

### 4.1 调用

每篇代表作调用：

```python
list_citations(
    paper_id=target_paper_id,
    limit=scope.max_citations_per_work,      # 默认 50
    scan_limit=min(4 * limit, 200),          # 默认 200
    include_contexts=True,
    include_intents=True,
    include_abstract=True,
    include_tldr=True,
    sort="citation_count",                   # S2 关闭时
)
```

S2 开启时 `sort="is_influential"`。

### 4.2 MCP 服务层

`CitationServiceImpl`，`src/mcp_tools/search/citations.py`：

1. 最多扫描 `scan_limit` 条（默认 200，最大 200）；
2. 每页最多 100 条；
3. 按 citing paper ID 去重；
4. 合并 contexts、intents、`is_influential`、citing paper 元数据和 versions；
5. **只对已扫描到的这最多 200 条排序**；
6. 截取前 `limit` 条返回。

`is_influential` 的当前语义：

- S2 明确布尔值：保留 `true/false`；
- 无值或 OpenAlex：`null`；
- 同时写 `is_influential_available`；
- 不再把“未知”强制写成 `false`。

### 4.3 Provider 行为

OpenAlex：

- `/works?filter=cites:W...`
- 不传服务端 `sort`
- 游标分页
- 本地 sort 只在扫描到的子集上生效

S2：

- `/paper/{id}/citations`
- offset 分页
- 本地 sort 只在扫描到的子集上生效

### 4.4 OpenAlex-only 的引用字段

S2 关闭时：

```json
{
  "contexts": [],
  "intents": [],
  "is_influential": null,
  "is_influential_available": false,
  "contexts_available": false
}
```

这些字段不会参与 OpenAlex-only 打分。

### 4.5 实际含义

> “按 `citation_count` 排序”只发生在**扫描到的前 200 条**里，不是对该论文全部引用做全局排序。

如果某篇高被引引用论文不在 OpenAlex 默认返回的前 200 条里，就不会进入候选。

每篇代表作最多返回 `max_citations_per_work` 条候选；默认 50。

---

## 5. ENRICHING_IMPACT：作者/论文指标预富集

代码：`EnrichingImpactPhase`，`src/core/phases.py:840`。

当前位于 triage 之前，目的是让作者/论文指标参与最终排序。

### 5.1 预富集池

对每篇代表作：

```python
pool_size = min(
    len(candidates),
    max(top_k * 3, top_k + 20),
)
```

默认：

```text
top_k = 20
max_citations_per_work = 50
pool_size = min(50, max(60, 40)) = 50
```

因此默认情况下 **50 条引用候选全部会被富集**。
如果 `top_k=10`，则 `pool_size=min(50, max(30,30))=30`。

只有进入池的候选有 `importance`；池外候选没有作者指标。

### 5.2 作者指标

通过 `get_authors` 批量查询，每批最多 50 个 author ID：

- `h_index`
- `cited_by_count`
- `works_count`
- `affiliations`
- `author_position`
- `is_corresponding`

缺失指标写 `null`，不阻塞其他作者。

`importance.authors` 保留该候选的全部作者，但后续信号、tie-break 与
`impact_enriched` 只使用 `_important_authors()` 过滤出的重要作者（方案 C：逐作者判定，
first 永远重要、纯通讯作者排除、其余非通讯作者算共同作者）。纯通讯作者的高 h-index
不会触发信号，也不影响 tie-break 或 enrichment 计数。

`author_id` 在查询 metrics 前先 canonical 化（`_canonical_author_id`）：裸 `A123`
补成 `openalex:A123`，小写 id 转大写，因此缓存/上游返回的不同写法都能命中同一作者。

### 5.3 论文指标

从 `citing_paper` 读取：

- `citation_count`
- `cited_by_percentile_year`

### 5.4 `importance` 结构

```json
{
  "authors": [
    {
      "name": "...",
      "author_id": "openalex:A...",
      "h_index": 45,
      "cited_by_count": 8000,
      "works_count": 200,
      "affiliations": ["..."],
      "author_position": "first",
      "is_corresponding": true
    }
  ],
  "paper": {
    "cited_by_count": 120,
    "cited_by_percentile_year": 95
  },
  "signals": [
    "author_h_index>=30",
    "author_cited_by_count>=5000",
    "paper_cited_by_count>=100"
  ],
  "is_high_impact_proxy": true,
  "rules_version": "impact-v1",
  "source": "openalex"
}
```

阈值来自配置：

```json
{
  "impact": {
    "author_h_index": 30,
    "author_cited_by_count": 5000,
    "paper_cited_by_count": 100
  }
}
```

三个阈值都不配置时：

- 不生成 `is_high_impact_proxy`；
- `signals=[]`；
- 原始 h-index、总引用、论文被引仍然写入 `importance`。

`source` 只由**当前候选重要作者**的 metrics sources 推导：

- 没有任何来源 → `unknown`；
- 含 `openalex` → `openalex`；
- 其他来源按名称排序拼接。

不会因为同批其他候选有 OpenAlex 指标就把当前候选标成 `openalex`。

### 5.5 覆盖统计

写入：

```json
{
  "coverage": {
    "impact_enriched": 48,
    "impact_pool": 50
  }
}
```

- `impact_pool`：进入富集池的候选数（尝试数）；
- `impact_enriched`：至少有**一个重要作者**拿到作者级非 `None` 指标
  （`h_index` / `cited_by_count` / `works_count`）的候选数；纯通讯作者的指标不算。

论文被引是从 citing 记录直接复制的，不算一次成功 enrichment。

---

## 6. TRIAGING_CITATIONS：引用打分与选择

代码：`TriagingCitationsPhase`，`src/core/phases.py:918`。

### 6.1 Profile 选择

```python
profile = "s2_v1" if s2_enabled else "openalex_only_v1"
```

当前 S2 不可用，因此实际是 `openalex_only_v1`。

注意：profile 是**按全局配置选择**的，不是按每篇论文实际的
`contexts_available` 选择。若 S2 开启但某篇 `list_citations` 回退到
OpenAlex，该篇仍使用 S2 profile，会丢失论文被引/百分位分数。

### 6.2 S2 profile

`_triage_score_s2()`，`src/core/phases.py:712`：

```text
score =
  5 × [is_influential is True]
+ 3 × [intents 包含 methodology 或 result]
+ 2 × [contexts 命中正向词]
+ 1 × [abstract/tldr 命中正向词]
+ 0.5 × recency
```

正向 context 词：

```text
adopt, use, extend, improve, based on, follow, build on
```

摘要/tldr 正向词：

```text
method, approach, use, extend, improve, adopt, based on
```

`recency = clamp((citing_year - 2015) / 11, 0, 1)`。

理论最高约 **11.5 分**。

### 6.3 OpenAlex-only profile

`_triage_score_openalex()`，`src/core/phases.py:736`：

```text
score =
  1 × [abstract/tldr 命中正向词]
+ 3   如果 citing_paper.citation_count >= 100
+ 2   如果 >= 20
+ 1   如果 >= 5
+ 1   如果 cited_by_percentile_year >= 90
+ 0.5 如果 >= 75
+ 0.5 × recency
```

理论最高约 **5.5 分**。

重要特征：

> 论文被引数和百分位是**主分**，不是 tie-break。  
> 这和计划 §8 的“作者/论文指标只做 tie-break”不一致；实际会把高被引但只是背景引用的论文往上推。

### 6.4 Tie-break

排序键，`_candidate_sort_key()`，`src/core/phases.py:795`：

```text
(
  -score,
  -impact_proxy,
  -len(signals),
  -max_author_h_index,
  -paper_cited_by_count,
  -citing_year,
  _candidate_paper_id(candidate)
)
```

其中：

- `impact_proxy=1` 当 `is_high_impact_proxy=True`，否则 0；
- `signals` 是阈值命中数量；
- `max_author_h_index` 取**重要作者**的最大 h-index（`_impact_tiebreak` 内部先做角色过滤），
  纯通讯作者不参与；`paper_cited_by_count` 来自 `importance.paper`；
- 末维改用 `_candidate_paper_id`（canonical citing paper id），保证不同命名空间/大小写的
  同一论文排序稳定；
- 只有进入 impact 池的候选才有这些值，池外候选全为 0。

因此：

1. 分数优先，impact 只能打破同分；
2. OpenAlex 的论文被引已进入主分，tie-break 又用一次，存在重复加权；
3. 即使没有配置 impact 阈值，h-index 和论文被引仍然会作为 tie-break 生效，只是没有 `is_high_impact_proxy`。

### 6.5 选中规则

```python
candidate["selected"] = index < top_k
```

`top_k` 是**每篇代表作**的 top_k，默认 20。

没有最低分数阈值；即使所有候选都是 0 分，也会按排序取前 `top_k`。

默认最多选中：

```text
5 篇代表作 × 20 = 100 条引用候选
```

`citations["triage_profile"]` 记录当前 profile；每个候选写
`triage_score`、`triage_profile`、`selected`。

---

## 7. FETCHING_FULLTEXT：全文获取

代码：`FetchingFulltextPhase`，`src/core/phases.py:1220`。

### 7.1 全局选择

1. 展平所有 work 的 `selected=True` 候选，得到 `(work, candidate)` 列表；
2. 用与 triage 相同的 `_candidate_sort_key(candidate, s2_enabled=当前配置)` 全局排序：
   分数优先，impact tie-break 只作用于重要作者，末尾用 citing `paper_id` 保证稳定；
3. work 顺序不再决定额度。前面的代表作即使有很多低分 selected，也不会饿死后面代表作的高分候选。

例如 5 篇代表作各有 20 个 selected，而 `max_fulltexts=20` 时，取的是全局排序前 20 个
**唯一论文**，不是第一篇代表作的 20 个。

### 7.2 按 citing paper 去重

全局排序后按 canonical citing `paper_id` 分组：

- 同一 citing paper 被多个 work 选中时，只调用一次 `get_fulltext`；
- 成功/失败字段（`fulltext_checked`、`fulltext_error`、`text_sha256`、`pdf_sha256`、
  `parser`、`source` 等）应用到该论文在所有 work 中的候选实例；
- 没有 `paper_id` 的候选无法去重，各自独立成组、各自消耗名额；
- 每个 work 的 `fulltext_checked` 由 `_refresh_work_fulltext` 按其候选重新计算。

### 7.3 名额语义

```text
max_fulltexts = 唯一论文尝试名额（默认 20）
attempts = 去重后前 max_fulltexts 组
```

- 失败、无 `paper_id` 都消耗名额；
- 不重试、不补位：失败后不会用下一个候选填空；
- `fulltext_checked` 仍只表示成功，失败写 `fulltext_error`；
- 失败时清除可能残留的旧成功字段：`text_sha256` / `pdf_sha256` / `parser` /
  `parser_version` / `fulltext_version` / `source`；
- `ok=True` 但 `data.text_sha256` 缺失视为失败（`empty fulltext payload`），同样消耗名额、
  不补位；
- `fulltexts_total = min(唯一候选数, max_fulltexts)`；
- `fulltexts_done` 按唯一尝试数递增；
- **先落盘再尝试**：写完 `total/done`（done=0）后立即 `write_citations()` + `save_status()`；
  若第一次 `get_fulltext` 触发 `BudgetExhausted` 向上抛，coverage 已记录
  `fulltexts_total=total`、`fulltexts_done=0`。

### 7.3.1 coverage 计数语义

- `fulltext_checked`：**候选实例数**——同一 citing paper 被两个 work 选中且成功时计 2；
- `fulltexts_total` / `fulltexts_done`：**唯一论文尝试数**（去重后）。

### 7.4 coverage/status 同步

同一份计数同时写入：

- `ctx.status.progress.fulltexts_total` / `fulltexts_done`
- `citations.coverage.fulltexts_total` / `fulltexts_done`

`FinalizingPhase._coverage()` 保留这两个字段，不用 work 顺序的旧计数重算。

### 7.5 获取与解析边界

- OpenAlex-only 时 `contexts=[]`，`query=""`；
- 有 S2 contexts 时取第一条 `contexts[0][:200]` 作为检索 query（当前 S2 不可用）；
- 调用 `get_fulltext`，使用默认 auto parser：`PyMuPDF → pdftotext → GROBID`；
- **GROBID TEI citation context 属于后续阶段**；PyMuPDF/pdftotext 文本不能被当成
  TEI context，也不能据此声称有 section/paragraph/ref 定位；
- 成功时写 `text_sha256`、`pdf_sha256`、`parser`、`parser_version`、`source`。

`get_fulltext` 会优先使用缓存；缓存不可用时才发现并下载全文。
`search_within_paper` 是 cache-only，不触发下载。

---

## 8. RECORDING_EVIDENCE：证据记录

代码：`RecordingEvidencePhase`，`src/core/phases.py:1455`。

### 8.1 输入

将所有 `selected=True` 的候选交给 LLM，包括没有获得全文的候选。

每个候选包含：

- `target_paper_id` / `target_title`
- `citing_paper_id` / `citing_title`
- `year` / `venue`
- `contexts` / `intents`
- `is_influential` / `is_influential_available`
- `citing_authors`
- `importance`
- `triage_score`
- `fulltext_checked`
- `text_sha256`
- `abstract_sha256`
- `record_sha256`
- `abstract`（截断 1200 字符）
- `tldr`

### 8.2 LLM 工具

可用：

- `search_within_paper`
- `get_fulltext`
- `record_evidence`
- `list_evidence`
- `get_evidence`

LLM 决定记录哪些证据、用什么 `relations`。

`record_evidence` 负责：

- `quote` 逐字校验；
- `source_sha256` 校验；
- `verification` 与来源类型校验；
- `status` 判定。

### 8.3 relation 语义定义

`RecordingEvidencePhase.system_prompt` 已写入 7 个 relation 的定义：

| relation | 含义 |
|---|---|
| `method_use` | 采用目标论文的方法/模型/流程/算法 |
| `extension` | 在目标工作基础上扩展、改进、后续工作 |
| `positive_evaluation` | 明确正面评价、报告收益、验证有效 |
| `data_reuse` | 复用目标论文的数据集/实验设置/评测集 |
| `background` | 背景列举、相关工作、泛泛提及 |
| `limitation` | 指出局限、负面对比、失败复现、不足 |
| `unknown` | 无法从可获得文本判断 |

同时写入约束：

- 一条证据只选一个主 relation；`positive_evaluation + limitation` 禁止，
  `unknown` 只能单独使用且只能配 `metadata_only`；
- `method_use` 不等于正面评价；`background` 不能写成正面；
  `is_influential=true` 不是“正向”证据；
- OpenAlex-only 且没有 contexts 时，只能基于摘要/全文判断，不能凭标题猜；
- 摘要证据不能标 `positive_evaluation` / `method_use` / `extension` / `limitation`；
  `positive_evaluation` 必须有 fulltext quote；
- quote 必须直接支持 `claim_zh` 和所选 relation。

**写入时冲突拒绝**：`record_evidence` 在请求模型（`schemas.py`）和 service
（`evidence.py`）两层都拒绝 `positive_evaluation + limitation`；前者是输入校验错误，
后者返回 `InvalidArgument`（`details.reason=conflicting_relations`）。`unknown` 混其它
relation 同样拒绝。

### 8.4 author_assessment 回填

`_backfill_author_assessment` 用当前候选的 role-filtered `importance` **确定性覆盖**：

- target 优先解析为 `_work_paper_id(work)`（缺失时回退 `target_paper_id`）；
  evidence 侧允许顶层 `target_paper_id` 与嵌套 `target.paper_id` 任一命中，
  `citing_paper_id` / `citing.paper_id` 同理，组合任一命中即可；
- 能匹配到候选 → 覆盖 `author_assessment`，即使 LLM 写了错误结构也覆盖；
- 匹配不到 → 保持原样；
- 旧 session 的空 assessment 仍可回填。

`evidence.csv` 的 author 列：`author_assessment` 有 `authors` 时，
`author_name` / `author_h_index` / `author_cited_by_count` / `author_is_high_impact` /
`author_signals` / `paper_cited_by_count` **全部只取 assessment**；只有 assessment 没有
`authors` 时才回退旧的顶层字段。primary author 仍按：

```text
first > middle > 其他重要作者（按作者列表顺序）
```

不按 h-index 选人，也不回退到纯通讯作者。

### 8.5 当前限制

> triage 只决定“哪些论文进入证据阶段”，不决定“这篇论文是正向、背景还是局限”。

正向/背景/局限仍由 LLM 依据摘要、全文和 contexts 写出；prompt 与
`report_rules` 只约束 relation 结构，quote 是否真正支持 claim/relation 仍需人工抽查。
当前没有 GROBID context 分类器，OpenAlex-only 也没有 contexts。

---

## 9. WRITING_REPORT / FINALIZING

### 9.1 写报告

代码：`WritingReportPhase`，`src/core/phases.py`。

可用工具：

- `write_report`
- `read_report`
- `edit_report`

报告结构要求：

1. 调研范围与方法
2. 学者消歧与代表作
3. 逐篇被引分析（3.x.1 检索覆盖、3.x.2 实质性正向、3.x.3 背景/局限/数据复用、3.x.4 未核查）
4. 高影响力引用者观察（可省略；只能基于 `author_assessment` 的 OpenAlex 指标，禁止诺奖/图灵奖/院士/Fellow 断言）
5. 覆盖统计与限制
6. 证据表

报告 prompt 会明确写入：

- `provider_mode`
- `s2_enabled`
- `citation_sort`
- 实际 `s2_contexts_available`

### 9.2 Finalizing

代码：`FinalizingPhase`，`src/core/phases.py:1561`。

1. 读取 `report.md`；
2. 读取 `citations.json`；
3. 读取 `evidence.json`；
4. 调用 `validate_report()` 校验章节、证据矩阵、引用状态；
5. 校验失败：session 进入 FAILED，不写 `evidence.csv`；
6. 校验通过：
   - 写 `evidence.csv`；
   - 写 `manifest.json`；
   - 更新 `citations["coverage"]`；
   - `status.phase=COMPLETED`。

`validate_report()` 的 relation 相关规则：

- **role 解析只认 `3.x.y` 第三段**：`3.1.2.1` 归到 `3.2`；2 级 `3.x` 标题是 work 标题，
  不是 role，直接挂在它下面的引用回退到 generic `3`，**不享受矩阵豁免**；
- `3.x.1` 允许 `metadata_only` / `needs_review` / `unknown`（`UNVERIFIED_ALLOWED`）；
- `3.x.2`（实质性正向）如果只引用 `background` / `data_reuse` → warning；relations 为空时
  不再给误导 warning；
- `3.x.3`（背景/局限）只要证据不包含 `background` / `limitation` / `data_reuse` 就 warning
  （只写 `method_use` 也会 warning）；
- 旧账本里若仍有 `positive_evaluation + limitation`、`unknown + 其他` →
  `conflicting_relations` **error**（写入时已被拒绝，此处只用于兜底旧数据）；
- warning 不阻断旧报告，error 阻断最终化。

Finalizing 的 coverage 会：

- 保留 `fulltexts_total` / `fulltexts_done`（全文阶段写入的值）；
- 重新计算 `impact_pool` / `impact_enriched`（按 `impact_pool` 标记和作者级指标）；
- 统计 `fulltext_checked`、`evidence_verified`、`evidence_needs_review`、`unknown`。

`evidence.csv` 列：

```text
evidence_id, target_paper_id, target_title, citing_paper_id, citing_title,
year, venue, relations, claim_zh, quote, page, section, verification,
status, source_url, source_version, pdf_sha256, text_sha256, source_sha256,
parser, parser_version, retrieved_at, author_name, author_is_high_impact,
author_signals, author_h_index, author_cited_by_count, paper_cited_by_count,
notes
```

`manifest.json` 包含：

- `provider_mode`
- `s2_enabled`
- `s2_contexts_available`（按实际 collected work 汇总）
- `providers`（s2/openalex/arxiv/grobid）
- `coverage`
- `sources`

---

## 10. 默认参数和实际数量

默认 `Scope`：

| 参数 | 默认值 | 作用 |
|---|---:|---|
| `year_from` | 2015 | 代表作年份下限 |
| `year_to` | 2026 | 代表作年份上限 |
| `max_works` | 5 | 代表作家数 |
| `max_citations_per_work` | 50 | 每篇代表作返回候选数 |
| `max_fulltexts` | 20 | 全 session 唯一论文尝试名额 |
| `triage_top_k` | 20 | 每篇代表作选中的引用论文数 |

默认数量上限：

```text
候选引用总量：5 × 50 = 250
impact 池：每篇 min(50, max(60, 40)) = 50（默认全部）
selected：5 × 20 = 最多 100
实际全文：最多 20 个唯一论文尝试（去重后）
```

`request.example.json`：

```text
max_works=1
max_citations_per_work=10
triage_top_k=10
max_fulltexts=5
```

对应：

```text
扫描 40 条，返回 10 条候选
10 条全部进入 impact 池
10 条全部 selected
最多 5 条全文
```

---

## 11. 当前逻辑的已知问题与不一致

以下按当前工作区代码列出，供后续调整。

### 11.1 本轮已修复

- **homepage 残留**：`_compute_match` / `merge_scholar_candidates` / rerank 都不再使用
  homepage；OpenAlex 恒为 `null`，只作为 S2 展示字段透传，不参与 confidence。
- **全文额度按 work 顺序消耗**：已改为全局排序 + 按 citing paper 去重，
  `max_fulltexts` 是唯一论文尝试名额，失败不重试、不补位。
- **`importance.source`**：改为只看当前候选重要作者的 metrics sources，无来源写 `unknown`。
- **`coverage.impact_enriched`**：改为“重要作者至少一个非 None 指标”的成功数，
  `impact_pool` 是尝试数。
- **代表作只取第一页 100 篇**：现在最多 5 页 / 500 篇，cursor 不前进即停止；
  第 2 页起失败写 `WORK_PAGE_FAILED` warning 后保留已扫描 works。
- **importance / tie-break / CSV primary author**：已按角色过滤，纯通讯作者不再污染。
- **证据 relation**：prompt 已写 7 个 relation 定义，`report_rules` 已加章节-relation
  warning 和冲突 relation error（见 8.3、9.2）。
- **作者角色 fallback**：改为逐作者判定，未知位置且非通讯作者按共同作者保留；不再整批丢弃。
- **`is_corresponding` 解析**：支持 bool/int/字符串，非法值按 unknown，不再 `bool(...)` 强转。
- **OpenAlex mega-author**：`is_authors_truncated` 触发单作品回源补全；失败跳过并写
  `WORK_AUTHOR_ROLE_UNKNOWN`。
- **canonical id**：跨阶段 paper id 统一走 `ids.canonical_paper_id`，排序末维用
  `_candidate_paper_id`；version merge 的 `author_position`/`is_corresponding` 成对合并。
- **year 缺失**：`filter_and_sort_works` 与 phase 层都不再误杀无 year 的 work。
- **全文失败清理**：失败清除旧 hash/parser/source；空 payload 视为失败；BudgetExhausted
  前已落盘 total/done。
- **coverage 语义**：`fulltext_checked` 是候选实例数，`fulltexts_total/done` 是唯一论文尝试数。
- **CSV author 列**：有 `author_assessment.authors` 时全部只取 assessment。
- **author_id canonical**：metrics 查询前归一裸 `A123`/小写 id。
- **写入时冲突拒绝**：schemas + evidence service 都拒绝 `positive_evaluation + limitation`。
- **report role 解析**：只认 `3.x.y` 第三段；2 级 `3.x` 是 work 标题，不享受豁免；
  `3.x.1` 允许未核查；`3.x.3` 扩大到“没有 background/limitation/data_reuse 就 warning”。

### 11.2 OpenAlex 打分把论文指标当主分

`_triage_score_openalex()` 使用：

- 论文被引 +3/+2/+1；
- 百分位 +1/+0.5。

计划 §8 要求作者/论文指标只做 tie-break。当前实现会把高被引的
背景引用推到前面，在没有 GROBID context 的情况下风险更大。

### 11.3 S2 fallback 仍使用 S2 profile

`profile` 按全局 `s2_enabled` 选择，不看每篇 work 的
`contexts_available`。当前 S2 不可用，实际恒为 `openalex_only_v1`；
若将来启用 S2，某篇回退 OpenAlex 时仍会使用 S2 打分公式，分数会明显偏低。

### 11.4 引用排序只覆盖扫描子集

- 每篇最多扫描 200 条；
- OpenAlex 请求没有服务端 `sort`；
- 本地只对这 200 条按 `citation_count` 排序；
- 不能保证覆盖该论文全部引用中的高被引论文。

### 11.5 语义支持仍需人工抽查

prompt 与 `report_rules` 只能约束 relation 的名称、来源和章节匹配，
不能判断 quote 是否真正支持 claim/relation。OpenAlex-only 没有 contexts，
判断依据主要是摘要和全文，仍需人工抽查。

### 11.6 Impact 池和 tie-break 的剩余细节

- 默认 `top_k=20`、候选 50 条时，池大小 60，实际全部 50 条被富集；
- 池外候选没有 `importance`，impact tie-break 为 0；
- 即使没有配置 impact 阈值，h-index 和论文被引仍然参与 tie-break；
- OpenAlex 主分已经用了论文被引，tie-break 又用一次 `paper.cited_by_count`，存在重复加权。

### 11.7 `is_influential` 的当前语义

当前代码已经修正为：

- S2 有值：`true/false`；
- OpenAlex / 未知：`null`；
- 同时写 `is_influential_available`。

这是正确的方向；但报告写作者仍需理解 `null` 不等于 `false`。

### 11.8 跨命名空间 paper_id 仍无法去重

canonical id 只统一同一命名空间内的写法（DOI 大小写/URL、arXiv `vN`、OpenAlex 大小写）。
若记录缺少 `external_ids` 关联，`doi:` / `arxiv:` / `openalex:` 无法互相识别为同一论文：
- 代表作去重可能让同一论文的不同版本各占一个 `max_works` 名额；
- 全文阶段的 citing paper 去重也可能对同一论文调用两次 `get_fulltext`。

### 11.9 OpenAlex page 分页漂移

`list_author_works` 使用 `page`/`per-page` 而不是稳定游标。扫描期间若学者新增作品或排序
变化，页边界会漂移，可能漏掉或重复某些 work。当前用 `seen_cursors` + 页上限缓解死循环，
但不能消除数据漂移。

### 11.10 pre-existing 学者合并启发式

`merge_scholar_candidates` 仍按 ORCID、姓名+机构、别名合并；没有 ORCID 时，
“同名同机构”的不同学者可能被合并成同一候选，或同一学者的不同拼写被拆开。
这属于 OpenAlex-only 的固有风险，本轮未改动。

### 11.11 报告结构解析的边角

`report_rules` 依赖标题编号识别章节：
- 重复标题（同一 `3.1.2` 出现两次）会按 label 合并关系集合；
- 未编号的子标题不会获得 role，引用会回退到 generic `3`（不享受矩阵豁免）；
- 这些情况不会静默通过矩阵，但 warning/error 的定位可能不如编号规范时清晰。

---

## 12. 后续调整点索引

| 想调整什么 | 优先修改位置 |
|---|---|
| 代表作作者角色定义（方案 C） | `_author_is_important()`、`_important_authors()`、`_as_bool()` |
| 代表作筛选规则/权重 | `SelectingWorksPhase`、`search/works.py::filter_and_sort_works` |
| 代表作拉取数量/分页 | `SelectingWorksPhase` 的 5 页 / 500 篇上限与 `WORK_PAGE_FAILED` 策略、各 provider 的 `list_author_works` |
| 代表作版本合并 | `search/works.py::_merge_author_role()`、`merge_works()` |
| mega-author 截断补全 | `OpenAlexProvider._expand_truncated_work()`、`_WORK_SELECT`、`WORK_AUTHOR_ROLE_UNKNOWN` |
| 跨阶段 paper id 归一 | `_canonical_paper_id()`、`_candidate_paper_id()`、`mcp_tools.ids.canonical_paper_id` |
| 引用扫描范围/排序 | `CollectingCitationsPhase`、`search/citations.py::CitationServiceImpl`、`OpenAlexProvider.list_citations` |
| S2 打分公式 | `_triage_score_s2()` |
| OpenAlex 打分公式 | `_triage_score_openalex()` |
| impact tie-break | `_impact_tiebreak()`、`_candidate_sort_key()` |
| impact 池大小 | `_impact_pool()`、`EnrichingImpactPhase.run()` |
| 每篇/全局 top_k 语义 | `TriagingCitationsPhase`、`Scope.triage_top_k` |
| 全文全局排序/去重 | `FetchingFulltextPhase.run()`、`_candidate_sort_key()`、`_refresh_work_fulltext()` |
| 全文失败清理/空 payload | `FetchingFulltextPhase._apply_failure()`、`_apply_success()` |
| 全文选择顺序/上限 | `FetchingFulltextPhase`、`Scope.max_fulltexts` |
| relation 语义/选择约束 | `RecordingEvidencePhase.system_prompt` |
| 写入时冲突拒绝 | `schemas.py::RecordEvidenceInput`、`evidence.py::record_evidence` |
| 引用关系与章节校验 | `report_rules.py::_role_of()`、`UNVERIFIED_ALLOWED`、warning/error |
| 证据 CSV 的 primary author | `_primary_author()`、`_evidence_row()`、`_backfill_author_assessment()` |
| 引用关系分类（未来） | `RecordingEvidencePhase`、未来的 GROBID context 提取 |
| homepage 展示字段 | `search/scholars.py`（不参与 match/merge/rerank） |
| 默认参数 | `src/core/models.py::Scope` |
| 文档同步 | `README.md`、`docs/implementation.md`、`docs/current-flow.md` |

---

## 13. 当前最值得优先验证的调整

1. **把 OpenAlex 的论文被引/百分位从主分移到 tie-break**，或明确接受“高被引优先”的产品决策。
2. **让 triage profile 按 work 的 `contexts_available` 选择**，避免将来 S2 fallback 被 S2 公式低估。
3. **修正引用扫描策略**：要么扩大 `scan_limit`，要么让 OpenAlex 服务端按被引排序，避免只在前 200 条里排序。
4. **补 GROBID context 提取/分类**，否则 OpenAlex-only 的“正向/背景”判断只能依赖 LLM 和摘要/全文。
5. **语义抽查**：prompt 与 `report_rules` 已约束 relation 结构，但 quote 是否真正支持 claim/relation 仍需人工抽查。
