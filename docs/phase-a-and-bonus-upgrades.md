# citeAgent v0.4.0 升级文档：阶段 A 必做补齐 + 加分项 1 与加分项 3

> 更新日期：2026-12-12  
> 版本：`0.4.0`（在 `0.3.0 / HEAD ff8ea05` 基础上演进）  
> 测试结果（conda 环境 `nlp`，Python 3.11）：**303 passed**（含 `test/` 与 `eval/f5tts_grounding_v1/test_evidence_ids.py`；另 2 项旧 Windows 非管理员 `os.symlink` 用例受系统特权限制）  
> 前提约束：本系统按 **OpenAlex-only**（不依赖 S2）设计与验收，所有新增核心接口均为免 Key 公开接口，同时为后续前端设置窗口预留可选 Key / 邮箱配置槽位。

---

## 1. 升级总览（改进前后对照）

本轮升级围绕作业任务书的必做标准与两大非前端加分项展开，系统性地补齐了**报告格式、高声望引用者头衔核验、通讯作者边界、全文预印本回退、开源生态多维分析、7 类引用意图评测与离线记分卡**七大能力：

| 维度 | v0.3.0（改进前） | v0.4.0（改进后） | 核心代码位置 |
|---|---|---|---|
| **报告输出格式** | 仅 `report.md` | `report.md` + 离线自包含 `report.html`（可一键打印导出 PDF、点击 `[E####]` 侧栏溯源） | `src/core/report_html.py`, `src/core/phases.py` |
| **高声望引用者核验** | 仅 OpenAlex 数值代理，禁止声称头衔 | 新增 MCP 工具 `verify_scholar_prestige`（OpenAlex + ORCID + Wikidata + Wikipedia 免 Key 核验头衔与主页，按 `high/medium/low` 置信度严格门控） | `src/mcp_tools/search/prestige.py`, `src/mcp_tools/registry.py` |
| **作者角色策略** | 代表作与引用作者均按方案 C 排除纯通讯作者 | **双轨制**：代表作保留方案 C 默认（`work_author_role_policy` 可配）；引用论文纳入通讯作者，显式标注 `role` + `coauthor_caveat` 区分共著与个人显性评价 | `src/core/models.py`, `src/core/phases.py` |
| **全文获取链路** | 仅尝 `versions[0]`；无标题反查与顶会直链推导 | 支持**跨版本自动降级** + ACL Anthology / OpenReview / arXiv 直链推导 + **arXiv 标题反查** + **Unpaywall** + 可选 **CORE** | `src/mcp_tools/search/fulltext.py`, `src/mcp_tools/providers/{openalex,arxiv,unpaywall,bundle}.py` |
| **引用召回排序** | OpenAlex 无服务端排序，只在默认前 200 条里本地排 | OpenAlex `list_citations` 透传服务端 `sort=cited_by_count:desc` / `publication_year` | `src/mcp_tools/providers/openalex.py`, `src/mcp_tools/search/citations.py` |
| **可选输入与自主扩读** | 无关注方向/关注名单；Prompt 未显式引导扩读 | `SessionRequest` 新增 `focus` / `watchlist`（triage 自动加权）；Prompt 引导正文简略时扩大 `context_chars` 或读章节 | `src/core/models.py`, `src/core/phases.py` |
| **防重复计数与续跑** | 仅账本句级去重；`disambiguate` 只改状态 | 新增按唯一 citing paper 去重统计（`unique_citing_papers_*`）；CLI 支持 `disambiguate --resume` | `src/core/phases.py`, `src/__main__.py` |
| **加分项 1：开源生态** | 无 | 新增第 17 个 MCP 工具 `analyze_open_source_impact`（GitHub + HuggingFace + Hacker News）+ 独立 CLI `ecosystem` + HTML 生态卡片 | `src/mcp_tools/search/ecosystem.py`, `src/__main__.py` |
| **加分项 3：评测补强** | 仅 24 条二元主张核查 | 新增 7 类引用意图多标签指标与克制诊断、F5-TTS 7 类意图三组消融脚本、组员盲审与 Cohen's κ、端到端离线记分卡 `evaluate` | `src/eval_metrics.py`, `eval/f5tts_grounding_v1/{intent_ground_truth.jsonl,run_intent_eval.py,review_agreement.py}` |

---

## 2. 信息来源（网址接口）全景与配置槽位

