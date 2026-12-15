# citeAgent 版本演进脉络（v0.1.0 – v0.5.0）

> 整理日期：2026-12-12  
> 依据来源：仓库 `git log` 全部提交记录、`docs/` 与 `docs/history_docs/` 历史文档、`eval/f5tts_grounding_v1/` 实验结果。  
> 用途：供课程设计报告（6–8 页 PDF）的「系统设计与迭代演进」章节及课堂答辩直接引用。

---

## 一、版本演进全景速览表

| 版本号 | 日期 | 阶段定位 | 对应 Commit / 文档 | 关键规模指标（工具 / 测试） | 核心突破（解决的痛点） |
|---|---|---|---|---|---|
| **`v0.1.0`** | 2026-12-05 | 文献调研与概念设计 | `docs/refs-and-academic-apis.md`、`docs/history_docs/initialPlan.md`（v0.1 概念） | 设计草案 | 调研 OpenScholar / PaperQA2 / STORM / SciCite 与四大接口，确立“搜索–记录–写入”三层解耦与实证反幻觉路线 |
| **`v0.2.0`** | 2026-12-05 | 契约冻结与控制面实现 | `956c0dd` → `0c19ca4` → `bc0f03d`、`docs/history_docs/initialPlan.md`、`docs/mcp-contracts.md` | 控制面 + 校验器 | 冻结会话协议与状态机，实现 `Orchestrator`、`ToolLoop`、`BudgetTracker`、原子存储与离线轨迹审计器 `verify.py` |
| **`v0.3.0`** | 2026-12-05 | MCP 闭环与首次真实 E2E | `c7867f9` → `56abf85` → `1665b4b`、`docs/history_docs/handover.md`、`docs/implementation.md` | 14 工具 / 180 passed | 落地 stdio MCP Server、SQLite 缓存、全文解析、逐字证据账本与报告矩阵；首次真实跑通陈谐 F5-TTS（`ses_e2e002`）并修复 HTML 假 PDF 误判 |
| **`v0.3.1`** | 2026-12-07 ~ 12-08 | OpenAlex-only 转型与预富集 | `7a5d029` → `5a56f49`、`docs/history_docs/openalex-grobid-plan.md` | 15 工具 / 198 passed | 面对 S2 不可用，硬关闭 S2 避免空跑；新增 `get_authors` 批量指标工具，重排阶段在 triage 前做 `ENRICHING_IMPACT` 预富集 |
| **`v0.3.2`** | 2026-12-08 | 精度精修与关系语义防线 | `d72d3ca` → `ecd7e51` → `43ba1a0`、`docs/next-round-tasks.md`、`docs/current-flow.md` | 15 工具 / 282 passed | 代表作分页 + 方案 C 角色过滤 + mega-author 回源；全文全局排序去重；7 类 relation 语义定义与三层冲突拦截 |
| **`v0.3.3`** | 2026-12-10 | 冻结评测基准与对照实验 | `ff8ea05`、`eval/f5tts_grounding_v1/` | 15 工具 / 282+4 passed | 构建 F5-TTS 12 篇 / 24 题 SHA-256 锁定评测集：全文消融 **20.8% → 100%**；对照通用智能体回查 **87.5% → 100%** 且省 **34.3%** token |
| **`v0.4.0`** | 2026-12-12 | 必做补齐 + 加分项 1 & 3 | 当前工作区、`docs/phase-a-and-bonus-upgrades.md`、`README.md` | **17 工具 / 303 passed** | 新增免 Key 头衔核验与开源生态工具；双轨角色策略（引用纳入通讯作者）；跨版本全文降级与服务端引用排序；离线交互 `report.html`/PDF；7 类意图评测、Cohen's κ 盲审与离线记分卡 |
| **`v0.5.0`** *(规划)* | 待定 | 交互看板 + 终版实机交付 | 计划阶段 B(UI) + C + D | 17 工具 + Web UI | 本地可视化交互看板（Key 配置窗 + 引用图谱 + 一键溯源）、多篇代表作真实运行归档、组员盲审实测、报告 PDF 与答辩 PPT |

---

## 二、逐版本演进脉络详解（可直接提炼入报告）

