# citeAgent Orchestrator 与 LLM 接入说明

> **状态说明（2026-12-12）**：本文档记录核心架构与 0.3.0 基线实现；**v0.4.0 的全部新增能力（17 个 MCP 工具、头衔核验、开源生态分析、HTML/PDF 导出、7 类意图评测与 303 passed 测试）** 请查阅 `docs/phase-a-and-bonus-upgrades.md` 与 `README.md`。
> 基线版本：0.3.0（当前代码已演进至 0.4.0）
> 日期：2026-12-08
> 对应代码：`src/`、`test/`、`src/mcp_tools/`
> 配套契约：`docs/mcp-contracts.md`、`docs/history_docs/initialPlan.md`
> 说明文档用途：记录已实现内容、接口契约、轨迹格式与验证方法，供人工与后续 Agent 交叉核对。

---

## 1. 本次完成范围

本次完成“控制面 + MCP 服务端 + 学术数据适配 + 证据/报告链路”，P0–P5 已集成；本地 mock HTTP 全流程与真实端到端均可跑通。

已完成：

- Orchestrator 会话生命周期：创建、运行、暂停/恢复、失败、取消、最终化。
- LLM 接入：OpenAI-compatible `AsyncOpenAI`，`base_url` / model / headers 从配置读取。
- MCP 接入：stdio 客户端、工具发现、JSON Schema → OpenAI function tools、工具调用。
- `src/mcp_server.py`：单个 stdio MCP server，暴露 Search / Evidence / Writer 三组共 15 个工具。
- Provider：Semantic Scholar、OpenAlex、arXiv 的 HTTP、字段归一化、缓存与 `api_usage` 统计。
- Search 服务：学者消歧、作者作品、论文解析、被引检索（S2 不可用时走 OpenAlex-only）。
- 全文链：local_pdf → openalex_pdf → arxiv_pdf → s2_full_document；PyMuPDF / pdftotext / GROBID / s2_native。
- 证据账本：引用边、quote 子串、source hash、关系/证据等级、去重、冲突、`needs_review`。
- Writer：`write_report` / `read_report` / `edit_report`，共享报告章节矩阵与 `evidence.csv` / `manifest.json` 最终化。
- 全局缓存：SQLite `cache/cache.db`，authors / papers / aliases / citation_edges / fulltexts / api_calls / negative_cache。
- 轨迹系统：`events.jsonl`、`status.json`、`llm_logs/`、`tool_logs/`。
- 校验器：`src/verify.py`，检查序号、引用、hash、请求头、消息合法性、reasoning 保留、脱敏和预算一致性。
- 测试：当前 282 个 pytest 用例通过。

**尚未完成 / 本轮不包含**：

- 真实 LLM 端到端已在 `runs/ses_e2e002` 跑通；极端限流、超时和不同 provider 的 reasoning 差异仍可能影响稳定性。
- S2 不可用，系统按 OpenAlex-only 设计和测试；`list_citations` 的 `contexts_available=false`，引用关系只能基于摘要/全文判断。
- 报告语义支持性校验：Writer 只保证引用结构、E 编号与状态矩阵；prompt/report_rules 已约束 relation，但 quote 是否真正支持 claim 仍需人工抽查。
- 前端文件协议 / 轮询界面未实现。

---

## 2. 验证结果

在项目根目录、`nlp` conda 环境下执行：

```bash
conda run -n nlp python -m compileall -q src test
# EXIT=0

conda run -n nlp python -m pytest -q test
# 282 passed

conda run -n nlp python -m pytest -q test/test_mcp_full_flow.py
# 1 passed
```

已完成的额外验证：

- **真实 OpenAlex key 冒烟**：`get_paper`、`search_authors`、`get_author`、`list_author_works`、`list_citations`、`fulltext_sources` 均成功。
  - ORCID 查询返回 `high / ORCID 精确匹配`。
  - `list_author_works` 能返回真实作品列表与 `total`。
  - `list_citations` 返回 citing papers，方向正确；S2 失败时 `contexts_available=false`。