系统当前整合了 **10+ 个免费/可选 Key 公开接口**，配置集中在 `config.example.json` 的 `providers` 区块（未来交互界面可直接映射为 Key/邮箱配置窗口）：

| 类别 | 接口 / 网址 | 鉴权与环境变量 | 用途 |
|---|---|---|---|
| **核心图谱** | OpenAlex (`https://api.openalex.org`) | 免 Key 可用；可选 `OPENALEX_API_KEY`、`OPENALEX_MAILTO` | 学者消歧、代表作、服务端排序被引、作者指标、OA 位置 |
| **预印本与直链** | arXiv API (`https://export.arxiv.org/api/query`) + PDF | 免 Key | arXiv ID 与标题反查公开预印本 PDF |
| **顶会直链推导** | ACL Anthology (`aclanthology.org/*.pdf`)、OpenReview (`openreview.net/pdf?id=...`) | 免 Key | 由 DOI / 着陆页直接推导 NLP/AI 顶会免费官方 PDF |
| **OA 补充** | Unpaywall (`https://api.unpaywall.org/v2/{doi}`) | 免 Key（配 `UNPAYWALL_EMAIL` 或复用 `OPENALEX_MAILTO`） | 按 DOI 发现合法 OA 机构库 PDF |
| **OA 扩展（可选）** | CORE API v3 (`https://api.core.ac.uk/v3/search/works`) | 可选 `CORE_API_KEY`（需开启 `providers.core.enabled`） | 机构知识库全文补充 |
| **头衔与声望核验** | Wikidata (`wikidata.org/w/api.php`)、ORCID (`pub.orcid.org/v3.0`)、Wikipedia REST Summary | 全部免 Key | 核验诺奖/图灵奖/院士/Fellow、个人主页与可回查来源 URL |
| **开源与社区生态** | GitHub REST (`api.github.com`)、HuggingFace Hub (`huggingface.co/api`，支持 `HF_ENDPOINT` 镜像)、Hacker News Algolia (`hn.algolia.com/api/v1`) | 免 Key 可用；可选 `GITHUB_TOKEN`、`HF_TOKEN` | 开源主仓库/衍生复用仓库、模型与数据集下载、Spaces 演示、技术社区讨论与工程落地信号 |
| **结构化解析（可选）** | 本地 GROBID (`CITEAGENT_GROBID_URL`) | 自部署可选 | PDF 结构化解析（未部署时默认 `PyMuPDF → pdftotext`） |

> 安全约束：所有密钥均只通过环境变量读取，配置文件中仅保存环境变量名称（如 `api_key_env` / `github_token_env`），不落盘真实密钥。

---

## 3. 新增 MCP 工具说明（15 → 17 个工具）

### 3.1 `verify_scholar_prestige`（学者身份、头衔与荣誉核验）

- **实现位置**：`src/mcp_tools/search/prestige.py::ScholarPrestigeVerifier`
- **输入契约**（`VerifyScholarPrestigeInput`）：`name`（必填）、`author_id`（可选）、`orcid`（可选）、`affiliation`（可选）。
- **核验链路**：
  1. 若传入 `author_id`，通过 OpenAlex 拉取 `orcid`、`affiliations` 与数值指标；
  2. 若获得 `orcid`，查询 ORCID Public API 提取个人主页（`researcher-urls`）、任职机构与公开荣誉（`distinctions`）；
  3. 查询 Wikidata：优先按 `haswbstatement:P496=<orcid>` 精确匹配（`identity_match_confidence="high"`），否则按姓名 + 机构重叠度 + 学术职业过滤（匹配成功为 `medium`，仅重名无机构重叠为 `low` 并设 `needs_disambiguation=true`）；
  4. 解析 `P166`（award received）、`P463`（member of）、`P108`（employer）、`P856`（official website）及 Wikipedia REST 摘要；
  5. **防幻觉门控**：仅 `high` / `medium` 置信度允许将头衔写入 `verified_honors` / `verified_memberships`；低置信度返回空列表与 `needs_disambiguation=true`。
- **分级标签（`prestige_tier`）**：`landmark_award`（诺奖/图灵奖/菲尔兹奖等） > `academy_fellow`（国内外院士） > `society_fellow`（IEEE/ACM/ACL/AAAI/ISCA Fellow 等） > `top_institution_or_high_metrics` > `unverified`。
- **边界提示**：每条返回均固定附带 `coauthor_caveat`，提醒共著/通讯署名不等同于个人显性评价。

