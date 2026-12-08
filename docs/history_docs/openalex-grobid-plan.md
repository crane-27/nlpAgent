# OpenAlex-only + GROBID 引用语境方案

> **历史目标方案（2026-12-08 标注）**：本文是早期目标设计，不是当前实现说明。
> 当前实际阶段顺序是 `COLLECTING_CITATIONS → ENRICHING_IMPACT → TRIAGING_CITATIONS → FETCHING_FULLTEXT`；
> `ENRICHING_IMPACT` 是 triage **之前**的预富集池（`top_k*3`，至少 `top_k+20`），不是只富集 selected；
> S2 不可用，当前按 OpenAlex-only 实现和测试，不要按本文建议申请 S2 key。
> 与当前实现冲突的段落已在行内标注 `[历史方案]`，当前行为以 `docs/current-flow.md` 为准。
> 补充：本文 §1 所说“`author_assessment` 没有任何自动填充逻辑”已过时——当前由
> `RecordingEvidencePhase._backfill_author_assessment` 用候选 `importance` 确定性回填；
> 代表作角色过滤已实现（含 mega-author `authors_truncated` 回源补全），见当前流程 §3。
>
> 状态：GROBID 冒烟测试已完成，计划已按实测结果修订；待实现  
> 测试样本：`1901.02860v3.pdf`（Transformer-XL）  
> 日期：2026-12-07  
> 适用版本：citeAgent 0.3.x

## 1. 硬约束

**S2 没有 API key，必须默认关闭。** OpenAlex 是主数据源，不是“S2 失败后的可选兜底”。

当前代码的问题：

- `DefaultProviderBundle` 即使没有 `S2_API_KEY` 仍会先请求 S2，失败后才回退 OpenAlex。
- 无 S2 时 `contexts_available=false`，`intents`、`contexts`、`is_influential` 全部缺失。
- `triage` 的 11.5 分上限中，10 分来自 S2 信号；无 S2 时最高只剩 1.5 分。
- `author_assessment` 没有任何自动填充逻辑，报告第 4 节没有可回查的作者影响力依据。
- GROBID 解析器存在，但当前 `GrobidParser._parse_tei` 把 TEI 拍平成纯文本，丢弃了 `<ref>` 和参考文献表结构。

因此方案的目标不是“保留 S2 逻辑再兜底”，而是：

1. **S2 关闭时完全不发 S2 请求**；
2. 用 OpenAlex 提供引用列表、作者、作者指标、论文被引；
3. 用 GROBID + 本地全文补回 S2 原本提供的 citation contexts；
4. 用规则/LLM 从 context 推导 intents、正向性和 `influence_proxy`；
5. 分析阶段只读缓存全文，不重复下载。

## 2. 可行性结论

**可行，但必须区分“可替代”和“只能代理”。**

| 需要的信息 | S2 来源 | OpenAlex | GROBID/本地全文 | 结论 |
|---|---|---|---|---|
| 引用该论文的文献列表 | `list_citations` | `/works?filter=cites:W...` | 不需要 | OpenAlex 可替代 |
| 引用者作者姓名/ID | `citingPaper.authors` | `authorships` | 可从 PDF 补充 | OpenAlex 可替代 |
| 作者机构、h-index、总引用、论文数 | 作者接口 | `/authors` | 不需要 | OpenAlex 可替代 |
| 论文总被引、年份、venue、摘要 | paper 记录 | work 记录 | 不需要 | OpenAlex 可替代 |
| 引用语境 contexts | citation contexts | **不提供** | TEI `<ref>` + 段落窗口 / 正文检索 | 本地全文替代 |
| intents（methodology/result/background） | S2 | **不提供** | 规则 + LLM 分类 | 本地推导 |
| `isInfluential` | S2 | **不提供** | context 分类 + 作者/论文指标 | 只能做 `influence_proxy` |
| TLDR | S2 | **不提供** | 可选：摘要/全文摘要 | 非关键，可省略 |
| 诺奖/图灵奖/院士/Fellow | 无 | **不提供** | 无 | 不能声称；只能写“OpenAlex 高影响代理” |