### `v0.1.0` — 文献调研与架构立项（2026-12-05）

- **背景与起点**：针对学术评价中“高被引 ≠ 实质正向影响”及通用大模型易脱离原文幻觉的痛点，系统调研 `refs/` 下 4 个代表性项目（OpenScholar、PaperQA2、STORM、SciCite）及 4 类学术接口（Semantic Scholar、OpenAlex、GROBID、arXiv），形成 [`docs/refs-and-academic-apis.md`](refs-and-academic-apis.md)。
- **关键结论**：现有开源框架虽具备“检索 → 重排 → 生成”骨架，但普遍缺失**程序化的逐字原文归因与引用事实校验**。据此确立 `citeAgent` 的核心架构思想——将**确定性数据抓取**与**智能体自主核查决策**分层，划分“搜索 / 记录 / 写入”三层职责。

---

### `v0.2.0` — 协议冻结与控制面基石（2026-12-05）

- **对应提交**：`956c0dd`（Repo Init）、`0c19ca4`（Core Implement）、`bc0f03d`（Core Bugfix）
- **核心产出**：
  - 编写可执行契约草案 [`docs/history_docs/initialPlan.md`](history_docs/initialPlan.md) 与 [`docs/mcp-contracts.md`](mcp-contracts.md)，冻结会话目录协议、错误码、事件流与报告状态矩阵；
  - 实现控制面核心：`Orchestrator` 状态机（含人工消歧暂停 `NEEDS_DISAMBIGUATION`）、`ToolLoop`、`Conversation`（含 reasoning 回放与工具序列校验）、`SessionStore`（原子写 + 连续 `seq` 事件流）、`BudgetTracker`（多维预算熔断）；
  - 实现离线审计校验器 `src/verify.py`，确立 17 条轨迹与防密钥泄露不变量。

---

### `v0.3.0` — MCP 全链路闭环与首次真实端到端跑通（2026-12-05）

- **对应提交**：`c7867f9`（MCP Implement）、`56abf85`（MCP Bugfix）、`1665b4b`（E2E finished and MCP Bugfix 2）
- **核心产出**：
  - 落地单进程 stdio MCP Server（14 个工具），完成 OpenAlex / arXiv / S2 适配、SQLite 缓存、SSRF/限流/熔断防护、`PyMuPDF → pdftotext → GROBID` 解析链、`EvidenceService` 逐字子串 + SHA-256 强校验、`WriterService` 报告 1–6 节状态矩阵实时拦截与 `FinalizingPhase`；
  - **首次真实端到端跑通**陈谐老师代表作 F5-TTS（`runs/ses_e2e002`：11 条证据、19 KB 报告、`verify ok: true`），实战修复了“出版商 HTML 下载页被误解析为 PDF”和 `record_evidence` 哈希组合歧义，回归测试达 **180 passed**（详见 [`docs/history_docs/handover.md`](history_docs/handover.md)）。
- **暴露的新问题**：真实运行暴露 5 个瓶颈——① 无 S2 Key 时空跑降级；② 缺少引用作者影响力指标；③ 代表作与全文筛选规则偏粗；④ 报告正文对 `background` 的归类偏宽；⑤ 全文获取覆盖率仅 5/10。

---

### `v0.3.1` — 彻底转向 OpenAlex-only 与作者指标预富集（2026-12-07 ~ 2026-12-08）

- **对应提交**：`7a5d029`（Disable S2 function added）、`5a56f49`（OpenAlex based author info added）
- **核心产出**：
  - 结合 [`docs/history_docs/openalex-grobid-plan.md`](history_docs/openalex-grobid-plan.md) 完成数据源可行性评估，将系统正式转型为 **OpenAlex-only 主架构**（无 `S2_API_KEY` 时零 S2 请求，且在报告与 `manifest.json` 透明披露 `provider_mode="openalex_only"`、`contexts_available=false`）；
  - 新增第 15 个 MCP 工具 `get_authors`（批量 50 ID 查询作者 h-index / 总引用 / 机构）；
  - 重构阶段顺序为 `COLLECTING_CITATIONS → ENRICHING_IMPACT → TRIAGING_CITATIONS`，在 triage 前对预富集池注入作者/论文指标，引入 `openalex_only_v1` 打分公式，并修正 `is_influential` 缺失语义（写入 `null` 而非误标 `false`）。

