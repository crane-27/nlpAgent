# citeAgent

> 面向“学者引用影响力调研”的端到端 Agent：从学者消歧、代表作筛选、被引检索、全文语境核查，到证据账本、中文报告与可校验轨迹。
>
> 当前版本：0.3.0
> 最近更新：2026-12-08

---

## 1. 当前状态

### 已经跑通

- **真实端到端已完成一次**：`runs/ses_e2e002`，目标学者使用 ORCID 精确匹配，代表作 F5-TTS（ACL 2025）。
- 最终状态：`state=completed`、`phase=COMPLETED`、`verify_session` 返回 `ok: true`。
- 该轮产物：`report.md`（约 19 KB）、`evidence.json`（11 条）、`evidence.csv`、`manifest.json`、完整 `events.jsonl` / `llm_logs` / `tool_logs`。
- 测试：**282 passed**。

### 最近修复

1. **代表作按作者角色筛选（方案 C）**
   - `first` 作者永远重要，纯通讯作者（非 first + `is_corresponding=true`）排除，其余非通讯作者算共同作者。
   - 逐作者判定：未知位置且非通讯作者按共同作者保留，不再“有位置就丢掉未知位置作者”。
   - `SelectingWorksPhase` 先分页拉取（最多 5 页 / 500 篇，cursor 不前进即停止），过滤后再按被引数截取 `max_works`；work 记录保留 `author_position` / `is_corresponding`。
2. **importance / evidence CSV 只看重要作者**
   - `_impact_signals` / `_impact_tiebreak` 只用重要作者，纯通讯作者 h-index 不再触发信号或影响 tie-break。
   - `_evidence_row` 的 `author_name` / `author_h_index` / `author_cited_by_count` 来自同一个 role-based primary author（first > middle > 其他重要作者），不再按 h-index 选人。
   - `_backfill_author_assessment` 对能匹配候选的 evidence 做确定性覆盖。
3. **全文选择改为全局排名 + 去重**
   - 展平所有 `selected` 后按 `_candidate_sort_key` 全局排序，再按 citing paper_id 去重。
   - `max_fulltexts` 是唯一论文尝试名额；同一论文只 `get_fulltext` 一次，成功/失败应用到所有 work 的该论文实例。
   - 失败或无 paper_id 消耗名额，不重试、不补位；`fulltexts_total == min(唯一候选数, max_fulltexts)`。
4. **证据 relation 语义约束**
   - `RECORDING_EVIDENCE` prompt 写入 7 个 relation 定义和互斥/来源约束（`method_use` ≠ 正面、`background` 不能写成正面、abstract 不能标 fulltext-only 关系等）。
   - `report_rules`：3.x.2 只引用 `background`/`data_reuse` → warning；3.x.3 没有 `background`/`limitation`/`data_reuse`（如只写 `method_use`）→ warning；旧账本 `positive_evaluation`+`limitation`、`unknown`+其他 → `conflicting_relations` error。
5. **homepage 彻底退出 OpenAlex 消歧**
   - `_compute_match` / `merge_scholar_candidates` / `rerank` 都不再使用 homepage；OpenAlex 恒为 `null`，只作为 S2 展示字段透传。
6. **impact 统计修正**
   - `importance.source` 只看当前候选重要作者的 metrics sources，无来源写 `unknown`。
   - `impact_pool` 是尝试数，`impact_enriched` 是重要作者至少拿到一个指标的成功数。
7. **新增测试**
   - `test/test_fulltext_selection.py`、`test/test_report_relations.py`、`test/test_recording_prompt.py`。

8. **P0/P1 复审修复（2026-12-08，测试 282）**
   - **mega-author**：OpenAlex list 端点带 `is_authors_truncated`；authorships 截断且目标角色缺失时回源单作品端点补全，补全失败则跳过并写 `WORK_AUTHOR_ROLE_UNKNOWN`，不猜角色。
   - **作者角色/布尔解析**：改为逐作者判定，未知位置且非通讯作者算共同作者；`is_corresponding` 支持 bool/int/字符串 `true/false/1/0/yes/no`，非法值按 unknown，provider 不再 `bool(...)` 强转。
   - **分页失败**：代表作扫描第 1 页失败仍 fail，第 2 页起失败写 `WORK_PAGE_FAILED` warning 后保留已扫描 works；`next_cursor` 优先用 `meta.page/per_page/count`，count 缺失时整页续页、短页停止。
   - **canonical id**：跨阶段 paper id 统一复用 `ids.canonical_paper_id`（DOI 大小写/URL、arXiv `vN`、OpenAlex 大小写），tie-break 末维改用 canonical id。
   - **版本合并**：`author_position` / `is_corresponding` 成对合并、first 优先；`year` 缺失的 work 不再被误杀。
   - **全文失败清理**：失败清除旧 `text_sha256/pdf_sha256/parser/parser_version/fulltext_version/source`；`ok=True` 但空 `text_sha256` 视为失败；写入 total/done 后先落盘，`BudgetExhausted` 时 coverage 已有 total/done=0。
   - **coverage/CSV/impact**：`fulltext_checked` 是候选实例数，`fulltexts_total/done` 是唯一论文尝试数；CSV 有 `author_assessment.authors` 时只取 assessment；`impact_enriched` 只统计重要作者，`author_id` 查询前 canonical 化。
   - **报告与写入**：`report_rules` role 只认 `3.x.y` 第三段，2 级 `3.x` 是 work 标题不享受豁免，`3.x.1` 允许未核查，`3.x.3` 扩大到“无 background/limitation/data_reuse 即 warning”；`record_evidence` 在 schemas + service 两层拒绝 `positive_evaluation + limitation`。