关键原则：

- **不得把代理字段命名成 S2 字段。** 使用 `context_source=grobid_tei`、`intent_source=local_classifier`、`influence_proxy`，不要伪装成 `s2_contexts` / `s2_intents`。
- **`contexts_available` 继续表示 S2 contexts 是否可用。** 本地 GROBID context 另用 `local_contexts_available` / `context_source` 表示，避免报告误解。
- **GROBID 只提供结构和文本，不判断正向性。** 正向/负向由分类层完成，最终仍由 `record_evidence` 做逐字 quote 校验。

## 3. 目标与非目标

### 目标

1. 无 S2 key 时默认 OpenAlex-only，全流程可完成。
2. 引用记录包含作者 ID、作者指标、论文被引。
3. 对选中的引用论文，用 GROBID 提取目标论文的引用上下文。
4. context 能定位到 quote、section、paragraph、char offset；page 可选，缺失时写 `page_unknown`。
5. 用 context 推导引用关系：正面评价、方法采用、扩展、数据复用、背景、局限、未知。
6. 重要性信息写入 candidate / evidence / CSV / 报告第 4 节。
7. 全文只下载/解析一次，后续分析读缓存。
8. 报告明确声明 OpenAlex-only、GROBID 覆盖率和限制。

### 非目标

1. 不声称复现 S2 的 `isInfluential` 语义；只做可解释的代理。
2. 不声称识别诺奖/图灵奖/院士/Fellow；除非未来接入可追溯头衔数据。
3. 不下载非 OA/无授权全文；只使用 OpenAlex OA、arXiv、本地 PDF。
4. 不把背景引用包装成正面评价。
5. 不在本阶段实现 Web UI。

## 4. GROBID 验证结果（已完成）

状态：冒烟测试完成，结论为 **可做主路径，但必须按以下限制实现**。

### 4.1 测试环境与样本

- 测试论文：`1901.02860v3.pdf`（4.4 MB）
- 论文标题：*Transformer-XL: Attentive Language Models Beyond a Fixed-Length Context*
- GROBID 地址：`http://127.0.0.1:8070`
- 健康检查：`/api/isalive` 返回 `true`
- 测试产物：`/tmp/opencode/grobid-test/`
  - `1901.02860v3.noconsol.tei.xml`（可用）
  - `1901.02860v3.tei.xml`（开启 consolidation，超时未完成）

实测命令：

```bash
curl -sS --max-time 180 \
  -F "input=@1901.02860v3.pdf" \
  -F "consolidateCitations=0" \
  -F "includeRawCitations=1" \
  -H "Accept: application/xml" \
  "http://127.0.0.1:8070/api/processFulltextDocument" \
  -o /tmp/opencode/grobid-test/1901.02860v3.noconsol.tei.xml
```

结果：

- `consolidateCitations=0`：**4.3 秒完成**，TEI 154 KB；
- `consolidateCitations=1`：180 秒超时，0 字节返回；
- GROBID 日志显示 Crossref 公共池被限到 1 请求/秒，随后返回 429，并按退避重试；
- 因此 **默认路径必须关闭 consolidation**，否则会被 Crossref 限流拖死。

Crossref 只适合作为可选的 DOI 补全，不应放在 GROBID 主解析路径里。

### 4.2 结构形态（实测）

