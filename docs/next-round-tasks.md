# 下一轮修复任务清单

> 生成日期：2026-12-08  
> 代码基线：当前工作区（`HEAD d72d3ca` + P0/P1 复审修复的未提交修改）
> 当前测试：`conda run -n nlp python -m pytest test -q` → **198 passed**（任务生成时基线；P0/P1 复审修复后 **282 passed**）
> 流程快照：`docs/current-flow.md`  
> 重要前提：**S2 不可用，没有 key，也不要在本轮建议申请 S2 key。所有实现和测试按 OpenAlex-only 设计。**  
> 参考代码限制：`refs/` 只能阅读，不能以任何形式直接引用或软链接。

---

## 0. 开工前先确认的歧义

### 0.1 “共同作者”到底指什么？

当前代码和 OpenAlex 数据只有：

- `author_position`: `first` / `middle` / `last`
- `is_corresponding`: `true/false`

OpenAlex **没有共同第一作者标志**。

需要先确定第 1 项“代表作要取目标学者为第一作者或共同作者”中的“共同作者”：

- 方案 A：任意合作者都算  
  → 当前 `authorships.author.id` 已经覆盖，基本不需要额外过滤，只需考虑是否排除通讯作者。
- 方案 B：只算第一作者 + 共同第一作者  
  → OpenAlex 无法可靠识别“共同一作”，需要额外规则/人工配置/其他数据源。
- 方案 C：第一作者 + 非通讯作者的共同作者  
  → 需要同时使用 `author_position` 和 `is_corresponding`。

**未定义清楚前，不要直接写过滤逻辑。**  
建议先在任务文件里补一行最终定义，再开始 A 组任务。

用户标注：使用方案C。

### 0.2 如果目标作者是第一作者但同时也是通讯作者，算不算？

需要明确“排除通讯作者”是否优先于“第一作者”。  
建议规则：角色判定优先级为：

```text
第一作者（按定义） > 共同作者 > 通讯作者
```

或者明确：通讯作者一律不计入作者重要性，即使同时是第一作者。

用户标注：只有“纯”通讯作者不纳入考量，即按照上面的不等式判断

### 0.3 最终定义（2026-12-08 实施）

本节是实际落地口径，A/B 两组均以此为准；上面的方案 C 与“纯通讯作者”判断已经写进代码。

- **重要作者（方案 C）**
  - `author_position=first`：永远重要，即使 `is_corresponding=true`；
  - 非 first 且 `is_corresponding=true`：纯通讯作者，不重要；
  - `middle` / `last` / 未知位置且非通讯作者：算共同作者，重要（**逐作者判定**）；
- **无位置信息时的 fallback（逐作者判定）**：`_important_authors` 对每个作者独立调用 `_author_is_important`——未知位置且非通讯作者按共同作者算重要；只有明确 `is_corresponding=true` 的非 first 作者被排除。**不再**采用“只要有一个作者带位置就丢掉所有未知位置作者”的整批规则。
- **bool 解析**：`is_corresponding` 支持 `bool` / `int(0/1)` / 字符串 `true/false/1/0/yes/no`；非法值按 `unknown`（`None`）处理，provider 不再用 `bool(...)` 强转。
- **mega-author 截断**：OpenAlex list 端点的 `_WORK_SELECT` 含 `is_authors_truncated`；当 authorships 被截断且目标作者角色缺失时，provider 回源单作品端点（`/works/{id}`）补全。补全失败时保留 `authors_truncated=True` 且 `author_position=None`，`SelectingWorksPhase` 跳过该 work 并写 `WORK_AUTHOR_ROLE_UNKNOWN` warning，不猜角色。
- **primary author**：`first` > `middle` > 其余重要作者（按作者列表顺序），不按 h-index；`author_name` / `author_h_index` / `author_cited_by_count` 都取同一个 primary author。
- **代表作选择**：`SelectingWorksPhase` 先分页拉取（最多 5 页 / 500 篇，cursor 不前进即停止；第 1 页失败仍 fail，第 2 页起失败写 `WORK_PAGE_FAILED` warning 后 break 并保留已扫描 works），按上述角色过滤，再按 `citation_count desc, year desc, paper_id asc` 排序并截取 `max_works`；过滤发生在截断之前。`year` 缺失的 work 不再被误杀。work 记录保留目标作者的 `author_position` / `is_corresponding`。
- **importance**：`_impact_signals` / `_impact_tiebreak` / `impact_enriched` 只用重要作者；纯通讯作者的 h-index 既不触发信号，也不参与 tie-break。
- **author_assessment**：`_backfill_author_assessment` 对能匹配到候选的 evidence 做确定性覆盖；匹配不到保持原样。