- **S2 历史冒烟（已不再使用）**：`paper/{id}` 曾成功；`citations` 因匿名/字段限制可能 400/429。当前 S2 不可用，系统按 OpenAlex-only 运行。
- **本地 mock HTTP 全流程**：真实 `src.mcp_server` + provider + cache + 全文 + evidence + writer + Finalizing，生成 `evidence.csv` / `manifest.json`；仅上游数据是 mock。
- **真实 LLM + OpenAlex 端到端**：`runs/ses_e2e002` 最终 `completed / COMPLETED`，`verify ok: true`；11 条证据、19 KB 报告。

说明：

- `pytest` 结果包含真实 stdio MCP echo server、MCP server 契约、provider/服务单测、报告矩阵、路径安全、全流程 mock、HTML/占位页拒绝等测试。
- 历史控制面冒烟 `/tmp/opencode/e2e_phases/...` 不再作为当前验收样本；以 `test/test_mcp_full_flow.py`、真实 OpenAlex 冒烟和 `runs/ses_e2e002` 为准。
- 当前 `src/`、`test/`、`docs/`、`README.md` 均已纳入 git；运行产物 `runs/`、`cache/` 仍被忽略。

---

## 3. 目录与模块职责

```text
src/
  __init__.py           # __version__ = "0.1.0"
  __main__.py           # run / verify / disambiguate / cancel CLI
  config.py             # 配置加载与环境变量覆盖
  verify.py             # 轨迹校验器与 CLI
  mcp_server.py         # MCP stdio 入口：build_server() + run("stdio")
  core/
    __init__.py
    models.py           # 请求、状态、阶段、候选、证据枚举
    errors.py           # 冻结错误码与异常
    session.py          # 会话目录、原子写、事件日志、blob 引用
    budget.py           # 预算计数器
    llm.py              # AsyncOpenAI 封装、请求头、错误映射
    conversation.py     # chat messages 拼接/校验/reasoning 策略
    tool_loop.py        # LLM <-> MCP 多轮工具循环与轨迹
    orchestrator.py     # 状态机、阶段调度、暂停/恢复/失败
    phases.py           # 默认阶段 handlers、最终化、CSV/manifest
  utils/
    __init__.py         # 时间、hash、JSON、脱敏、截断
    mcp_client.py       # stdio MCP 客户端与工具 schema 转换
  mcp_tools/
    contracts.py        # ProviderBundle / 五个 Service 协议
    envelope.py         # {ok,data,meta} / {ok:false,error,meta}
    schemas.py          # 15 个工具的严格 Pydantic 输入
    paths.py            # session 路径、原子写、大小限制
    ids.py              # DOI/arXiv/S2/OpenAlex 规范化、稳定 hash
    cache.py            # SQLite 缓存、TTL、负缓存接口、api_calls
    http.py             # HTTP、SSRF 防护、大小/超时/重定向
    ratelimit.py        # 令牌桶、退避、熔断
    runtime.py          # 环境配置、provider 限流、session 锁
    providers/          # semantic_scholar / openalex / arxiv / bundle
    search/             # scholars / works / papers / citations / fulltext
    parsers.py          # PyMuPDF / pdftotext / GROBID / s2_native
    evidence.py         # 证据账本与强校验
    report.py           # write/read/edit report
    report_rules.py     # 报告章节解析与证据状态矩阵
    registry.py         # 15 个工具注册
    services.py         # provider + 五个 service 装配
test/
  conftest.py           # anyio asyncio backend
  helpers.py            # FakeLLM/FakeMCP/会话构造
  fixtures/
    echo_mcp_server.py
    academic_mock.py    # 本地 S2/OpenAlex/arXiv/PDF mock
    tiny_paper.pdf
    s2_fulltext.txt
  test_*.py             # 282 个测试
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
  "providers": {
    "s2": {"enabled": false},
    "openalex": {"enabled": true},
    "grobid": {"url": "", "context_extraction": true}
  },
  "impact": {
    "author_h_index": null,
    "author_cited_by_count": null,
    "paper_cited_by_count": null
  },
  "runs_dir": "runs",
  "cache_dir": "cache",
  "local_pdf_dir": "",
  "max_tool_result_chars": 20000,
  "max_agent_steps": 12
}
```

约束：

