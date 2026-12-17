<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/citetrace-logo-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/citetrace-logo-light.svg" />
    <img alt="CiteTrace" src="docs/assets/citetrace-logo-light.svg" width="440" />
  </picture>
</p>

# CiteTrace（`citeAgent`）

> **面向真实学术影响力的可溯源学者引用调研智能体**  
> 从学者身份消歧、代表作筛选、后续被引检索、跨版本全文语境核查、高声望引用者头衔核验，到开源生态多维分析、密码学级证据账本、离线交互 HTML/PDF 调研报告与可审计轨迹。
>
> **当前版本**：`0.5.0` · **运行模式**：`OpenAlex-only`（全流程免 S2 Key）

---

## 核心特性一览

- **严格聚焦“后续被引”与正文实证**：仅查“谁引用了目标代表作及如何使用”，绝不将目标论文文末参考文献充当被引；每条结论强制绑定 `[E####]`、逐字原文短引、页码/章节定位与 SHA-256 哈希。
- **标准 MCP 架构（17 个契约化工具）**：基于 stdio MCP 解耦控制面与数据面，严格 Pydantic 输入校验、统一 `{ok, data, meta}` 信封与冻结错误码体系。
- **高声望引用者头衔核验（免 Key）**：通过 `verify_scholar_prestige` 串联 OpenAlex + ORCID + Wikidata + Wikipedia 核查诺奖/图灵奖/院士/Fellow 与个人主页；按 `high/medium/low` 置信度门控防幻觉，显式区分共同作者/通讯作者参与与个人显性评价。
- **高可用全文跨版本降级链**：`local_pdf → acl_anthology_pdf → openreview_pdf → openalex_pdf → unpaywall_pdf → arxiv_pdf（含标题反查）→ core_pdf`，自动拦截 HTML 下载占位页，出版商受阻自动降级预印本。
- **离线自包含交互 HTML / PDF 报告**：最终化自动生成 `report.html`（零外部 CDN，双击即开），内置目录、覆盖 KPI 卡片、点击 `[E####]` 侧栏原文溯源抽屉、开源生态卡片及一键打印导出 PDF。
- **多维开源与社区生态分析（加分项 1）**：通过 `analyze_open_source_impact` 聚合 GitHub（主仓库/Star/Fork/下游复用）、HuggingFace（模型下载/数据集/Spaces）与 Hacker News 技术讨论及工程落地信号。
- **ChatGPT 风格本地交互前端 `CiteTrace`（加分项 2）**：基于 `Starlette + Uvicorn` + 零依赖现代 ES 前端，一条命令 `python -m src web` 启动；支持极简留白/静谧暗黑双主题、自然语言输入直接开跑、可隐藏历史会话侧边栏、左下角可视化设置弹窗（密钥仅保存至本机忽略文件）、SSE 实时思考与自主决策过程、内联消歧确认、交互式 SVG 引用关系图谱、点击 `[E####]` 侧滑原文溯源抽屉与一键导出。
- **可复现评测基准与离线记分卡（加分项 3）**：内置 F5-TTS 12 篇 / 24 题冻结基准（SHA-256 锁 PDF），支持全文消融、通用智能体对照、7 类引用意图多标签评测、组员盲审 Cohen's κ 一致性与端到端离线自动记分卡。

---

## 1. 当前状态

### 1.1 已完成（v0.5.0）

- **加分项 2（ChatGPT 风格本地 Web 前端 `CiteTrace`）**：
  - 零新增依赖复用 `Starlette + Uvicorn`，通过 `python -m src web` 启动本地服务（默认 `http://127.0.0.1:8000`）。
  - 支持自然语言输入直接解析并启动后台调研（`src/web/query_parser.py`）、SSE 实时展示 9 阶段进度与自主决策卡片（`src/web/runner.py`）、同名学者内联消歧续跑、4 视图工作区（调研报告 / 交互式 SVG 引用关系图谱 / 开源生态与快速单篇查询 / 证据表与离线记分卡）、点击 `[E####]` 右侧滑出原文溯源抽屉、可隐藏历史会话侧边栏，以及左下角设置弹窗（`config.local.json` + 本机 gitignored `.citeagent.secrets.json` 脱敏管理）。
