# citeAgent 交接文档

> 版本：0.2.0
> 日期：2026-12-05  
> 交接范围：Orchestrator、LLM 接入、MCP 服务端与客户端、Search/Evidence/Writer 服务、缓存/全文/证据/报告链路、轨迹、校验器与测试
> 配套文档：`docs/implementation.md`、`docs/mcp-contracts.md`、`docs/initialPlan.md`

---

## 1. 当前状态

### 已完成

- `src/core/orchestrator.py`：状态机、`create/run/stop_after/disambiguate/cancel`、暂停/恢复、失败处理；启动自有 MCP 时注入 runs/cache/local_pdf/session 环境变量。
- `src/core/llm.py`：OpenAI-compatible `AsyncOpenAI` 接入，`base_url` / model / headers 来自配置。
- `src/utils/mcp_client.py`：stdio MCP 客户端，支持 `env_overrides` / `cwd`，工具发现、schema 转换、调用与结果解析。
- `src/core/conversation.py` / `tool_loop.py` / `session.py` / `verify.py`：消息合法性、tool loop、轨迹、校验器保持可用。
- `src/core/phases.py`：8 个默认阶段 handler；`FINALIZING` 复用 `report_rules.validate_report`，生成 `evidence.csv` / `manifest.json`。
- `src/mcp_server.py`：单个 stdio MCP server，注册 Search / Evidence / Writer 共 14 个工具。
- `src/mcp_tools/`：统一 envelope、严格 Pydantic 输入、路径安全、SQLite 缓存、HTTP/限流/重试、S2/OpenAlex/arXiv provider、全文解析、证据账本、Writer 与报告矩阵。
- 真实学术数据适配：Semantic Scholar、OpenAlex、arXiv；本地 PDF + OpenAlex/arXiv/S2 全文来源链。
- `test/`：当前 **178 个 pytest 用例通过**；包含真实 stdio MCP server 契约、mock HTTP 全流程、证据/报告矩阵、路径安全、provider 归一化等。

### 已验证

```bash
conda run -n nlp python -m compileall -q src test
# EXIT=0

conda run -n nlp python -m pytest -q test
# 178 passed

conda run -n nlp python -m pytest -q test/test_mcp_full_flow.py
# 1 passed
```

额外验证：

- **真实 OpenAlex key 冒烟通过**：`get_paper`、`search_authors`、`get_author`、`list_author_works`、`list_citations`、`fulltext_sources`。
- **S2 匿名 `paper/{id}` 通过**；`citations` 在无 key 时可能 400/429，系统按设计回退 OpenAlex，`contexts_available=false`。
- **本地 mock HTTP 全流程通过**：真实 MCP server + provider + cache + 全文 + evidence + writer + Finalizing，生成 `evidence.csv` / `manifest.json`。

### 未完成 / 关键缺口

1. **真实 LLM 端到端未跑**。测试使用 fake LLM / fake HTTP；真实 provider 的 tool call、reasoning、429/超时仍需实测。
2. **S2 API key 尚未配置**。无 key 时被引语境缺失，报告只能拿到 OpenAlex 无语境兜底。
3. **真实 S2 + 真实 OpenAlex + 真实 LLM 的完整纵向切片尚未跑**；当前全流程由 mock HTTP 验证。
4. **真实全文下载/解析**只做了 mock 全流程，尚未对真实 OA PDF/arXiv PDF 做端到端冒烟。
5. **报告语义支持性**仍需人工抽查；Writer 只保证引用结构、E 编号和状态矩阵。
6. **前端文件协议/轮询界面**未实现。
7. **Git 状态**：`src/`、`test/`、`docs/` 已纳入版本控制；`runs/`、`cache/`、`config.local.json` 被忽略。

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

必须填写：

```json
{
  "llm": {
    "base_url": "https://.../v1",
    "api_key_env": "OPENAI_API_KEY",
    "model": "..."
  },
  "mcp": {
    "command": "",
    "args": ["-m", "src.mcp_server"]
  },
  "runs_dir": "runs",
  "cache_dir": "cache",
  "local_pdf_dir": ""
}
```