- API key **只从环境变量读取**，配置里只放 `api_key_env`；不要把 key 写入 `config.local.json`、代码或日志。
- `config.local.json` 被 `.gitignore` 忽略。
- `MCPConfig.command` 为空时，MCP 客户端用当前 Python 解释器（`sys.executable`）。
- `local_pdf_dir` 只由服务端启动配置；Agent 不能传入任意本地路径。
- 当前 `config.local.json` 的 LLM `base_url` / `model` 按实际 provider 填写；未配置时 `python -m src -- run` 会明确失败。
- `providers.s2.enabled=false` 或缺少 `S2_API_KEY` 时 S2 强制关闭；`impact.*` 三个阈值均可为 `null`，全部为 `null` 时只记录原始指标，不输出 `is_high_impact_proxy`。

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
CITEAGENT_RUNS_DIR        # Orchestrator 注入 MCP 子进程
CITEAGENT_CACHE_DIR       # Orchestrator 注入 MCP 子进程
CITEAGENT_LOCAL_PDF_DIR
CITEAGENT_SESSION_ID      # Evidence 工具解析当前 session
S2_API_KEY
CITEAGENT_S2_ENABLED     # 显式开关；无 S2_API_KEY 时强制 false
OPENALEX_API_KEY
OPENALEX_MAILTO
CITEAGENT_GROBID_URL     # Orchestrator 注入；也可用 GROBID_URL
CITEAGENT_S2_BASE_URL     # 测试/代理可覆盖，默认官方 Graph API
CITEAGENT_OPENALEX_BASE_URL
CITEAGENT_ARXIV_API_URL
CITEAGENT_ALLOW_LOOPBACK  # 仅本地 mock 测试；默认关闭
CITEAGENT_HTTP_TIMEOUT_S
CITEAGENT_PDF_TIMEOUT_S   # 每个候选来源下载+解析超时，默认 60
CITEAGENT_MAX_PDF_MB      # 默认 50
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

`ref` 指向实际命中的 provider 字段：优先 `reasoning_content`，没有时指向 `reasoning`。校验器会解析该 JSON Pointer，要求它属于当前 `llm_logs/<seq>.json` 且解析值等于 response message 中的 reasoning 原文；`present=false` 时 `ref` 必须为空。

`wire_messages` 的回放策略：

- `tool_loop`（默认）：当前工具调用轮次保留 reasoning；出现新的 user turn 后，旧 assistant reasoning 不再回传。
- `always`：所有 assistant 消息都回传 reasoning。
- `never`：请求中完全不回传 reasoning，但原始 trajectory 仍保留。

若 provider 因 `reasoning_content` 返回 400，`ToolLoop` 会自动用 `never` 重试一次，并写 `REASONING_REPLAY_FALLBACK` warning 事件；原始 reasoning 不丢失。

> 与 `initialPlan.md` 8.4“事件流不记录模型隐藏思维链”的张力：当前实现只把 reasoning 原文放在 `llm_logs` 附件，`events.jsonl` 只记录存在性、长度和指针；不把 reasoning 写入最终报告。若要求连附件也不保留原文，需要改为只存 hash/长度。

---

## 6. 消息拼接合法性

`src/core/conversation.py::validate_messages()` 在每次请求前强制检查：

1. `system` / `user` 消息 content 必须是字符串。
2. `assistant.tool_calls` 每项必须有非空 `id`、**显式存在且严格等于** `type="function"`、`function.name`、字符串 `function.arguments`；缺少 `type` 也会被拒绝。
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

`src/utils/mcp_client.py` 使用 MCP 2.x API：

- `mcp.client.stdio.stdio_client` + `mcp.ClientSession`。
- `session.list_tools()` → 每个 `Tool.input_schema` 直接转换为 OpenAI `function.parameters`。
- `session.call_tool(name, arguments)` 返回 `CallToolResult`，解析优先级：
  1. `structured_content`
  2. text content 拼接后 JSON parse
  3. 原始 text
- 工具错误（`is_error=true`）会转换为统一的 `{"ok": false, "error": {...}}`，仍作为 tool 消息返回给模型。
- 本项目的 MCP server 对业务错误返回 `ok:false` envelope（`is_error=false`），保留冻结错误码；客户端的 `is_error=true` 兼容路径仍可用于其他 server。

工具侧可取得原始 MCP 请求参数：

```python
ctx.request_context.params
# {"name": "echo_raw", "arguments": {"text": "hello"}}
```

已验证 echo server 返回的 `raw_params` 与客户端发送的 `arguments` 一致。客户端日志记录 `mcp_request = {"name", "arguments"}`；完整 JSON-RPC 包可由服务端 `ctx.request_context.request_id/method/params` 重组。MCP 库分配的 JSON-RPC id 不保证在客户端可见。