- **全链路核心能力与阶段 A 必做项（v0.4.0）**：
  - 真实端到端已跑通一次（`runs/ses_e2e002`，ORCID 精确匹配陈谐，代表作 F5-TTS，`state=completed`，`verify_session` 返回 `ok: true`）。
  - OpenAlex `list_citations` 启用服务端按被引/年份排序，不再受限于默认前 200 条。
  - 作者角色策略双轨制：代表作筛选默认采用方案 C 且支持 `scope.work_author_role_policy` 可配；引用论文高影响力核验纳入通讯作者，标注 `role` 与 `coauthor_caveat`，`evidence.csv` 扩充至 34 列。
  - 新增第 16 个 MCP 工具 `verify_scholar_prestige`（OpenAlex/ORCID/Wikidata/Wikipedia 免费头衔核验），接入 `RECORDING_EVIDENCE` 自主触发与报告第 4 节。
  - 全文获取升级为**跨版本自动降级** + ACL Anthology / OpenReview / arXiv 直链推导 + arXiv 标题反查 + Unpaywall OA + 可选 CORE API v3。
  - 支持可选输入 `focus`（关注方向/重点问题）与 `watchlist`（关注引用者/机构名单），并在 triage 自动加权。
  - 新增唯一引用论文去重计数（`unique_citing_papers_*`），同一引用论文多处摘录不重复计为多份独立支持。
  - `FinalizingPhase` 自动导出离线交互式 `report.html`（支持 `@media print` 导出 PDF）。
  - CLI `disambiguate` 支持 `--resume` 一步恢复执行。
- **加分项 1（开源与社区生态多维影响力）**：
  - 新增第 17 个 MCP 工具 `analyze_open_source_impact`（GitHub + HuggingFace + Hacker News）与独立 CLI `python -m src ecosystem`，支持 `scope.include_ecosystem=true` 自动写入 `ecosystem.json` 与 `report.html`。
- **加分项 3（系统评测与对照实验）**：
  - 已完成 `eval/f5tts_grounding_v1` 全文访问消融（20.8% → 100%）与通用工具型智能体对照（声明位置回查率 87.5% → 100%，总 token 节省 34.3%）。
  - 补齐 7 类引用意图多标签评测与表述克制诊断（`src/eval_metrics.py`、`run_intent_eval.py`、`intent_ground_truth.jsonl`）、组员盲审与 Cohen's κ 一致性工具（`review_agreement.py`）以及端到端离线自动记分卡（`python -m src evaluate`）。
- **自动化测试** 使用 conda `nlp` 环境，项目回归命令为 `python -m pytest test`。

### 1.2 后续待推进项

- **多篇代表作真实运行与提交产物固化**：以授课老师为输入跑通 `max_works=2~3` 的完整真实运行（开启头衔核验与 `include_ecosystem=true`），留存脱敏原始输出并附人工核查修正表。
- **人工交叉复核与最终提交材料**：由第二位组员完成 `review_agreement.py` 盲审计算 Cohen's κ，撰写 6–8 页课程设计报告 PDF 与课堂答辩 PPT。

> 详细 v0.4.0 变更记录与设计说明见 [`docs/phase-a-and-bonus-upgrades.md`](docs/phase-a-and-bonus-upgrades.md)。

---

## 2. 系统边界：做什么与不做什么

### 做什么

1. 基于姓名 / 机构 / ORCID / 别名检索并消歧目标学者（仅唯一 `high` 置信度自动选中，否则暂停人工确认）；
2. 从作者发表记录按作者角色策略、年份范围、引用数与版本去重筛选代表作；
3. 按服务端排序检索“谁引用了这些代表作”，而非代表作自己的参考文献；
4. 对引用文献批量富集作者/论文指标（含通讯作者与 `watchlist` 匹配），结合 `focus` 做 triage 打分；
5. 全局排序去重获取引用文献全文，出版商受阻时自动跨版本降级并反查公开预印本/OA 源；
6. 在 `RECORDING_EVIDENCE` 阶段自主定位原文、语境简略时扩读上下文、对高影响力作者主动核验头衔与荣誉；
7. 写入密码学级可校验证据账本（区分 `fulltext` / `abstract` / `metadata_only` 与 7 类 `Relation`）；
8. 生成通过证据状态矩阵强校验的中文 `report.md` 与离线交互 `report.html`（可打印 PDF），并输出 `evidence.csv`、`manifest.json`、可选 `ecosystem.json` 与离线记分卡。

### 不做什么

- 不把目标论文文末的 `references` 当作后续被引；
- 不为了突出影响力将背景引用、对比基线或仅数据集复用拔高为正面评价/方法采用；
- 不编造未经工具核实（`high`/`medium` 置信度）的诺奖/图灵奖/院士/Fellow 头衔；
- 不将共同作者/通讯作者署名自动等同于该学者的个人显性评价；
- 不依赖不可用的 Semantic Scholar API，也不训练或微调新模型。

