# citeAgent 交接文档

> 版本：0.1.0  
> 日期：2026-12-05  
> 交接范围：Orchestrator、LLM 接入、MCP 客户端、轨迹系统、默认阶段 handler、校验器与测试  
> 配套文档：`docs/implementation.md`、`docs/initialPlan.md`

---

## 1. 当前状态

### 已完成

- `src/core/orchestrator.py`：状态机、`create/run/stop_after/disambiguate/cancel`、暂停/恢复、失败处理。
- `src/core/llm.py`：OpenAI-compatible `AsyncOpenAI` 接入，`base_url` / model / headers 来自配置。
- `src/utils/mcp_client.py`：stdio MCP 客户端，工具发现、schema 转换、调用与结果解析。
- `src/core/conversation.py`：OpenAI tool-call 消息拼接与合法性校验，reasoning 保留/回放。
- `src/core/tool_loop.py`：LLM ↔ MCP 多轮工具循环，写完整 `llm_logs` / `tool_logs` / `events`。
- `src/core/session.py`：会话目录、原子写、事件日志、blob 引用、路径校验。
- `src/verify.py`：轨迹校验器与 CLI。
- `src/core/phases.py`：8 个默认阶段 handler；`FINALIZING` 可生成 `evidence.csv` / `manifest.json`。
- `src/__main__.py`：`run/verify/disambiguate/cancel` CLI。
- `test/`：44 个 pytest 用例，当前全部通过；含 4.1–4.9 审计问题回归测试。
- `config.example.json` / `config.local.json`。

### 已验证

```bash
conda run -n nlp python -m compileall -q src test
# EXIT=0

conda run -n nlp python -m pytest -q test
# 44 passed

conda run -n nlp python -m src -- verify --session /tmp/opencode/e2e_phases/runs/ses_e2e123
# ok: true, events=16, llm_calls=2, tool_calls=7
```

### 未完成 / 关键缺口

1. **`src/mcp_server.py` 不存在**。真实运行缺少 Search/Evidence/Writer MCP 工具服务端。
2. **真实 LLM 未联调**。测试使用 local fake HTTP server；真实 provider 的 tool call、reasoning、429/超时仍需实测。
3. **真实学术 API 未接入**。Semantic Scholar / OpenAlex / arXiv / PDF 下载 / 缓存 / 限流均未实现。
4. **`RECORDING_EVIDENCE` / `WRITING_REPORT` 是通用 tool loop**，尚未实现领域特定的补查、换版本、证据不足重试策略。
5. **`FINALIZING` 的报告矩阵校验不完整**。当前只检查 `[E####]` 存在与 evidence.json 对应；3.2/3.3/3.4 的证据状态矩阵仍应由 Writer MCP 或后续 handler 强制执行。
6. **Git 状态**。`src/`、`test/`、`docs/` 已纳入版本控制；`runs/`、`cache/` 被忽略。

---

## 2. 环境与配置

### 环境

- conda 环境：`nlp`（Python 3.11）
- 已安装：`openai 3.63.0`、`mcp 2.3.0`、`pydantic 2.14`、`pytest 9.2`、`anyio`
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
  }
}
```

- API key 只从环境变量读取；配置里只写变量名。
- `mcp.command` 为空时使用当前 Python 解释器。
- 当前 `config.local.json` 的 `base_url` / `model` 仍为空。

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

### P0：实现 `src/mcp_server.py`

目标：用 MCP 2.x `MCPServer` 启动一个 stdio server，暴露计划中的三组工具。建议先实现 Search，再 Evidence，最后 Writer。

```python
from mcp.server.mcpserver import MCPServer, Context

server = MCPServer("citeAgent")
# 注册工具...
if __name__ == "__main__":
    server.run("stdio")
