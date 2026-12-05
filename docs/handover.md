# citeAgent 交接文档

> 版本：0.3.0
> 日期：2026-12-05
> 交接范围：Orchestrator、LLM 接入、MCP 服务端与客户端、Search/Evidence/Writer 服务、缓存/全文/证据/报告链路、真实端到端运行、轨迹、校验器与测试
> 配套文档：`README.md`、`docs/implementation.md`、`docs/mcp-contracts.md`、`docs/initialPlan.md`

---

## 0. 本次更新（2026-12-05）

### 真实端到端已跑通

```text
session:        ses_e2e002
目标学者:        ORCID 精确匹配（high confidence）
代表作:         F5-TTS (ACL 2025)
总被引:         710
扫描/返回:       40 / 10
证据:           11 条（6 verified fulltext，5 metadata_only）
报告:           report.md 约 19 KB
耗时:           718s
LLM:            16 calls / 344,078 tokens
工具:           39 calls
最终状态:       completed / COMPLETED
校验:           verify ok: true
```

该轮说明控制面、MCP、Search、Fulltext、Evidence、Writer、Finalizing 和 verify 已经能串成完整真实链路。

### 本次修复

1. **HTML 下载页不再被当成 PDF 全文**
   - `src/mcp_tools/search/fulltext.py`
   - PDF 解析前先检查 HTML；`Preparing to download ...`、`HHS Vulnerability Disclosure` 等占位页直接判 `FULLTEXT_UNAVAILABLE`，不再写入 fulltext 缓存。
   - `MIN_FULLTEXT_CHARS` 从 20 提到 200。
2. **`record_evidence` 的 hash/quote 组合说明清楚**
   - `src/core/phases.py` 的 `_selected_candidate_summary` 增加 `record_sha256` / `abstract_sha256`。
   - `RECORDING_EVIDENCE` 系统提示明确三种 verification 的合法组合和“全文不可得时直接 metadata_only”的策略。
3. **`max_agent_steps` 12 → 30**
   - 仅改本地 `config.local.json`；该文件被 gitignore。
4. **测试**
   - 新增 HTML 假 PDF、占位页 PDF 两个回归用例。
   - 当前 **180 passed**。

### 仍未完成

1. 高影响力引用者核验（诺奖/图灵奖/院士/Fellow/知名团队）尚未真正实现，`author_assessment` 仍为空。
2. 证据 `relations` 与报告结论存在不一致：真实样本中已核验证据均为 `background`，但报告把其中 3 条解释为“实质性正向（作为基线被评测）”。
3. 前端文件协议 / 轮询界面未实现。
4. 全文获取可靠性不足：真实运行中 5/10 条引用只有 metadata，arXiv PDF 多次 60s 超时。
5. S2 API key 未配置；无 key 时 `contexts_available=false`。
6. `disambiguate` CLI 只切换状态，不会自动继续执行，需要额外调用 `Orchestrator.run(session_id)`。
7. 当前真实样本只选 1 篇代表作、扫描 40/710 条被引，覆盖仍需扩大。

---

## 1. 当前状态

### 已完成

- `src/core/orchestrator.py`：状态机、`create/run/stop_after/disambiguate/cancel`、暂停/恢复、失败处理；启动自有 MCP 时注入 runs/cache/local_pdf/session 环境变量。
- `src/core/llm.py`：OpenAI-compatible `AsyncOpenAI` 接入，`base_url` / model / headers 来自配置。
- `src/utils/mcp_client.py`：stdio MCP 客户端，支持 `env_overrides` / `cwd`，工具发现、schema 转换、调用与结果解析。
- `src/core/conversation.py` / `tool_loop.py` / `session.py` / `verify.py`：消息合法性、tool loop、轨迹、校验器保持可用。
- `src/core/phases.py`：默认阶段 handler；`FINALIZING` 复用 `report_rules.validate_report`，生成 `evidence.csv` / `manifest.json`。
- `src/mcp_server.py`：单个 stdio MCP server，注册 Search / Evidence / Writer 共 14 个工具。
- `src/mcp_tools/`：统一 envelope、严格 Pydantic 输入、路径安全、SQLite 缓存、HTTP/限流/重试、S2/OpenAlex/arXiv provider、全文解析、证据账本、Writer 与报告矩阵。
- 真实学术数据适配：Semantic Scholar、OpenAlex、arXiv；本地 PDF + OpenAlex/arXiv/S2 全文来源链。
- `test/`：当前 **180 个 pytest 用例通过**；包含真实 stdio MCP server 契约、mock HTTP 全流程、证据/报告矩阵、路径安全、provider 归一化、HTML/占位页拒绝等。