**API 用量约定**：MCP 工具应在返回 envelope 的 `meta.api_usage` 中报告上游请求与费用，一次可返回多个 provider：

```json
"meta": {"api_usage": [
  {"provider": "semantic_scholar", "count": 1, "cost_usd": 0.0},
  {"provider": "openalex", "count": 1, "cost_usd": 0.02}
]}
```

`meta.provider` 仅用于描述来源，不表示发生过上游请求：缓存命中和内部工具也会带 provider，因此不能据此推断计费。`ToolLoop` 只按 `meta.api_usage` 计费，并兼容外部 MCP 旧格式的 `error.details.usage`；规范化后的 `api_usage` 写入 `tool_call` 事件。未报告时对应计数保持 0。

`MCPClient.start()` 使用 `MCPConfig.startup_timeout_s` 包住 stdio 启动与 `initialize()`；初始化超时抛 `RequestTimeout`，不会无限挂起。

### 7.1 MCP 服务端结构

```text
src/mcp_server.py
  → src/mcp_tools/registry.py（15 个工具、严格输入校验、envelope）
    → src/mcp_tools/services.py
      → ScholarService / CitationService / FulltextService / EvidenceService / WriterService
        → DefaultProviderBundle（S2 / OpenAlex / arXiv）
          → cache.py + http.py + ratelimit.py
```

- 服务端是单进程 stdio MCP，不拆三个物理 server；逻辑上仍是 search / evidence / writer。
- 服务端不写 `status.json` / `events.jsonl` / `citations.json`；只写 `cache/`、当前 session 的 `evidence.json`、`report.md`。
- `Orchestrator` 启动自有 MCP 时注入 `CITEAGENT_RUNS_DIR`、`CITEAGENT_CACHE_DIR`、`CITEAGENT_LOCAL_PDF_DIR`、`CITEAGENT_SESSION_ID`，并设置 `cwd=config.base_dir`。
- 统一 envelope；业务错误返回 `ok:false`，不抛 MCP `isError`，保留冻结错误码。

### 7.2 工具清单

| 命名空间 | 工具 | 说明 |
|---|---|---|
| search | `search_scholars` / `get_scholar` | 学者候选与详情；ORCID 精确匹配为 high，不自动选第一条 |
| search | `get_authors` | 批量作者指标（最多 50 个 ID）；缺失 ID 写入 `missing` |
| search | `list_author_works` | 只返回目标 author 的作品；版本合并、排序、游标 |
| search | `resolve_paper` / `get_paper` | DOI/arXiv/标题解析；摘要与稳定 `record_sha256` |
| search | `list_citations` | **谁引用了目标论文**；S2 contexts/intents，OpenAlex 兜底 |
| search | `get_fulltext` / `search_within_paper` | 全文摘录/文内检索；双 hash、版本选择、locator |
| evidence | `record_evidence` / `list_evidence` / `get_evidence` | 引用边、quote、hash、关系、去重、冲突、`needs_review` |
| writer | `write_report` / `read_report` / `edit_report` | 报告 1–6 节、E 编号、3.x 覆盖、状态矩阵、原子写 |

### 7.3 Provider 与限流

- S2：`/author/search`、`/author/{id}`、`/author/{id}/papers`、`/paper/{id}`、`/paper/search`、`/paper/{id}/citations`；全文来源使用 `paper.openAccessPdf`，未调用 `/paper/search/match` 或 `/paper/{id}/full-document`；默认 1 RPS 串行，`x-api-key`。
- **S2 默认关闭**：无 `S2_API_KEY` 时 `providers.s2.enabled` 强制为 `false`，bundle 不会向 S2 发出任何探测请求；有 key 时仍可用 `providers.s2.enabled=false` / `CITEAGENT_S2_ENABLED=0` 显式关闭。关闭时 `search_authors` / `search_papers` / `get_paper` / `list_citations` / `fulltext_sources` 全部走 OpenAlex/arXiv，`list_citations` 的默认排序改为 `citation_count`。
- OpenAlex：`/authors`、`/authors/{id}`、`/works`（`authorships.author.id`、`cites:`、`search`）、单条 `/works/{id}`；匿名 10 RPS / 有 key 30 RPS，按端点估算成本并写 `api_usage`。
- arXiv：`export.arxiv.org/api/query`，1 请求 / 3 秒；只提供元数据/PDF，无引文网络。
- 429/5xx/超时指数退避 + jitter；S2 失败回退 OpenAlex；缓存命中不产生 usage。
- `CITEAGENT_S2_BASE_URL` / `CITEAGENT_OPENALEX_BASE_URL` / `CITEAGENT_ARXIV_API_URL` 仅用于测试代理或本地 mock；`CITEAGENT_ALLOW_LOOPBACK=1` 只放宽 loopback，不放宽其他私网，且默认关闭。