---

### `v0.3.2` — 角色筛选、全局全文去重与三层关系语义防线（2026-12-08）

- **对应提交**：`d72d3ca`（Final Improve First Commit）、`ecd7e51`（Final Improve Bugfix）、`43ba1a0`（request json update）
- **核心产出**（详见 [`docs/next-round-tasks.md`](next-round-tasks.md) 与 [`docs/current-flow.md`](current-flow.md)）：
  - **代表作筛选升级**：分页扫描最多 500 篇，在 `max_works` 截断前执行角色过滤（方案 C），并针对 OpenAlex mega-author 截断（`is_authors_truncated`）实现单作品回源补全；
  - **全文名额全局公平分配**：取消按代表作顺序消耗额度，改为跨代表作全局排序 + 按 canonical citing `paper_id` 去重，同一论文只抓一次且失败自动清理脏字段；
  - **7 类引用关系三层防线**：在 `RECORDING_EVIDENCE` Prompt、`schemas.py` + `evidence.py` 写入层与 `report_rules.py` 章节矩阵三层同时约束 7 类 `Relation` 与矛盾关系拦截；
  - **工程健壮性加固**：统一 `canonical_paper_id` / `canonical_author_id`、`author_assessment` 确定性回填、清理 OpenAlex 无效 `homepage` 消歧残留，测试跃升至 **282 passed**。

---

### `v0.3.3` — 冻结评测基准与消融/通用智能体实证对照（2026-12-10）

- **对应提交**：`ff8ea05`（Add F5-TTS citation verification evaluation）
- **核心产出**（详见 [`eval/f5tts_grounding_v1/README.md`](../eval/f5tts_grounding_v1/README.md)）：
  - 围绕陈谐老师代表作 F5-TTS 构建 **12 篇引用论文 × 2 条对立主张 = 24 题**的冻结评测集（附 `pdf-lock.jsonl` SHA-256 校验），实现程序化证据编号（`A###`/`S###`）自动回填原文与页码；
  - **核心模块消融（仅摘要 vs 可查全文）**：主张判断正确率由 **20.8%（5/24）跃升至 100%（24/24）**，验证深入正文核查的不可替代性；
  - **同模型同后端对照（通用工具型智能体 vs citeAgent）**：两者主张判断均为 24/24，但通用组出现 **3 处 PDF 页码偏移幻觉**（声明位置回查率仅 **87.5%**），而 citeAgent 达到 **100%** 回查忠实度且 **总 token 消耗降低 34.3%**（305,953 → 201,067）。

---

### `v0.4.0` — 阶段 A 必做全面达标 + 加分项 1 & 3 补强（2026-12-12）

- **对应文档**：[`docs/phase-a-and-bonus-upgrades.md`](phase-a-and-bonus-upgrades.md)（当前代码工作区）
- **核心产出**：
  - **报告交付格式达标**：新增 `src/core/report_html.py`，`FinalizingPhase` 自动输出离线自包含 `report.html`（含目录、KPI 卡片、点击 `[E####]` 侧栏溯源与一键打印 PDF）；
  - **高声望引用者头衔核验落地**：新增第 16 个 MCP 工具 `verify_scholar_prestige`（OpenAlex + ORCID + Wikidata + Wikipedia 免 Key 核验诺奖/图灵奖/院士/Fellow 与个人主页），配合置信度门控与 `coauthor_caveat`；
  - **作者角色双轨制**：代表作保留方案 C 默认（`work_author_role_policy` 可配），引用论文高影响力核验**纳入通讯作者**（解决大牛 PI 通讯引用被误滤问题），`evidence.csv` 扩展至 34 列；
  - **信息源与全文覆盖率跃升**：OpenAlex `list_citations` 启用服务端排序；`get_fulltext` 改为跨版本自动降级，新增 ACL Anthology / OpenReview 直链推导、arXiv 标题反查、Unpaywall OA 与可选 CORE API v3；
  - **可选输入、去重与 CLI 完善**：支持 `focus` / `watchlist` 可选输入与 triage 加权、正文简略扩读引导、唯一引用论文去重计数（`unique_citing_papers_*`）以及 `disambiguate --resume` 一键续跑；
  - **加分项 1（开源与社区生态）**：新增第 17 个 MCP 工具 `analyze_open_source_impact`（GitHub + HuggingFace + Hacker News）与独立 CLI `ecosystem`，并在 `report.html` 集成生态展示卡片；
  - **加分项 3 补强**：新增 `src/eval_metrics.py`（7 类引用意图多标签 P/R/F1、克制违规诊断、Cohen's κ、端到端离线记分卡 CLI `evaluate`）、`intent_ground_truth.jsonl`、`run_intent_eval.py` 与组员盲审脚本 `review_agreement.py`；
  - **测试验收**：搭建 `nlp`（Python 3.11）环境，全量测试通过 **303 passed**。

