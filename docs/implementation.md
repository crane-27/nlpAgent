# citeAgent Orchestrator 与 LLM 接入说明

> 版本：0.1.0  
> 日期：2026-12-05  
> 对应代码：`src/`、`test/`  
> 说明文档用途：记录已实现内容、接口契约、轨迹格式与验证方法，供人工与后续 Agent 交叉核对。

---

## 1. 本次完成范围

本次完成的是纵向切片的“控制面”，不包含真正的学术数据 MCP 服务端：

- Orchestrator 会话生命周期：创建、运行、暂停/恢复、失败、取消、最终化。
- LLM 接入：OpenAI-compatible `AsyncOpenAI`，`base_url` / model / headers 从配置读取。
- MCP 接入：stdio 客户端、工具发现、JSON Schema → OpenAI function tools、工具调用。
- LLM ↔ MCP 工具循环：多轮 tool call、工具结果拼接、预算计数、事件落盘。
- 轨迹系统：`events.jsonl`、`status.json`、`llm_logs/`、`tool_logs/`。
- 校验器：`src/verify.py`，检查序号、引用、hash、请求头、消息合法性、reasoning 保留、脱敏和预算一致性。
- 默认阶段 handler：学者消歧、代表作筛选、被引收集、triage、全文获取、证据记录（通用）、报告写作（通用）、最终化。
- 测试：24 个 pytest 用例通过。

**不包含**：

- `src/mcp_server.py`，即 `search_*` / `evidence_*` / `writer_*` 的真实工具实现。
- 真实 Semantic Scholar / OpenAlex / arXiv / PDF 下载。
- 真实 LLM 端到端运行（测试使用本地 fake HTTP server 与 fake LLM/MCP）。
- 报告语义支持性校验。Writer MCP 或人工仍需判断引用是否真正支持结论。

---

## 2. 验证结果

在项目根目录、`nlp` conda 环境下执行：

```bash
conda run -n nlp python -m compileall -q src test
# EXIT=0

conda run -n nlp python -m pytest -q test
# 24 passed in 5.06s

conda run -n nlp python -m src -- verify --session /tmp/opencode/e2e_phases/runs/ses_e2e123
# {
#   "ok": true,
#   "errors": [],
#   "warnings": [],
#   "stats": {"events": 16, "llm_calls": 2, "tool_calls": 7, "llm_tokens": 30}
# }
```

说明：

- `pytest` 结果包含真实 stdio MCP echo server、LLM 请求头断言、tool loop 轨迹、orchestrator 暂停恢复、finalizing 等测试。
- `/tmp/opencode/e2e_phases/...` 是 fake MCP/fake LLM 的冒烟产物，不是真实学术数据运行结果。
- 当前 `src/`、`test/` 尚未 `git add`，`git status` 中显示为 untracked。

---

## 3. 目录与模块职责

```text
src/
  __init__.py           # __version__ = "0.1.0"
  __main__.py           # run / verify / disambiguate / cancel CLI
  config.py             # 配置加载与环境变量覆盖
  models.py             # 请求、状态、阶段、候选、证据枚举
  errors.py             # 冻结错误码与异常
  utils.py              # 时间、hash、JSON、脱敏、截断
  session.py            # 会话目录、原子写、事件日志、blob 引用
  budget.py             # 预算计数器
  llm.py                # AsyncOpenAI 封装、请求头、错误映射
  conversation.py       # chat messages 拼接/校验/reasoning 策略
  mcp_client.py         # stdio MCP 客户端与工具 schema 转换
  tool_loop.py          # LLM <-> MCP 多轮工具循环与轨迹
  orchestrator.py       # 状态机、阶段调度、暂停/恢复/失败
  phases.py             # 默认阶段 handlers、最终化、CSV/manifest
  verify.py             # 轨迹校验器与 CLI
test/
  conftest.py           # anyio asyncio backend
  helpers.py            # FakeLLM/FakeMCP/会话构造
  fixtures/echo_mcp_server.py
  test_*.py             # 24 个测试
```

---

## 4. 配置

`base_url`、model、headers、MCP 启动命令都在配置中，不在代码里硬编码。运行时默认读取项目根目录的 `config.local.json`；不存在时回退到 `config.example.json`。