### 7.4 缓存与全文

- `cache/cache.db`：authors、papers、aliases、citation_edges、fulltexts、api_calls、negative_cache；WAL、TTL；`negative_cache` 目前仅有存储接口，provider 尚未调用。
- 全文文本存 `cache/fulltexts/<text_sha256>.txt`，PDF 存 `cache/pdfs/<pdf_sha256>.pdf`；Evidence 只读缓存做校验。
- 来源链：local_pdf → openalex_pdf → arxiv_pdf → s2_full_document。
- 解析链：PyMuPDF（可用时）→ pdftotext（当前环境可用）→ GROBID（可选）→ s2_native。
- 每个候选来源的下载+解析超时 60s（多来源会累加）；`pdf_sha256` 哈希原始字节，`text_sha256` 哈希抽取文本；quote 校验使用 `text_sha256`。
- 显式版本不可用返回 `NOT_FOUND`；全部来源失败返回 `FULLTEXT_UNAVAILABLE`，`details.attempts` 逐项记录。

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
- `tool_call`：`tool` / `mcp_request` / `mcp_request_sha256` / `ok` / `duration_ms` / `response_summary` / `response_ref`；若 MCP `meta` 报告了 API 用量，还包含 `api_usage`。
- `warning`：工具单次失败、reasoning fallback 等。
- `error`：会话失败。
- `evidence` / `report`：当前通过对应 `tool_call` 的 `response_summary` 与 `tool_logs` 反映，未单独写 evidence/report 事件。
- `budget`：不单独写事件；`status.budget` 在 `save_status()` 时按事件重算。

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

脱敏一致性：`ToolLoop` 先对 report 大文本做长度/hash 替换，再对 request 调用 `redact()`；`event.mcp_request`、`event.mcp_request_sha256` 与 `tool_logs.request` 全部基于同一个脱敏后的 request，不保留未脱敏原文。`utils.is_secret_key()` 定义统一规则：`max_tokens`、`total_tokens`、`*_tokens`、`token_count`、`tokenizer`、`user_agent`、`x_opencode_session` 明确安全；只有凭据字段会被替换为 `***REDACTED***`。

### 8.4 `status.json`

在 `initialPlan.md` 的 status schema 基础上增加可选字段：

```json
"selected_scholar": {
  "author_id": "...",
  "name": "...",
  "...": "..."
},
"provider_mode": "openalex_only"
```

用途：`NEEDS_DISAMBIGUATION` 暂停后恢复时保存已选学者；`provider_mode` 取 `openalex_only` / `s2_enabled`，由 `AppConfig.s2_enabled` 推导。其他字段保持计划约定；`status.seq` 始终等于最后一条事件 seq。

`citations.json` 同样记录 `provider_mode` 与 `s2_enabled`；`manifest.json` 额外记录 `providers`、`s2_enabled`、`s2_contexts_available`，其中 `s2_contexts_available=false` 表示没有 S2 citation contexts，不代表没有引用关系。

---

## 9. Orchestrator 状态机