更早的修复（保留记录）：

9. **HTML 下载页不再被当成 PDF 全文**
   - `src/mcp_tools/search/fulltext.py` 在 PDF 解析前检查 HTML/下载提示页。
   - `MIN_FULLTEXT_CHARS` 从 20 提到 200。
   - 增加 `preparing to download`、`HHS Vulnerability Disclosure`、`access denied` 等占位页特征检测。
10. **`record_evidence` 的 hash/quote 组合说明清楚**
    - 候选摘要补充 `record_sha256` / `abstract_sha256` / `text_sha256`。
    - `RECORDING_EVIDENCE` 系统提示明确三种 verification 的合法组合。
    - 全文不可得时直接记录 `metadata_only + unknown + 空 quote`，避免反复试错。
11. **`max_agent_steps` 从 12 调到 30**
    - 仅改本地 `config.local.json`；该文件被 gitignore。

### 仍然欠缺

- **高影响力引用者核验未真正完成**：报告第 4 节目前只按来源类型观察；`author_assessment` 已由候选 `importance` 确定性回填，但“头衔级”核验仍只能靠 OpenAlex 指标代理。
- **证据 relation 的语义支持仍建议人工抽查**：prompt 和 `report_rules` 已约束结构，但 quote 是否真正支持 claim/relation 仍需抽查。
- **前端未实现**：目前只有文件协议和 CLI。
- **全文获取可靠性不足**：真实运行中 5/10 条引用只有 metadata，arXiv PDF 请求多次 60s 超时。
- **S2 不可用**：系统按 OpenAlex-only 设计和测试，`contexts_available=false`；不要建议申请 S2 key。
- **`disambiguate` CLI 只切状态，不会自动继续执行**：需要额外调用 `Orchestrator.run(session_id)` 恢复。
- **跨命名空间 paper_id 无法完全去重**：canonical id 只统一同一命名空间内的写法；缺少 `external_ids` 时，`doi:`/`arxiv:`/`openalex:` 可能被当成不同论文，影响代表作名额与全文去重。
- **OpenAlex page 分页漂移**：`list_author_works` 用 page/per-page 而非稳定游标，扫描期间新增作品或排序变化可能漏/重 work。
- **pre-existing 学者合并启发式**：无 ORCID 时，“同名同机构”的不同学者可能被合并，或同一学者的不同拼写被拆开。
- **OpenAlex 主分重复计权**：论文被引/百分位既进 triage 主分，又参与 tie-break，存在重复加权。
- **报告结构边角**：重复标题或未编号子标题会让 `report_rules` 的定位/role 解析变粗糙，需人工确认。
- **语义支持仍需人工抽查**：矩阵只检查结构，不能判断 quote 是否真正支持 claim/relation。

---

## 2. 它做什么、不做什么

### 做什么

给定一位目标学者，系统会：

1. 用姓名 / 机构 / ORCID / 别名检索并消歧学者身份；
2. 从作者作品中按引用数、年份、版本去重选出代表作；
3. 检索“谁引用了这些代表作”，而不是代表作自己引用了谁；
4. 对引用文献做 triage，优先处理有影响力、有引用语境、有摘要的候选；
5. 尝试获取引用文献全文，定位具体引用句、页码、章节和字符偏移；
6. 记录证据账本，区分全文核验、摘要核验、仅元数据；
7. 生成带 `[E####]` 引用的中文报告；
8. 最终化生成 `evidence.csv` / `manifest.json`，并用校验器检查轨迹和报告结构。

### 不做什么

- 不把目标论文文末的 references 当成“被引”；
- 不为了突出影响力而把背景引用包装成正面评价；
- 不保证每条结论都语义正确；Writer 只保证引用结构、E 编号和状态矩阵，语义支持性仍需人工抽查；
- 不在当前阶段提供 Web UI；
- 不训练或微调模型，只编排 LLM + 学术 API + 本地缓存。