```text
TEI root
├─ teiHeader
│  ├─ fileDesc/titleStmt
│  │  ├─ title: Transformer-XL: Attentive Language Models Beyond a Fixed-Length Context
│  │  └─ author: Zihang Dai / Zhilin Yang / Yiming Yang / ...
│  └─ profileDesc/abstract: 1271 字符
└─ text
   ├─ body
   │  ├─ Introduction (5 p)
   │  ├─ Related Work (3 p)
   │  ├─ Model
   │  │  ├─ Vanilla Transformer Language Models (4 p)
   │  │  ├─ Segment-Level Recurrence with State Reuse (7 p)
   │  │  └─ Relative Positional Encodings (14 p)
   │  ├─ Experiments
   │  │  ├─ Main Results (5 p)
   │  │  ├─ Ablation Study (7 p)
   │  │  ├─ Generated Text (1 p)
   │  │  └─ Evaluation Speed (2 p)
   │  └─ Appendix A–E
   └─ back
      └─ listBibl: 63 条 biblStruct
```

规模统计：

| 项目 | 数量 |
|---|---:|
| `<div>` | 20 |
| 正文 `<p>` | 98 |
| `<ref>` 总数 | 95 |
| `<ref type="bibr">` | 61 |
| `<biblStruct>` | 63 |
| `<figure>` | 17 |
| `<table>` | 6 |
| `<pb>` 分页标记 | **0** |

关键观察：

- 61 个 `<ref type="bibr">` 中，54 个带 `target="#b..."`；
- 7 个引用标记 `target` 为空，属于 GROBID 未解析出的 raw citation；
- 63 条参考文献中，62 条有标题；
- **0 条有 DOI**：关闭 consolidation 后，多数只有标题、arXiv ID 或 MD5；
- 引用分布集中在少数条目：`#b0` 8 次、`#b53` 5 次、`#b38/#b36/#b48` 各 3 次；
- 该 PDF **没有 `<pb>`**，page locator 不可用。

### 4.3 引用上下文定位验证：`b39`

`b39` 对应：

> Mikolov and Zweig, 2012. *Context dependent recurrent neural network language model.* SLT.

正文出现 2 次。

#### 第一次：Related Work

引用节点：

```xml
<ref type="bibr" target="#b39">(Mikolov and Zweig, 2012;</ref>
```

所在句子：

> To capture the long-range context in language modeling, a line of work directly feeds a representation of the wider context into the network as an additional input. Existing works range from ones where context representations are manually defined **(Mikolov and Zweig, 2012;** Ji et al., 2015; Wang and Cho, 2015) to others that rely on document-level topics learned from data (Dieng et al., 2016; Wang et al., 2017).

段内字符偏移约：

```text
247–272
```

判断：这是**背景/相关工作列举**，b39 与 Ji et al. 2015、Wang and Cho 2015 一起作为“手工定义 context 表示”的代表工作；不是正面评价，也不是方法采用。

#### 第二次：Main Results

引用节点：

```xml
<ref type="bibr" target="#b39">(Mikolov and Zweig, 2012)</ref>
```

所在句子：

> ... including WikiText-103 (Merity et al., 2016), enwik8 (LLC, 2009), text8 (LLC, 2009), One Billion Word (Chelba et al., 2013), and Penn Treebank **(Mikolov and Zweig, 2012)**.

段内字符偏移约：

```text
203–228
```

判断：b39 紧跟在 “Penn Treebank” 后面，但 b39 本身是 Mikolov & Zweig 的语言模型论文，不一定是 Penn Treebank 的数据集论文。不能只凭紧邻词判成 `data_reuse`，需要结合句意判断它是在引用 PTB 实验设置、基线结果，还是数据集来源。

验证结论：

- 可以稳定拿到 **section + paragraph + char offset + ref_text + sentence window**；
- 不能拿到 page，必须标记 `page_unknown`；
- 同一句可能包含多个引用，必须保存同句内所有 `ref targets`，不能把 b39 单独截出来当作该句的唯一支持；
- 该例说明 context 定位能防止“背景引用/数据集邻近引用被误判成正面评价”。

### 4.4 对实现的硬性结论

1. **主路径使用 `grobid_tei`**，调用参数固定为：
   - `consolidateCitations=0`
   - `includeRawCitations=1`