实施后测试：`conda run -n nlp python -m pytest test -q` → **282 passed**（2026-12-08，含 P0/P1 复审修复）。

### 0.4 P0/P1 复审修复（2026-12-08）

首轮 A/B/C/D/E 组实现后，复审又修了一轮 P0/P1 行为，均以当前工作区代码为准：

1. **作者角色 fallback 改为逐作者判定**：未知位置且非通讯作者算共同作者，重要；只有明确 `is_corresponding=true` 的非 first 才排除。不再“只要有一个作者带位置就丢掉未知位置作者”。
2. **`is_corresponding` 宽松解析**：bool/int/字符串 `true/false/1/0/yes/no` 均可，非法值按 unknown；provider 不再 `bool(...)` 强转。
3. **OpenAlex mega-author**：`_WORK_SELECT` 含 `is_authors_truncated`；list 端点截断且目标角色缺失时，provider 回源单作品端点补全；补全失败保留 `authors_truncated=True` + 角色 `None`，`SelectingWorksPhase` 跳过并写 `WORK_AUTHOR_ROLE_UNKNOWN` warning。
4. **`SelectingWorksPhase` 分页失败策略**：第 1 页失败仍 fail；第 2 页起失败写 `WORK_PAGE_FAILED` warning 后 break，保留已扫描 works。`next_cursor` 优先用 `meta.page/per_page/count`；count 缺失时整页续页、短页停止。
5. **版本合并**：`author_position` / `is_corresponding` 成对合并，first 优先，不混用不同记录。
6. **`filter_and_sort_works`**：`year` 缺失的 work 不再误杀；phase 层也保留 year 缺失。
7. **canonical paper id**：`_canonical_paper_id` 复用 `mcp_tools.ids.canonical_paper_id`，DOI 大小写/DOI URL/arXiv `vN`/OpenAlex 大小写统一；`_candidate_sort_key` 末维改用 `_candidate_paper_id`。
8. **`FetchingFulltextPhase` 失败清理**：失败时清除旧 `text_sha256/pdf_sha256/parser/parser_version/fulltext_version/source`；`ok=True` 但无 `text_sha256` 视为失败（empty fulltext payload），消耗名额不补位；写 total/done 后先落盘 citations/status，`BudgetExhausted` 时 coverage 已有 total/done=0。
9. **coverage 语义**：`fulltext_checked` 是候选实例数（同一 paper 跨 work 可计 2）；`fulltexts_total/done` 是唯一论文尝试数。
10. **CSV author 列**：`author_assessment` 有 `authors` 时，`author_name/h_index/cited_by_count/is_high_impact/signals/paper_cited_by_count` 全部只取 assessment；无 `authors` 才回退旧字段。
11. **impact 统计**：`impact_enriched` 只统计重要作者有指标；`author_id` 在 metrics 查询前 canonical 化（裸 `A123`/小写均可命中）；`importance.source` 只看当前候选重要作者。
12. **author_assessment 回填**：target 优先 `_work_paper_id(work)`；evidence 顶层/嵌套 `target` + `citing` 组合任一命中即可。
13. **`report_rules` role 解析**：role 只认 `3.x.y` 第三段（`3.1.2.1` → `3.2`）；2 级 `3.x` 是 work 标题，不享受矩阵豁免；`3.x.1` 允许 `metadata_only`/`needs_review`/`unknown`；`3.x.3` 只要没有 `background/limitation/data_reuse` 就 warning（`method_use`-only 也 warning）；`3.x.2` 空 relations 不再给误导 warning。
14. **写入时冲突拒绝**：`schemas` + `evidence` service 都拒绝 `positive_evaluation + limitation`；`report_rules` 仍对旧账本报 `conflicting_relations` 硬错误。
15. **工具数**：实际 15 个 MCP 工具。

---

