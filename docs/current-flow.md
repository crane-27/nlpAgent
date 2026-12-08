# citeAgent 当前完整流程（实现快照）

> 快照日期：2026-12-08  
> 代码基线：`HEAD 5a56f49` + 当前工作区未提交修改  
> 测试结果：`conda run -n nlp python -m pytest test -q` → **198 passed**  
> 说明：本文只描述当前代码的实际行为。`docs/openalex-grobid-plan.md` 是目标方案，部分内容尚未实现或已与代码不一致，不能直接当作当前流程文档。  
> 行号基于当前工作区；后续改动后行号会漂移，优先按函数名和文件定位。

---

## 0. 总览

```text
RESOLVING_SCHOLAR        LLM 工具循环：定位学者
        │
        ▼
SELECTING_WORKS          规则：按被引数选代表作
        │
        ▼
COLLECTING_CITATIONS     规则：逐篇拉引用，扫描/去重/排序/截断
        │
        ▼
ENRICHING_IMPACT         规则：对候选池批量取作者/论文指标
        │
        ▼
TRIAGING_CITATIONS       规则：按 profile 打分，每篇取 top_k
        │
        ▼
FETCHING_FULLTEXT        规则：按 work 顺序取前 max_fulltexts 个 selected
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

注意：`README.md` 和 `docs/openalex-grobid-plan.md` 仍写旧的
`TRIAGING_CITATIONS → ENRICHING_IMPACT → FETCHING_FULLTEXT` 顺序。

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

当前 OpenAlex 作者对象不提供主页字段，`homepage` 恒为 `null`；但
`_compute_match` 仍保留 homepage 分支，见第 11 节。

---

## 3. SELECTING_WORKS：代表作筛选

代码：`SelectingWorksPhase`，`src/core/phases.py:446`。

### 3.1 调用

```python
list_author_works(
    author_id=...,
    year_from=scope.year_from,
    year_to=scope.year_to,
    sort="cited_by_count",
    order="desc",
    limit=100,
)
```

默认 scope：

- `year_from=2015`
- `year_to=2026`
- `max_works=5`

### 3.2 Provider 行为

OpenAlex：

- `/works?filter=authorships.author.id:...,publication_year:...`
- `sort=cited_by_count:desc`
- `per-page=100`
- `page=1`

因此 OpenAlex 路径拿的是该学者在年份范围内**被引数最高的第一页 100 篇**。
`next_cursor` 被编排层忽略。

S2：

- 先取 S2 author papers 第一页 100 篇；
- 再在本地按 `citation_count` 排序；
- 不保证是 S2 全量作品中被引最高的 100 篇。
- S2 默认关闭，实际默认走 OpenAlex。

### 3.3 服务层与阶段层处理

`filter_and_sort_works()`：

1. 按 canonical `paper_id` 去重；
2. 合并 `versions`、`oa_locations`、`external_ids`；
3. 年份过滤；
4. 排序：`citation_count` 降序、`year` 降序、`paper_id` 升序。

`SelectingWorksPhase` 再执行一次：

```python
filtered.sort(key=lambda item: (-citation_count, -(year or 0), paper_id))
```

然后按 canonical `paper_id` 去重，截取：

```python
chosen = deduped[: scope.max_works]
```

### 3.4 实际含义

代表作选择是：

> 年份范围内、被引数最高的前 `max_works` 篇；默认 5 篇。

没有主题过滤、相关性模型或 LLM 参与。

潜在问题：

- 只看第一页 100 篇，第 101 篇之后即使年份符合、被引更高也不会进入；
- 同一论文的 arXiv/DOI 版本如果 canonical ID 不同，可能不会合并，重复版本可能占用 `max_works` 名额；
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

### 5.5 覆盖统计

写入：

```json
{
  "coverage": {
    "impact_enriched": 50,
    "impact_pool": 50
  }
}
```

当前 `impact_enriched` 统计的是“尝试富集的候选数”，不是“成功拿到指标的候选数”。

---

## 6. TRIAGING_CITATIONS：引用打分与选择

代码：`TriagingCitationsPhase`，`src/core/phases.py:918`。

### 6.1 Profile 选择

```python
profile = "s2_v1" if s2_enabled else "openalex_only_v1"
```

当前默认无 S2 key，因此实际是 `openalex_only_v1`。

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
  paper_id
)
```

其中：