```text
CREATED
  → RESOLVING_SCHOLAR
  → NEEDS_DISAMBIGUATION（暂停）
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

任一阶段可转 `FAILED` / `CANCELLED` / `BUDGET_EXHAUSTED`。

### 9.1 默认阶段行为

| 阶段 | 实现方式 |
|---|---|
| `RESOLVING_SCHOLAR` | LLM + `search_scholars` / `get_scholar`；解析最终 JSON，支持确定性 fallback |
| `SELECTING_WORKS` | 分页调用 `list_author_works`（≤5 页 / 500 篇，cursor 不前进即停止；第 1 页失败 fail，第 2 页起失败 `WORK_PAGE_FAILED` warning 后保留已扫描）；mega-author 截断回源单作品补全，失败写 `WORK_AUTHOR_ROLE_UNKNOWN` 并跳过；按方案 C **逐作者**过滤（first 永远重要、纯通讯作者排除、middle/last/未知且非通讯算共同作者），再按引用数排序、版本去重（角色字段成对合并、first 优先）、取 `max_works`；year 缺失保留；过滤在截断前 |
| `COLLECTING_CITATIONS` | 逐篇调用 `list_citations`，写 `citations.json`，单篇失败 warning 继续 |
| `ENRICHING_IMPACT` | 在 triage 前对 `top_k*3`（至少 `top_k+20`）的候选池批量调用 `get_authors`，写 `importance`（作者 h-index/总引用/论文数、论文被引/百分位、signals、`is_high_impact_proxy`）；`author_id` 查询前 canonical 化；`source` 只按当前候选重要作者 metrics 推导；`impact_pool` 为尝试数、`impact_enriched` 为重要作者有指标的成功数 |
| `TRIAGING_CITATIONS` | 确定性打分：S2 启用用 `s2_v1`，否则 `openalex_only_v1`（摘要、论文被引、百分位、年份）；impact 指标只做 tie-break，且只用重要作者 |
| `FETCHING_FULLTEXT` | 展平所有 `selected` 后按 canonical id 全局排序，按 citing paper 去重；`max_fulltexts` 是唯一论文尝试名额，失败/空 payload/无 paper_id 不重试不补位；失败清除旧 hash/parser/source；total/done 先落盘；coverage/status 同步 `fulltexts_total`/`fulltexts_done` |
| `RECORDING_EVIDENCE` | LLM tool loop，工具已接真实服务：`search_within_paper` / `get_fulltext` / `record_evidence` / `list_evidence` / `get_evidence`；prompt 定义 7 个 relation；`author_assessment` 由候选 `importance` 确定性覆盖，CSV 用 role-based primary author |
| `WRITING_REPORT` | LLM tool loop，工具已接真实 Writer：`write_report` / `read_report` / `edit_report`；写入后必须通过章节/矩阵校验 |
| `FINALIZING` | 复用 `report_rules.validate_report` 校验 1–6 节与矩阵（role 只认 `3.x.y` 第三段，2 级 `3.x` 是 work 标题；`3.x.1` 允许未核查；旧账本冲突 relation 硬错误），生成 `evidence.csv`、`manifest.json`，更新 coverage |

`RECORDING_EVIDENCE` 与 `WRITING_REPORT` 仍是通用 tool loop，但工具端已强制执行引用边、quote、hash、关系/等级和报告矩阵；“证据不足时补查/换版本”的策略仍由模型在工具循环中决定，尚未做成独立规则引擎。

### 9.2 暂停/恢复

- 只有 `match.confidence == "high"` 的候选可以被自动选中；单候选为 `medium` / `low`、或模型显式选择非 high 候选时都会回退到 fallback，并最终 pause 等待人工确认。
- 候选不唯一且没有唯一 high 置信度候选时，`ResolvingScholarPhase` 返回 `PhaseOutcome.pause(candidates)`。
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

超限时抛 `BudgetExhausted`，Orchestrator 将 phase 置为 `BUDGET_EXHAUSTED`、state 置为 `failed`，并写 error 事件。`status.budget` 在每次 `save_status()` 时按事件重算，保证与 `events.jsonl` 一致；其中 `s2_requests` / `arxiv_requests` / `openalex_usd` 从 `tool_call.api_usage` 聚合。

注意：LLM 工具循环的 `max_agent_steps` 不是预算计数器。超过步数上限时 `ToolLoop` 抛 `InternalError`（`reason=max_agent_steps`），Orchestrator 落为 `state=failed`、`phase=FAILED`、`last_error.code=INTERNAL`，不会误标为 `BUDGET_EXHAUSTED`。只有 `BudgetExhausted` 才映射到 `BUDGET_EXHAUSTED`。

### 9.4 初始化失败

`Orchestrator.run()` 在进入主循环前构造 `BudgetTracker` / `LLMClient` / `MCPClient`、启动 MCP 并读取 `citations.json`。这些步骤中的 `CiteAgentError` 或普通异常都会通过 `_fail()` 写入 `error` 事件、`status.last_error`、`state=failed`、`phase=FAILED`，不会向 CLI 抛裸栈。自有 MCP 在 `finally` 中关闭；注入的外部 MCP 不关闭。初始化失败时 `PhaseContext` 已可构造，且失败 session 仍能通过 `verify_session`。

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
   - `reasoning.ref` 必须是当前 `llm_logs/<seq>.json#/...`，JSON Pointer 可解析且等于 reasoning 原文，否则 `REASONING_REF_INVALID`；
   - 整个 llm log（不只 headers）递归扫描敏感 key，不出现未脱敏的 `authorization` / `api_key` 等。