## 1. A 组：代表作按作者角色筛选

### A1. 保留目标作者角色字段

**现状**

`SelectingWorksPhase` 创建 `citations.json` 的 `works` 时，只保留：

```text
target_paper_id
target_title
year
venue
citation_count
```

没有保留：

- 目标作者在该论文中的 `author_position`
- 目标作者是否 `is_corresponding`

`_normalize_work` 其实已经能给出这些信息，只是 phase 层丢掉了。

**修改点**

- `src/core/phases.py::SelectingWorksPhase`
- 可选：`src/mcp_tools/search/works.py`
- 可选：`src/mcp_tools/providers/openalex.py::list_author_works`

**要求**

- work 记录增加目标作者的：
  - `author_position`
  - `is_corresponding`
- 或者保留完整 `authors`，后续按 selected.author_id 查找。
- 不要只靠 `citation_count` 排序后直接丢弃作者信息。

**验收**

- fixture 中包含同一作者：
  - first author
  - middle author
  - last/corresponding author
- 选出的 works 能正确反映目标作者角色。

### A2. 按定义过滤代表作

**现状**

`list_author_works` 的 OpenAlex filter 是：

```text
authorships.author.id:<A...>
```

不区分作者位置，因此目标作者作为 middle/last/corresponding 的论文也会进入候选。

**要求**

- 按 0.1 中确定的定义过滤；
- 过滤应发生在**截取 `max_works` 之前**；
- 排序仍按 `citation_count desc, year desc, paper_id asc`（除非另行调整）。

**注意**

- 如果先取前 100 再本地过滤，可能把第一作者论文过滤掉；
- 需要分页拉取，或者在 provider/service 层做角色过滤。

**验收**

- 构造 100 篇高被引 middle-author 论文 + 少量 first-author 论文；
- 确认 first-author 论文不会被前 100 截断误杀；
- `max_works` 结果全部符合角色定义。

### A3. 分页/数量策略

**现状**

`SelectingWorksPhase` 调用：

```python
list_author_works(limit=100)
```

只取第一页，忽略 `next_cursor`。

**要求**

- 如果角色过滤在本地做，需要拉取足够页数；
- 或者在 OpenAlex provider 支持按角色过滤，避免本地分页成本；
- 明确最大扫描页数/作品数，避免无限拉取。

**验收**

- 已有多页作品时，能取到符合角色定义且被引数足够的作品；
- 不会无限循环或忽略 `next_cursor` 导致候选不足。

### A4. 测试

新增/更新：

- `test/test_orchestrator.py` 或新 fixture：
  - first / middle / last / corresponding 四种角色；
  - 角色过滤后 `max_works` 正确；
  - 过滤发生在截断前；
  - 没有作者角色信息时不崩溃。

---

## 2. B 组：引用论文作者重要性只看第一作者/共同作者

### B1. `_impact_signals` 改为角色感知

**现状**

`src/core/phases.py::_impact_signals` 对 `authors` 使用 `any(...)`：

```text
任意作者 h-index >= 阈值
任意作者 cited_by_count >= 阈值
```

通讯作者 h-index 很高也会触发。

**要求**

- 先按 0.1 定义筛选“重要作者”；
- 只对重要作者计算：
  - `author_h_index`
  - `author_cited_by_count`
- `signals` 字符串仍可保留，但要对应重要作者。

**验收**

- 构造：
  - 第一作者 h-index=5
  - 通讯作者 h-index=80
- 阈值 `author_h_index=30` 时，不应触发高影响信号。

### B2. `_impact_tiebreak` 改为角色感知

**现状**

`_impact_tiebreak` 取全部作者的 `max(h_index)`：

```python
max_h_index = max(h_index for authors if ...)
```

**要求**

- 只对第一作者/共同作者（按定义）取 max；
- 如果重要作者缺失，回退为 0，不要回退到通讯作者。

**验收**

- 高 h-index 通讯作者不影响 tie-break；
- 第一作者低 h-index 仍按真实值参与。

### B3. `_evidence_row` 的 `primary_author` 改为角色优先

**现状**

`src/core/phases.py::_evidence_row`：

```python
primary_author = max(
    candidates,
    key=lambda item: (h_index, cited_by_count),
)
```

这会把“挂名通讯作者”选成 evidence CSV 的 `author_name`。