### 3.2 `analyze_open_source_impact`（开源与社区生态影响力）

- **实现位置**：`src/mcp_tools/search/ecosystem.py::EcosystemImpactAnalyzer`
- **输入契约**（`AnalyzeOpenSourceImpactInput`）：`paper_title`（必填）、`paper_id`、`keywords`、`scholar_name`、`repo_url`、`max_results`（1–20，默认 5）。
- **核心逻辑**：
  1. 自动从论文标题提取方法简称（如 `F5-TTS: A Fairytaler...` → `F5-TTS`），并做严格相关性过滤，屏蔽高星无关噪声仓库；
  2. 区分 `primary_repo`（主仓库候选）与 `downstream_repos`（社区衍生、封装、插件与代码复用项目）；
  3. 同步拉取 HuggingFace Models / Datasets / Spaces 与 Hacker News 讨论，自动识别工程落地信号（`inference_runtime`、`deployment_packaging`、`workflow_plugin`、`edge_or_realtime`、`fine_tune_or_derivative`、`live_community_demo`）；
  4. 生成表述克制的 `summary_zh`、可回查 `evidence_urls` 与 `caveat`（声明为即时快照，不替代正文引用核查）。
- **接入方式**：
  - 流程自动触发：在 `request.json` 中设置 `scope.include_ecosystem = true`，`EnrichingImpactPhase` 会为每篇代表作自动分析并写入 `ecosystem.json`、`citations.json`、`manifest.json` 与 `report.html`；
  - Agent 自主调用：`RECORDING_EVIDENCE` 阶段允许按需调用；
  - 独立 CLI：`python -m src ecosystem --title "..." --scholar "..." [--output eco.json]`。

---

## 4. 全文跨版本降级与作者角色双轨制

### 4.1 全文来源链与自动降级

来源优先级（`_SOURCE_ORDER`）：

```text
local_pdf → acl_anthology_pdf → openreview_pdf → openalex_pdf → unpaywall_pdf → arxiv_pdf → core_pdf → s2_full_document
```

行为升级：
- 未显式指定 `version` 时，`FulltextService.get_fulltext()` 按 `_version_rank`（`published → accepted → submitted → arxiv → s2`）**顺序遍历所有可用版本**；
- 当主来源（如出版商 `published` PDF 返回 403 或 HTML 占位页）全部失败时，自动触发 `DefaultProviderBundle.fallback_fulltext_sources()`：执行 **arXiv 标题反查**（要求归一化标题精确匹配或 token Jaccard ≥ 0.9 且年份差 ≤ 2）、**Unpaywall** 与可选 **CORE**，显著减少因出版商付费墙导致的 `metadata_only`。

### 4.2 作者角色策略双轨制

- **目标学者代表作筛选（`SelectingWorksPhase`）**：
  - 默认维持方案 C（`scope.work_author_role_policy = "plan_c"`：第一作者或非通讯共同作者）；
  - 同时开放 `"include_corresponding"` 与 `"any"` 配置，方便针对导师/PI 通讯代表作灵活调整。
- **引用论文高影响力作者核验（`EnrichingImpactPhase` / `RecordingEvidencePhase` / `FinalizingPhase`）**：
  - 纳入通讯作者（PI / 团队负责人），为每位作者写入明确角色标签 `role`（`first_and_corresponding` / `first` / `corresponding` / `coauthor` / `unknown`）；
  - 通讯作者命中阈值时追加 `corresponding_author_high_impact` 信号，并写入 `notable_authors` 与 `coauthor_caveat`；
  - `_backfill_author_assessment()` 在确定性覆盖 OpenAlex 指标时，**保留** Agent 通过 `verify_scholar_prestige` 写入的 `prestige_verifications`；
  - `evidence.csv` 末尾新增 5 列（总计 34 列）：`author_role`、`notable_author`、`notable_author_role`、`author_honors`、`prestige_sources`。

---

## 5. 可选输入、唯一论文去重与离线 HTML/PDF 报告