```

工具契约：

| 工具 | 关键输入 | 关键输出 |
|---|---|---|
| `search_scholars` | name/orcid/affiliation/homepage/limit | `data.candidates[]`，含 `match.confidence/reasons` |
| `get_scholar` | author_id | `data` 为 Scholar |
| `list_author_works` | author_id/year_from/year_to/sort/order/limit/cursor | `data.works[]`、`next_cursor`、`total` |
| `resolve_paper` | doi/arxiv_id/title/year/authors | `data.resolved`、`paper_id`/`candidates` |
| `get_paper` | paper_id | Paper，含 abstract/record_sha256 |
| `list_citations` | paper_id/year/limit/cursor/sort/scan_limit/include_* | `data.citations[]`、`total/scanned/returned/deduped` |
| `get_fulltext` | paper_id/version/source_sha256/parser/query/section/max_chars | 摘录 + pdf_sha256/text_sha256/parser/version |
| `search_within_paper` | paper_id/version/source_sha256/query/limit/context_chars | snippets + locator |
| `record_evidence` | target/citing/quote/locator/claim_zh/relations/source_sha256/verification | evidence_id/status/duplicate |
| `list_evidence` / `get_evidence` | 过滤条件 / evidence_id | 证据列表 / 完整证据 |
| `write_report` | session_id/markdown/overwrite | path/bytes/cited_evidence_ids |
| `read_report` | session_id/offset/max_chars | content/bytes/sha256/truncated |
| `edit_report` | session_id/find/replace/expected_count | path/replacements |

统一返回包：

```json
{"ok": true, "data": {}, "meta": {"request_id": "...", "provider": "...", "cached": false, "fetched_at": "..."}}
```

失败：

```json
{"ok": false, "error": {"code": "RATE_LIMITED", "message": "...", "retryable": true, "details": {}}, "meta": {}}
```

要求：

- 用 Pydantic 定义输入输出，`extra="forbid"`；生成 JSON Schema 供 MCP 客户端转 OpenAI tools。
- 工具内可读取 `ctx.request_context.params` 记录原始请求（如需 server 侧日志）。
- Search 工具是唯一允许写 `cache/cache.db` 的组件；Evidence 只写当前 session `evidence.json`；Writer 只写 `report.md`。
- MCP server 不写 `status.json` / `events.jsonl` / `citations.json`；这些由 Orchestrator 负责。
- 路径安全：拒绝 `..`、绝对路径、符号链接；PDF 本地目录只从 server 启动配置 `LOCAL_PDF_DIR` 读取。
- API key 只从环境变量读取，不写入日志。

### P1：真实 LLM 联调

- 填 `config.local.json` 的 `base_url` / model，设置 API key 环境变量。
- 跑 `RESOLVING_SCHOLAR`，确认 tool call 能正常发出。
- 验证 reasoning：
  - provider 返回 `reasoning_content` 时，`llm_logs/<seq>.json` 必须保留；
  - provider 拒绝 reasoning 时，确认 `REASONING_REPLAY_FALLBACK` warning 出现且重试成功。
- 检查 `events.jsonl` / `status.json` / `llm_logs` 是否满足 `verify_session`。

### P2：Search MCP + 缓存/限流

- 实现 `cache/cache.db` 表：authors、papers、aliases、citation_edges、fulltexts、api_calls、negative_cache。
- 实现 Semantic Scholar / OpenAlex / arXiv 客户端，遵守计划 7.2 限流。
- 实现 `get_fulltext` 来源链：local_pdf → openalex_pdf → arxiv_pdf → s2_full_document；解析链 PyMuPDF → GROBID（可选）→ s2_native。
- 实现引用方向去重、版本聚合、abstract/tldr triage 字段。
- 目标：`list_citations` 返回 `scanned/returned/deduped` 与 `citations.json` 一致。

### P3：Evidence MCP

- 强制引用边存在、quote 子串校验、hash 校验、关系/证据等级校验、去重/冲突。
- `needs_review` 与 `unknown` 规则必须严格按计划 4.4。
- 用测试覆盖：伪造 quote 被拒绝、真实 quote 通过、重复证据返回已有 id、冲突返回 `EVIDENCE_CONFLICT`。

### P4：Writer MCP + 报告矩阵

- `write_report` 校验 1–6 节所有 `[E####]` 存在且属于当前 session。
- 按报告矩阵校验 `verified` / `needs_review` / `metadata_only` / `unknown` 与章节的允许关系。
- 每个 `### 3.x` 至少一个 E，或 `returned=0` 覆盖说明。
- `edit_report` 使用临时文件 + 重新校验 + 原子替换。

### P5：纵向切片验收

目标链路：

```text
1 位学者 → 1 篇代表作 → 5 篇被引 → 2 篇全文 → 3 条证据 → 1 份报告
```

验收：

- `run` 完成 `COMPLETED`。
- `report.md` 有 E 编号并可回链。
- `evidence.csv`、`manifest.json` 自动生成。
- `verify_session` 返回 `ok: true`。
- 至少一次由中间证据触发的补查/换版本/停止决策记录在 `events.jsonl`。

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

### 校验命令

```bash
conda run -n nlp python -m src -- verify --session runs/ses_xxx
```

错误返回码 1。当前校验器不判断引用语义，也不完整判断报告章节矩阵。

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
10. **`llm_logs` 与 `events` 的 seq 对齐**：新增 LLM 调用时必须先写 log blob 再写事件，保持 ref 可解析。
11. **脱敏规则不要分叉**：新增日志/校验逻辑统一调用 `utils.is_secret_key()`；不要另写包含 `token` 子串的正则，否则会误伤 `max_tokens`。
12. **MCP `meta` 用量**：Search MCP 应在 `meta` 返回 `api_requests` / `cost_usd` 或 `api_usage`；否则 API 预算计数保持 0，`status.budget` 与事件仍一致。
13. **初始化失败**：LLM/MCP 构造与 `start()` 失败必须落 `FAILED` 并写 error 事件；自有 MCP 关闭，外部注入 MCP 不关闭。
14. **配置回退**：`load_config()` 负责 `config.local.json -> config.example.json -> defaults`；CLI 不再重复这套逻辑。

---

## 7. 交叉验证清单

### 7.1 代码与测试

```text
[ ] conda run -n nlp python -m compileall -q src test
[ ] conda run -n nlp pytest -q test
[ ] 确认 44 passed
[ ] 确认没有新增未声明依赖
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
[ ] 运行 python -m src -- verify --session ...
```

### 7.3 真实 MCP 服务端接入后

```text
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

1. `git add src test docs/implementation.md docs/handover.md config.example.json`
2. 确认 `config.local.json`、`runs/`、`cache/` 未被提交。
3. 搜索是否有真实 API key：

```bash
grep -RInE "sk-[A-Za-z0-9]|api[_-]?key\s*[:=]\s*['\"]" src test docs config.example.json || true
```

4. 更新 `requirements.txt` 如有依赖变化（当前不应有新增）。
5. 至少保留一份 `/tmp/opencode/e2e_phases` 或真实 `runs/ses_*` 作为验收样本；若删除临时目录，请重新生成一份可复现的 fixture。

---

## 9. 交接结论

当前控制面、LLM 接入、MCP 适配、轨迹与校验已经可运行并有测试覆盖；真实业务能力的缺口集中在 `src/mcp_server.py` 与真实学术数据源。下一阶段应先实现 Search MCP，按“1 位学者 → 1 篇代表作 → 5 篇被引 → 2 篇全文 → 3 条证据 → 1 份报告”的纵向切片推进，再补 Evidence/Writer 的强校验。