示例：

```json
{
  "llm": {
    "base_url": "https://your-openai-compatible-endpoint/v1",
    "api_key_env": "OPENAI_API_KEY",
    "model": "your-model",
    "default_headers": {"User-Agent": "citeAgent/0.1.0"},
    "request_headers": {},
    "reasoning_replay": "tool_loop",
    "timeout_s": 120,
    "max_retries": 2,
    "temperature": 0.2,
    "max_completion_tokens": null
  },
  "mcp": {
    "command": "",
    "args": ["-m", "src.mcp_server"],
    "env": {},
    "cwd": null,
    "startup_timeout_s": 30,
    "call_timeout_s": 120
  },
  "runs_dir": "runs",
  "cache_dir": "cache",
  "max_tool_result_chars": 20000,
  "max_agent_steps": 12
}
```

约束：

- API key **只从环境变量读取**，配置里只放 `api_key_env`。
- `config.local.json` 被 `.gitignore` 忽略。
- `MCPConfig.command` 为空时，MCP 客户端用当前 Python 解释器（`sys.executable`）。
- 当前 `config.local.json` 的 `base_url` / `model` 仍为空，需要使用者填写。

环境变量覆盖（便于 CI/临时运行）：

```text
CITEAGENT_CONFIG
LLM_BASE_URL / OPENAI_BASE_URL
LLM_MODEL / OPENAI_MODEL
LLM_API_KEY_ENV
LLM_DEFAULT_HEADERS       # JSON object
LLM_REQUEST_HEADERS       # JSON object
LLM_REASONING_REPLAY
LLM_TIMEOUT_S
LLM_MAX_RETRIES
LLM_MAX_COMPLETION_TOKENS
MCP_COMMAND
MCP_ARGS                  # JSON array
MCP_CWD
RUNS_DIR
CACHE_DIR
```

---

## 5. LLM 请求身份与 reasoning

### 5.1 固定请求头

每次 `chat.completions.create()` 都强制发送：

```text
User-Agent: citeAgent/0.1.0
x-opencode-session: <session_id>
```

`x-opencode-session` 由 `LLMClient.bind_session()` 绑定，配置层不能覆盖；`User-Agent` 也由代码强制覆盖配置。

已验证：OpenAI SDK 的 `default_headers` 中设置 `User-Agent` 会覆盖 SDK 默认值；`extra_headers` 的 session 头会实际到达服务端。

注意：OpenAI SDK 仍会附带 `x-stainless-*` 指纹头。当前实现没有移除它们；如果要求完全隐藏 SDK 指纹，需要自定义 `http_client` 或传输层过滤。

### 5.2 reasoning 轨迹

模型返回的 `reasoning_content` / `reasoning` 原文写入 `llm_logs/<seq>.json` 的完整 response 中，同时在 `events.jsonl` 的 `llm_call` 事件里记录：

```json
"reasoning": {
  "present": true,
  "chars": 123,
  "ref": "llm_logs/7.json#/response/choices/0/message/reasoning_content"
}
```

`wire_messages` 的回放策略：

- `tool_loop`（默认）：当前工具调用轮次保留 reasoning；出现新的 user turn 后，旧 assistant reasoning 不再回传。
- `always`：所有 assistant 消息都回传 reasoning。
- `never`：请求中完全不回传 reasoning，但原始 trajectory 仍保留。

若 provider 因 `reasoning_content` 返回 400，`ToolLoop` 会自动用 `never` 重试一次，并写 `REASONING_REPLAY_FALLBACK` warning 事件；原始 reasoning 不丢失。

> 与 `initialPlan.md` 8.4“事件流不记录模型隐藏思维链”的张力：当前实现只把 reasoning 原文放在 `llm_logs` 附件，`events.jsonl` 只记录存在性、长度和指针；不把 reasoning 写入最终报告。若要求连附件也不保留原文，需要改为只存 hash/长度。

---

## 6. 消息拼接合法性

`src/conversation.py::validate_messages()` 在每次请求前强制检查：