### 已验证

```bash
conda run -n nlp python -m compileall -q src test
# EXIT=0

conda run -n nlp python -m pytest -q test
# 180 passed

conda run -n nlp python -m pytest -q test/test_mcp_full_flow.py
# 1 passed

conda run -n nlp python -m src -- verify --session runs/ses_e2e002
# ok: true
```

额外验证：

- **真实 LLM + 真实 OpenAlex 端到端通过**：`runs/ses_e2e002`，见第 0 节。
- **真实 OpenAlex key 冒烟通过**：`get_paper`、`search_authors`、`get_author`、`list_author_works`、`list_citations`、`fulltext_sources`。
- **S2 匿名 `paper/{id}` 通过**；`citations` 在无 key 时可能 400/429，系统按设计回退 OpenAlex，`contexts_available=false`。
- **本地 mock HTTP 全流程通过**：真实 MCP server + provider + cache + 全文 + evidence + writer + Finalizing，生成 `evidence.csv` / `manifest.json`。
- **HTML 假全文回归通过**：PMC 的 `Preparing to download ...` 页面不再被当成 PDF 全文。

### 未完成 / 关键缺口

1. **高影响力引用者核验未实现**：报告第 4 节目前只按来源类型观察（IEEE 期刊、AAAI、Interspeech、arXiv 技术报告），没有核验作者是否为诺奖/图灵奖得主、院士、Fellow 或领域知名团队；`evidence.json` 的 `author_assessment` 全部为 `None`。
2. **证据语义与报告结论不一致**：`evidence.csv` 中 6 条已核验证据的 `relations` 全是 `background`，但报告 3.1.2 将 `E0002/E0003/E0005` 解释为“实质性正向（作为基线被评测）”。需要统一 relation 字段，或在报告中明确说明“检索标签 vs 正文归类”。
3. **报告语义支持性仍需人工抽查**：Writer 只保证引用结构、E 编号和状态矩阵；quote 是否真正支持 claim 仍需人工检查。
4. **前端未实现**：目前只有文件协议和 CLI，没有 HTTP 前端/轮询界面。
5. **全文获取可靠性不足**：真实运行中 5/10 条引用只有 metadata；arXiv PDF 多次 60s 超时；PMC/出版商占位页已拒绝，但更多真实来源仍需冒烟。
6. **S2 API key 尚未配置**：无 key 时被引语境缺失，报告只能拿到 OpenAlex 无语境兜底。
7. **`disambiguate` CLI 不会自动续跑**：`Orchestrator.disambiguate()` 只把 phase 切到 `SELECTING_WORKS`；CLI 命令结束后需要再调用 `Orchestrator.run(session_id)`。
8. **覆盖范围有限**：真实样本只选 1 篇代表作、扫描 40/710 条被引（5.6%）；需在报告中公开筛选规则和覆盖统计。
9. **Git 状态**：`src/`、`test/`、`docs/`、`README.md` 已纳入版本控制；`runs/`、`cache/`、`config.local.json` 被忽略。

---

## 2. 环境与配置

### 环境

- conda 环境：`nlp`（Python 3.11）
- 已安装：`openai 3.63.0`、`mcp 2.3.0`、`pydantic 2.14`、`pytest 9.2`、`anyio`、`pymupdf`
- 不安装新依赖；所有命令使用：

```bash
conda run -n nlp python ...
conda run -n nlp pytest ...
```

### 配置

运行时默认读取 `config.local.json`（gitignored）；不存在时回退 `config.example.json`。

示例：