**要求**

- 优先选择第一作者/共同作者（按定义）；
- 不能按 h-index 选；
- 如果多个重要作者，定义稳定 tie-break（如作者顺序，不是 h-index）；
- 写 CSV 的：
  - `author_name`
  - `author_h_index`
  - `author_cited_by_count`

都使用同一个 primary author。

**验收**

- 第一作者 h-index=5、通讯作者 h-index=80；
- CSV `author_name` 必须是第一作者，`author_h_index` 必须是 5。

### B4. `author_assessment` 的生成/回填策略

**现状**

- `RecordingEvidencePhase` 提示 LLM 原样传入 `importance`；
- `_backfill_author_assessment` 只在 evidence 没有 `author_assessment` 时补；
- 如果 LLM 自己写了错误结构，不会被覆盖。

**要求（二选一）**

1. 确定性覆盖：`_backfill` 总是用当前候选的 role-filtered `importance` 覆盖；
2. 校验后覆盖：如果结构不合法或作者角色不对，覆盖并 warning。

**验收**

- LLM 传入错误 `author_assessment` 时，最终 evidence/CSV 仍使用正确角色；
- 旧 session 的空 assessment 仍可回填；
- 不破坏 `author_assessment` 旧字段。

### B5. 缺失角色时的 fallback

**要求明确**

- 没有 `author_position` 时：
  - 标 `unknown`？
  - 还是用全部作者？
  - 不能默认用通讯作者。
- 没有第一作者时：
  - 是否允许用任意作者？
  - 需要在任务实现前写死规则。

**建议**

```text
有 first → 用 first
否则有 middle → 用 middle（按作者顺序）
否则 → 空 / unknown
永不优先 corresponding
```

### B6. 测试

- 新增 `test/test_mcp_impact.py`：
  - first vs corresponding 高低 h-index 对照；
  - CSV primary author；
  - `author_assessment` 覆盖/回填；
  - 缺失角色 fallback。

---

## 3. C 组：全文按混合池总排名拉取

### C1. 展平所有 work 的 selected

**现状**

`FetchingFulltextPhase`：

```python
selected = []
for work in works:
    for candidate in work["candidates"]:
        if candidate["selected"]:
            selected.append((work, candidate))
```

然后按这个顺序取前 `max_fulltexts` 个。

问题：前面的代表作先消耗全文额度。

**要求**

- 先展平所有 `selected`；
- 按全局排序键排序；
- 再取前 `max_fulltexts`。

### C2. 全局排序键

**要求**

- 不能只按 `triage_score`，否则丢失 impact tie-break；
- 建议复用 `_candidate_sort_key(candidate, s2_enabled=False)`；
- 或者 triage 时把完整排序键持久化到候选，例如 `triage_rank_key`；
- 排序键必须稳定（同分时按 paper_id 等）。

**验收**

- 第一篇代表作有 20 个 selected，分数较低；
- 第二篇代表作有 1 个 selected，分数较高；
- `max_fulltexts=1` 时，必须先拉第二篇的高分候选，而不是第一篇的第一个。

### C3. 按 citing paper 去重

**现状**

同一篇 citing paper 可能同时引用多个 target work，被多个 work 选中。

**要求**

- 全局排序后按 citing `paper_id` 去重；
- 同一篇论文只拉一次全文；
- `max_fulltexts` 按唯一论文计数；
- coverage 的 `fulltexts_total` 也按唯一论文计数。

**验收**

- 同一 citing paper 在两个 work 中 selected；
- `get_fulltext` 只调用一次；
- coverage 不重复计数。

### C4. 失败、无 paper_id、重试策略

**现状**

- 失败、无 paper_id 都会 `done += 1`，消耗名额；
- 不重试。

**要求明确**

- 失败是否继续补位到下一个候选？
- 是否允许一次重试？
- `fulltexts_total` 是“尝试数”还是“成功数”？
- 失败后 work-level `fulltext_checked` 如何更新？

建议：

```text
max_fulltexts = 成功/尝试名额
失败不补位（简单）
或失败补位（更充分但更慢）
```

二选一，写入文档并测试。

### C5. coverage/status 同步