1. `system` / `user` 消息 content 必须是字符串。
2. `assistant.tool_calls` 每项必须有非空 `id`、`type="function"`、`function.name`、字符串 `function.arguments`。
3. 同一 assistant 消息内不允许重复 `tool_call_id`。
4. 每个 assistant tool call 后面必须有且仅有一个对应 `role="tool"` 消息。
5. 不允许孤儿 tool 消息。
6. 不允许在 tool calls 未全部应答前插入新的 assistant/user/system 消息。
7. tool 消息 content 必须是字符串。
8. 工具失败也必须生成 tool 消息，内容为结构化错误，不能跳过。
9. 模型返回非法 JSON 参数时，向模型返回错误 tool 消息，不中断轨迹。

`Conversation` 同时保留 raw view 和 wire view：raw view 保留 reasoning 与未知 provider 扩展字段；wire view 只保留 OpenAI 协议允许的字段，并按 reasoning 策略决定是否带 reasoning。

---

## 7. MCP 接入

`src/mcp_client.py` 使用 MCP 2.x API：

- `mcp.client.stdio.stdio_client` + `mcp.ClientSession`。
- `session.list_tools()` → 每个 `Tool.input_schema` 直接转换为 OpenAI `function.parameters`。
- `session.call_tool(name, arguments)` 返回 `CallToolResult`，解析优先级：
  1. `structured_content`
  2. text content 拼接后 JSON parse
  3. 原始 text
- 工具错误（`is_error=true`）会转换为统一的 `{"ok": false, "error": {...}}`，仍作为 tool 消息返回给模型。

工具侧可取得原始 MCP 请求参数：

```python
ctx.request_context.params
# {"name": "echo_raw", "arguments": {"text": "hello"}}
```

已验证 echo server 返回的 `raw_params` 与客户端发送的 `arguments` 一致。客户端日志记录 `mcp_request = {"name", "arguments"}`；完整 JSON-RPC 包可由服务端 `ctx.request_context.request_id/method/params` 重组。MCP 库分配的 JSON-RPC id 不保证在客户端可见。

---

## 8. 轨迹文件

```text
runs/<session_id>/
  request.json          # 受理时快照，含 received_at，只写一次
  status.json           # 当前状态，原子替换
  events.jsonl          # 主索引，seq 从 1 连续
  llm_logs/<seq>.json   # 每次 LLM 调用的完整请求/响应
  tool_logs/<seq>.json  # 每次 MCP 调用的完整响应
  citations.json        # 聚合的候选与覆盖统计
  evidence.json         # 证据账本（由 Evidence MCP/阶段写入）
  evidence.csv          # 最终化生成
  report.md             # Agent 报告
  manifest.json         # 最终化生成
```

### 8.1 `events.jsonl`

每行一个 JSON，至少包含 `seq`、`ts`、`type`、`session_id`。主要类型：

- `state`：state/phase 变化。
- `llm_call`：`request_ref` / `response_ref` / usage / reasoning 指针。
- `tool_call`：`tool` / `mcp_request` / `mcp_request_sha256` / `ok` / `duration_ms` / `response_summary` / `response_ref`。
- `warning`：工具单次失败、reasoning fallback 等。
- `error`：会话失败。
- `evidence`、`report`、`budget`：后续接入。

示例：

```json
{"seq":3,"ts":"...","type":"llm_call","model":"...","usage":{"total_tokens":15},"tool_calls":["search_scholars"],"reasoning":{"present":false,"chars":0,"ref":null},"request_ref":"llm_logs/3.json","response_ref":"llm_logs/3.json","session_id":"ses_..."}
{"seq":4,"ts":"...","type":"tool_call","tool":"search_scholars","mcp_request":{"name":"search_scholars","arguments":{"name":"Ada"}},"mcp_request_sha256":"sha256:...","ok":true,"duration_ms":0,"response_summary":{"ok":true,"candidates":1},"response_ref":"tool_logs/4.json","session_id":"ses_..."}
```

> 当前实现对所有工具调用都写 `tool_logs`，比计划中的“仅大响应”更严格，便于交叉验证。

### 8.2 `llm_logs/<seq>.json`

包含：

```json
{
  "session_id": "ses_...",
  "model": "...",
  "headers": {"user-agent": "citeAgent/0.1.0", "x-opencode-session": "ses_..."},
  "request": {"messages": [...], "tools": [...], "tool_choice": "auto", "reasoning_mode": "tool_loop"},
  "response": {"choices": [{"message": {"role": "assistant", "content": "...", "reasoning_content": "..."}}], "usage": {}},
  "duration_ms": 123
}
```