2. **默认不依赖 DOI。** 目标匹配顺序改为：
   1. 规范化标题；
   2. 第一作者姓 + 年份；
   3. arXiv ID；
   4. DOI（仅当存在本地补全或显式开启 consolidation 时）；
   5. 正文文本搜索，标记 `text_fallback`。
3. **page 不是必需字段。** 没有 `<pb>` 时写 `page_unknown`；locator 使用 `section + paragraph + char_start/char_end`，并记录 `locator_confidence`。
4. **必须在遍历 TEI 时直接记录 `<ref>` 的字符偏移**，不要解析后靠字符串 `find` 反查；同一段落里相同 `ref_text` 可能重复。
5. **同一句多引用要保留引用组。** `context` 应包含 `ref_ids` 列表和每个 ref 的局部窗口；分类时不能把整句支持平均归给某一个 ref。
6. **section 跟踪要按 `<div>/<head>` 层级实现**；测试样本的 Appendix 层级是扁平的，section 只能算“最近 heading”，必要时标记 `section_confidence`。
7. **`context_source` 必须写 `grobid_tei` 或 `text_fallback`**，不得写成 S2 contexts。
8. **Crossref consolidation 不作为默认路径。** 需要 DOI 时，走本地 OpenAlex/Crossref 选择性补全，或单独的后处理任务。

### 4.5 回归测试门

实现阶段必须用该 TEI 做一个精简 fixture，至少覆盖：

- `b39` 的两次出现及段内偏移；
- 同一句多个 `<ref>` 的引用组；
- 无 `<pb>` 时 `page_unknown`；
- 0 DOI、仅有标题/arXiv 的参考文献；
- target 为空字符串的 raw citation；
- 参考文献表缺失时的 `text_fallback`；
- quote 在拍平文本中逐字匹配。

## 5. 实施阶段

### Phase 1：S2 无 key 强制关闭 + OpenAlex-only

**改动**

- `src/config.py`
  - 增加 `providers.s2.enabled`。
  - 无 `S2_API_KEY` 时强制 `enabled=false`；有 key 时也允许显式关闭。
- `src/mcp_tools/runtime.py`
  - `RuntimeConfig` 增加 `s2_enabled`。
  - `from_env` 读取 `CITEAGENT_S2_ENABLED`，默认由 key 是否存在决定。
- `src/core/orchestrator.py`
  - 启动 MCP 子进程时传递 `CITEAGENT_S2_ENABLED`、`CITEAGENT_GROBID_URL`。
- `src/mcp_tools/providers/bundle.py`
  - S2 关闭时，所有方法跳过 S2，不构造 S2 请求：
    - `search_authors`
    - `search_papers`
    - `get_paper`
    - `list_citations`
    - `fulltext_sources`
  - provider 元数据写 `openalex` 或 `openalex+arxiv`，不写 `semantic_scholar`。
- `src/mcp_tools/search/scholars.py`
  - OpenAlex-only 时，用机构/主页/ORCID 对候选做本地重排；OpenAlex 的 `search` 只按姓名/ORCID，机构过滤要在本地做。
- `src/core/phases.py`
  - `CollectingCitationsPhase` 在 S2 关闭时不再使用 `sort="is_influential"`。
  - 改为可配置的 `citation_count` 或 `year` 排序；建议默认 `citation_count`，并在报告中声明。
  - 可提高 `max_citations_per_work` / `scan_limit`，弥补 S2 context 缺失。
- `src/core/models.py` / `status.json`
  - 增加 `provider_mode`：`openalex_only` / `s2_enabled`。
- `manifest.json`
  - 增加 `providers`、`s2_enabled`、`s2_contexts_available`。

**验收**

- 无 S2 key 时，mock HTTP 记录中没有任何 S2 URL 请求；
- `api_usage` 没有 S2 计数；
- OpenAlex-only 全流程可到 `COMPLETED`；
- 报告第 1/5 节明确写出 `s2_enabled=false`。