---

## 3. 目录结构

```text
src/
  __main__.py              # run / verify / disambiguate / cancel CLI
  config.py                # 配置加载与环境变量覆盖
  verify.py                # 轨迹校验器
  mcp_server.py            # stdio MCP server 入口
  core/
    orchestrator.py        # 状态机、阶段调度、暂停/恢复/失败/取消
    phases.py              # 9 个默认阶段 handler、最终化、CSV/manifest
    llm.py                 # OpenAI-compatible AsyncOpenAI 客户端
    conversation.py        # 消息拼接、合法性校验、reasoning 回放
    tool_loop.py           # LLM <-> MCP 工具循环、轨迹、预算
    session.py             # 会话目录、原子写、事件日志、blob 引用
    budget.py              # 预算计数器
    models.py              # 请求、状态、阶段、候选、证据枚举
    errors.py              # 冻结错误码与异常
  utils/
    mcp_client.py          # stdio MCP 客户端
    __init__.py            # 时间、hash、JSON、脱敏、截断
  mcp_tools/
    registry.py            # 15 个 MCP 工具注册
    services.py            # provider + 五个 service 装配
    contracts.py           # ProviderBundle / 五个 Service Protocol
    schemas.py             # 15 个工具的严格输入模型
    envelope.py            # {ok,data,meta} / {ok:false,error,meta}
    paths.py               # session 路径、原子写、大小限制
    ids.py                 # DOI / arXiv / S2 / OpenAlex 规范化
    cache.py               # SQLite 缓存、TTL、api_calls、negative_cache
    http.py                # HTTP、SSRF 防护、大小/超时/重定向
    ratelimit.py           # 令牌桶、退避、熔断
    runtime.py             # 环境配置、provider 限流、session 锁
    providers/             # semantic_scholar / openalex / arxiv / bundle
    search/                # scholars / works / papers / citations / fulltext
    parsers.py             # PyMuPDF / pdftotext / GROBID / s2_native
    evidence.py            # 证据账本与强校验
    report.py              # write/read/edit report
    report_rules.py        # 报告章节解析与证据状态矩阵
test/
  fixtures/                # mock HTTP、tiny PDF、S2 fulltext
  test_*.py                # 282 个 pytest 用例
docs/
  homework.md              # 作业要求
  implementation.md        # 实现说明
  mcp-contracts.md         # MCP 契约
  current-flow.md          # 当前流程快照
  next-round-tasks.md      # 下一轮修复任务清单
  refs-and-academic-apis.md # 参考代码与学术 API 说明
  history_docs/
    handover.md            # 历史交接文档
    initialPlan.md         # 早期设计
    openalex-grobid-plan.md # 历史目标方案
config.example.json
config.local.json          # gitignored，运行时优先读取
request.example.json       # 真实运行使用的输入样例
requirements.txt
```

---

## 4. Pipeline

### 4.1 状态机

```text
CREATED
  → RESOLVING_SCHOLAR
  → NEEDS_DISAMBIGUATION（暂停，等待人工选择）
  → SELECTING_WORKS
  → COLLECTING_CITATIONS
  → ENRICHING_IMPACT
  → TRIAGING_CITATIONS
  → FETCHING_FULLTEXT
  → RECORDING_EVIDENCE
  → WRITING_REPORT
  → FINALIZING
  → COMPLETED
```

任一阶段可转：

```text
FAILED / CANCELLED / BUDGET_EXHAUSTED
```

### 4.2 阶段行为