- `ctx.status.progress.fulltexts_total`
- `coverage["fulltexts_total"]`
- `coverage["fulltexts_done"]`
- `work["fulltext_checked"]`

全局排序 + 去重后必须一致，不要继续用 work 顺序的旧计数。

### C6. 解析器注意

当前 `get_fulltext` 默认 parser 链：

```text
PyMuPDF → pdftotext → GROBID
```

如果后续要 GROBID TEI 引用段，不能依赖默认 auto；需要显式 `parser="grobid"` 或单独的 context 解析阶段。  
本轮如果只做全文全局排序，可以先保持 auto，但要在文档中注明。

---

## 4. D 组：relation 机制优化

### D1. 在 `RecordingEvidencePhase` prompt 中定义 7 个 relation

当前 prompt 只有格式/来源约束，没有语义定义。

需要在 `src/core/phases.py::RecordingEvidencePhase.system_prompt` 中明确：

- `method_use`：采用目标论文的方法/模型/流程/算法；
- `extension`：在目标工作基础上扩展、改进、后续工作；
- `positive_evaluation`：明确正面评价、报告收益、验证有效；
- `data_reuse`：复用目标论文的数据集/实验设置/评测集；
- `background`：背景列举、相关工作、泛泛提及；
- `limitation`：指出局限、负面对比、失败复现、不足；
- `unknown`：无法从可获得文本判断。

还要明确：

- `method_use` 不等于正面评价；
- `background` 不能写成正面；
- `is_influential` 不是“正向”；
- OpenAlex-only 没有 contexts 时，只能基于摘要/全文，不能凭标题猜测；
- 摘要证据不能标 `positive_evaluation`/`method_use`/`extension`/`limitation`；
- `positive_evaluation` 必须有 fulltext quote。

### D2. `report_rules` 增加 relation 与章节的对应校验

**现状**

`validate_report` 只检查：

- `3.x.2` 至少一条 verified；
- `needs_review`/`metadata_only`/`unknown` 不能出现在 3.2/3.3；
- 不检查 relation 是否与章节匹配。

**要求**

- `3.x.2` 实质性正向：
  - 引用的 evidence relation 应包含 `positive_evaluation`、`method_use` 或 `extension`；
  - 如果只有 `background`/`data_reuse`，应 warning 或 error。
- `3.x.3` 背景/局限：
  - 允许 `background`、`limitation`、`data_reuse`；
  - 不应使用 `positive_evaluation` 作为唯一证据。
- 先做 warning，稳定后再考虑 error，避免破坏旧报告。

### D3. 多 relation 冲突

**现状**

`relations` 允许最多 10 个，未定义组合规则。

**要求**

- 明确允许的组合；
- 或要求一条 evidence 只选一个主 relation；
- 至少禁止明显冲突，例如：
  - `positive_evaluation` + `limitation`
  - `unknown` + 其他（已禁止）

### D4. quote 必须支持 claim 和 relation

**现状**

`record_evidence` 只验证 quote 在全文/摘要中存在，不验证语义支持。

**要求**

在 prompt 中明确：

- quote 必须直接支持 `claim_zh`；
- quote 必须能支持所选 relation；
- 不能从全文随便截一句无关的话；
- 优先选择包含引用陈述、评价、方法使用、局限说明的句子。

代码层可先加 warning/抽查，不必马上做 NLP 校验。

### D5. 测试

- prompt 中 7 个 relation 定义存在；
- `report_rules` 对 positive section 使用 background evidence 给出 warning/error；
- `record_evidence` 仍保持 fulltext/abstract 来源约束；
- `unknown` 仍只能 metadata_only。

---

## 5. E 组：其它小 bug

### E1. homepage 残留

**现状**

- OpenAlex provider 将 `homepage` 固定为 `None`；
- `rerank_candidates_locally` 已移除 homepage；
- 但 `_compute_match` 仍计算 `homepage_match` 并输出“主页一致”；
- `merge_scholar_candidates` 仍按 homepage 合并；
- 测试仍断言“主页一致”。

**要求**

- OpenAlex-only 下彻底移除 homepage 对 match/merge 的影响；
- 或者显式区分 S2-only homepage；
- 更新测试和 `docs/mcp-contracts.md`。

### E2. `importance.source` 来源按候选计算

**现状**