### Phase 2：OpenAlex 作者/论文影响力信息

**改动**

- `src/mcp_tools/providers/openalex.py`
  - `_normalize_work` 的 `authors` 增加：
    - `author_position`（first/middle/last）
    - `is_corresponding`
    - `institutions`
  - `_WORK_SELECT` 增加 `cited_by_percentile_year`（若 OpenAlex 返回）。
  - `_normalize_author` 保留 `summary_stats` 原始字段。
- 新增批量作者查询：
  - 优先在 `ScholarServiceImpl` 增加 `get_author_metrics(author_ids)`；
  - 或新增 MCP 工具 `get_authors`，输入最多 50 个 OpenAlex author ID；
  - 失败时逐个 `get_author`，结果写作者缓存。
- **`[历史方案]`** 新增 `ENRICHING_IMPACT` 阶段（原文写 `TRIAGING_CITATIONS` 之后、`FETCHING_FULLTEXT` 之前）：
  - 当前实现是 `COLLECTING_CITATIONS` 之后、`TRIAGING_CITATIONS` 之前，作为 triage 前预富集池；
  - 原文“只对 `triage_top_k` / `selected` 候选做 enrichment”已不成立，当前富集 `top_k*3`（至少 `top_k+20`）的池；
  - 读取 `citing_paper.authors`；
  - 批量取作者指标；
  - 读取 `citing_paper.cited_by_count` / `cited_by_percentile_year`；
  - 生成 `importance`。