---

## 3. 目录结构

```text
src/
  __init__.py                # 版本号
  __main__.py                # run / verify / disambiguate (--resume) / cancel / ecosystem / evaluate CLI
  config.py                  # 配置模型、provider Key/邮箱槽位与环境变量覆盖
  verify.py                  # 离线轨迹审计器（序号/引用/哈希/脱敏/预算）
  eval_metrics.py            # 7 类意图评测、克制违规诊断、Cohen's κ 与端到端离线记分卡
  mcp_server.py              # stdio MCP 服务端入口
  core/
    orchestrator.py          # 状态机、阶段调度、暂停/恢复/失败/取消、MCP 环境变量透传
    phases.py                # 9 个阶段 handler、双轨角色策略、去重统计、最终化
    report_html.py           # 离线自包含 HTML/PDF 报告与证据溯源抽屉渲染器
    llm.py                   # OpenAI-compatible AsyncOpenAI 客户端
    conversation.py          # 消息拼接、合法性校验、reasoning 回放策略
    tool_loop.py             # LLM <-> MCP 多轮工具循环、轨迹落盘与预算计费
    session.py               # 会话目录、原子写、事件日志、blob 引用
    budget.py                # 多维预算熔断计数器
    models.py                # 请求（含 focus/watchlist/role policy）、状态、枚举模型
    errors.py                # 冻结错误码与异常体系
  utils/
    mcp_client.py            # stdio MCP 客户端与 OpenAI function tools 转换
    __init__.py              # 时间、SHA-256、JSON、脱敏与截断工具
  mcp_tools/
    registry.py              # 17 个 MCP 工具注册与严格 schema 透出
    services.py              # ProviderBundle + 五大 Service 装配
    contracts.py             # Service / ProviderBundle Protocol 契约
    schemas.py               # 17 个工具的严格 Pydantic 输入模型
    envelope.py              # 统一 {ok,data,meta} / {ok:false,error,meta} 信封
    paths.py                 # session 路径防穿越、原子写与大小限制
    ids.py                   # DOI / arXiv / S2 / OpenAlex 规范化与稳定 record hash
    cache.py                 # SQLite 缓存、TTL、引用边、全文索引与负缓存
    http.py                  # HTTP 客户端、SSRF 防护、超时/重定向/大小限制
    ratelimit.py             # 令牌桶、最小间隔限流与熔断器
    runtime.py               # 运行时配置、provider 限流器与 session 锁
    providers/
      openalex.py            # OpenAlex（含服务端排序、mega-author 回源、ACL/OpenReview 推导）
      arxiv.py               # arXiv（ID 查询 + 标题反查公开预印本）
      unpaywall.py           # Unpaywall（免 Key 邮箱 OA）与 CORE API v3（可选 Key）
      semantic_scholar.py    # S2 适配器（无 Key 时完全禁用）
      bundle.py              # 统一 Provider facade 与二次回退发现
    search/
      scholars.py            # 学者检索/合并/重排、作品与论文解析入口
      works.py               # 作品版本合并、角色保留与排序
      papers.py              # 标题相似度匹配
      citations.py           # 引文方向、扫描、去重与排序
      fulltext.py            # 跨版本全文获取、HTML 占位页拒绝与文内检索
      prestige.py            # 学者头衔/荣誉/主页核验（OpenAlex/ORCID/Wikidata/Wikipedia）
      ecosystem.py           # 开源与社区生态分析（GitHub/HuggingFace/Hacker News）
    parsers.py               # PyMuPDF / pdftotext / GROBID / s2_native 解析链
    evidence.py              # 证据账本、逐字 quote 校验与冲突拦截
    report.py                # write/read/edit_report
    report_rules.py          # 报告 1–6 节结构解析与证据状态矩阵
eval/
  f5tts_grounding_v1/        # 陈谐 F5-TTS 冻结评测基准（12 篇 / 24 题 + 7 类意图 + 盲审脚本）
test/
  fixtures/                  # mock HTTP、tiny PDF、echo MCP server
  test_*.py                  # 299 项核心测试 + 4 项评测单测（合计 303 passed）
docs/
  phase-a-and-bonus-upgrades.md # v0.4.0 阶段 A + 加分项 1/3 完整升级说明
  homework.md                # 作业任务书原文
  current-flow.md            # 完整流程实现快照
  mcp-contracts.md           # MCP 数据形状与契约（17 工具）
  implementation.md          # 架构与控制面说明
  next-round-tasks.md        # 历史修复清单
  refs-and-academic-apis.md  # 参考项目与学术接口调研
  history_docs/              # 历史规划与交接归档
```

