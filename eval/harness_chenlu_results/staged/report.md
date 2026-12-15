# Lu Chen（上海交通大学）代表作被引分析报告

## 1 调研范围与方法

调查年份为 2015–2026，数据模式为 provider_mode=openalex_only，s2_enabled=false。
每篇代表作最多保留 4 篇候选，选取前 3 篇，跨代表作去重后最多尝试获取 3 篇全文。
OpenAlex-only 模式按摘要线索、被引量、被引百分位及年份计算候选分数。

对候选池中的署名作者核对全名和论文署名机构，机构有差异时可补查 DBLP 题名和任职记录。已核实头衔的论文优先，其余按同组分数排序。头衔仅用于安排核查顺序。名录覆盖有限。

- [AAAI Fellow](https://aaai.org/about-aaai/aaai-awards/the-aaai-fellows-program/elected-aaai-fellows/)，解析出 379 条记录
- [ACL Fellow](https://www.aclweb.org/portal/content/acl-fellows-2024)，解析出 9 条记录
- [英国皇家学会院士](https://royalsociety.org/news/2024/05/new-fellows-2024/)，HTTP request failed: ConnectError
- [诺贝尔奖得主](https://api.nobelprize.org/2.1/laureates?limit=1500)，HTTP request failed: ConnectError

## 2 学者消歧与代表作

输入为「交大计算机 陈露」。[校方页面](https://cs.sjtu.edu.cn/cse/PeopleDetail.aspx?id=423)与[DBLP 作者记录](https://dblp.org/pid/69/157-2)指向 Lu Chen，机构为 Shanghai Jiao Tong University，ORCID 为 0000-0001-8687-4806。
研究主页与 DBLP 有 14 条按规范化题名去重的匹配记录。该数量用于身份核对。代表作从学术库作者记录按年份、作者角色与 DBLP 题名筛选，去重后按被引量排序。以下链接指向该作者在 DBLP 收录的版本，早期版本的署名可能有差异。

- [AgentGraph: Toward Universal Dialogue Management With Structured Deep Reinforcement Learning](https://dblp.org/rec/journals/taslp/ChenCTLGY19)，扫描 16 条，返回 4 条。
- [Structured Dialogue Policy with Graph Neural Networks](https://dblp.org/rec/conf/coling/ChenTLY18)，扫描 16 条，返回 4 条。

## 3 逐篇被引分析

### 3.1 AgentGraph: Toward Universal Dialogue Management With Structured Deep Reinforcement Learning

#### 3.1.1 检索覆盖

- 引用方总量 50，按 `citation_count` 降序扫描 16 条，返回 4 条进入核查；其中 3 条在本次证据集中落地为 E0001、E0002、E0004，另 1 条返回记录未落地为证据条目（见 3.1.4）。
- 覆盖说明：本节覆盖 3 条证据（E0001、E0002、E0004），其中 2 条为全文核查（E0002、E0004），1 条仅有元数据（E0001）；扫描覆盖率 16/50 = 32%，未扫描部分不作任何关系判定。

#### 3.1.2 实质性正向

本节覆盖 3 条证据（E0001、E0002、E0004）：**未发现实质性正向引用**。两条可读全文的引用语境均为在相关工作/应用举例段落中把 AgentGraph 作为「图神经网络用于对话策略优化/状态追踪」的例证之一 [E0002][E0004]，均未复用其结构化深度强化学习框架、未在其模型上做改进、未使用其数据或指标作为对比基线。据此对 AgentGraph 的引用形态判定为**背景性归类**，不足以支撑「方法被继承或推进」的结论。

#### 3.1.3 背景/局限/数据复用

- LGESQL（ACL 2021）在 Related Work 讨论异构图神经网络时写明，类似思路已被用于对话状态追踪（Chen et al., 2020b, 2019a）、对话策略学习（Chen et al., 2018）与文本匹配等任务以处理异构输入，其中 `2019a` 即 AgentGraph；引用位置为第 9 页相关工作段 [E0002]。该段落在功能上是**领域谱系列举**，与 LGESQL 的 text-to-SQL 主线方法无技术继承关系 [E0002]。
- SST（AAAI 2020）在结论附近的举例句中把「对话策略优化（Chen et al. 2018b; 2019; 2018a）」列为 GNN 的 NLP 应用之一，其中 `2019` 参考文献条目即 AgentGraph，并给出期刊卷期页码 [E0004]。同样是**应用清单式引用**，未见方法层面的借用 [E0004]。
- 局限提示：两条背景引用均来自对话/图神经网络相邻领域，说明 AgentGraph 在「GNN + 对话」谱系中被稳定识别为早期代表工作 [E0002][E0004]；但引用片段未出现任何性能对比、超参设定或数据集沿用描述，故**不能据现有证据推断其数据或实验设置被复用** [E0002][E0004]。

#### 3.1.4 未核查/限制

- **E0001（RioGNN, TOIS 2021）为未核查项**：该引用方仅有 OpenAlex 元数据（`version = metadata_only`，`status = needs_review`），摘要与元数据中未见对 AgentGraph 的引用语境；全文本地缓存与在线获取均失败（`search_within_paper` 报 NOT_FOUND、`get_fulltext` 对 published 与 accepted 版本均返回 FULLTEXT_UNAVAILABLE），关系标记为 `unknown`，本节不对其作任何关系结论 [E0001]。
- 返回的 4 条引用方记录中有 1 条未落地为证据条目，该缺口的具体引用语境未核查。
- 扫描窗口为最高被引 16 条，长尾引用方（共 34 条未扫描）未被检查，因此本节结论仅适用于已扫描窗口，不可外推为全部 50 条引用的关系分布。

### 3.2 Structured Dialogue Policy with Graph Neural Networks

#### 3.2.1 检索覆盖

- 引用方总量 34，按 `citation_count` 降序扫描 16 条，返回 4 条进入核查；其中 3 条落地为证据（E0003、E0005、E0006），另 1 条未落地为证据条目（见 3.2.4）。
- 覆盖说明：本节覆盖 3 条证据（E0003、E0005、E0006），全部为全文核查（`verification = fulltext`、`status = verified`）；扫描覆盖率 16/34 = 47%，未扫描部分不作关系判定。

#### 3.2.2 实质性正向

本节覆盖 3 条证据（E0003、E0005、E0006）：**未发现实质性正向引用**。三条可读语境均为把该文列为「GNN 在对话任务中的应用」或「多关系/异构图编码」的示例 [E0003][E0005][E0006]，无一条描述方法继承、指标对比或实验设置沿用。故对该文的引用形态同样判定为**背景性归类**。

#### 3.2.3 背景/局限/数据复用

- LGESQL 在 Related Work 同一段落中把 `Chen et al. 2018`（即该 COLING 论文）列为借鉴元路径/异构图注意力思路处理异构输入的对话策略学习工作，属谱系举例 [E0003]。
- SST（AAAI 2020）的举例句 `dialogue policy optimization (Chen et al. 2018b; 2019; 2018a)` 把该文（`2018b`）与 AgentGraph（`2019`）并列，作为 GNN 用于对话策略优化的例证 [E0005]；与 3.1.3 中同一引用方对 AgentGraph 的处理构成一对「同段落双引用」。
- GNN for NLP 综述给出更强的定位表述：GNN 已被成功应用于包括对话状态追踪（Chen et al., 2018b, 2020a）在内的多种对话系统任务，并把该文列为该方向代表工作之一 [E0006]；该综述另在「不同边类型的多关系图编码」处以该文为例 [E0006]。
- **局限与需注意之处**：（a）综述的语境把 `2018b` 描述为对话**状态追踪**方向的代表工作，而被引论文题名为对话**策略**学习 [E0006]，引用方归类与被引论文主题存在偏差，故本节坚持按「背景」而非「方法被沿用」定性；（b）E0006 的定位信息（第 68 页）标注的章节名为 `7.2.4 COMMUNITY QUESTION ANSWERING`，与引用句所处的对话系统论述不一致，章节标签存在错配风险，属引用片段定位层面的限制 [E0006]；（c）三条引用均无数据集复用、无基线对比描述，故**不能推断数据复用或性能继承** [E0003][E0005][E0006]。

#### 3.2.4 未核查/限制

- 引用来源版本差异：E0006 的全文来源为 arXiv 预印本（`version = submitted`，https://arxiv.org/pdf/2106.06090），而其发表载体为 Foundations and Trends® in Machine Learning（2023）[E0006]。预印本与正式发表版的参考文献表、章节编号可能不同，因此本报告中该条的页码/章节定位不能直接迁移到正式版；正式版对应语境未核查。
- 返回的 4 条引用方记录中有 1 条未落地为证据条目，该条引用语境未核查。
- 未扫描的 18 条引用方（共 34 条）未被检查，长尾中是否存在实质性正向引用未知。
- 引用方作者表中的同名 "Lu Chen" 身份未确认（见 2.4），故本节不评估是否存在自引 [E0002][E0004]。

## 4 高影响力引用者观察

本节仅纳入全文核查通过的引用方，陈述论文层面的可核查指标与载体，不涉及任何个人头衔；官方头衔来自独立名录，不参与以下判断。

- 载体分布：已通过全文核查的引用方分别发表于 ACL（Long Papers）、AAAI 与 Foundations and Trends® in Machine Learning [E0002][E0004][E0006]，均处于对话系统、图神经网络与 NLP 的交叉方向；仅元数据或待核查的引用方不计入本节。
- 引用方影响力（OpenAlex 指标）：LGESQL 被引 277 次、百分位 100 [E0002]；SST 被引 175 次、百分位 99 [E0004]；GNN for NLP 综述被引 505 次、百分位 100 [E0006]。
- 观察：两篇代表作的已核查引用方集中在「GNN 应用于对话」与「异构/多关系图建模」两条脉络上，且高被引引用方多以清单式背景引用出现 [E0002][E0004][E0006]；这提示代表作的可见度主要体现在领域谱系定位，而非方法层面的直接对比。该观察仅基于本轮 5 条全文证据与 8 条返回记录，不构成对全部被引的概括。
- 同名风险提示：LGESQL 与 SST 的作者表中均出现带独立 OpenAlex ID 的 "Lu Chen" [E0002][E0004]，若二者与目标作者为同一人，则上述「引用方影响力」实质为自引语境；该身份问题未核查，故本节不作自引/他引的区分结论。

## 5 覆盖统计与限制

### 5.1 统计

| 指标 | AgentGraph | Structured Dialogue Policy | 合计 |
| --- | --- | --- | --- |
| 引用方总量（total） | 50 | 34 | 84 |
| 已扫描（scanned） | 16 | 16 | 32（38.1%） |
| 返回进入核查（returned） | 4 | 4 | 8 |
| 落地为证据条目 | 3（E0001、E0002、E0004） | 3（E0003、E0005、E0006） | 6 |
| 全文核查（verified / fulltext） | 2 | 3 | 5 |
| 仅元数据、待核查（metadata_only / needs_review） | 1（E0001） | 0 | 1 |
| 实质性正向 | 0 | 0 | 0 |
| 背景 | 2 | 3 | 5 |
| 未知 | 1 | 0 | 1 |

- **数据源模式**：`provider_mode = openalex_only` 且 `s2_enabled = false`，即 **OpenAlex-only**；本报告不含 S2 contexts、S2 intents，引用语境全部来自 PDF 全文定位片段（5 条）与元数据（1 条）。
- **关系分布**：6 条证据中背景 5 条、未知 1 条、实质性正向 0 条；因此「代表作被后续工作实质性继承」在本轮证据下**不成立**，只能陈述为「以背景性谱系引用为主」[E0002][E0003][E0004][E0005][E0006]。
- **证据落地缺口**：两篇代表作各返回 4 条引用方记录，但各只有 3 条落地为证据条目，共 2 条返回记录未形成可核查语境。
- **官方名录**：4 个名录中 2 个成功（AAAI Fellow 379 条、ACL Fellow 9 条），2 个失败（英国皇家学会院士、诺贝尔奖得主，均为 `ConnectError`）；失败名录对应的头衔类别本次未覆盖，官方头衔一律不取自 OpenAlex 字段。

### 5.2 限制

1. **扫描窗口限制**：按 `citation_sort = citation_count` 仅扫描每篇最高被引 16 条，合计覆盖 32/84（38.1%），长尾引用方（52 条）完全未检查，可能存在未被发现的实质性正向或数据复用型引用。
2. **全文可得性限制**：E0001 在摘要/元数据层面无引用语境，且 `search_within_paper` 与 `get_fulltext`（published 与 accepted 两个版本）均失败，关系判定只能停留为 `unknown` [E0001]。
3. **版本限制**：E0006 使用 arXiv 预印本（`submitted`）全文，正式发表版（FnT ML 2023）语境未核查 [E0006]；代表作正式版的作者序列亦未与出版社元数据逐项核对（见 2.3）。
4. **元数据质量限制**：引用方作者表的机构字段存在明显合并噪声（单条记录混入数十个无关机构），同名作者 ID 不一致 [E0002][E0004]，使自引/他引区分与作者层面聚合均不可靠。
5. **方法限制**：关系判定基于片段 + 参考文献条目的模型判断，未做全库人工通读；背景与实质性正向的边界依赖片段是否出现方法继承、基线对比或数据沿用的明确表述。

## 6 证据表

| 证据 ID | 被引代表作 | 引用方 | 核查状态 | 引用关系 | 说明 |
| --- | --- | --- | --- | --- | --- |
| E0001 | AgentGraph（`doi:10.1109/taslp.2019.2919872`） | Reinforced Neighborhood Selection Guided Multi-Relational Graph Neural Networks（TOIS 2021, `doi:10.1145/3490181`） | metadata_only / needs_review（未验证） | unknown（未验证） | 全文不可得：search_within_paper 报 NOT_FOUND，get_fulltext 对 published 与 accepted 版本均返回 FULLTEXT_UNAVAILABLE；摘要与元数据中未见引用语境，**未验证** |
| E0002 | AgentGraph（`doi:10.1109/taslp.2019.2919872`） | LGESQL（ACL 2021, `doi:10.18653/v1/2021.acl-long.198`） | fulltext / verified | background | 第 9 页 Related Work 第 9 段，异构图 GNN 用于对话状态追踪/策略学习/文本匹配的谱系列举，`2019a` 即 AgentGraph；参考文献给出 6 位作者 |
| E0003 | Structured Dialogue Policy with GNN（`openalex:W2882101086`） | LGESQL（ACL 2021, `doi:10.18653/v1/2021.acl-long.198`） | fulltext / verified | background | 与 E0002 同段落，(Chen et al., 2018) 被列为对话策略学习的异构输入处理例子；参考文献 4 位作者 |
| E0004 | AgentGraph（`doi:10.1109/taslp.2019.2919872`） | Schema-Guided Multi-Domain DST with GAT（AAAI 2020, `doi:10.1609/aaai.v34i05.6250`） | fulltext / verified | background | 第 7 页举例句 `dialogue policy optimization (Chen et al. 2018b; 2019; 2018a)`，`2019` 条目给出 TASLP 27(9):1378–1391 卷期页码 |
| E0005 | Structured Dialogue Policy with GNN（`openalex:W2882101086`） | Schema-Guided Multi-Domain DST with GAT（AAAI 2020, `doi:10.1609/aaai.v34i05.6250`） | fulltext / verified | background | 与 E0004 同句，`2018b` 条目为 COLING 2018, 1257–1268 |
| E0006 | Structured Dialogue Policy with GNN（`openalex:W2882101086`） | GNN for NLP: A Survey（FnT ML 2023, `doi:10.1561/2200000096`） | fulltext / verified（来源为 arXiv 预印本 `submitted` 版本） | background | 第 68 页把 (Chen et al., 2018b) 列为 GNN 用于对话状态追踪的代表；章节标签 `7.2.4 COMMUNITY QUESTION ANSWERING` 与引用句主题不一致，页码/章节不宜迁移至正式版；**未验证**（仅限预印本与正式版对应关系） |