| 阶段 | 实现方式 | 主要产物 |
|---|---|---|
| `RESOLVING_SCHOLAR` | LLM + `search_scholars` / `get_scholar`；只有 `high` confidence 可自动选中 | `status.selected_scholar`、候选列表 |
| `NEEDS_DISAMBIGUATION` | 暂停，等待 `disambiguate` 或人工选择 | `status.candidates` |
| `SELECTING_WORKS` | 分页拉取 `list_author_works`（≤5 页 / 500 篇；第 2 页起失败 warning 保留已扫描）；mega-author 截断回源补齐，角色仍未知则跳过；按方案 C 逐作者过滤（first 永远重要、纯通讯作者排除、其余算共同作者）后再按引用数排序、版本去重、取 `max_works`；过滤在截断前 | `citations.json` 的 `works` 骨架（含 `author_position` / `is_corresponding`） |
| `COLLECTING_CITATIONS` | 逐篇调用 `list_citations`；单篇失败 warning 继续 | `citations.json` |
| `ENRICHING_IMPACT` | triage 前对 `top_k*3`（至少 `top_k+20`）的候选池批量 `get_authors`，写 `importance`；`impact_pool` 为尝试数、`impact_enriched` 为成功数 | `candidates[].importance` |
| `TRIAGING_CITATIONS` | 确定性打分：S2 开启用 `s2_v1`，关闭用 OpenAlex profile（摘要、论文被引、百分位、年份）；作者/论文 impact 只做 tie-break，且只用重要作者 | `candidates[].triage_score` / `selected` |
| `FETCHING_FULLTEXT` | 展平所有 `selected` 后全局排序，按 citing paper_id 去重；`max_fulltexts` 是唯一论文尝试名额，失败/空 payload/无 paper_id 不重试不补位，失败清理旧成功字段 | `citations.json` 的全文 hash / parser / version |
| `RECORDING_EVIDENCE` | LLM tool loop：`search_within_paper` / `get_fulltext` / `record_evidence`；prompt 定义 7 个 relation；`author_assessment` 由候选 `importance` 确定性覆盖 | `evidence.json` |
| `WRITING_REPORT` | LLM tool loop：`write_report` / `read_report` / `edit_report`；写后必须通过报告矩阵 | `report.md` |
| `FINALIZING` | 复用 `report_rules.validate_report`，生成 CSV/manifest | `evidence.csv`、`manifest.json` |
| `COMPLETED` | 成功终态 | `status.json` |

### 4.3 数据流

```text
request.json
  → search_scholars / get_scholar
  → selected_scholar
  → list_author_works
  → list_citations
  → enrich impact（get_authors）
  → triage
  → get_fulltext / search_within_paper
  → record_evidence
  → evidence.json
  → write_report
  → report.md
  → validate_report
  → evidence.csv + manifest.json
```

### 4.4 全文来源链与解析链

来源链：

```text
local_pdf → openalex_pdf → arxiv_pdf → s2_full_document
```

解析链：

```text
PyMuPDF (pymupdf) → pdftotext → GROBID (可选)；S2 已解析文本用 s2_native
```

- 每个候选来源的下载 + 解析超时默认 60s；多个来源会累加。
- PDF 原文用 `pdf_sha256`，抽取文本用 `text_sha256`；quote 校验使用 `text_sha256`。
- HTML 下载页/占位页在解析前直接拒绝，不进入 fulltext 缓存。
- 显式版本不可用返回 `NOT_FOUND`；全部来源失败返回 `FULLTEXT_UNAVAILABLE`，`details.attempts` 记录逐项原因。

---

## 5. 输入与输出

### 5.1 `request.json`

```json
{
  "scholar": {
    "name": "目标学者姓名",
    "orcid": "0000-0000-0000-0000",
    "affiliation": "所属机构",
    "homepage": "https://...",
    "aliases": ["英文名", "曾用名"]
  },
  "scope": {
    "year_from": 2015,
    "year_to": 2026,
    "max_works": 2,
    "max_citations_per_work": 20,
    "max_fulltexts": 5,
    "triage_top_k": 10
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

- `name` 与 `orcid` 至少提供一个。
- 只有姓名时，系统必须返回候选并消歧，不能默认取第一条。
- 想避免暂停，最稳的是提供能精确命中的 `orcid`；本次真实运行就是通过 ORCID 达到 `high confidence`。
- 不知道 ORCID 时删掉该字段，只保留姓名和机构。
- 仓库中的 `request.example.json` 是本次真实运行使用的输入；复制为 `request.json` 后按需修改。

### 5.2 输出目录

```text
runs/<session_id>/
  request.json          # 受理时快照，只写一次
  status.json           # 当前状态，原子替换
  events.jsonl          # 主索引，seq 从 1 连续
  llm_logs/<seq>.json   # 每次 LLM 调用的完整请求/响应
  tool_logs/<seq>.json  # 每次 MCP 调用的完整响应
  citations.json        # 聚合的候选与覆盖统计
  evidence.json         # 证据账本
  evidence.csv          # 最终化生成的扁平证据表
  report.md             # Agent 报告
  manifest.json         # 最终化生成的覆盖统计与来源清单