---

## 4. Pipeline 与核心机制

### 4.1 状态机与阶段职责

```text
CREATED
  → RESOLVING_SCHOLAR       (LLM 工具循环：学者检索与消歧；非唯一 high 则暂停 NEEDS_DISAMBIGUATION)
  → SELECTING_WORKS         (规则：分页拉 ≤500 篇，mega-author 截断回源，按 work_author_role_policy 过滤)
  → COLLECTING_CITATIONS    (规则：OpenAlex 服务端排序拉被引，去重截断)
  → ENRICHING_IMPACT        (规则：批量富集作者/论文指标（含通讯作者与 watchlist）；可选开源生态分析)
  → TRIAGING_CITATIONS      (规则：OpenAlex profile 打分 + focus/watchlist 加权 + 含通讯作者 tie-break)
  → FETCHING_FULLTEXT       (规则：全局排序 + 按 citing paper 去重，跨版本自动降级获取唯一论文名额)
  → RECORDING_EVIDENCE      (LLM 工具循环：文内检索/扩读上下文 + 自主核验头衔 + 记录逐字证据)
  → WRITING_REPORT          (LLM 工具循环：撰写 1–6 节中文报告并通过证据状态矩阵强校验)
  → FINALIZING              (规则：矩阵复检 + evidence.csv + report.html + manifest.json + 唯一论文去重)
  → COMPLETED
```

任一阶段可安全转入 `FAILED` / `CANCELLED` / `BUDGET_EXHAUSTED`。

### 4.2 信息来源（网址接口）与配置槽位

| 类别 | 接口 / 网址 | 鉴权方式（均支持环境变量配置） | 用途 |
|---|---|---|---|
| **学术图谱** | OpenAlex (`https://api.openalex.org`) | 免 Key 可用；可选 `OPENALEX_API_KEY`、`OPENALEX_MAILTO` | 学者消歧、代表作、服务端排序被引、作者指标、OA 位置 |
| **预印本与直链** | arXiv (`https://export.arxiv.org/api/query`) | 免 Key | arXiv ID 与标题反查公开预印本 PDF |
| **顶会直链推导** | ACL Anthology / OpenReview | 免 Key | 自动由 DOI / 着陆页推导免费官方 PDF |
| **OA 补充** | Unpaywall (`https://api.unpaywall.org/v2/{doi}`) | 免 Key（配 `UNPAYWALL_EMAIL` 或复用 `OPENALEX_MAILTO`） | 按 DOI 发现合法 OA 机构库 PDF |
| **OA 扩展（可选）** | CORE API v3 (`https://api.core.ac.uk/v3`) | 可选 `CORE_API_KEY`（开启 `providers.core.enabled`） | 机构知识库全文补充 |
| **头衔与声望核验** | Wikidata + ORCID Public API + Wikipedia REST | 全部免 Key | 核验诺奖/图灵奖/院士/Fellow、个人主页与可回查来源 URL |
| **开源与社区生态** | GitHub REST + HuggingFace Hub（支持 `HF_ENDPOINT` 镜像）+ Hacker News Algolia | 免 Key 可用；可选 `GITHUB_TOKEN`、`HF_TOKEN` | 开源仓库、Star/Fork、衍生复用、模型/数据集下载、Spaces 与社区讨论 |
| **PDF 解析链** | `PyMuPDF → pdftotext → GROBID`（可选 `CITEAGENT_GROBID_URL`） | 本地运行 | 抽取正文、页码与字符偏移；解析前拦截 HTML 占位页 |

### 4.3 全文获取与解析链

```text
来源优先级：local_pdf → acl_anthology_pdf → openreview_pdf → openalex_pdf → unpaywall_pdf → arxiv_pdf → core_pdf → s2_full_document
版本降级链：published → accepted → submitted → arxiv → s2（主源全失败时自动触发 arXiv 标题反查 + Unpaywall + CORE）
```

---

## 5. 输入与输出

### 5.1 `request.json` 示例