- **可选输入**：`SessionRequest` 新增 `focus`（关注方向/问题，支持字符串或字符串列表）与 `watchlist`（关注引用者/机构名单）。triage 阶段命中 `focus` 加 `+1.0`、命中 `watchlist` 加 `+2.0`，并透传至证据记录、报告写作与 `manifest.json`。
- **唯一引用论文去重计数**：`_unique_citing_stats()` 按规范 `citing_paper_id`（缺失时回退归一化标题+年份）去重，向 `manifest.json` 与 `citations.json` 的 `coverage` 写入 `unique_citing_papers_total`、`unique_citing_papers_verified`、`unique_citing_papers_positive`、`prestige_verified_count`，防止同一论文多条摘录被重复计为多份独立支持。
- **离线自包含 `report.html`**：`FinalizingPhase` 调用 `src/core/report_html.py::render_report_html()` 输出零外部依赖的 `report.html`：
  - 顶部展示学者名、数据源模式、关注方向/名单与 **打印 / 导出 PDF** 按钮（内置 `@media print` 样式）；
  - 展示 6 项核心覆盖 KPI 卡片与（若有数据）开源生态卡片；
  - 左侧目录导航，正文中所有 `[E####]` 渲染为交互徽章，点击打开右侧**证据溯源抽屉**（显示主张、关系标签、核查状态、高亮原文短引、页码/章节、头衔核验结果、来源链接、SHA-256 哈希与共著提示）；
  - 全量 HTML 转义与脚本安全编码，防止原始内容注入。
- **CLI 续跑**：`python -m src disambiguate --session <id> --author-id <aid> --resume [--stop-after PHASE]` 可一步完成人工消歧并恢复执行。

---

## 6. 评测与一致性补强体系（加分项 3）

| 工具 / 数据 | 位置 | 用途与命令 |
|---|---|---|
| **7 类引用意图自动评测库** | `src/eval_metrics.py` | 提供 `score_intent_predictions()`（Exact Match、Jaccard、Micro/Macro-F1、正向二分类 F1、克制违规诊断）、`compute_cohens_kappa()`、`evaluate_session_dir()` 与 `format_session_scorecard_md()` |
| **F5-TTS 7 类意图标准集** | `eval/f5tts_grounding_v1/intent_ground_truth.jsonl` | 将 F01–F12 严格映射到 `citeAgent` 7 类 `Relation` 词表 |
| **7 类意图三组消融脚本** | `eval/f5tts_grounding_v1/run_intent_eval.py` | `conda run -n nlp python -m eval.f5tts_grounding_v1.run_intent_eval --output runs/f5tts_intent_v1 --parallel 4`（对比 `abstract` / `fulltext` / `generic`） |
| **组员盲审与 Cohen's κ** | `eval/f5tts_grounding_v1/review_agreement.py` | `--export-blind blind.csv` 导出隐藏 GT 的 24 题盲审表；`--score-agreement blind.csv` 计算双人独立复核 Cohen's κ 与分歧列表 |
| **端到端离线记分卡 CLI** | `src/__main__.py` | `conda run -n nlp python -m src evaluate --session runs/ses_xxx --markdown runs/ses_xxx/scorecard.md` |

---

## 7. 测试与验证记录

新增测试文件：
- `test/test_phase_a.py`（11 项）：OpenAlex 服务端排序、ACL/OpenReview/arXiv PDF 推导、跨版本降级与 arXiv 标题反查、Unpaywall/CORE、`verify_scholar_prestige` 高/低置信度门控、可配置代表作角色策略、`focus`/`watchlist` 加权与头衔保留、唯一论文去重、`report.html` 导出与 XSS 防护、`disambiguate --resume`。
- `test/test_bonus_1_3.py`（8 项）：`analyze_open_source_impact` 全链路聚合与噪声过滤、`include_ecosystem` 流程集成与 HTML 渲染、`evaluate_session_dir` 离线记分卡、F5-TTS 7 类意图 GT 词表一致性、克制违规诊断、Cohen's κ 与盲审表闭环、`ecosystem`/`evaluate` CLI 解析。

同步更新测试：
- `test/test_mcp_server_contract.py`（更新至 17 个 MCP 工具契约校验）
- `test/test_mcp_impact.py`（同步引用作者纳入通讯作者的新口径）

全量验证命令（Windows 下如遇 `%TEMP%` 权限限制可附加 `--basetemp`）：

```powershell
conda run -n nlp python -m pytest test eval/f5tts_grounding_v1/test_evidence_ids.py -q
# 303 passed（注：Windows 非管理员未开开发者模式时 test_mcp_paths.py 中 2 项 os.symlink 用例会触发 WinError 1314）
```