`headers` 只记录安全头，绝不记录 `authorization`。

### 8.3 `tool_logs/<seq>.json`

包含：

```json
{
  "session_id": "ses_...",
  "request": {"name": "...", "arguments": {...}},
  "mcp_response": {"content": [...], "isError": false},
  "payload": {...},
  "is_error": false,
  "duration_ms": 0
}
```

失败时改为 `error` 字段。

### 8.4 `status.json`

在 `initialPlan.md` 的 status schema 基础上增加可选字段：

```json
"selected_scholar": {
  "author_id": "...",
  "name": "...",
  "...": "..."
}
```

用途：`NEEDS_DISAMBIGUATION` 暂停后恢复时保存已选学者。其他字段保持计划约定；`status.seq` 始终等于最后一条事件 seq。

---

## 9. Orchestrator 状态机

```text
CREATED
  → RESOLVING_SCHOLAR
  → NEEDS_DISAMBIGUATION（暂停）
  → SELECTING_WORKS
  → COLLECTING_CITATIONS
  → TRIAGING_CITATIONS
  → FETCHING_FULLTEXT
  → RECORDING_EVIDENCE
  → WRITING_REPORT
  → FINALIZING
  → COMPLETED
```

任一阶段可转 `FAILED` / `CANCELLED` / `BUDGET_EXHAUSTED`。

### 9.1 默认阶段行为

| 阶段 | 实现方式 |
|---|---|
| `RESOLVING_SCHOLAR` | LLM + `search_scholars` / `get_scholar`；解析最终 JSON，支持确定性 fallback |
| `SELECTING_WORKS` | 确定性调用 `list_author_works`，按引用数排序、去重、取 `max_works` |
| `COLLECTING_CITATIONS` | 逐篇调用 `list_citations`，写 `citations.json`，单篇失败 warning 继续 |
| `TRIAGING_CITATIONS` | 确定性打分：influential、intents、contexts、abstract/tldr、年份 |
| `FETCHING_FULLTEXT` | 逐篇调用 `get_fulltext`，受 `max_fulltexts` 限制，记录 hash/version/parser |
| `RECORDING_EVIDENCE` | 通用 LLM tool loop，工具：`search_within_paper` / `get_fulltext` / `record_evidence` / `list_evidence` / `get_evidence` |
| `WRITING_REPORT` | 通用 LLM tool loop，工具：`write_report` / `read_report` / `edit_report` |
| `FINALIZING` | 校验 `report.md` 与 `[E####]`，生成 `evidence.csv`、`manifest.json`，更新 coverage |

`RECORDING_EVIDENCE` 与 `WRITING_REPORT` 是首版通用实现，尚未做领域特定的多轮反思/重查策略；后续可替换为更细的 handler。

### 9.2 暂停/恢复

- 候选不唯一或置信度不足时，`ResolvingScholarPhase` 返回 `PhaseOutcome.pause(candidates)`。
- Orchestrator 设置 `state=paused`、`phase=NEEDS_DISAMBIGUATION`、`status.candidates=[...]`，追加 state 事件并停止。
- 调用：

```bash
conda run -n nlp python -m src -- disambiguate --session ses_xxx --config config.local.json --author-id openalex:A...
```

恢复后 `state=running`、`phase=SELECTING_WORKS`、`selected_scholar` 写入 status，`candidates=[]`。

### 9.3 预算

`BudgetTracker` 覆盖：

- `max_wall_minutes`
- `max_llm_calls`
- `max_llm_tokens`
- `max_tool_calls`
- `max_triage_llm_calls`
- `max_s2_requests`
- `max_arxiv_requests`
- `max_openalex_usd`

超限时抛 `BudgetExhausted`，Orchestrator 将 phase 置为 `BUDGET_EXHAUSTED`、state 置为 `failed`，并写 error 事件。`status.budget` 在每次 `save_status()` 时按事件重算，保证与 `events.jsonl` 一致。

---

## 10. 校验器

`src/verify.py::verify_session(path)` 检查：