```json
{
  "scholar": {
    "name": "陈谐",
    "orcid": "0000-0001-7423-617X",
    "affiliation": "Shanghai Jiao Tong University",
    "aliases": ["Xie Chen", "陈 谐"]
  },
  "scope": {
    "year_from": 2015,
    "year_to": 2026,
    "citation_year_from": null,
    "citation_year_to": null,
    "max_works": 3,
    "max_citations_per_work": 30,
    "max_fulltexts": 10,
    "triage_top_k": 15,
    "work_author_role_policy": "plan_c",
    "include_ecosystem": true
  },
  "focus": ["语音合成", "方法采用与跨语种扩展"],
  "watchlist": ["ACL Fellow", "Stanford University"],
  "budget": {
    "max_wall_minutes": 30,
    "max_llm_calls": 160,
    "max_llm_tokens": 5000000,
    "max_tool_calls": 400,
    "max_triage_llm_calls": 80,
    "max_s2_requests": 300,
    "max_openalex_usd": 0.5,
    "max_arxiv_requests": 50
  }
}
```

- `scholar.name` 与 `scholar.orcid` 至少提供一个；提供精准 `orcid` 可避免消歧暂停。
- `scope.year_from` 和 `scope.year_to` 限定代表作的发表年份。`scope.citation_year_from` 和 `scope.citation_year_to` 单独限定后续引用论文的发表年份，包含边界。两端都可留空、设为 `null` 或省略，默认不限。只填一端即单侧限制。设限时排除年份未知的记录。网页高级选项也可分别设置。
- `scope.fulltexts_per_work` 默认每篇代表作争取 5 篇，先照顾取得全文较少的代表作。同一论文编号跨代表作仅获取一次。`scope.max_fulltexts` 默认 30，限制全局成功取得的不同论文数，包含缓存。设为 0 即关闭全文获取。
- `scope.max_fulltext_downloads` 默认 60，限制新增获取尝试的论文数，失败也计入。单篇可尝试多个公开版本。设为 0 仅复用已校验缓存。`scope.reuse_fulltext_cache` 默认开启。`scope.fulltext_timeout_s` 默认 45 秒，`scope.fulltext_concurrency` 默认 3。
- `scope.fulltext_backfill` 默认开启。失败时从已入选队列候补。首轮目标达成后，如有全局余量可继续复用缓存。还有下载余量时，智能体可对缺乏正向证据的代表作再决定一轮补读。已保存的全局上限继续生效。`fulltexts_done` 表示已取得的不同论文数，实际核实正文短引的数量单列。
- 超过代表作数量上限时，智能体在初筛列表中选择，并记录理由。预算不足或选择无效时按被引量排序回退。`citations.json` 保存实际筛选规则与结果。
- `scope.work_author_role_policy` 默认为 `"plan_c"`（一作或非通讯共同作者）。选 `"plan_d"` 仅保留 OpenAlex 将目标学者标为 `author_position="first"` 的论文，包括一作兼通讯作者。共同一作只计署名首位，缺少署名顺序时跳过。`"include_corresponding"` 和 `"any"` 均允许所有署名角色。
- `focus`、`watchlist` 与 `scope.include_ecosystem` 均为可选字段。

### 5.2 会话输出目录

```text
runs/<session_id>/
  request.json          # 受理时输入快照（只写一次）
  status.json           # 当前状态与进度（原子替换）
  events.jsonl          # 轨迹主索引（seq 从 1 连续）
  llm_logs/<seq>.json   # 每次 LLM 调用完整请求/响应（脱敏）
  tool_logs/<seq>.json  # 每次 MCP 调用完整请求/响应
  citations.json        # 代表作、被引候选、指标与覆盖统计
  ecosystem.json        # 开源与社区生态分析结果（开启 include_ecosystem 时生成）
  evidence.json         # 证据账本（含逐字短引、定位、哈希与头衔核验）
  evidence.csv          # 最终化扁平证据表（包含全文获取状态、身份依据和来源）
  report.md             # 中文调研报告（Markdown）
  report.html           # 离线交互式 HTML 报告（点击 [E####] 溯源 + 一键打印 PDF）
  manifest.json         # 覆盖统计、唯一论文去重统计、来源清单与报告哈希
```

> `runs/`、`cache/`、`config.local.json` 均已加入 `.gitignore`，避免提交临时产物或本地密钥配置。

---

## 6. 快速开始

### 6.1 环境与配置

本项目统一使用 conda 环境 `nlp`（Python 3.11），不要未经许可在其他环境安装依赖：

```bash
conda create -y -n nlp python=3.11
conda run -n nlp pip install -r requirements.txt
cp config.example.json config.local.json
```

在 `config.local.json` 中填写 `llm.base_url`、`llm.api_key_env`、`llm.model`，并按需通过环境变量提供 API Key / 邮箱（**不要将真实密钥写入 JSON**）：