- API key 只从环境变量读取；配置里只写变量名，不要把 key 写入 `config.local.json`。
- `mcp.command` 为空时使用当前 Python 解释器。
- `local_pdf_dir` 只由服务端启动配置；Agent 不能传入任意本地路径。
- 当前 `config.local.json` 的 LLM `base_url` / `model` 已按实际 provider 填写；未配置时 `run` 会明确失败。

### 环境变量

```text
# LLM
OPENAI_API_KEY              # 或 llm.api_key_env 指定的变量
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

```bash
# 创建并运行
conda run -n nlp python -m src -- run \
  --request request.json \
  --config config.local.json \
  --stop-after TRIAGING_CITATIONS

# 恢复消歧
conda run -n nlp python -m src -- disambiguate \
  --session ses_xxx \
  --config config.local.json \
  --author-id openalex:A...

# 校验轨迹
conda run -n nlp python -m src -- verify --session runs/ses_xxx

# 取消
conda run -n nlp python -m src -- cancel --session ses_xxx --config config.local.json
```

`run --stop-after` 可用于分阶段调试，例如只跑到 `TRIAGING_CITATIONS`。

---

## 3. 下一步任务（按优先级）

P0–P5 实现已完成，以下只剩真实联调与验收。

### P0：真实 LLM + 真实 OpenAlex 端到端

1. 选定一位授课老师作为目标学者，准备 `request.json`。
2. 确认 `config.local.json` 的 LLM `base_url` / model 可用，`OPENALEX_API_KEY` 已设置。
3. 运行：

```bash
conda run -n nlp python -m src -- run \
  --request request.json \
  --config config.local.json
```

4. 若进入 `NEEDS_DISAMBIGUATION`，用 `status.json.candidates` 选择并恢复：

```bash
conda run -n nlp python -m src -- disambiguate \
  --session ses_xxx \
  --config config.local.json \
  --author-id openalex:A...