1. `request.json`、`status.json`、`events.jsonl`、`tool_logs/`、`llm_logs/` 存在。
2. events 每行合法 JSON，`seq` 从 1 连续，`ts` 可解析。
3. status 能被 `SessionStatus` 校验，`status.seq == 最后事件 seq`，session_id 匹配。
4. `llm_call`：
   - `request_ref` / `response_ref` 可解析；
   - headers 包含 `user-agent: citeAgent/0.1.0` 和正确 `x-opencode-session`；
   - `request.messages` 通过 `validate_messages`；
   - event 的 reasoning 存在性/长度与 response 一致；
   - 不出现 `authorization` / `api_key` 等敏感 key。
5. `tool_call`：
   - `response_ref` 可解析；
   - `mcp_request.name == event.tool`；
   - `mcp_request_sha256` 与日志 request 一致；
   - `response_summary` 存在。
6. `status.budget` 的 `llm_calls` / `tool_calls` / `llm_tokens` 与事件重算一致。

CLI：

```bash
conda run -n nlp python -m src -- verify --session runs/ses_xxx
conda run -n nlp python -m src.verify --session runs/ses_xxx
```

有错误时返回码 1。

校验器**不**做：

- 引用语义是否支持 claim；
- 报告章节与证据状态的完整矩阵校验（应由 Writer MCP 执行）；
- 报告是否存在 `needs_review` 出现在 3.2 等违规（当前仅检查 E 编号存在性与各阶段结构）。

---

## 11. 测试覆盖

| 测试文件 | 覆盖点 |
|---|---|
| `test_conversation.py` | tool-call 合法性、孤儿 tool、重复 id、reasoning 回放/剥离 |
| `test_session.py` | 原子写、request 不可覆盖、seq 连续、blob ref、路径穿越 |
| `test_llm_headers.py` | `citeAgent/0.1.0` UA、`x-opencode-session`、reasoning 保留、Authorization 不落日志 |
| `test_mcp_client.py` | stdio MCP、工具发现、OpenAI schema、raw params 往返、大响应、工具错误 |
| `test_tool_loop.py` | 两轮 tool loop、llm_logs/tool_logs/events、verify 通过 |
| `test_orchestrator.py` | 学者选择、暂停/恢复、verify 通过 |
| `test_verify.py` | 正常轨迹、篡改 seq、悬空 ref |
| `test_finalizing.py` | evidence.csv、manifest、缺失 E 编号拒绝 |

---

## 12. 已知限制与后续

1. **缺少真实 MCP 服务端**：`src/mcp_server.py` 未实现，真实 `run` 会在启动 MCP 或工具调用时失败。下一步优先级最高。
2. **真实 LLM 未验证**：测试使用 fake HTTP server；真实 provider 的 reasoning 兼容性、429、超时、tool call 格式仍需实测。
3. **`x-stainless-*` 未移除**：只替换了 `User-Agent`；如需完全自定义指纹，需要自定义 HTTP transport。
4. **通用阶段**：`RECORDING_EVIDENCE` / `WRITING_REPORT` 是首版通用 loop，缺少“证据不足时补查/换版本”的领域策略。
5. **最终化校验范围**：只校验 E 编号存在与报告非空；未实现完整报告引用矩阵。
6. **未提交 Git**：当前 `src/`、`test/`、两个文档均为 untracked；`.gitignore` 已有外部改动，不是本次任务修改。

---

## 13. 交叉验证快速清单

```text
[ ] git status 确认改动范围
[ ] config.local.json 已填 base_url/model，API key 环境变量存在
[ ] conda run -n nlp python -m compileall -q src test
[ ] conda run -n nlp python -m pytest -q test
[ ] 选一个 runs/ses_xxx，运行 python -m src -- verify --session ...
[ ] 打开 llm_logs/<seq>.json，确认 headers 无 Authorization
[ ] 打开 events.jsonl，确认 seq 连续、tool_call 有 response_ref
[ ] 打开 status.json，确认 seq == 最后事件 seq
[ ] 检查 tool_logs/<seq>.json 中的 request 与事件 mcp_request 一致
[ ] 检查 llm_logs 中 reasoning_content 是否保留（如 provider 返回）
```