```bash
export OPENAI_API_KEY='...'        # 或你在 api_key_env 中指定的变量名
export OPENALEX_API_KEY='...'      # 可选，提升 OpenAlex 速率上限
export OPENALEX_MAILTO='you@edu'   # 可选，同时自动启用 Unpaywall OA 兜底
export GITHUB_TOKEN='...'          # 可选，将 GitHub 限额从 60/h 提升至 5000/h
export HF_ENDPOINT='https://hf-mirror.com'  # 国内网络访问 HuggingFace 推荐
```

### 6.2 常用 CLI 命令

```bash
# 1. 运行端到端调研会话
conda run --no-capture-output -n nlp python -m src run \
  --request request.json \
  --config config.local.json \
  --session-id ses_demo01

# 2. 若暂停在 NEEDS_DISAMBIGUATION，选择学者并一步恢复运行（--resume）
conda run --no-capture-output -n nlp python -m src disambiguate \
  --session ses_demo01 \
  --config config.local.json \
  --author-id openalex:A... \
  --resume

# 3. 离线轨迹与防泄密校验
conda run -n nlp python -m src verify --session runs/ses_demo01

# 4. 离线端到端自动评测记分卡（输出 JSON 与 Markdown）
conda run -n nlp python -m src evaluate \
  --session runs/ses_demo01 \
  --markdown runs/ses_demo01/scorecard.md

# 5. 独立查询单篇代表作的开源与社区生态影响力
conda run -n nlp python -m src ecosystem \
  --title "F5-TTS: A Fairytaler that Fakes Fluent and Faithful Speech with Flow Matching" \
  --scholar "陈谐" \
  --output runs/f5tts_ecosystem.json
```

---

## 7. 架构与 17 个 MCP 工具

### 7.1 调用分层

```text
CLI (src/__main__.py)
  → Orchestrator → PhaseHandler → PhaseContext → ToolLoop
    → LLMClient (OpenAI-compatible)
    → MCPClient (stdio) → src.mcp_server → registry.py → services.py
      → ProviderBundle (OpenAlex / arXiv / Unpaywall / CORE / S2)
      → PrestigeVerifier (ORCID / Wikidata / Wikipedia)
      → EcosystemAnalyzer (GitHub / HuggingFace / Hacker News)
      → runtime.http + runtime.cache (SQLite) + ratelimit
```

### 7.2 17 个 MCP 工具总表

| 命名空间 | 工具名 | 核心职责 |
|---|---|---|
| search | `search_scholars` | 按姓名 / ORCID / 机构检索并合并学者候选 |
| search | `get_scholar` | 获取单学者规范详情 |
| search | `get_authors` | 批量获取作者指标（每次最多 50 个 ID） |
| search | `verify_scholar_prestige` | **免 Key 核验诺奖/图灵奖/院士/Fellow 与个人主页（ORCID/Wikidata/Wikipedia）** |
| search | `analyze_open_source_impact` | **调研 GitHub/HuggingFace/Hacker News 开源与社区生态影响力** |
| search | `list_author_works` | 分页拉取目标作者作品及作者角色信息 |
| search | `resolve_paper` | DOI / arXiv / 标题解析为规范 `paper_id` |
| search | `get_paper` | 获取论文元数据、摘要哈希与版本列表 |
| search | `list_citations` | **检索“谁引用了目标论文”**（OpenAlex 服务端排序 + 去重） |
| search | `get_fulltext` | 跨版本自动降级获取全文并解析索引 |
| search | `search_within_paper` | 基于本地缓存全文的关键词/上下文（`context_chars` ≤ 2000）检索 |
| evidence | `record_evidence` | 强制校验引用边、逐字 quote、哈希与关系互斥后落账 |
| evidence | `list_evidence` | 按目标/引用论文、关系或状态筛选证据 |
| evidence | `get_evidence` | 读取单条完整证据对象 |
| writer | `write_report` | 写入 `report.md` 并实时执行 1–6 节证据状态矩阵校验 |
| writer | `read_report` | 分页读取报告用于自查 |
| writer | `edit_report` | 受控字面替换并重新校验，失败自动回滚 |

### 7.3 证据与报告状态矩阵约束

| `verification` | 允许的 `relations` | `quote` 要求 | `source_sha256` |
|---|---|---|---|
| `fulltext` | 非 `unknown`（禁止 `positive_evaluation + limitation`） | 非空，归一化后逐字为全文子串 | `text_sha256` |
| `abstract` | 仅非 fulltext-only 关系（不可标 `positive_evaluation` / `method_use` / `extension` / `limitation`） | 非空，逐字来自摘要 | `abstract_sha256` |
| `metadata_only` | 仅 `["unknown"]` 且 `needs_review=true` | 必须为空字符串 | `record_sha256` |