```json
{
  "llm": {
    "base_url": "https://.../v1",
    "api_key_env": "YOUR_LLM_KEY_ENV",
    "model": "..."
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

- API key 只从环境变量读取；配置里只写变量名，不要把 key 写入 `config.local.json`。
- `mcp.command` 为空时使用当前 Python 解释器。
- `local_pdf_dir` 只由服务端启动配置；Agent 不能传入任意本地路径。
- 当前 `config.local.json` 的 LLM `base_url` / model 已按实际 provider 填写；`api_key_env` 当前为 `OPENCODE_API_KEY`。
- `max_agent_steps` 建议 30；`config.example.json` 已同步为 30，`config.local.json` 也应保持 30。

### 环境变量

```text
# LLM
OPENCODE_API_KEY / OPENAI_API_KEY   # 以 llm.api_key_env 为准
LLM_BASE_URL / LLM_MODEL
LLM_REASONING_REPLAY

# 学术 API
OPENALEX_API_KEY            # 已拿到，建议配置
OPENALEX_MAILTO             # 可选
S2_API_KEY                  # 待申请；无 key 时 OpenAlex 兜底

# Orchestrator -> MCP 子进程
CITEAGENT_RUNS_DIR
CITEAGENT_CACHE_DIR
CITEAGENT_LOCAL_PDF_DIR
CITEAGENT_SESSION_ID

# 测试/代理覆盖（默认官方地址）
CITEAGENT_S2_BASE_URL
CITEAGENT_OPENALEX_BASE_URL
CITEAGENT_ARXIV_API_URL
CITEAGENT_ALLOW_LOOPBACK    # 仅本地 mock，默认关闭

# 全文
CITEAGENT_HTTP_TIMEOUT_S
CITEAGENT_PDF_TIMEOUT_S     # 默认 60
CITEAGENT_MAX_PDF_MB        # 默认 50
```

### 运行

仓库中保留了本次真实运行使用的 `request.example.json`；复制为 `request.json` 后按需修改。

```bash
# 创建并运行
conda run --no-capture-output -n nlp python -m src -- run \
  --request request.json \
  --config config.local.json \
  --session-id ses_xxx

# 恢复消歧（只切状态，不会自动继续）
conda run -n nlp python -m src -- disambiguate \
  --session ses_xxx \
  --config config.local.json \
  --author-id openalex:A...

# 继续已存在的 session（当前 CLI 缺口；用 Python API）
conda run --no-capture-output -n nlp python - <<'PY'
import anyio, json
from src.config import load_config
from src.core.orchestrator import Orchestrator

sid = "ses_xxx"
cfg = load_config("config.local.json")
status = anyio.run(Orchestrator(cfg).run, sid)
print(json.dumps(status.model_dump(mode="json"), ensure_ascii=False, indent=2))
PY

# 校验轨迹
conda run -n nlp python -m src -- verify --session runs/ses_xxx