---

### `v0.5.0` — ChatGPT 风格交互前端 `CiteTrace`（加分项 2 落地，2026-12-14）

- **核心产出**：
  - **零新增依赖 Web 架构**：新增 `src/web/`（`server.py`、`runner.py`、`query_parser.py`、`settings_store.py`）及静态前端 `src/web/static/`（`index.html`、`styles.css`、`app.js`），通过 `python -m src web` 启动。
  - **ChatGPT 极简交互与双主题**：首屏居中自然语言输入即直接开跑，支持可隐藏历史调研侧边栏（直接读取 `runs/<session_id>/`，兼容 CLI 会话）、浅色极简留白与暗黑模式切换、左下角设置弹窗（LLM / 可选数据源 Key / 邮箱 / 默认范围与角色策略 / 阈值，敏感密钥落盘至 gitignored `.citeagent.secrets.json` 且仅返回脱敏预览）。
  - **实时思考过程与 4 视图结果工作区**：SSE 实时推送 9 阶段进度、自主决策亮点与同名学者内联消歧续跑；报告中 `[E####]` 一键唤出右侧原文溯源抽屉；交互式 SVG 展示“学者 → 代表作 → 引用论文/高声望学者”关系图谱；集成开源生态卡片与单篇快速查询、可筛选证据表、离线 `evaluate_session_dir` 记分卡及多格式导出。
  - **测试验收**：新增 `test/test_web.py`（7 项测试），全量回归 **310 passed**（conda `nlp`）。

---

### `v0.5.x`（收官交付）— 实机多篇代表作归档与课程汇报

1. **终版实机验证与归档**：以陈谐老师为目标运行 `max_works=2~3`（启用头衔核验、`include_ecosystem=true`、跨版本全文降级与 `report.html`），跑通 7 类意图三组消融并由第二位组员完成盲审计算 Cohen's κ，输出 `verify` + `evaluate` 全绿记分卡。
2. **最终提交物打包**：6–8 页课程设计报告 PDF（含附录调研报告与证据表）、脱敏原始产物与人工修正标注、代码运行包与课堂汇报 PPT。

---

## 三、写进课程报告时的推荐叙事主线（4 句话概括）

1. **从“能跑通”到“真可靠”（`v0.1.0 → v0.3.0`）**：先冻结 MCP 与轨迹审计契约，跑通端到端链路，用逐字校验、SHA-256 锚定与报告矩阵堵住生成式幻觉。
2. **从“依赖 S2”到“OpenAlex-only 精修”（`v0.3.1 → v0.3.2`）**：直面真实 API 受限现实，重构为 OpenAlex 主架构并引入作者角色过滤、全局全文去重与 7 类关系三层约束。
3. **用实证证明系统价值（`v0.3.3`）**：构建 F5-TTS 冻结评测集，量化证明全文核查（20.8% → 100%）与编号回填机制（消除通用 Agent 3 处页码偏移、回查 87.5% → 100%、省 34.3% token）的显著收益。
4. **向“完整学者影响力系统”迈进（`v0.4.0 → v0.5.0`）**：补齐免 Key 学术头衔核验、跨版本全文降级、开源/社区生态多维影响、离线交互 HTML/PDF 报告与 7 类意图/一致性评测体系，最终以可视化交互看板收官。