报告强校验（Writer 与 Finalizing 共用 `src/mcp_tools/report_rules.py`）：
- 必须包含第 1–6 节，第 7 节保留给人工复核分析；
- 正文中所有 `[E####]` 必须真实存在于当前会话 `evidence.json`；
- `needs_review` / `metadata_only` / `unknown` 仅允许出现在 `3.x.1`、`3.x.4`、第 5 节和第 6 节，严禁混入 `3.x.2` 正向结论或第 4 节高影响力观察。

---

## 8. 系统评测与对照实验（加分项 3）

评测基准位于 [`eval/f5tts_grounding_v1/`](eval/f5tts_grounding_v1/README.md)，以陈谐老师代表作 **F5-TTS（ACL 2025）** 的 12 篇真实后续引用论文（24 条成对主张，附 `pdf-lock.jsonl` SHA-256 锁定）构成冻结测试集：

### 8.1 已完成实证结果（同模型 `deepseek-v4.1-flash`、同预算、同 PDF）

| 对照实验 | 关键指标 | 基线组 | **citeAgent（全文组）** | 核心发现 |
|---|---|---|---|---|
| **全文访问消融** | 主张判断准确率 | 仅摘要：**20.8%**（5/24） | **100%**（24/24） | 摘要组 18 题因信息不足弃答，深入正文核查覆盖率大幅跃升 |
| **通用工具型智能体对照** | 摘录按声明来源与页码可回查率 | 通用助手：**87.5%**（21/24） | **100%**（24/24） | 通用组出现 **3 处页码偏移幻觉**（如第 10 页写成第 9 页）；citeAgent 编号回填消除位置幻觉且 **总 token 节省 34.3%** |

### 8.2 7 类引用意图消融与组员盲审一致性

```bash
# 运行 7 类引用意图多标签分类三组消融（abstract / fulltext / generic）
conda run --no-capture-output -n nlp python -m eval.f5tts_grounding_v1.run_intent_eval \
  --output runs/f5tts_intent_v1 --parallel 4

# 导出隐藏 GT 的 24 题组员独立盲审表
conda run -n nlp python -m eval.f5tts_grounding_v1.review_agreement \
  --export-blind runs/blind_review.csv

# 组员填完后计算双人独立复核 Cohen's κ 与关系一致性
conda run -n nlp python -m eval.f5tts_grounding_v1.review_agreement \
  --score-agreement runs/blind_review.csv
```

---

## 9. 轨迹不变量与离线审计

`src/verify.py` 会使用本机全文缓存复查短引、页码、参考文献区和文件哈希。自定义缓存路径时，请在运行审计时传入相同配置。缺少缓存的条目单列为无法复查。其他轨迹检查包括以下项目。

1. `events.jsonl` 的 `seq` 从 1 连续递增；`status.seq` 等于最后一条事件 seq。
2. 每条 `llm_call` / `tool_call` 的 `request_ref` / `response_ref` 精确指向 `llm_logs/<seq>.json` 与 `tool_logs/<seq>.json`。
3. 递归扫描所有日志防敏感密钥泄露（`SECRET_IN_LOG`），放行 `max_tokens` / `token_count` / `user_agent` 等安全字段。
4. 每次 LLM 请求携带 `User-Agent` 与 `x-opencode-session: <session_id>`。
5. `Conversation` 工具调用序列通过 `validate_messages`，`tool_call.type == "function"`。
6. `reasoning` 原文仅留存在 `llm_logs`，`events.jsonl` 的 `reasoning.ref` 指向实际字段。
7. 大工具返回可向模型截断，但 `tool_logs/<seq>.json` 必须留存完整响应。
8. `tool_call.mcp_request`、`mcp_request_sha256` 与 `tool_logs.request` 一致。
9. `status.budget` 与事件流重算完全一致（含 LLM/工具/API 用量）。
10. `max_agent_steps` 超限归类为 `INTERNAL`，与 `BUDGET_EXHAUSTED` 区分。
11. 仅唯一 `high` 置信度学者候选可自动选中；单候选 `medium`/`low` 也会暂停确认。
12. MCP 子进程严格绑定 `CITEAGENT_RUNS_DIR`、`CITEAGENT_CACHE_DIR`、`CITEAGENT_SESSION_ID`。
13. MCP server 仅写 `cache/` 及当前会话的 `evidence.json` / `report.md`。
14. 报告 `[E####]`、3.x 覆盖与状态矩阵由 `report_rules.py` 统一把关。
15. `api_usage` 包含失败的上游请求，缓存命中不重复计费。