- 数据结构：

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
  "signals": ["author_h_index>=30", "paper_cited_by_count>=100"],
  "is_high_impact_proxy": true,
  "rules_version": "impact-v1",
  "source": "openalex"
}
```

- 阈值必须显式配置，不在代码里暗设“知名”阈值：

```json
{
  "impact": {
    "author_h_index": 30,
    "author_cited_by_count": 5000,
    "paper_cited_by_count": 100
  }
}
```

- 未配置阈值时，只记录原始指标，不生成 `is_high_impact_proxy`。
- `record_evidence.author_assessment` 填充该结构。
- `evidence.csv` 填充已有列：
  - `author_name`
  - `author_is_high_impact`
  - `author_signals`
  - 可新增 `author_h_index`、`author_cited_by_count`、`paper_cited_by_count`。

**验收**

- 至少若干条候选有作者指标和论文被引；
- 缺失 author ID / 指标时写 `unknown` 或留空，不崩溃；
- 报告第 4 节能回查作者指标；
- 不出现“诺奖/图灵奖/院士/Fellow”断言。

### Phase 3：GROBID context 提取

**改动**

- `src/mcp_tools/parsers.py`
  - 新增 `CitationContext` 数据结构：
    ```python
    {
      "quote": "...",
      "char_start": 123,
      "char_end": 456,
      "paragraph_text": "...",
      "page": null,
      "page_status": "page_unknown",
      "section": "Related Work",
      "section_confidence": "high|medium|low",
      "ref_id": "b39",
      "ref_text": "(Mikolov and Zweig, 2012;",
      "ref_ids_in_sentence": ["b39", "b..."],
      "match_method": "title|author_year|arxiv|doi|text_fallback",
      "confidence": 0.92,
      "locator_confidence": "high|medium|low",
      "context_source": "grobid_tei"
    }
    ```
  - `ParseResult` 增加 `citation_contexts`；`index()` 写入 `contexts`、`context_schema_version`。
  - `GrobidParser._parse_tei`：
    - GROBID 调用固定使用 `consolidateCitations=0`、`includeRawCitations=1`；
    - 只扫描 `<body>`，不要把 `<back>` 参考文献表当正文；
    - 解析 `<listBibl>/<biblStruct>` 的 `xml:id`、标题、DOI、arXiv ID、作者、年份；
    - 遍历 `<p>` 中的 `<ref type="bibr" target="#b...">`；
    - **在遍历时直接记录 `<ref>` 的字符起点/终点**，不要解析后靠 `raw.find(ref_text)` 反查；
    - 同一句可能有多个引用：记录 `ref_ids_in_sentence`，context 窗口保存整句，不把整句支持平均归给单个 ref；
    - 用最近的 `<head>` 得到 section；section 层级不明确时标 `section_confidence`；
    - 用最近的 `<pb>` 得到 page；没有 `<pb>` 时写 `page=null`、`page_status="page_unknown"`；
    - context 窗口默认“前后各 1 句”，同时保留整段 `paragraph_text` 供回查。
  - 目标匹配顺序（按测试样本调整）：
    1. 规范化标题；
    2. 第一作者姓 + 年份；
    3. arXiv ID；
    4. DOI（仅当本地补全或显式开启 consolidation 时）；
    5. 正文文本搜索标题/DOI，标记 `text_fallback`。
  - 正式实现不能假设参考文献有 DOI；`1901.02860v3.pdf` 关闭 consolidation 后 DOI 数为 0。
- `src/mcp_tools/cache.py`
  - 复用 `put_fulltext(..., index=...)`，无需改表；
  - 增加 `context_schema_version`；解析器逻辑变更时 bump 版本。
- 新工具 `get_citation_contexts`
  - 输入：`citing_paper_id`、`target_paper_id`、`limit`；
  - 只读缓存，不触发下载；
  - 返回 `contexts`、`text_sha256`、`context_source`、`cache_only=true`、`local_contexts_available`。
  - 若不想扩工具数，可给 `search_within_paper` 加 `mode="citation_context"`；建议先新增独立工具，语义更清楚。
- context 分类
  - 规则预标注 + LLM 判定：
    - `positive_evaluation`：明确正面评价；
    - `method_use`：采用方法；
    - `extension`：扩展；
    - `data_reuse`：复用数据；
    - `background`：泛泛提及；
    - `limitation`：局限/负面对比；
    - `unknown`：上下文不足。
  - 不确定时 `needs_review=true`。
  - `record_evidence` 仍要求 fulltext quote 逐字来自缓存文本，`source_sha256=text_sha256`。

**验收**

- 用 `1901.02860v3` 的精简 TEI fixture 验证 `b39` 两次出现及段内偏移（约 247–272、203–228）；
- 同一句多个 `<ref>` 时能保留引用组；
- 无 `<pb>` 时返回 `page_unknown`，不伪造页码；
- 0 DOI、仅标题/arXiv 的参考文献仍能匹配；
- quote 在全文中逐字存在；
- 匹配失败有 `text_fallback`，不阻塞；
- 正向/负向/背景分类有明确依据，不强行拔高。

### Phase 4：缓存优先全文

**改动**

- `FETCHING_FULLTEXT`
  - 先查 `cache.get_fulltext(paper_id, include_text=True)`：
    - 命中可用文本且 parser 符合要求 → 直接使用，记录 `fulltext_from_cache=true`；
    - 未命中才下载。
  - 下载后解析一次，写入：
    - `text`
    - `text_sha256`
    - `pdf_sha256`
    - `parser`
    - `parser_version`
    - `index`（含 contexts）
  - GROBID 解析使用 `consolidateCitations=0`；不要因为缺少 DOI 而重跑 consolidation。
  - 若缓存只有纯文本、没有 context：
    - 用缓存文本做 `text_fallback` 窗口提取；
    - 不重新下载 PDF，除非显式 `refresh=true`；
    - 没有 `<pb>` 时写 `page_unknown`，不要把 section/paragraph 伪造成 page。
- `RECORDING_EVIDENCE`
  - 只允许 `search_within_paper` / `get_citation_contexts` / `record_evidence` / `list_evidence` / `get_evidence`；
  - 禁止在证据阶段触发网络下载；
  - `search_within_paper` 保持 cache-only。
- 可选：PDF blob 缓存
  - 仅当希望“不重新下载也能重跑 GROBID”时增加；
  - 按 `pdf_sha256` 存储，有大小上限；
  - 否则接受“重跑 GROBID 需要重新下载”。

**验收**

- 同一 session 第二次分析不产生 PDF 下载请求；
- `tool_logs` 中 `cached=true`；
- context 和 quote 使用同一 `text_sha256`；
- 缓存版本不兼容时，纯文本仍可复用。

### Phase 5：证据与报告

**改动**

- `src/mcp_tools/evidence.py`
  - `author_assessment` 接受结构化对象；
  - 旧 session 的任意 dict 仍可读取；
  - `metadata_only` / `abstract` / `fulltext` 规则不变。
- `src/core/phases.py`
  - `_selected_candidate_summary` 增加：
    - `citing_authors`（姓名、ID、指标）；
    - `importance`；
    - `local_contexts_available`；
    - `context_source`。
  - `WritingReportPhase` 第 4 节使用 `author_assessment`。
- `src/mcp_tools/report_rules.py`
  - 第 4 节现有规则：引用的 `[E####]` 必须 `verified`；
  - 增加 warning：第 4 节出现“高影响作者”时，应存在 `author_assessment.source=openalex` 和对应指标；
  - 稳定后再考虑硬错误，避免破坏旧报告。
- 报告第 5 节必须写：
  - `s2_enabled=false`；
  - OpenAlex-only；
  - GROBID 成功/失败数量；
  - 全文覆盖率和缺失原因；
  - 作者指标是代理，不是头衔核验。

**验收**

- 报告中的“高影响引用者”能回查到作者指标 + 原文 context；
- 背景引用不会被写成正面评价；
- `evidence.csv` 的 relation/status 与报告一致；
- `verify_session` 通过。

### Phase 6：测试与真实运行

**单元/集成测试**

- S2 关闭时无 S2 请求；
- OpenAlex-only 学者消歧、作品、被引、全文来源；
- 批量作者指标、缺失 ID、缓存命中；
- GROBID TEI fixture（来自 `1901.02860v3` 的精简片段）：
  - `b39` 两次出现及段内偏移；
  - 多 ref/多 section；
  - 同一句多引用组；
  - 无 `<pb>` → `page_unknown`；
  - 0 DOI、仅有标题/arXiv 的 bibliography；
  - `target=""` 的 raw citation；
  - bibliography 缺失时的 `text_fallback`；
  - 扫描件/空文本；
  - `consolidateCitations=0` 参数断言；
- context 分类：
  - 正面；
  - 方法采用；
  - 背景；
  - 局限；
  - 不明确 → `needs_review`；
- 缓存：
  - 第二次不下载；
  - `text_sha256` / context 版本一致；
- E2E：
  - `s2_enabled=false` + OpenAlex mock + GROBID fixture；
  - `verify_session`。

**真实运行验收**

1. 无 S2 key 的真实 session 能到 `COMPLETED`；
2. 至少 1–2 条“OpenAlex 高影响代理作者 + 明确正向/方法采用 context”的可回查证据；
3. `evidence.csv` 与报告一致；
4. 第二次运行命中全文缓存，不重复下载；
5. `verify_session` 返回 `ok: true`；
6. 报告明确写出 S2 关闭、GROBID 覆盖、OpenAlex 代理限制。

## 6. 配置草案

```json
{
  "providers": {
    "s2": {
      "enabled": false
    },
    "openalex": {
      "enabled": true
    },
    "grobid": {
      "url": "http://127.0.0.1:8070",
      "context_extraction": true
    }
  },
  "impact": {
    "author_h_index": 30,
    "author_cited_by_count": 5000,
    "paper_cited_by_count": 100
  }
}
```

约束：

- `providers.grobid.url` 只来自服务端配置，Agent 不能传入任意 URL。
- 无 `S2_API_KEY` 时 `providers.s2.enabled` 强制为 `false`。
- `impact` 阈值不配置时只存原始指标，不做“高影响”布尔判断。
- 不新增 Python 依赖；GROBID 是外部服务，TEI 解析优先用标准库 `xml.etree`。

## 7. 影响文件清单

| 文件 | 改动 |
|---|---|
| `src/config.py` | 新增 provider/impact 配置 |
| `src/mcp_tools/runtime.py` | `s2_enabled`、GROBID 配置、环境变量 |
| `src/core/orchestrator.py` | 传递新环境变量 |
| `src/mcp_tools/providers/bundle.py` | S2 关闭路由 |
| `src/mcp_tools/providers/openalex.py` | 作者位置/机构/百分位、批量作者 |
| `src/mcp_tools/search/scholars.py` | 作者指标、OpenAlex-only 重排 |
| `src/mcp_tools/search/citations.py` | S2-free 排序/profile |
| `src/mcp_tools/parsers.py` | TEI context 提取 |
| `src/mcp_tools/search/fulltext.py` | 缓存优先、context 返回 |
| `src/mcp_tools/cache.py` | context index 版本 |
| `src/mcp_tools/schemas.py` | 新输入/结构 |
| `src/mcp_tools/contracts.py` | Service Protocol |
| `src/mcp_tools/registry.py` | 新工具注册 |
| `src/mcp_tools/services.py` | 装配 |
| `src/core/phases.py` | `ENRICHING_IMPACT`、prompt、CSV |
| `src/core/models.py` | provider mode / impact 模型 |
| `src/mcp_tools/report_rules.py` | 第 4 节 warning |
| `test/*` | 新增/更新测试 |
| `docs/*` | 契约、实现、交接文档 |

## 8. 风险与缓解

| 风险 | 影响 | 缓解 |
|---|---|---|
| S2 关闭后 triage 退化 | 选错候选，漏掉正向引用 | 单独 `openalex_only` 评分 profile；扩大候选池；作者/论文指标只做 tie-break |
| GROBID 不可用/超时 | context 缺失 | 缓存文本 fallback；单篇失败不阻塞；报告覆盖统计 |
| Crossref consolidation 429/超时 | 解析被拖死 | 默认 `consolidateCitations=0`；DOI 作为可选后处理 |
| `<ref>` 匹配错误 | 引用错配 | 标题/作者年/arXiv/DOI 多重匹配；低置信度 `needs_review` |
| 无 `<pb>` | 无法给页码 | `page_unknown`；使用 section/paragraph/char offset |
| 参考文献表缺失 | 拿不到目标引用 | 正文标题/DOI 搜索 fallback |
| OpenAlex 作者消歧错误 | 指标张冠李戴 | 使用 author ID；ORCID/机构交叉验证；缺失时留空 |
| 引用数偏差 | 年轻论文/领域差异 | 同时记录 h-index、总引用、年份/百分位；不输出单一“知名”结论 |
| 全文覆盖不足 | 结论偏差 | 报告公开覆盖率和缺失原因；不把未发现写成不存在 |
| 缓存版本不一致 | quote 校验失败 | `text_sha256` + `parser_version` + `context_schema_version` |
| GROBID 变成瓶颈 | 运行时间过长 | 只对 top_k/selected 跑；信号量、超时、重试上限 |

## 9. 下一步

测试输入已就绪：

- 测试论文：`1901.02860v3.pdf`
- GROBID 端口：`8070`
- 已验证 `b39` 的两次引用位置和上下文

后续按顺序：

1. 先实现 Phase 1（S2 无 key 强制关闭 + OpenAlex-only），不依赖 GROBID；
2. 用 `1901.02860v3` 的精简 TEI 做 Phase 3 fixture；
3. 为真实代表作选定一个目标论文（DOI/标题/作者），验证 `target_paper_id` 到目标 `<ref>` 的匹配；
4. 保持 GROBID 容器可用，后续做 context 分类和缓存回归测试。