```

5. 检查：
   - `status.json` 最终 `state=completed`、`phase=COMPLETED`；
   - `report.md` 每条实质性结论有 `[E####]`；
   - `evidence.json` / `evidence.csv` / `manifest.json` 一致；
   - `verify_session` 返回 `ok: true`。

### P1：S2 key 与真实被引语境

- 申请并设置 `S2_API_KEY`。
- 重跑 `list_citations`，确认 `contexts_available=true`、`contexts` / `intents` 有值。
- 验证 S2 `/paper/{id}/full-document` 的真实返回；当前实现兼容纯文本和 JSON 包裹文本。
- 无 key 时可继续用 OpenAlex 兜底，但报告中必须说明 `contexts_available=false`。

### P2：真实全文下载/解析冒烟

- 选一篇 OpenAlex/arXiv OA 论文，真实调用 `get_fulltext`。
- 检查 `pdf_sha256`、`text_sha256`、`parser`、`parser_version`、locator。
- 确认 PyMuPDF 可用；否则回退 `pdftotext`；GROBID 可选。
- 每个候选来源的下载+解析超时默认 60s（多来源会累加）；DNS 解析有 5s 保护，不会再无限挂起。

### P3：报告质量人工检查

- 抽查 `[E####]` 是否语义支持对应 claim，而不只是 quote 子串存在。
- 检查 `needs_review` / `metadata_only` / `unknown` 是否只出现在 3.4/5/6。
- 检查 3.x 覆盖说明与 `returned=0` 是否与实际覆盖统计一致。
- 至少保留一次由中间证据触发的补查/换版本/停止决策（可从 `events.jsonl` 找）。

### P4：收尾与提交

- 更新 `docs/implementation.md`（已完成）与 `docs/handover.md`（本文件）。
- 确认 `requirements.txt` 包含 `pymupdf` / `pytest`。
- 确认 `config.local.json`、`/tmp/opencode/openalex.env`、`runs/`、`cache/` 未提交。
- 跑最终全量测试与 `verify_session`。
- 保留一份真实 `runs/ses_*` 或 mock 全流程测试作为验收样本。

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

### PhaseContext

提供 `store`、`request`、`status`、`budget`、`llm`、`mcp`、`config`、`selected_scholar`、`citations`、`state`。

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
)
```

返回 `ToolLoopResult`，含 `final_text`、`final_message`、`steps`、`llm_seqs`、`tool_seqs`、`tool_results`。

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
- Evidence 通过 `runtime.session_id` / `CITEAGENT_SESSION_ID` 解析当前 session；Writer 的 `session_id` 由工具参数传入，但服务端必须已绑定当前 session（缺少绑定时返回 `session_id_required`），且参数必须等于该 session，跨 session 的 `write_report` / `read_report` / `edit_report` 返回 `INVALID_ARGUMENT`。

### 服务契约

- `src/mcp_tools/contracts.py`：`ProviderBundle`、五个 service Protocol。
- `src/mcp_tools/schemas.py`：14 个工具的严格输入模型。
- `src/mcp_tools/evidence.py`：`EvidenceService(runtime, session_id=...)`。
- `src/mcp_tools/search/fulltext.py`：`FulltextService(runtime, providers)`。
- `src/mcp_tools/report.py`：`WriterServiceImpl(runtime)`。
- `src/mcp_tools/services.py`：生产装配入口。

新增工具或改契约时，先改 `contracts.py` / `schemas.py`，再改 registry/service，避免服务和工具签名漂移。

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
12. `max_agent_steps` 超限是 `INTERNAL` 失败，不是 `BUDGET_EXHAUSTED`。
13. 只有 `high` confidence 候选可自动选中；单候选 `medium`/`low` 也会 pause。
14. MCP 子进程必须拿到 `CITEAGENT_RUNS_DIR`、`CITEAGENT_CACHE_DIR`、`CITEAGENT_SESSION_ID`；否则 Evidence/Writer 找不到 session。
15. MCP server 只写 `cache/`、当前 session 的 `evidence.json` 和 `report.md`；不写 `status.json` / `events.jsonl` / `citations.json`。
16. 报告 `[E####]`、3.x 覆盖和状态矩阵由 `src/mcp_tools/report_rules.py` 统一执行；Writer 与 Finalizing 必须共用。
17. `api_usage` 必须覆盖失败的上游请求；缓存命中不产生 usage。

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
10. **`llm_logs` / `tool_logs` 与 `events` 的 seq 对齐**：新增调用时必须先写 log blob 再写事件；`verify.py` 现在要求 `request_ref` / `response_ref` 精确等于 `llm_logs/<seq>.json` 或 `tool_logs/<seq>.json`，不是仅可解析。
11. **脱敏规则不要分叉**：新增日志/校验逻辑统一调用 `utils.is_secret_key()`；不要另写包含 `token` 子串的正则，否则会误伤 `max_tokens`。
12. **MCP `meta` 用量**：Search MCP 应在 `meta.api_usage` 返回上游请求与费用；`meta.provider` 只是描述字段，不产生计费。为兼容外部 MCP，错误 envelope 的 `error.details.usage` 会作为回退；若两者都没有，API 预算计数保持 0，`status.budget` 与事件仍一致。
13. **初始化失败**：LLM/MCP 构造与 `start()` 失败必须落 `FAILED` 并写 error 事件；MCP `start()` 受 `MCPConfig.startup_timeout_s` 限制，初始化超时抛 `RequestTimeout`；自有 MCP 关闭，外部注入 MCP 不关闭。
14. **配置回退**：`load_config()` 负责 `config.local.json -> config.example.json -> defaults`；CLI 不再重复这套逻辑。
15. **S2 citations 字段限制**：`/paper/{id}/citations` 不接受 `citingPaper.tldr`，已移除；`tldr` 返回 null，不要假设有值。S2 4xx 现在抛非重试 `UpstreamError`，bundle 会回退 OpenAlex。
16. **OpenAlex select 字段**：`homepage_url` 不是合法 `select` 字段；作者作品过滤必须用 `authorships.author.id`，不能用 `author.id`。
17. **OpenAlex arXiv ID**：`ids.doi` 可能是 `10.48550/arXiv.*`，不能把含 "arxiv" 的 DOI 当 arXiv ID；`_extract_arxiv` 已优先显式 `arxiv` key / `arxiv.org/` URL。
18. **S2/OpenAlex 网络**：DNS 已加 5s 超时；HTTP 超时/429/5xx 按 provider 重试。S2 无 key 时 citations 可能失败，回退 OpenAlex 是预期行为。
19. **本地 mock 开关**：`CITEAGENT_ALLOW_LOOPBACK=1` 仅允许 loopback，默认关闭；`CITEAGENT_S2_BASE_URL` 等 base URL 覆盖仅用于测试/代理。
20. **全文 parser 命名**：PyMuPDF 不在时用 `pdftotext` 就写 `pdftotext`，不要伪装成 `pymupdf`；S2 已解析文本写 `s2_native`。
21. **`s2_full_document`**：当前 S2 provider 用 `openAccessPdf` 作为来源时标记为 `s2_full_document`；真实 `/full-document` 端点尚未单独联调，申请 key 后补验。
22. **API key 文件**：`/tmp/opencode/openalex.env` 只用于本机临时联调，chmod 600，不提交、不复制到 config。

---

## 7. 交叉验证清单

### 7.1 代码与测试

```text
[ ] conda run -n nlp python -m compileall -q src test
[ ] conda run -n nlp python -m pytest -q test
[ ] 确认 178 passed
[ ] conda run -n nlp python -m pytest -q test/test_mcp_full_flow.py
[ ] 确认 requirements.txt 含 pymupdf / pytest
[ ] 确认 src/、test/、docs/ 的改动范围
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
[ ] disambiguate 后进入 SELECTING_WORKS
[ ] list_author_works 只返回目标 author_id 的作品
[ ] list_citations 返回 citing papers，不是 references
[ ] 无 OA 全文的引用以 metadata_only + unknown 记录
[ ] 伪造 quote 被 record_evidence 拒绝
[ ] 报告中不存在的 [E9999] 被 write_report 拒绝
[ ] 最终化生成 evidence.csv 与 manifest.json
```

---

## 8. 提交前建议

1. `git add src test docs/implementation.md docs/handover.md docs/mcp-contracts.md config.example.json requirements.txt`
2. 确认 `config.local.json`、`/tmp/opencode/openalex.env`、`runs/`、`cache/` 未被提交。
3. 搜索是否有真实 API key：

```bash
grep -RInE "sk-[A-Za-z0-9]|api[_-]?key\s*[:=]\s*['\"]" src test docs config.example.json requirements.txt || true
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

P0–P5 已实现并集成：控制面、LLM 接入、MCP 客户端/服务端、Search/Evidence/Writer 服务、缓存、全文链、证据账本、报告矩阵、轨迹与校验均有测试覆盖；当前全量 **178 passed**，本地 mock HTTP 全流程和真实 OpenAlex key 冒烟已通过。

下一阶段不再需要补核心 MCP 功能，重点是：

1. 用真实 LLM + 真实 OpenAlex 跑一次端到端学者调研；
2. 申请 `S2_API_KEY` 后验证 citations contexts/intents 与 S2 full-document；
3. 对真实 OA PDF 做全文下载/解析冒烟；
4. 人工抽查报告证据语义；
5. 更新交接文档并提交。

建议新会话从 `docs/implementation.md`、`docs/mcp-contracts.md`、本文件第 3 节和 `test/test_mcp_full_flow.py` 开始，避免重新设计已完成的 MCP 契约。