- `impact_proxy=1` 当 `is_high_impact_proxy=True`，否则 0；
- `signals` 是阈值命中数量；
- `max_author_h_index`、`paper_cited_by_count` 来自 `importance`；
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

代码：`FetchingFulltextPhase`，`src/core/phases.py:1084`。

### 7.1 选择顺序

先收集所有 work 的 `selected=True` 候选：

```python
selected = []
for work in works:
    for candidate in work["candidates"]:
        if candidate["selected"]:
            selected.append((work, candidate))
```

然后按这个列表顺序取前 `max_fulltexts` 个：

```python
max_fulltexts = scope.max_fulltexts   # 默认 20
```

这不是全局按分数取前 20，而是：

1. 先按代表作顺序；
2. 每篇内按 triage 排序；
3. 前面的代表作优先消耗完全文额度。

例如 5 篇代表作各有 20 个 selected，而 `max_fulltexts=20`：

> 第一篇代表作的 20 个候选就会用完额度，后面 4 篇不会获得全文。

### 7.2 获取行为

- OpenAlex-only 时 `contexts=[]`，`query=""`；
- S2 有 contexts 时取第一条 `contexts[0][:200]` 作为检索 query；
- 调用 `get_fulltext`；
- 失败不重试，`fulltext_checked=false`；
- 失败的候选也会 `done += 1`，会消耗 `max_fulltexts` 名额；
- 没有 `paper_id` 的候选也会消耗名额；
- 成功时写 `text_sha256`、`pdf_sha256`、`parser`、`parser_version`、`source`。

`get_fulltext` 会优先使用缓存；缓存不可用时才发现并下载全文。
`search_within_paper` 是 cache-only，不触发下载。

---

## 8. RECORDING_EVIDENCE：证据记录

代码：`RecordingEvidencePhase`，`src/core/phases.py:1230`。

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

### 8.3 当前限制

> triage 只决定“哪些论文进入证据阶段”，不决定“这篇论文是正向、背景还是局限”。

正向/背景/局限是 LLM 依据摘要、全文和 contexts 写出来的。
当前没有 GROBID context 分类器；OpenAlex-only 也没有 contexts。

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
| `max_fulltexts` | 20 | 全 session 全文尝试数 |
| `triage_top_k` | 20 | 每篇代表作选中的引用论文数 |

默认数量上限：