`_build_importance` 使用整批 `metrics_by_id` 的 `sources` 推导 `source`，不是当前候选作者自己的来源。

**要求**

- 只用当前候选重要作者的 metrics 推导；
- 无来源时写 `unknown`；
- 不要因为其他候选有 OpenAlex 指标就把当前候选标成 `openalex`。

### E3. `coverage.impact_enriched` 统计成功数

**现状**

`coverage["impact_enriched"] = len(pool)`，统计尝试数。

**要求**

- 区分 `impact_pool`（尝试数）和 `impact_enriched`（成功拿到至少一个指标的候选数）；
- 报告 coverage 不要高估成功率。

### E4. 文档同步

- `README.md` 阶段图/阶段表仍是旧顺序；
- `docs/history_docs/openalex-grobid-plan.md` 原写 `ENRICHING_IMPACT` 在 `TRIAGING_CITATIONS` 之后，且写只 enrichment selected；已在顶部加历史方案提示并就地标注；
- `docs/implementation.md` 已更新，但需核对；
- `docs/current-flow.md` 本轮改完后必须更新（作者角色、全文全局排序、relation 定义）。

### E5. `config.example.json` 的 S2 示例

当前仍写：

```json
"s2": {"enabled": true}
```

S2 不可用，建议改成：

```json
"s2": {"enabled": false}
```

并在注释/文档中说明无 key 时强制关闭。不要建议申请 key。

### E6. 代表作第一页限制

**现状**

`SelectingWorksPhase` 只取 `limit=100` 第一页，忽略 `next_cursor`。

**要求**

- 如果 A 组需要角色过滤/分页，一并处理；
- 至少不要因为只取第一页导致符合条件的代表作不足；
- 在文档中注明最大扫描范围。

### E7. `fulltext` 解析器选择

如果本轮不实现 GROBID context，明确写：

- 当前全文阶段默认 auto parser；
- GROBID 引用段属于后续阶段；
- 不要把 PyMuPDF 文本误当成 TEI context。

### E8. 测试数/文档

改完后更新：

- README 的 passed 数；
- implementation 的 passed 数；
- current-flow 的流程和 issues。

---

## 6. 建议实施顺序

1. **A 组**：代表作作者角色过滤（先定义“共同作者”）。
2. **B 组**：importance/CSV 作者角色过滤。
3. **C 组**：全文全局排序 + 去重 + coverage。
4. **D 组**：relation prompt + report_rules。
5. **E 组**：homepage、source、coverage、docs、config。

A 和 B 有数据字段依赖，建议一起改；C 依赖 selected，但不需要等 A/B；D 可以独立做。

---

## 7. 验证命令

```bash
conda run -n nlp python -m compileall -q src test
conda run -n nlp python -m pytest test -q
conda run -n nlp python -m pytest test/test_mcp_impact.py -q
conda run -n nlp python -m pytest test/test_orchestrator.py -q
```

当前基线（任务生成时）：

```text
198 passed
```

实施后（2026-12-08，含 P0/P1 复审修复）：

```text
282 passed
```

---

## 8. 非目标

- 不建议、不实现任何依赖 S2 key 的路径；
- 本轮不要求实现 GROBID citation context 提取；
- 不要求把所有 250 篇引用全部拉全文；
- 不改变 evidence quote/hash 的现有校验强度；
- 不重写 orchestrator 状态机。

---

## 9. 完成定义

- [x] “共同作者”定义已写入文档（§0.3）；
- [x] 代表作过滤符合定义，且过滤发生在 `max_works` 截断前；
- [x] importance、tie-break、CSV 的作者都按角色筛选，不再被通讯作者 h-index 污染；
- [x] 全文按全局混合排名拉取，按 citing paper 去重；
- [x] relation prompt 有完整语义定义；
- [x] report_rules 能发现 positive 章节引用 background 证据（warning）；
- [x] homepage 在 OpenAlex-only 下不再影响 confidence；
- [x] `importance.source`、`impact_enriched` 统计修正；
- [x] README / plan / implementation / current-flow 同步；
- [x] `pytest test` 全绿（复审修复后 282 passed）。
- [ ] quote 是否真正支持 claim / relation 的自动语义校验——本轮只做了 prompt 约束与 `report_rules` 结构校验，语义支持仍靠人工抽查。