5. `tool_call`：
   - `response_ref` 可解析；
   - `mcp_request.name == event.tool`；
   - `mcp_request_sha256` 与日志 request 一致；
   - `response_summary` 存在；
   - 整个 tool log 递归扫描敏感 key；`***REDACTED***` 视为已脱敏。
6. `status.budget` 的 `llm_calls` / `tool_calls` / `llm_tokens` 与事件重算一致；事件含 `api_usage` 时，`s2_requests` / `arxiv_requests` / `openalex_usd` 也必须一致。

敏感 key 判定统一复用 `utils.is_secret_key()`；安全名单优先级高于敏感规则，避免把 `max_tokens` 等合法参数误报。

CLI：

```bash
conda run -n nlp python -m src -- verify --session runs/ses_xxx
conda run -n nlp python -m src.verify --session runs/ses_xxx
```

有错误时返回码 1。

校验器**不**做：

- 引用语义是否支持 claim（仍需人工抽查）；
- 报告章节与证据状态的完整矩阵校验：该职责已由 `src/mcp_tools/report_rules.py` 执行，Writer 与 `FinalizingPhase` 共用；`verify.py` 只校验轨迹结构、blob ref 与事件 seq 的一致性、引用可达和预算一致性；
- `needs_review` / `metadata_only` / `unknown` 的章节位置判断：同样在 `report_rules.py`，不在 `verify.py`。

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
| `test_finalizing.py` | evidence.csv、manifest、嵌套 evidence 字段、矩阵拒绝 |
| `test_mcp_impact.py` | `ENRICHING_IMPACT`、批量作者指标、阈值/缺失/失败降级 |
| `test_audit_fixes.py` | redact/轨迹一致、reasoning ref、全量日志扫描、confidence 门控、初始化失败、tool_call.type、config 回退、API 预算、step limit |
| `test_mcp_envelope.py` | ok/error envelope、未知参数、ToolResult meta、错误码保持 |
| `test_mcp_ids.py` | DOI/arXiv/S2/OpenAlex 规范化、别名、标题相似度、稳定 record hash |
| `test_mcp_paths.py` | session 路径、`..`/绝对路径/符号链接、大小限制 |
| `test_mcp_cache.py` | papers/aliases、TTL、引用边、全文文本/索引、PDF、负缓存 |
| `test_mcp_http.py` | JSON/bytes、404/429/5xx 映射、大小上限、重试、URL 脱敏、SSRF |
| `test_mcp_server_contract.py` | 真实 stdio 15 工具、schema、session env、envelope |
| `test_mcp_providers.py` | S2/OpenAlex/arXiv 归一化、缓存、usage、错误映射、bundle 回退 |
| `test_mcp_search_metadata.py` | 候选合并、不自动选、作品去重/版本、resolve_paper |
| `test_mcp_citations.py` | 方向、分页、去重、排序、scan_limit、OpenAlex 兜底 |
| `test_mcp_fulltext.py` | 版本选择、双 hash、PDF/S2 JSON、attempts、文内检索缓存只读 |
| `test_mcp_evidence.py` | 伪造 quote、metadata-only、duplicate、conflict、source mismatch、并发 ID |
| `test_mcp_writer.py` | 报告矩阵、未知 E、3.x 覆盖、edit 回滚、200 KB、分页 |
| `test_mcp_e2e.py` | 真实 MCP server 的 evidence + writer + read/edit |
| `test_mcp_full_flow.py` | 本地 mock HTTP 全流程：学者→代表作→被引→全文→证据→报告→Finalizing |
| `test_fulltext_selection.py` | 全文全局排序、按 citing paper 去重、唯一尝试名额、失败不补位、coverage 同步 |
| `test_report_relations.py` | relation 与章节匹配 warning、冲突 relation error |
| `test_recording_prompt.py` | RECORDING_EVIDENCE prompt 的 7 个 relation 定义与约束 |

