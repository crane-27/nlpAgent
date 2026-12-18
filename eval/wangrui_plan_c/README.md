# 王瑞 Plan C 端到端消融

四组均由 `python -m src run` 创建独立会话，再由会话内部调用本仓库的 MCP 工具。输入采用上海交通大学王瑞及 ORCID `0000-0001-8007-2503`，通过正式学者检索入口解析，未提供论文或引文候选清单。Plan C 允许第一作者及非通讯共同作者，过滤非第一位的通讯作者。请求中的代表作上限为 2，候选和全文额度见 [request.json](request.json)。实验关闭跨会话全文缓存复用，每组使用单独的缓存目录。

| 条件 | 改动 |
| --- | --- |
| `full` | 正式分阶段流程 |
| `abstract` | 全文篇数和下载次数都设为 0。继续运行正式分阶段流程与证据校验 |
| `generic` | 正式分阶段流程。证据核查阶段使用通用研究助理提示，自行构造摘录和位置。保留该阶段的工具列表、候选权限、存证校验及后续报告生成 |
| `single` | 将身份、选文、检索、证据和写报告要求放入同一个系统提示。一个持续对话接受完整 MCP 工具列表。代表作和候选额度由该对话执行，证据与报告继续走正式工具的校验 |

在仓库根目录，激活 `nlp` 环境，使用同一个配置和同一模型运行。每次复跑请更换会话 ID 前缀。

```powershell
python eval/wangrui_plan_c/run.py full --session-id ses_wangplanC2full
python eval/wangrui_plan_c/run.py abstract --session-id ses_wangplanC2abstract
python eval/wangrui_plan_c/run.py generic --session-id ses_wangplanC2generic
python eval/wangrui_plan_c/run.py single --session-id ses_wangplanC2single
python -m eval.wangrui_plan_c.summarize ses_wangplanC2 --output runs/wangrui_plan_c/metrics.json
```

每组会话目录下保留报告、证据、调用日志与状态。精确输入及该组全文缓存保存在 `runs/wangrui_plan_c/<session-id>/`。自动汇总直接读这些文件，不额外调用模型或检索工具。

报告校验检查证据编号与报告规则。全文短引回查使用正式校验器，在该组缓存的原始解析文本里重新定位短引并校验定位和哈希。分母为登记的全文短引，分母为 0 时指标不适用。它衡量可溯源性，语义是否充分支持主张需要另行审核。正向文献计数使用系统标出的已校验全文证据，按「代表作、后续引用文献」去重。没有独立标注的王瑞引用意图真值，本实验不计算引用意图分类准确率。

四组各自真实选择代表作、检索并排序候选。先查看各组实际选择了哪些作品和候选，再对比共有作品。整个流程汇总包含代表作筛选差异；本批每个条件运行一次。

## 2026-12-17 运行结果

实验基于 `main` 的 `1a3e2ba` 及本目录对应的消融改动。四组均使用 `deepseek-v4.1-flash` 和 OpenAlex-only 模式。四份报告及完整过程日志均通过对应校验。

| 条件 | 全文证据条数 | 原文短引回查 | 系统登记的正向文献数 | 人工复核确认的正向文献数 | LLM 调用 | 累计 tokens | 耗时 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 原流程 | 3 | 3/3 | 0 | 0 | 29 | 846,964 | 7 分 56 秒 |
| 仅摘要与元数据 | 0 | 不适用 | 0 | 0 | 13 | 253,571 | 6 分 58 秒 |
| **通用证据智能体** | 5 | 5/5 | **1** | **0** | 23 | 642,033 | 7 分 58 秒 |
| 极简 Harness | 4 | 4/4 | 1 | 1 | 30 | 1,981,796 | 8 分 42 秒 |

### 同篇论文对照：WIND 的基线复用被误计为方法采用

原流程与通用组入选的两篇代表作相同，成功取得正文的三篇引用论文也相同。两组使用同一个模型和同一套存证校验，证据核查提示不同。WIND 同时在引言讨论了王瑞论文中的实例加权工作，并在实验中复用了该论文曾采用的 Ensemble 对比基线。

| 核查方 | 原始判断及依据 | 是否计入王瑞论文的方法采用 |
| --- | --- | --- |
| 原流程 | [E0003](../../runs/ses_wangplanC1217full/evidence.json) 从 WIND 引言提取传统实例加权方法的背景讨论，登记为 `background`。 | 否 |
| 通用证据智能体 | [E0003](../../runs/ses_wangplanC1217generic/evidence.json) 从 Table 4 摘录 `Ensemble (Wang et al., 2017)` 及准确率 91.55，登记为 `method_use`。同组另有 E0002 记录引言中的背景与局限。 | 是，构成本组唯一的正向记录 |
| 人工复核 | WIND §3.3「Baselines」明确说明 Ensemble 在 Wang et al. (2017) 中本身用作对比基线。Table 4 报告的是 WIND 把这条基线迁移到情感分类任务后的结果。 | 否，可记录为复用对比基线 |

**通用组的短引能够逐字回查，归因仍然出错。** 表格中的作者名和实验分数支持「使用了 Ensemble 基线」，单凭这行表格无法证明「采用了王瑞论文提出的实例加权方法」。正式组在同一份全文上保留了有依据的背景判断，避免了这一次假阳性。正式组也未单独记录基线复用。原始证据和报告完整保留，人工复核仅反映在上表的复核计数中。这一案例展示了两种核查提示在同一篇论文上的区别，样本规模不足以据此估计整体误判率。 [WIND 原文，§3.3 与 Table 4](https://aclanthology.org/2021.findings-acl.209.pdf)

### 其余两项对照

四组共有代表作是 *Relational Graph Attention Network for Aspect-based Sentiment Analysis*。原流程和通用组的第二篇都是 *Instance Weighting for Neural Machine Translation Domain Adaptation*。仅摘要组选了 RAFT，极简组选了 SG-Net。四组实际纳入的代表作均可通过作品工具返回的署名字段核对 Plan C。

- **全文访问**。仅摘要组的全文工具调用为 0，四条记录中两条是摘要背景证据，两条是元数据待复核。共有的 R-GAT 各有一条。原流程对该作取得一条可回查的正文局限性讨论。本次对照体现了全文对引用用途核查的作用。
- **极简 Harness**。同一对话每轮向模型提供全部 17 个 MCP 工具，正式组分阶段，每轮最多提供 7 个。极简组实际取得四篇正文，`E0002` 的 KGAN 案例分析第 10 页明确报告 R-GAT 在特定样例上强于两种上下文基线，支持限定性的正面评价。原流程核查了不同的 R-GAT 引用论文。极简组在本次运行的 token 消耗约为原流程的 2.34 倍。 [KGAN 所读版本](https://arxiv.org/pdf/2201.04831)

原始产物位于 `runs/ses_wangplanC1217full/`、`runs/ses_wangplanC1217abstract/`、`runs/ses_wangplanC1217generic/` 和 `runs/ses_wangplanC1217single/`。每个目录都有 `report.html`、`evidence.csv` 和 `events.jsonl`。指标汇总见 `runs/wangrui_plan_c/metrics.json`。

???????? [?????](ablation_results.md) ? [?? JSON](results/metrics.json)?????????????? Markdown ????? CSV ????

- [???](results/full/)
- [???????](results/abstract/)
- [???????](results/generic/)
- [?? Harness](results/single/)

## 旧版基线复跑

[查看 72452c1 加 OpenAlex 补丁的复跑结果](results-72452c1/README.md)。

## 三份 ZIP 固定全文候选复现

[最新三学者消融及验证说明](../zip_ablation/README.md)。