```

`runs/`、`cache/`、`config.local.json` 默认被 gitignore。

---

## 6. 快速开始

### 6.1 环境

```bash
conda create -n nlp python=3.11
conda run -n nlp pip install -r requirements.txt
```

当前项目约定使用 conda 环境 `nlp`。不要未经许可安装新依赖。

### 6.2 配置

复制示例：

```bash
cp config.example.json config.local.json
```

填写：

```json
{
  "llm": {
    "base_url": "https://your-openai-compatible-endpoint/v1",
    "api_key_env": "YOUR_LLM_KEY_ENV",
    "model": "your-model"
  },
  "mcp": {
    "command": "",
    "args": ["-m", "src.mcp_server"]
  },
  "runs_dir": "runs",
  "cache_dir": "cache",
  "local_pdf_dir": "",
  "max_tool_result_chars": 20000,
  "max_agent_steps": 30
}
```

约束：

- API key 只从环境变量读取；配置里只写变量名，**不要把 key 写进 `config.local.json`**。
- `mcp.command` 为空时使用当前 Python 解释器。
- `local_pdf_dir` 只由服务端启动配置；Agent 不能传入任意本地路径。
- `max_agent_steps` 建议 30；代码默认仍是 12，`config.example.json` 与本地配置已设为 30。
- 当前真实运行还建议设置：

```bash
export OPENALEX_API_KEY='...'
export OPENALEX_MAILTO='...'       # 可选
# S2 不可用：不要设置 S2_API_KEY，系统按 OpenAlex-only 运行
```

### 6.3 运行

```bash
conda run --no-capture-output -n nlp python -m src -- run \
  --request request.json \
  --config config.local.json \
  --session-id ses_e2e002 \
  2>&1 | tee /tmp/opencode/e2e_run.log
```

说明：

- `--session-id` 必须匹配 `^ses_[A-Za-z0-9]+$`。
- 同一个 session id 不能重复创建；重跑前删掉旧目录或换 id。
- 如果只想调试到某个阶段，可加 `--stop-after TRIAGING_CITATIONS`。

### 6.4 消歧后继续运行

如果停在 `NEEDS_DISAMBIGUATION`：

```bash
conda run --no-capture-output -n nlp python - <<'PY'
import json
s = json.load(open("runs/ses_e2e002/status.json", encoding="utf-8"))
print(s["state"], s["phase"])
for c in s.get("candidates", []):
    print(c["author_id"], "|", c["name"], "|", c.get("orcid"), "|", c.get("affiliations"))
PY
```

选择候选：

```bash
conda run -n nlp python -m src -- disambiguate \
  --session ses_e2e002 \
  --config config.local.json \
  --author-id openalex:A...
```

**注意**：当前 CLI 的 `disambiguate` 只把状态切到 `SELECTING_WORKS`，不会自动继续执行。紧接着用下面的片段恢复：

```bash
conda run --no-capture-output -n nlp python - <<'PY'
import anyio, json
from src.config import load_config
from src.core.orchestrator import Orchestrator

sid = "ses_e2e002"
cfg = load_config("config.local.json")
status = anyio.run(Orchestrator(cfg).run, sid)
print(json.dumps(status.model_dump(mode="json"), ensure_ascii=False, indent=2))
PY
```

### 6.5 校验

```bash
conda run -n nlp python -m src -- verify --session runs/ses_e2e002
```

期望：

```json
{
  "ok": true,
  "errors": [],
  "warnings": []
}
```

---

## 7. 架构与关键接口

### 7.1 总体调用方向

```text
CLI (src/__main__.py)
  → Orchestrator
    → PhaseHandler
      → PhaseContext
        → ToolLoop
          → LLMClient
          → MCPClient (stdio)
            → src.mcp_server
              → registry.py
                → services.py
                  → ProviderBundle (S2 / OpenAlex / arXiv)
                    → runtime.http + runtime.cache + ratelimit
```

Evidence / Writer 只读写当前 session 文件；Search / Provider 只读写全局 cache，不写 `status.json` / `events.jsonl` / `citations.json`。

### 7.2 Orchestrator

```python
class Orchestrator:
    async def create(self, request: SessionRequest, session_id: str | None = None) -> SessionStore
    async def run(self, session_id: str | None = None, *, stop_after: Phase | None = None) -> SessionStatus
    async def disambiguate(self, session_id: str, author_id: str) -> SessionStatus
    async def cancel(self, session_id: str) -> SessionStatus
    def register(self, handler: PhaseHandler) -> None