---

## 12. 已知限制与后续

1. **真实 LLM 端到端已验证一次**：`runs/ses_e2e002` 完成 `completed / COMPLETED` 且 `verify ok: true`；不同 provider 的 reasoning 兼容性、429、超时仍需持续观察。
2. **S2 不可用**：系统按 OpenAlex-only 设计和测试；`contexts_available=false`，报告只能得到无 S2 context 的证据。不要建议申请 S2 key。
3. **真实 OpenAlex + 真实 LLM 全流程已跑通一次**：`runs/ses_e2e002` 可作为样本；S2 路径不纳入当前验收。
4. **OpenAlex 预算/限流**：匿名共享 `$0.10/天`，key 为 `$1/天`、30 RPS；单条 work 免费，list/search/PDF 有成本。`OpenAlexProvider` 目前按端点估算成本，未读取所有 `x-ratelimit-*` 响应头。
5. **全文解析器依赖环境**：PyMuPDF 已安装；否则回退 `pdftotext`；GROBID 可选，未部署时不能单独作为全文来源。
6. **通用阶段策略**：`RECORDING_EVIDENCE` / `WRITING_REPORT` 仍是通用 tool loop；“证据不足时补查/换版本”由模型在循环中决定，未做独立规则引擎。
7. **报告语义支持性**：Writer 只保证引用结构、E 编号、章节矩阵；quote 是否真正支持 claim 仍需人工抽查。
8. **`x-stainless-*` 未移除**：只替换了 `User-Agent`；如需完全自定义指纹，需要自定义 HTTP transport。
9. **前端未实现**：`status.json` / `events.jsonl` 文件协议仍在，但没有 HTTP 前端/轮询界面。
10. **Git 状态**：`src/`、`test/`、`docs/`、`README.md` 已纳入版本控制；运行产物 `runs/`、`cache/` 被忽略。
11. **HTML 假全文已修复**：PDF 分支先检查 HTML/占位页；`MIN_FULLTEXT_CHARS` 为 200。不要把阈值调低。
12. **证据 relation 语义支持仍需抽查**：`RECORDING_EVIDENCE` prompt 已定义 7 个 relation，`report_rules` 会对章节-relation 不匹配给出 warning、对冲突 relation 给出 error；但 quote 是否真正支持 claim/relation 仍需人工抽查。
13. **残余数据风险**：跨命名空间 `paper_id` 在缺少 `external_ids` 时无法去重；OpenAlex `page` 分页可能漂移；无 ORCID 时“同名同机构”的学者合并启发式可能误合/误拆；OpenAlex 论文被引在主分与 tie-break 中重复计权。

---

## 13. 交叉验证快速清单

```text
[ ] git status 确认改动范围
[ ] config.local.json 已填 LLM base_url/model；API key 只通过环境变量提供
[ ] OpenAlex：OPENALEX_API_KEY（可选 OPENALEX_MAILTO）
[ ] S2：当前不可用，确认 `s2_enabled=false`、OpenAlex-only、`contexts_available=false`
[ ] conda run -n nlp python -m compileall -q src test
[ ] conda run -n nlp python -m pytest -q test          # 当前 282 passed
[ ] conda run -n nlp python -m pytest -q test/test_mcp_full_flow.py
[ ] 真实 OpenAlex 冒烟：search_authors / get_author / list_author_works / list_citations
[ ] 选一个 runs/ses_xxx，运行 python -m src -- verify --session ...
[ ] 打开 llm_logs/<seq>.json，确认 headers 无 Authorization
[ ] 打开 events.jsonl，确认 seq 连续、tool_call 有 response_ref
[ ] 打开 status.json，确认 seq == 最后事件 seq
[ ] 检查 tool_logs/<seq>.json 中的 request 与事件 mcp_request 一致
[ ] 检查 evidence.json 为 target/citing/source 结构，evidence.csv 含 source_sha256/retrieved_at/author_h_index/paper_cited_by_count
[ ] 检查 report.md 的 3.x 覆盖说明与 needs_review/metadata_only/unknown 矩阵
[ ] 检查 llm_logs 中 reasoning_content 是否保留（如 provider 返回）
```