# 取消
conda run -n nlp python -m src -- cancel --session ses_xxx --config config.local.json
```

`run --stop-after` 可用于分阶段调试，例如只跑到 `TRIAGING_CITATIONS`；继续运行同样使用上面的 resume 片段。

---

## 3. 下一步任务（按优先级）

核心 MCP 功能和真实端到端已完成，以下是当前阶段的优先级。

### P0：作业硬要求

1. **高影响力引用者核验**
   - 对引用文献作者做 OpenAlex/S2 作者检索，识别诺奖/图灵奖/院士/Fellow/领域知名团队。
   - 在 `record_evidence.author_assessment` 中记录核验依据（作者 ID、机构、头衔、来源）。
   - 报告中至少给出 1–2 条“高影响力引用者 + 原文正面引用/采用”的可回查证据。
   - 注意：知名学者出现在共同作者名单中，不等于其个人显性评价。

2. **证据 relation 与报告结论一致性**
   - 统一 `evidence.json` / `evidence.csv` 的 `relations` 与报告归类。
   - 如果原文只是“作为基线参与评测”，应明确使用 `positive_evaluation` / `method_use` 等关系，或在报告中保持克制表述。
   - 不能让证据表写 `background`、正文却写“实质性正向”。
   - 人工抽查 `[E####]` 的 quote 是否真正支持 claim。

3. **报告语义抽查**
   - 检查 `needs_review` / `metadata_only` / `unknown` 是否只出现在 3.x.4/5/6。
   - 检查 3.x 覆盖说明与实际 `returned` / `scanned` 一致。
   - 检查“未发现”没有被写成“不存在”。

### P1：前端与可观测性

4. **文件协议 / 轮询界面**
   - 读取 `runs/<session_id>/status.json`、`events.jsonl`、`report.md`、`evidence.csv`。
   - 展示阶段进度、预算、候选消歧、证据表、报告预览。
   - 不直接读 `cache/`，不写 session 文件。
   - 可选：SSE/WebSocket 推送 events。

5. **状态刷新**
   - 当前 `status.json` 只在阶段边界保存，工具循环中可能长时间不更新。
   - 前端应同时展示 `events.jsonl` 最新 seq 和 heartbeat。

### P1：全文与数据可靠性

6. **全文获取**
   - arXiv PDF 目前 60s 超时；可改为直接 arXiv PDF URL、降低单源超时、增加重试、并发抓取。
   - PMC/出版商 HTML 占位页已拒绝；继续补真实来源冒烟。
   - 配置 `S2_API_KEY` 后验证 `/paper/{id}/full-document`。
   - 引入 `negative_cache`，避免重复失败。

7. **S2 contexts / intents**
   - 申请并设置 `S2_API_KEY`。
   - 重跑 `list_citations`，确认 `contexts_available=true`、`contexts` / `intents` 有值。
   - 无 key 时报告中必须说明 `contexts_available=false`。

### P2：CLI 与工程化

8. **`disambiguate` 恢复**
   - 增加 `run --session-id <id>` 不带 `--request` 的恢复模式；
   - 或让 `disambiguate` 成功后直接继续跑。

9. **覆盖与规模**
   - 从 1 篇代表作扩到 2–3 篇；
   - 提高 `max_citations_per_work` / `triage_top_k` / `max_fulltexts`；
   - 报告中公开筛选规则与覆盖统计。

10. **成本与时间**
    - 真实样本约 718s、344k tokens、16 次 LLM、39 次工具；
    - 可优化：减少重复 `get_fulltext`、合并工具调用、压缩 prompt、缓存 triage/evidence 中间结果。

### P3：提交前

11. 保留一份真实 `runs/ses_*` 作为验收样本；
12. 确认 `config.local.json`、`runs/`、`cache/`、API key 文件未提交；
13. 确认 `docs/implementation.md` 顶部状态说明已指向最新 `README.md` / `handover.md`；
14. 跑最终全量测试与 `verify_session`。

---

## 4. 关键接口与扩展点

### Orchestrator

```python
class Orchestrator:
    async def create(self, request: SessionRequest, session_id: str | None = None) -> SessionStore
    async def run(self, session_id: str | None = None, *, stop_after: Phase | None = None) -> SessionStatus
    async def disambiguate(self, session_id: str, author_id: str) -> SessionStatus
    async def cancel(self, session_id: str) -> SessionStatus
    def register(self, handler: PhaseHandler) -> None
```

新增阶段：实现 `PhaseHandler`，在 `_register_defaults()` 注册，或在测试中注册自定义 handler。

注意：`disambiguate()` 只修改 `status`，不会调用 `run()`；暂停恢复必须再调 `run(session_id)`。

### PhaseContext

提供：

```text
store / request / status / budget / llm / mcp / config /
selected_scholar / citations / state
```

常用方法：

- `set_phase(phase, message)`：改 phase + 写 state 事件 + 保存 status。
- `save_status()`：同步预算并写 status。
- `write_citations()`：写 `citations.json`。

### ToolLoop

```python
result = await ToolLoop(...).run(
    system_prompt=...,
    user_prompt=...,
    allowed_tools={"search_scholars", ...},
    max_steps=30,
)
```

返回 `ToolLoopResult`，含 `final_text`、`final_message`、`steps`、`llm_seqs`、`tool_seqs`、`tool_results`、`conversation`。

超过 `max_steps` 抛 `InternalError`，Orchestrator 落 `FAILED` / `INTERNAL`，不是 `BUDGET_EXHAUSTED`。

### 确定性工具调用

非 LLM 阶段用：

```python
payload = await ToolLoop(...).call_tool_logged("list_author_works", args)
```

它和 LLM 调用的工具一样写 `tool_logs`、`events`、预算计数。

### MCP 服务端

```python
from src.mcp_server import build_server
server = build_server(runtime)
server.run("stdio")
```

- `build_server(runtime)` 在 `src/mcp_tools/registry.py` 注册 14 个工具。
- `register_tools(server, runtime)` 内部调用 `services.build_services(runtime)`，装配：
  - `DefaultProviderBundle`
  - `ScholarServiceImpl`
  - `CitationServiceImpl`
  - `FulltextService`
  - `EvidenceService`
  - `WriterServiceImpl`
- 工具返回统一 envelope；业务错误用 `ok:false`，不要抛 MCP `isError`。
- Evidence 通过 `runtime.session_id` / `CITEAGENT_SESSION_ID` 解析当前 session；Writer 的 `session_id` 由工具参数传入，但服务端必须已绑定当前 session，且参数必须等于该 session。

### 服务契约

- `src/mcp_tools/contracts.py`：`ProviderBundle`、五个 service Protocol。
- `src/mcp_tools/schemas.py`：14 个工具的严格输入模型。
- `src/mcp_tools/evidence.py`：`EvidenceService(runtime, session_id=...)`。
- `src/mcp_tools/search/fulltext.py`：`FulltextService(runtime, providers)`。
- `src/mcp_tools/report.py`：`WriterServiceImpl(runtime)`。
- `src/mcp_tools/services.py`：生产装配入口。

新增工具或改契约时，先改 `contracts.py` / `schemas.py`，再改 registry/service，避免服务和工具签名漂移。

### 证据与报告规则

`record_evidence` 的合法组合：

| verification | relations | quote | source_sha256 |
|---|---|---|---|
| `fulltext` | 非 `unknown` | 非空，逐字来自全文 | `text_sha256` |
| `abstract` | 非 `unknown`，且不能是 fulltext-only 关系 | 非空，逐字来自摘要 | `abstract_sha256` |
| `metadata_only` | 只能是 `["unknown"]` | 必须为空 | `record_sha256` |

`needs_review`：`metadata_only` 必须为 true；`fulltext` / `abstract` 可按质量设置。

报告矩阵：

- 第 1–6 节必须存在；
- `[E####]` 必须存在于当前 session 的 `evidence.json`；
- `needs_review` / `metadata_only` / `unknown` 只允许出现在 `3.x.4`、第 5 节、第 6 节；
- 每个 `3.x` 代表作必须有证据；若 `3.x.1` 写 `returned=0`，可豁免。

---

## 5. 轨迹与验收细节

### 必须保持的不变量

1. `events.jsonl` 的 `seq` 从 1 连续递增。
2. `status.seq` 等于最后一条事件 seq。
3. 每条 `llm_call` 有 `request_ref` / `response_ref`，且指向可解析的 `llm_logs/<seq>.json`。
4. 每条 `tool_call` 有 `response_ref`，且指向可解析的 `tool_logs/<seq>.json`。
5. `llm_logs` / `tool_logs` 整个正文都递归扫描敏感 key；`max_tokens`、`*_tokens`、`token_count`、`tokenizer`、`user_agent`、`x_opencode_session` 是安全 key。
6. 每次 LLM 请求实际发送 `User-Agent: citeAgent/0.1.0` 和 `x-opencode-session: <session_id>`。
7. `Conversation` 的 tool-call 序列必须通过 `validate_messages`；`tool_call.type` 必须显式存在且等于 `"function"`。
8. reasoning 原文只放 `llm_logs`；`events.jsonl` 的 `reasoning.ref` 指向实际命中的 `reasoning_content` 或 `reasoning` 字段，并由校验器解析核对。
9. 大工具响应返回模型时可截断，但完整响应必须在 `tool_logs/<seq>.json`。
10. `tool_call.mcp_request`、`mcp_request_sha256`、`tool_logs.request` 必须基于同一份脱敏 request。
11. `status.budget` 的计数与事件重算一致；`api_usage` 存在时也校验 S2/arXiv/OpenAlex 计数。
12. `max_agent_steps` 超限是 `INTERNAL` 失败，不是 `BUDGET_EXHAUSTED`；当前本地配置为 30。
13. 只有 `high` confidence 候选可自动选中；单候选 `medium`/`low` 也会 pause。
14. MCP 子进程必须拿到 `CITEAGENT_RUNS_DIR`、`CITEAGENT_CACHE_DIR`、`CITEAGENT_SESSION_ID`；否则 Evidence/Writer 找不到 session。
15. MCP server 只写 `cache/`、当前 session 的 `evidence.json` 和 `report.md`；不写 `status.json` / `events.jsonl` / `citations.json`。
16. 报告 `[E####]`、3.x 覆盖和状态矩阵由 `src/mcp_tools/report_rules.py` 统一执行；Writer 与 Finalizing 必须共用。
17. `api_usage` 必须覆盖失败的上游请求；缓存命中不产生 usage。
18. `write_report` 被矩阵拒绝是正常校验行为；模型应根据 `details.issues` 修正后重写，而不是绕过校验。
19. HTML/占位页不能进入 fulltext 缓存；`MIN_FULLTEXT_CHARS=200` 是当前下限，不要为通过测试而调低。

### 校验命令

```bash
conda run -n nlp python -m src -- verify --session runs/ses_xxx
```

错误返回码 1。当前校验器不判断引用语义；报告章节矩阵由 `report_rules.py` 执行，不在 `verify.py` 重复。

---

## 6. 已知坑与注意事项

1. **RLock 不能回退**：`SessionStore` 的 `append_event_with_blob` 会重入 `append_event`，必须使用 `threading.RLock()`；改回 `Lock` 会自死锁。
2. **reasoning provider 差异**：不同 provider 对 `reasoning_content` 回传策略不同。默认 `tool_loop`；遇到 400 会自动 `never` 重试。真实联调时保留 `llm_logs` 原文用于排查。
3. **`x-stainless-*` 仍在**：只替换了 `User-Agent`，没有移除 OpenAI SDK 指纹头。若作业要求完全自定义请求身份，需要自定义 `http_client` 或在传输层删除。
4. **大响应**：`max_tool_result_chars` 默认 20000，超过时模型只看到 preview + `ref`；完整内容在 `tool_logs`。不要用 preview 做证据定位。
5. **路径安全**：所有 session 写入必须经过 `SessionStore`；不要直接拼 `runs/<id>/...` 写文件。
6. **事件不要写完整 report**：`write_report` / `edit_report` 只记录长度/hash，避免事件流过大。
7. **不要修改 `refs/`**：参考代码只读，不能 import 或软链接。
8. **API key 泄露**：配置只写 `api_key_env`；日志/事件不得出现 key。提交前检查 `git diff`。
9. **`status.selected_scholar` 是扩展字段**：原计划 status schema 没有它，但断点恢复需要；下游如需严格 schema，请同步更新文档。
10. **`llm_logs` / `tool_logs` 与 `events` 的 seq 对齐**：新增调用时必须先写 log blob 再写事件；`verify.py` 要求 `request_ref` / `response_ref` 精确等于 `llm_logs/<seq>.json` 或 `tool_logs/<seq>.json`，不是仅可解析。
11. **脱敏规则不要分叉**：新增日志/校验逻辑统一调用 `utils.is_secret_key()`；不要另写包含 `token` 子串的正则，否则会误伤 `max_tokens`。
12. **MCP `meta` 用量**：Search MCP 应在 `meta.api_usage` 返回上游请求与费用；`meta.provider` 只是描述字段，不产生计费。为兼容外部 MCP，错误 envelope 的 `error.details.usage` 会作为回退。
13. **初始化失败**：LLM/MCP 构造与 `start()` 失败必须落 `FAILED` 并写 error 事件；MCP `start()` 受 `MCPConfig.startup_timeout_s` 限制；自有 MCP 关闭，外部注入 MCP 不关闭。
14. **配置回退**：`load_config()` 负责 `config.local.json -> config.example.json -> defaults`；CLI 不再重复这套逻辑。
15. **S2 citations 字段限制**：`/paper/{id}/citations` 不接受 `citingPaper.tldr`，已移除；`tldr` 返回 null。S2 4xx 抛非重试 `UpstreamError`，bundle 会回退 OpenAlex。
16. **OpenAlex select 字段**：`homepage_url` 不是合法 `select` 字段；作者作品过滤必须用 `authorships.author.id`，不能用 `author.id`。
17. **OpenAlex arXiv ID**：`ids.doi` 可能是 `10.48550/arXiv.*`，不能把含 "arxiv" 的 DOI 当 arXiv ID；`_extract_arxiv` 已优先显式 `arxiv` key / `arxiv.org/` URL。
18. **S2/OpenAlex 网络**：DNS 已加 5s 超时；HTTP 超时/429/5xx 按 provider 重试。S2 无 key 时 citations 可能失败，回退 OpenAlex 是预期行为。
19. **本地 mock 开关**：`CITEAGENT_ALLOW_LOOPBACK=1` 仅允许 loopback，默认关闭；`CITEAGENT_S2_BASE_URL` 等 base URL 覆盖仅用于测试/代理。
20. **全文 parser 命名**：PyMuPDF 不在时用 `pdftotext` 就写 `pdftotext`，不要伪装成 `pymupdf`；S2 已解析文本写 `s2_native`。
21. **`s2_full_document`**：当前 S2 provider 用 `openAccessPdf` 作为来源时标记为 `s2_full_document`；真实 `/full-document` 端点尚未单独联调，申请 key 后补验。
22. **API key 文件**：`/tmp/opencode/openalex.env` 只用于本机临时联调，chmod 600，不提交、不复制到 config。
23. **HTML 假全文**：已修复。PDF 分支现在先检查 HTML；`Preparing to download ...`、`HHS Vulnerability Disclosure` 等页面会被拒绝。不要把 `MIN_FULLTEXT_CHARS` 调回 20。
24. **`record_evidence` hash 映射**：`metadata_only` 用 `record_sha256` 且 quote 必须为空；`abstract` 用 `abstract_sha256`；`fulltext` 用 `text_sha256`。候选摘要已经带上三个 hash，不要再让模型猜。
25. **`max_agent_steps`**：本地配置 30；超过仍会落 `INTERNAL`。当前没有“连续同类错误自动停止”机制，模型仍可能烧步数；后续可在 `ToolLoop` 增加重复错误检测。
26. **`disambiguate` 不续跑**：CLI 只切状态；必须再调用 `Orchestrator.run(session_id)`，或后续补 `run --session-id` 恢复模式。
27. **证据 relation 与报告一致性**：真实样本中 `evidence.csv` 的 6 条已核验证据都是 `background`，报告却把 3 条解释为“实质性正向”。这是当前最需要人工复核的语义问题。
28. **`status.json` 在工具循环中会滞后**：`status` 只在阶段边界保存；排查进度时以 `events.jsonl` 最新 seq 和 `evidence.json` 为准。
29. **`write_report` 第一次失败是正常现象**：矩阵会拒绝把 `metadata_only` / `unknown` 放进 1–4 节；模型应根据 `details.issues` 重写，不要放宽校验。
30. **`config.local.json` 是本地文件**：`max_agent_steps=30` 只对当前机器生效；换机器或重新 clone 后要重新设置。

---

## 7. 交叉验证清单

### 7.1 代码与测试

```text
[ ] conda run -n nlp python -m compileall -q src test
[ ] conda run -n nlp python -m pytest -q test
[ ] 确认 180 passed
[ ] conda run -n nlp python -m pytest -q test/test_mcp_full_flow.py
[ ] 确认 requirements.txt 含 openai / mcp / pymupdf / pytest
[ ] 确认 src/、test/、docs/、README.md 的改动范围
```

### 7.2 轨迹

```text
[ ] 打开任意 runs/ses_xxx/events.jsonl，检查 seq 连续
[ ] 打开 status.json，检查 seq == 最后事件 seq
[ ] 打开 llm_logs/<seq>.json，检查 headers 无 Authorization
[ ] 检查 request.messages 中 assistant tool_calls 与 tool 消息一一对应
[ ] 检查 reasoning_content（如 provider 返回）仍在 response 原文
[ ] 打开 tool_logs/<seq>.json，检查 request 与事件 mcp_request 一致
[ ] 检查 tool_call.api_usage 与 status.budget 的 S2/arXiv/OpenAlex 计数
[ ] 运行 python -m src -- verify --session ...
```

### 7.3 真实联调

```text
[ ] OpenAlex：search_authors / get_author / list_author_works / list_citations
[ ] S2：paper/{id}；有 key 后验证 citations contexts/intents
[ ] search_scholars 返回候选，不自动选第一条
[ ] 同名候选暂停到 NEEDS_DISAMBIGUATION
[ ] disambiguate 后进入 SELECTING_WORKS，并用 resume 片段继续
[ ] list_author_works 只返回目标 author_id 的作品
[ ] list_citations 返回 citing papers，不是 references
[ ] 无 OA 全文的引用以 metadata_only + unknown 记录
[ ] 伪造 quote 被 record_evidence 拒绝
[ ] HTML/占位页不被当成全文
[ ] 报告中不存在的 [E9999] 被 write_report 拒绝
[ ] 最终化生成 evidence.csv 与 manifest.json
```

### 7.4 作业质量

```text
[ ] 每条实质性结论的 [E####] 能回查 quote 与 locator
[ ] evidence.csv 的 relations / status 与报告归类一致
[ ] 至少 1–2 条高影响力引用者核验证据
[ ] 引用者身份核验依据（作者 ID、机构、头衔、来源）已记录
[ ] needs_review / metadata_only / unknown 只出现在 3.x.4/5/6
[ ] 覆盖统计（scanned / returned / fulltext / evidence）与报告一致
[ ] 至少保留一次由中间证据触发的补查/换版本/停止决策
```

---

## 8. 提交前建议

1. `git add src test docs README.md config.example.json requirements.txt`
2. 确认 `config.local.json`、`/tmp/opencode/openalex.env`、`runs/`、`cache/` 未被提交。
3. 搜索是否有真实 API key：

```bash
grep -RInE "sk-[A-Za-z0-9]|api[_-]?key\s*[:=]\s*['\"]" src test docs README.md config.example.json requirements.txt || true
```

4. 确认 `requirements.txt` 包含 `openai`、`mcp`、`pymupdf`、`pytest`。
5. 至少保留一份真实 `runs/ses_*` 或 `test/test_mcp_full_flow.py` 作为验收样本；若删除临时目录，请重新跑 mock 全流程。
6. 提交前跑：

```bash
conda run -n nlp python -m compileall -q src test
conda run -n nlp python -m pytest -q test
```

---

## 9. 交接结论

P0–P5 核心功能已实现并集成：控制面、LLM 接入、MCP 客户端/服务端、Search/Evidence/Writer 服务、缓存、全文链、证据账本、报告矩阵、轨迹与校验均有测试覆盖；当前全量 **180 passed**，真实 LLM + OpenAlex 端到端已完成一次（`runs/ses_e2e002`，`verify ok: true`）。

下一阶段不再需要补核心 MCP 功能，重点是：

1. **高影响力引用者核验**：补作者身份与头衔核验，避免报告只停留在“来源类型观察”；
2. **证据 relation 与报告一致性**：统一 `background` / `positive_evaluation` / `method_use` 的语义；
3. **前端文件协议/轮询界面**：展示 status / events / report / evidence；
4. **全文可靠性**：arXiv/PMC 下载、S2 full-document、超时与重试；
5. **CLI 恢复模式**：让 `disambiguate` 后可以直接继续；
6. **覆盖与成本**：2–3 篇代表作、更多被引、更少重复工具调用。

建议新会话从 `README.md`、本文件第 3 节和 `test/test_mcp_full_flow.py` 开始，避免重新设计已完成的 MCP 契约。