```text
候选引用总量：5 × 50 = 250
impact 池：每篇 min(50, max(60, 40)) = 50（默认全部）
selected：5 × 20 = 最多 100
实际全文：最多 20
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

### 11.1 计划/README 与代码不一致

- `docs/openalex-grobid-plan.md` 仍写 `ENRICHING_IMPACT` 在 `TRIAGING_CITATIONS` 之后；
- 计划仍写只 enrichment `top_k` / `selected`，实际是 `top_k*3`（至少 `top_k+20`）的池；
- `README.md` 的阶段图仍是 `TRIAGING → FETCHING`，没有 `ENRICHING_IMPACT`；
- `docs/implementation.md` 已更新为当前顺序，相对一致。

### 11.2 OpenAlex 打分把论文指标当主分

`_triage_score_openalex()` 使用：

- 论文被引 +3/+2/+1；
- 百分位 +1/+0.5。

计划 §8 要求作者/论文指标只做 tie-break。当前实现会把高被引的
背景引用推到前面，在没有 GROBID context 的情况下风险更大。

### 11.3 S2 fallback 仍使用 S2 profile

`profile` 按全局 `s2_enabled` 选择，不看每篇 work 的
`contexts_available`。S2 开启但某篇回退 OpenAlex 时，该篇使用
S2 打分公式，只有摘要/年份信号，分数会明显偏低。

### 11.4 引用排序只覆盖扫描子集

- 每篇最多扫描 200 条；
- OpenAlex 请求没有服务端 `sort`；
- 本地只对这 200 条按 `citation_count` 排序；
- 不能保证覆盖该论文全部引用中的高被引论文。

### 11.5 代表作只取第一页 100 篇

`list_author_works(limit=100)` 后忽略 `next_cursor`；OpenAlex 路径是
服务端按被引排序的前 100 篇，但第 101 篇之后不会进入候选。

### 11.6 全文额度按 work 顺序消耗

`max_fulltexts` 是全局上限，但选择顺序是 work 顺序 + 每篇候选顺序；
前面的代表作会优先用完额度。失败和缺少 paper_id 的候选也会消耗额度。

### 11.7 Impact 池和 tie-break 的细节

- 默认 `top_k=20`、候选 50 条时，池大小 60，实际全部 50 条被富集；
- 池外候选没有 `importance`，impact tie-break 为 0；
- 即使没有配置 impact 阈值，h-index 和论文被引仍然参与 tie-break；
- OpenAlex 主分已经用了论文被引，tie-break 又用一次 `paper.cited_by_count`，存在重复加权；
- `importance.source` 用整批 `metrics_by_id` 的来源推导，不是按候选作者逐个推导，混合来源时可能标错；
- `coverage.impact_enriched` 统计尝试数，不是成功数。

### 11.8 Homepage 残留

OpenAlex provider 现在将 `homepage` 固定为 `null`，`rerank_candidates_locally`
也不再使用 homepage。

但 `_compute_match()` 仍计算 `homepage_match` 并输出“主页一致”，
`merge_scholar_candidates()` 仍会按 homepage 合并候选，
测试中也仍断言 `["主页一致"]`。

因此如果候选来自旧缓存或测试数据并带有 homepage，OpenAlex-only 的
confidence 仍可能受 homepage 影响；和
`docs/mcp-contracts.md` 的“homepage 不参与 OpenAlex 消歧”不完全一致。

### 11.9 没有 GROBID context 分类

当前没有 Phase 3 的 GROBID context 提取/分类：

- OpenAlex-only 的 `contexts` 为空；
- 引用关系（正向/方法采用/背景/局限）完全由 LLM 根据摘要、全文和
  有限的 S2 contexts 判断；
- report 规则的“正向”结论没有确定性的 context 证据背书。

### 11.10 `is_influential` 的当前语义

当前代码已经修正为：

- S2 有值：`true/false`；
- OpenAlex / 未知：`null`；
- 同时写 `is_influential_available`。

这是正确的方向；但报告写作者仍需理解 `null` 不等于 `false`。

---

## 12. 后续调整点索引

| 想调整什么 | 优先修改位置 |
|---|---|
| 代表作筛选规则/权重 | `SelectingWorksPhase`、`search/works.py::filter_and_sort_works` |
| 代表作拉取数量/分页 | `SelectingWorksPhase` 的 `list_author_works(limit=100)`、各 provider 的 `list_author_works` |
| 引用扫描范围/排序 | `CollectingCitationsPhase`、`search/citations.py::CitationServiceImpl`、`OpenAlexProvider.list_citations` |
| S2 打分公式 | `_triage_score_s2()` |
| OpenAlex 打分公式 | `_triage_score_openalex()` |
| impact tie-break | `_impact_tiebreak()`、`_candidate_sort_key()` |
| impact 池大小 | `_impact_pool()`、`EnrichingImpactPhase.run()` |
| 每篇/全局 top_k 语义 | `TriagingCitationsPhase`、`Scope.triage_top_k` |
| 全文选择顺序/上限 | `FetchingFulltextPhase`、`Scope.max_fulltexts` |
| 引用关系分类 | `RecordingEvidencePhase`、未来的 GROBID context 提取 |
| 学者消歧 homepage 残留 | `search/scholars.py::_compute_match`、`merge_scholar_candidates` |
| 默认参数 | `src/core/models.py::Scope` |
| 文档同步 | `README.md`、`docs/openalex-grobid-plan.md`、`docs/implementation.md` |

---

## 13. 当前最值得优先验证的调整

1. **把 OpenAlex 的论文被引/百分位从主分移到 tie-break**，或明确接受“高被引优先”的产品决策。
2. **让 triage profile 按 work 的 `contexts_available` 选择**，避免 S2 fallback 被 S2 公式低估。
3. **修正引用扫描策略**：要么扩大 `scan_limit`，要么让 OpenAlex 服务端按被引排序，避免只在前 200 条里排序。
4. **决定全文额度是 work 维度还是全局分数维度**；当前是 work 顺序，容易让后面的代表作完全拿不到全文。
5. **清理 homepage 残留**：如果确认 OpenAlex 不提供作者主页，就从 `_compute_match`/合并逻辑和契约文档中彻底移除，或只在 S2 候选上使用。
6. **补 GROBID context 提取/分类**，否则 OpenAlex-only 的“正向/背景”判断只能依赖 LLM 和摘要/全文。