---

## 10. 测试套件

```bash
conda run -n nlp python -m compileall -q src test
conda run -n nlp python -m pytest -q test eval/f5tts_grounding_v1/test_evidence_ids.py
# 303 passed
```

> 注：在未开启开发者模式的非管理员 Windows 环境下，`test/test_mcp_paths.py` 中 2 项 `os.symlink` 权限测试会报 `WinError 1314`；若 `%TEMP%` 存在访问限制，可附加 `--basetemp=.pytest_tmp`。

核心测试覆盖：

| 测试文件 | 覆盖范围 |
|---|---|
| `test_phase_a.py` | OpenAlex 服务端排序、ACL/OpenReview PDF 推导、跨版本全文降级、arXiv 标题反查、Unpaywall/CORE、`verify_scholar_prestige` 高/低置信度门控、可配置代表作角色策略、`focus`/`watchlist` 加权、唯一论文去重、`report.html` 导出与 XSS 防护、`disambiguate --resume` |
| `test_bonus_1_3.py` | `analyze_open_source_impact`（GitHub/HuggingFace/HN 聚合与噪声过滤）、`include_ecosystem` 流程与 HTML 渲染、7 类意图 F1 与克制诊断、Cohen's κ 与盲审表闭环、`evaluate_session_dir` 离线记分卡、`ecosystem`/`evaluate` CLI |
| `test_mcp_server_contract.py` | 真实 stdio 17 工具契约、JSON Schema、session 环境绑定 |
| `test_mcp_impact.py` | 引用作者含通讯作者策略、信号/tie-break、CSV 角色列、`author_assessment` 覆盖与头衔保留 |
| `test_fulltext_selection.py` / `test_mcp_fulltext.py` | 全文全局排名去重、双哈希、HTML 占位页拦截、解析链 |
| `test_mcp_evidence.py` / `test_mcp_writer.py` / `test_report_relations.py` / `test_recording_prompt.py` | 逐字 quote 校验、7 类关系语义、报告状态矩阵与冲突拦截 |
| `test_orchestrator.py` / `test_finalizing.py` / `test_verify.py` / `test_mcp_full_flow.py` | 端到端状态机、暂停/恢复、最终化、离线审计与本地 mock 全流程 |
| `eval/f5tts_grounding_v1/test_evidence_ids.py` | 评测集证据编号跨页定位与防篡改校验 |

---

## 11. 最近一次真实端到端运行参考（基线）

```text
session:        ses_e2e002（v0.3.0 基线）
目标学者:       陈谐（ORCID 精确匹配）
代表作:         F5-TTS (ACL 2025)，总被引 710，扫描/返回 40/10
证据与产物:     11 条证据（6 verified fulltext，5 metadata_only），report.md 19 KB
耗时与成本:     718s · 16 LLM calls · 344,078 tokens · 39 tool calls
校验结果:       completed / COMPLETED · verify ok: true
```

*该轮首次 `write_report` 因将 `metadata_only` 引用进正文正向小节被报告矩阵实时拦截，模型自查重写后第二次通过。下一轮将使用 v0.4.0 跑通 2–3 篇代表作并启用头衔核验、`include_ecosystem=true` 与 `report.html` 导出。*

---

## 12. 文档索引

- [`docs/version-history.md`](docs/version-history.md)：**全周期版本演进脉络（`v0.1.0` – `v0.5.0`，报告撰写素材）**
- [`docs/phase-a-and-bonus-upgrades.md`](docs/phase-a-and-bonus-upgrades.md)：**v0.4.0 完整升级说明（阶段 A + 加分项 1 + 加分项 3）**
- [`docs/homework.md`](docs/homework.md)：课程作业任务书与评分标准
- [`docs/current-flow.md`](docs/current-flow.md)：当前流程实现快照
- [`docs/mcp-contracts.md`](docs/mcp-contracts.md)：MCP 17 工具数据形状与契约
- [`docs/implementation.md`](docs/implementation.md)：Orchestrator 与核心模块实现说明
- [`docs/refs-and-academic-apis.md`](docs/refs-and-academic-apis.md)：参考项目与学术 API 调研
- [`eval/f5tts_grounding_v1/README.md`](eval/f5tts_grounding_v1/README.md)：F5-TTS 冻结评测基准、消融与对照实验说明
- `docs/history_docs/`：早期设计、历史交接与旧方案归档