```

新增阶段：实现 `PhaseHandler`，在 `_register_defaults()` 注册，或在测试中注册自定义 handler。

### 7.3 PhaseContext

提供：

```text
store / request / status / budget / llm / mcp / config /
selected_scholar / citations / state
```

常用方法：

- `set_phase(phase, message)`：改 phase + 写 state 事件 + 保存 status。
- `save_status()`：同步预算并写 status。
- `write_citations()`：写 `citations.json`。

### 7.4 ToolLoop

```python
result = await ToolLoop(
    llm=...,
    mcp=...,
    store=...,
    budget=...,
    config=...,
).run(
    system_prompt=...,
    user_prompt=...,
    allowed_tools={"search_scholars", ...},
    max_steps=30,
)
```

返回 `ToolLoopResult`：

```text
final_text / final_message / steps /
llm_seqs / tool_seqs / tool_results / conversation
```

非 LLM 阶段使用确定性调用：

```python
payload = await ToolLoop(...).call_tool_logged("list_author_works", args)
```

它和 LLM 调用一样写 `tool_logs`、`events` 和预算。

### 7.5 MCP 服务端与 15 个工具

```python
from src.mcp_server import build_server
server = build_server(runtime)
server.run("stdio")
```

| 命名空间 | 工具 | 作用 |
|---|---|---|
| search | `search_scholars` | 姓名/ORCID/机构检索学者候选 |
| search | `get_scholar` | 学者详情 |
| search | `get_authors` | 批量作者指标（最多 50 个 ID） |
| search | `list_author_works` | 目标作者作品列表 |
| search | `resolve_paper` | DOI/arXiv/标题解析 |
| search | `get_paper` | 论文元数据 |
| search | `list_citations` | **谁引用了目标论文** |
| search | `get_fulltext` | 全文摘录/来源链 |
| search | `search_within_paper` | 文内检索 |
| evidence | `record_evidence` | 记录引用边、quote、hash、关系 |
| evidence | `list_evidence` | 过滤证据 |
| evidence | `get_evidence` | 读取单条证据 |
| writer | `write_report` | 写报告并校验矩阵 |
| writer | `read_report` | 分页读报告 |
| writer | `edit_report` | 精确替换并校验 |

统一 envelope：

```json
{"ok": true, "data": {}, "meta": {}}
{"ok": false, "error": {"code": "...", "message": "...", "retryable": false}, "meta": {}}
```

业务错误返回 `ok:false`，不抛 MCP `isError`，保留冻结错误码。

### 7.6 服务与契约

- `src/mcp_tools/contracts.py`：`ProviderBundle` + 五个 Service Protocol。
- `src/mcp_tools/schemas.py`：15 个工具的严格 Pydantic 输入。
- `src/mcp_tools/services.py`：生产装配入口。
- `src/mcp_tools/evidence.py`：`EvidenceService(runtime, session_id=...)`。
- `src/mcp_tools/search/fulltext.py`：`FulltextService(runtime, providers)`。
- `src/mcp_tools/report.py`：`WriterServiceImpl(runtime)`。
- `src/mcp_tools/report_rules.py`：报告章节/证据矩阵，Writer 与 Finalizing 共用。

新增工具或改契约时，先改 `contracts.py` / `schemas.py`，再改 registry/service，避免签名漂移。

### 7.7 证据与报告规则

`record_evidence` 的合法组合：

| verification | relations | quote | source_sha256 |
|---|---|---|---|
| `fulltext` | 非 `unknown` | 必须非空，逐字来自全文 | `text_sha256` |
| `abstract` | 非 `unknown`，且不能是 fulltext-only 关系 | 必须非空，逐字来自摘要 | `abstract_sha256` |
| `metadata_only` | 只能是 `["unknown"]` | 必须为空 | `record_sha256` |

`needs_review`：

- `metadata_only` 必须 `needs_review=true`；
- `fulltext` / `abstract` 可按证据质量设置。

报告矩阵：

- 第 1–6 节必须存在；
- `[E####]` 必须存在于当前 session 的 `evidence.json`；
- `needs_review` / `metadata_only` / `unknown` 只允许出现在 `3.x.4`、第 5 节、第 6 节；
- 每个 `3.x` 代表作必须有证据；若 `3.x.1` 写 `returned=0`，可豁免。

---

## 8. 轨迹与校验

### 8.1 关键文件

```text
events.jsonl           # 主索引，seq 从 1 连续
status.json            # 当前状态，seq == 最后事件 seq
llm_logs/<seq>.json    # 完整 LLM 请求/响应
tool_logs/<seq>.json   # 完整 MCP 响应
```

### 8.2 必须保持的不变量

1. `events.jsonl` 的 `seq` 从 1 连续递增。
2. `status.seq` 等于最后一条事件 seq。
3. 每条 `llm_call` 有 `request_ref` / `response_ref`，指向可解析的 `llm_logs/<seq>.json`。
4. 每条 `tool_call` 有 `response_ref`，指向可解析的 `tool_logs/<seq>.json`。
5. `llm_logs` / `tool_logs` 递归扫描敏感 key；`max_tokens`、`*_tokens`、`token_count`、`tokenizer`、`user_agent`、`x_opencode_session` 是安全 key。
6. 每次 LLM 请求实际发送 `User-Agent: citeAgent/0.1.0` 和 `x-opencode-session: <session_id>`。
7. `Conversation` 的 tool-call 序列必须通过 `validate_messages`；`tool_call.type` 必须显式存在且等于 `"function"`。
8. reasoning 原文只放 `llm_logs`；`events.jsonl` 的 `reasoning.ref` 指向实际命中的字段。
9. 大工具响应返回模型时可截断，但完整响应必须在 `tool_logs/<seq>.json`。
10. `tool_call.mcp_request`、`mcp_request_sha256`、`tool_logs.request` 必须基于同一份脱敏 request。
11. `status.budget` 的计数与事件重算一致；`api_usage` 存在时也校验 S2/arXiv/OpenAlex 计数。
12. `max_agent_steps` 超限是 `INTERNAL` 失败，不是 `BUDGET_EXHAUSTED`。
13. 只有 `high` confidence 候选可自动选中；单候选 `medium` / `low` 也会 pause。
14. MCP 子进程必须拿到 `CITEAGENT_RUNS_DIR`、`CITEAGENT_CACHE_DIR`、`CITEAGENT_SESSION_ID`。
15. MCP server 只写 `cache/`、当前 session 的 `evidence.json` 和 `report.md`。
16. 报告 `[E####]`、3.x 覆盖和状态矩阵由 `report_rules.py` 统一执行；Writer 与 Finalizing 必须共用。
17. `api_usage` 必须覆盖失败的上游请求；缓存命中不产生 usage。

### 8.3 校验命令

```bash
conda run -n nlp python -m src -- verify --session runs/ses_xxx
```

有错误时返回码 1。校验器不判断引用语义；语义支持性仍需人工抽查。

---

## 9. 测试

```bash
conda run -n nlp python -m compileall -q src test
conda run -n nlp python -m pytest -q test
# 282 passed
```

测试覆盖：

| 文件 | 覆盖点 |
|---|---|
| `test_conversation.py` | tool-call 合法性、孤儿 tool、reasoning 回放/剥离 |
| `test_session.py` | 原子写、request 不可覆盖、seq 连续、blob ref、路径穿越 |
| `test_llm_headers.py` | User-Agent、session header、Authorization 不落日志 |
| `test_mcp_client.py` | stdio MCP、工具发现、schema 转换、大响应 |
| `test_tool_loop.py` | 多轮 tool loop、日志/事件、verify |
| `test_orchestrator.py` | 学者选择、暂停/恢复、verify |
| `test_verify.py` | 正常轨迹、篡改 seq、悬空 ref |
| `test_finalizing.py` | evidence.csv、manifest、矩阵拒绝 |
| `test_audit_fixes.py` | redact、reasoning ref、confidence 门控、预算、step limit |
| `test_mcp_envelope.py` | envelope、未知参数、错误码 |
| `test_mcp_ids.py` | DOI/arXiv/S2/OpenAlex 规范化、标题相似度 |
| `test_mcp_paths.py` | session 路径、路径穿越、大小限制 |
| `test_mcp_cache.py` | papers/aliases、TTL、引用边、全文索引 |
| `test_mcp_http.py` | JSON/bytes、404/429/5xx、重试、SSRF |
| `test_mcp_server_contract.py` | 真实 stdio 15 工具、schema、session env |
| `test_mcp_providers.py` | S2/OpenAlex/arXiv 归一化、缓存、错误映射 |
| `test_mcp_search_metadata.py` | 候选合并、作品去重、resolve_paper |
| `test_mcp_citations.py` | 方向、分页、去重、排序、OpenAlex 兜底 |
| `test_mcp_fulltext.py` | 版本选择、双 hash、PDF/S2 文本、HTML/占位页拒绝 |
| `test_fulltext_selection.py` | 全文全局排序、按 citing paper 去重、唯一尝试名额、失败不补位、coverage 同步 |
| `test_report_relations.py` | relation 与章节匹配 warning、冲突 relation error |
| `test_recording_prompt.py` | RECORDING_EVIDENCE prompt 的 7 个 relation 定义与约束 |
| `test_mcp_evidence.py` | 伪造 quote、metadata-only、冲突、source mismatch |
| `test_mcp_writer.py` | 报告矩阵、未知 E、3.x 覆盖、edit 回滚 |
| `test_mcp_e2e.py` | 真实 MCP server 的 evidence + writer |
| `test_mcp_full_flow.py` | 本地 mock HTTP 全流程 |

---

## 10. 已知限制与后续任务

### P0：作业硬要求

1. **高影响力引用者核验**
   - 现状：报告第 4 节只按来源类型观察；`author_assessment` 已由候选 `importance` 确定性回填，但仍只是 OpenAlex 指标代理。
   - 目标：对引用文献作者做 OpenAlex 作者检索，识别诺奖/图灵奖/院士/Fellow/领域知名团队，并在证据中记录核验依据。
   - 验收：至少 1–2 条“高影响力引用者 + 原文正面引用”证据，报告中能回查作者身份。

2. **证据 relation 与报告结论一致性**
   - 现状：`RECORDING_EVIDENCE` prompt 已定义 7 个 relation 并写入互斥约束；`report_rules` 会对 3.x.2 只引用 `background`/`data_reuse`、3.x.3 不含 `background`/`limitation`/`data_reuse` 给出 warning，对旧账本冲突 relation 给出 error。
   - 目标：统一 `relations` 字段与报告归类；不能既在证据表写 `background`，又在正文写“实质性正向”。
   - 验收：人工抽查 `[E####]` 与 `evidence.csv` 的 relation/status 一致（语义支持仍建议人工抽查）。

3. **人工语义抽查**
   - 抽查每条 `[E####]` 的 quote 是否真正支持 claim；
   - 检查 `needs_review` / `metadata_only` / `unknown` 是否只在 3.x.4/5/6；
   - 检查“作为基线”是否足以称为“实质性正向”，避免拔高。

### P1：前端与可观测性

4. **文件协议 / 轮询界面**
   - 读取 `runs/<session_id>/status.json`、`events.jsonl`、`report.md`、`evidence.csv`；
   - 展示阶段进度、预算、候选消歧、证据表、报告预览；
   - 不直接读 `cache/`，不写 session 文件；
   - 可选：SSE/WebSocket 推送 events。

5. **运行状态可视化**
   - 当前 `status.json` 只在阶段边界保存，工具循环中看起来“长时间不动”；
   - 可增加 heartbeat 或前端显示 events 最新 seq。

### P1：全文与数据可靠性

6. **全文获取**
   - arXiv PDF 60s 超时；可改为直接 arXiv PDF URL、增加重试、降低单源超时、并发抓取；
   - PMC/出版商 HTML 占位页已拒绝，但仍需更多真实来源冒烟；
   - S2 `/paper/{id}/full-document` 有 key 后补验；
   - 可引入 `negative_cache` 避免重复失败。

7. **S2 与 contexts/intents**
   - S2 不可用，系统按 OpenAlex-only 设计和测试；`contexts_available=false`；
   - 报告必须说明没有 S2 contexts/intents，引用关系来自摘要/全文判断。

### P2：CLI 与工程化

8. **`disambiguate` 恢复**
   - 当前 CLI 只切状态，不继续运行；
   - 建议增加 `run --session-id <id>`（不带 `--request`）恢复已有 session；
   - 或让 `disambiguate` 直接继续跑。

9. **覆盖与规模**
   - 当前真实样本只选 1 篇代表作、扫描 40/710 条被引；
   - 可扩到 2–3 篇代表作、更多被引、更多全文；
   - 在报告中公开筛选规则和覆盖统计。

10. **成本与时间**
    - 真实样本约 718s、344k tokens、16 次 LLM、39 次工具；
    - 可优化：减少重复 `get_fulltext`、合并工具调用、减小 prompt、缓存 triage 结果。

### P3：提交前

11. 保留一份真实 `runs/ses_*` 作为验收样本；
12. 确认 `config.local.json`、`runs/`、`cache/`、API key 文件未提交；
13. 确认 `docs/implementation.md` 顶部状态说明已指向最新 `README.md` / `handover.md`；
14. 跑最终全量测试与 `verify_session`。

---

## 11. 最近一次真实运行

```text
session:        ses_e2e002
目标:           ORCID 精确匹配的学者
代表作:         F5-TTS (ACL 2025)
总被引:         710
扫描/返回:       40 / 10
证据:           11 条（6 verified fulltext，5 metadata_only）
报告:           report.md 19 KB
耗时:           718s
LLM:            16 calls / 344,078 tokens
工具:           39 calls
最终:           completed / COMPLETED
校验:           verify ok: true
```

该次运行中：

- 第一次 `write_report` 被报告矩阵拒绝，因为把 `metadata_only / needs_review / unknown` 证据引用到了第 1、2.2、3.1.1 节；
- 模型重写后只引用已核验证据，第二次成功；
- 这说明报告矩阵在正常工作，但也说明提示词和证据选择仍有优化空间。

---

## 12. 文档索引

- `docs/homework.md`：作业要求与评分标准
- `docs/implementation.md`：实现说明
- `docs/mcp-contracts.md`：MCP 数据形状与语义
- `docs/current-flow.md`：当前流程快照与已知问题
- `docs/next-round-tasks.md`：下一轮修复任务清单
- `docs/refs-and-academic-apis.md`：参考代码与学术 API 说明
- `docs/history_docs/initialPlan.md`：早期设计与冻结契约（历史）
- `docs/history_docs/handover.md`：历史交接文档
- `docs/history_docs/openalex-grobid-plan.md`：历史目标方案（与当前实现有差异）
- `README.md`：本文件，面向新成员和复现者
