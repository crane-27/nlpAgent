# 基础实现 · 从学者到引用证据

[文档目录](README.md) · [配置与运行](setup.md) · [拓展实现](extensions.md)

以“哪些系统实际采用了 F5-TTS”为例，调研的起点是作者名下的 F5-TTS，核查对象是后来引用这篇论文的工作。F5-TTS 自己的参考文献指向更早的研究，不能回答这个问题。

![九阶段引用核查流程](figures/fig2_citetrace_workflow.png)

[编排器](../src/core/orchestrator.py)保存阶段状态，按阶段划分可用工具并检查预算。[阶段实现](../src/core/phases.py)负责准备候选、执行规则和启动模型对话。[工具循环](../src/core/tool_loop.py)把工具结果交回模型，记录请求、响应和消耗。图中二次审稿、独立性审计和生态检索均为可选能力。

<a id="selection"></a>

## 1–2　确认身份，筛选代表作

1. **学者消歧**（`RESOLVING_SCHOLAR`）。请求至少提供姓名或 ORCID，可附机构、别名和主页。结合候选的 ORCID、姓名和机构核对身份。遇到无法安全区分的候选时，状态变成 `NEEDS_DISAMBIGUATION`，等待用户在网页或命令行确认。
2. **代表作筛选**（`SELECTING_WORKS`）。从学者发表记录中分页取回作品，按年份和署名条件过滤、去重，再选择最多 `max_works` 篇。检查 `citations.json` 的 `selection` 可了解筛选过程。

| `work_author_role_policy` | 当前主分支的行为 |
|---|---|
| `plan_c`（默认） | 保留第一作者，包括同时担任通讯作者者。排除明确标为通讯作者的非首位作者，其余共同作者保留 |
| `include_corresponding` / `any` | 不限制署名角色。三份最终实验使用前者 |

作者顺序与共同第一作者声明是不同字段。不能仅凭作者排在第二位或通讯标记推断共同第一作者身份。

<a id="retrieval"></a>

## 3–5　检索后续论文，确定阅读顺序

| 阶段 | 主要操作 | 如何核对 |
|---|---|---|
| `COLLECTING_CITATIONS` | 逐篇查找引用该代表作的后续论文，按时间范围过滤、合并重复记录 | 查看各作品的 `scanned`、`returned` 和 `candidates` |
| `ENRICHING_IMPACT` | 为候选补充论文和作者指标，可另查独立性与开源生态 | 查看作者位置、机构、指标可得性和来源 |
| `TRIAGING_CITATIONS` | 综合摘要措辞、年份、被引量、关注方向等信号排序。更关注可能使用目标方法的论文，降低泛综述的优先级 | 查看候选的 `triage_score`、`selected` 和排序依据 |

OpenAlex 使用 `cites:` 查询。编排层可以补充发起带线索的检索，但[当前适配器](../src/mcp_tools/providers/openalex.py)不会把 `search` 拼进被引列表的标题与摘要过滤器。重复查询可能没有新增候选。OpenAlex 模式下缺少现成的引用意图和正文上下文，排序只决定先读什么。

## 6　取得全文并记录失败原因

`FETCHING_FULLTEXT` 在代表作间轮流分配阅读机会。先检查可复用缓存，再在可用来源中按优先级尝试本地 PDF、ACL Anthology、OpenReview、OpenAlex、Unpaywall、arXiv、CORE。实际可用来源取决于论文标识、访问权限和配置。[全文服务](../src/mcp_tools/search/fulltext.py)负责取得版本与解析文本，[解析器](../src/mcp_tools/parsers.py)保留可供回查的位置。

| 参数 | 计数方式 |
|---|---|
| `max_fulltexts` | 成功取得的不同论文数，含缓存命中 |
| `max_fulltext_downloads` | 本轮新获取尝试的上限，包括失败尝试。缓存命中不消耗此额度 |
| `fulltexts_per_work` | 每篇代表作首轮的阅读目标，后续可补读 |
| `fulltext_backfill` | 允许候补。首轮后仍有预算时，可针对缺乏正向证据的代表作补读未尝试候选 |

例如，陈露会话取得了 54 篇不同论文的全文，其中 13 篇来自缓存，41 篇由本次成功获取。另有 32 次尝试失败。按目标作品分别统计，54 篇全文覆盖 61 对引用关系。下载尝试、唯一论文和引用配对不能混算。

<a id="evidence"></a>

## 7　定位原句，判断引用关系

`RECORDING_EVIDENCE` 通过方法名、作者年份或编号定位正文。编号式引用需要回查参考文献对应的目标，再回到正文阅读前后句。只有参考文献条目时，无法由此推断具体用途。

| 标签 | 判断依据 | 单独计入正向 |
|---|---|---|
| `method_use` | 作者说明采用、实现或复现了目标方法 | 是 |
| `extension` | 明确基于目标工作扩展、修改或改进 | 是 |
| `positive_evaluation` | 对目标作出明确肯定，或具体报告其收益 | 是 |
| `data_reuse` | 使用数据集、评测划分或实验设置 | 否 |
| `background` | 相关工作、普通基线列举或技术背景 | 否 |
| `limitation` | 指出局限、负面对比或失败复现 | 否 |
| `unknown` | 材料不足，留待复核 | 否 |

正向统计同时要求 `verification=fulltext` 和 `status=verified`。同一条记录中 `unknown` 必须单独出现，明确正面评价与局限不能并列。不同句子支持不同关系时，应分别保留证据。

**容易混淆的例子**　“模型在 WebSRC 上取得新成绩”能说明基准被使用。要将它计为对 WebSRC 的明确肯定，还要找到直接评价基准本身的文字。哈希和位置能证明原文出处，评价对象仍需阅读上下文判断。

## 8–9　写作、复检与导出

`WRITING_REPORT` 根据[写作规则](../src/skills/academic_report_writer.md)生成六节报告，依次说明范围、学者与代表作、逐篇分析、高影响力引用者、覆盖限制和证据表。[报告校验器](../src/mcp_tools/report_rules.py)检查证据编号、所在章节和状态。报告不符合规则时，写入工具返回问题供模型修订。

`FINALIZING` 复检报告并导出会话产物。打开 `report.html` 查看原句，或用 `evidence.csv` 逐行分析。核验时先检查会话终态，再看[轨迹与短引回查](setup.md#verify)。某一代表作没有找到正向证据，只能说明当前材料未提供充分支持。
