# 引用影响力调查：陈露（Lu Chen，上海交通大学计算机学院）

## 1 调研范围与方法

**请求设定**：`identity_mode=directory`（名录模式），学者原始输入为姓名 `交大计算机 陈露`，ORCID、机构、主页与别名均为空；年份窗口 2015–2026；`target_paper_id=null`（未指定单篇目标论文）；`max_works=2`、`max_citations_per_work=4`、`max_fulltexts=3`、`triage_top_k=3`、`max_citation_scan_per_work=16`、`citation_sort=citation_count`；`provider_mode=openalex_only`、`s2_enabled=false`。

**执行流程**：

1. 以请求中的姓名原值调用 `resolve_faculty`。首次返回连接错误（`NOT_FOUND`，`ConnectError`，`retryable=false`），单次重试后成功，取得名录档案、ORCID 与 DBLP 出版题名清单。
2. 以名录给出的 ORCID `0000-0001-8687-4806` 调用 `search_scholars`，返回唯一候选 `openalex:A5100605093`，`match.confidence=high`，理由是「ORCID 精确匹配」。
3. 以 OpenAlex 作者 ID 调用 `list_author_works`（2015–2026，按被引量降序，共 26 条），逐条与名录 DBLP 题名交叉核对。
4. 对选定的两篇代表作调用 `get_paper` 核实元数据，再用 `list_citations`（`sort=citation_count`，`scan_limit=16`，`limit=4`）取引用方。
5. 对 3 篇引用方论文调用 `get_fulltext` / `search_within_paper` 定位引用语境，其余引用方按摘要或元数据记录。

**方法限制（重要）**：本会话 `s2_enabled=false`、`provider_mode=openalex_only`，**引用接口未提供引用语境（`contexts_available=false`、`intents` 为空、`is_influential=null`）**。因此所有关系判断均来自被引论文摘要或引用方全文中检索到的原文片段，未依赖任何预置引用语境字段。引用关系由模型结合检索片段判断，不代表人工通读全文。

## 2 学者消歧与代表作

**身份确认**：名录返回学者为 Lu Chen（别名「陈露」），机构 Shanghai Jiao Tong University，ORCID `0000-0001-8687-4806`，官方档案 `cs.sjtu.edu.cn/cse/PeopleDetail.aspx?id=423`，DBLP 人物页 `dblp.org/pid/69/157-2`。ORCID 在学术库中精确匹配到唯一作者 `openalex:A5100605093`，消歧成立，可继续调查。

**需要注意的身份混淆**：`openalex:A5100605093` 的作者档案合并了多个同名研究者，其 `affiliations` 含 16 个机构（含医学、铁路、电网等单位），返回作品中混入运筹学/物流方向的同名论文，例如「A multi-compartment vehicle routing problem in cold-chain distribution」（75 次引用）与「An inverse optimization approach for a capacitated vehicle routing problem」（51 次引用）。这些题名**均不在**名录 DBLP 题名清单中，且学科方向与陈露的对话系统/语义解析/大模型研究方向不符，故判定为同名他人作品并在选材时剔除。这属于工具层面的作者档案污染，而非名录判定错误。

**代表作选择**：在 2015–2026 窗口内，按被引量降序逐条与 DBLP 题名核对，通过核对的作品中，按「保留第一作者与非纯通讯共同作者」的署名规则筛选后，取 `max_works=2`：

| 序号 | 代表作 | paper_id | 年份 | 被引量 | 陈露署名 | DBLP 题名核对 |
|---|---|---|---|---|---|---|
| 3.1 | AgentGraph: Toward Universal Dialogue Management With Structured Deep Reinforcement Learning（IEEE/ACM TASLP） | `doi:10.1109/taslp.2019.2919872` | 2019 | 52 | 第一作者，非通讯（通讯为末位 Kai Yu） | 命中 |
| 3.2 | Structured Dialogue Policy with Graph Neural Networks（COLING） | `openalex:W2882101086` | 2018 | 36 | 第一作者，非通讯（通讯为末位 Kai Yu） | 命中 |

**因署名规则被排除的更高被引作品（透明说明）**：同一批核对通过的作品中，被引量更高的两篇因陈露仅为中间署名且为**唯一通讯作者**（纯通讯）而被排除，未纳入本次逐篇分析：
- WebSRC: A Dataset for Web-Based Structural Reading Comprehension（EMNLP 2021，146 次引用）——第一作者 Xingyu Chen，陈露为中间作者且唯一 `is_corresponding=true`；
- ShadowGNN: Graph Projection Neural Network for Text-to-SQL Parser（NAACL 2021，80 次引用）——第一作者 Zhi Chen，陈露为中间作者且唯一 `is_corresponding=true`。

若后续希望覆盖其引用影响，应把它们作为独立目标论文重新发起调查。此为选材口径造成的覆盖缺口，已在第 5 节计入限制。

**版本说明（DBLP 正式记录 vs 引用方所列早期版本）**：3.1 在 DBLP 名下有正式出版记录（TASLP），但引用方 LGESQL 的参考文献列的是早期 arXiv 版本 `CoRR abs/1905.11259`，正文标注为「Chen et al., 2019a」[E0003]；无 DOI 的 3.2 由 OpenAlex 记录（`openalex:W2882101086`，无 DOI/arXiv 标识），其正式出版信息（COLING 2018, pages 1257–1268）可见于引用方参考文献条目 [E0005]。

## 3 逐篇被引分析

### 3.1 AgentGraph（TASLP 2019，52 次引用，第一作者）

目标论文经 `get_paper` 核实：`doi:10.1109/taslp.2019.2919872`，含 arXiv 1905.11259 版本。引用检索返回 `total=50`、`scanned=16`、`returned=4`、`deduped=0`。

#### 3.1.1 检索覆盖

按 `citation_sort=citation_count` 取前 4 篇引用方：Reinforcement learning algorithms: A brief survey（ESWA 2023）[E0006]、LGESQL（ACL 2021，277 次引用）[E0003]、RioGNN（TOIS 2021）[E0007]、Schema-Guided Multi-Domain DST with Graph Attention Networks（AAAI 2020，175 次引用）[E0001]。其中全文可取 2 篇（SST、LGESQL），另 2 篇仅有元数据、无可判断语境 [E0006][E0007]。接口未提供任何引用语境字符串，覆盖依赖自采全文，故 `scanned=16` 中另有 12 篇未取用。

#### 3.1.2 实质性正向

本次取得的全文语境中**未发现**对 AgentGraph 的正面评价、收益报告或有效性验证性陈述。最接近的表述来自 AAAI 2020 的 SST，仅把该工作与 2018 年同类工作并列为「图神经网络已应用于对话策略优化」的例子 [E0001]；该句为背景性列举，不含效果评价，按规则不构成 `positive_evaluation`。因此本节结论为「无实质性正向证据」，而非「无引用」。

#### 3.1.3 背景/局限/数据复用

- **背景**：SST 在正文中把 AgentGraph（2019）与 COLING 2018 工作合并列举为 GNN 用于对话策略优化的既有工作 [E0001]。
- **背景**：LGESQL 在 Related Work 把该工作（按早期 arXiv 版本标注为 2019a）归入「类似思路已被采用于」对话状态跟踪等任务的图结构建模范畴 [E0003]。需注意该归类把对话管理/策略工作放到了 DST 语境下，属引用方的概括，不宜据此认为目标论文做过 DST 实验。
- **局限 / 数据复用**：已取得全文的两条引用均未指出该工作的局限、失败复现，也未提及复用其数据集或评测设置（PyDial 18 任务）；两类关系在本次可读文本中均无证据 [E0001][E0003]。

#### 3.1.4 未核查/限制

- ESWA 的强化学习综述（ESWA 2023）记录 `abstract=null`，且未分配到全文配额，无法判断引用语境，标记为需复核 [E0006]。
- RioGNN（TOIS 2021）未分配全文配额，`contexts_available=false`，关系无法判断，标记为需复核 [E0007]。其摘要仅描述自身多关系图神经网络机制，未提及 AgentGraph，故不据摘要推断。
- 其余 46 篇引用方（未扫描部分）完全未核查。

### 3.2 Structured Dialogue Policy with Graph Neural Networks（COLING 2018，36 次引用，第一作者）

目标论文经 `get_paper` 核实：`openalex:W2882101086`，作者为 Lu Chen、Bowen Tan、Sishan Long、Kai Yu，与 LGESQL 参考文献条目一致 [E0005]。引用检索返回 `total=34`、`scanned=16`、`returned=4`、`deduped=0`。

#### 3.2.1 检索覆盖

按被引量取前 4 篇引用方：Graph Neural Networks for NLP: A Survey（FnT ML 2023）[E0008]、Neural Approaches to Conversational AI（FnT IR 2019，490 次引用）[E0005]、LGESQL（ACL 2021，277 次引用）[E0004]、SST（AAAI 2020，175 次引用）[E0002]。全文可取 2 篇（Neural Approaches to Conversational AI、LGESQL），1 篇仅有元数据 [E0008]。与 3.1 存在 2 篇重合引用方（LGESQL、SST），已按不同引用论文分别记录。

#### 3.2.2 实质性正向

**未发现**实质性正向证据。最接近的语境是 SST 把该工作列为 GNN 对话策略优化的既有工作 [E0002]，以及 LGESQL 将「类似思路」概括为已被对话策略学习采用 [E0004]；两者均为相关工作的归类表述，未报告收益或验证性结论，故不构成 `positive_evaluation`。

#### 3.2.3 背景/局限/数据复用

- **背景**：SST 以「Chen et al. 2018b」引用该文，与 AgentGraph 一并作为 GNN 用于对话策略优化的例子 [E0002]。
- **背景**：LGESQL 在 Related Work 中以「Chen et al., 2018」引用该文，列入「类似思路已被采用于对话策略学习」的图神经网络相关工作 [E0004]。
- **背景**：在《Neural Approaches to Conversational AI》的 arXiv 提交版全文中仅检索到参考文献条目，正文无对应讨论句，属书目性引用 [E0005]。
- **局限 / 数据复用**：已取得的全文语境未指出该文局限，也未提及复用其数据或实验设置；两类关系在本次可读文本中均无证据 [E0002][E0004][E0005]。

#### 3.2.4 未核查/限制

- Graph Neural Networks for NLP: A Survey 未分配全文配额，`contexts_available=false`，摘要未提及目标论文，标记为需复核 [E0008]。
- 《Neural Approaches to Conversational AI》取到的是 arXiv 提交版本，正式发表版可能含正文讨论，本次未能比对两版差异 [E0005]。
- 其余 30 篇引用方（未扫描部分）完全未核查。

## 4 高影响力引用者观察

本节仅依据已核实（verified）的证据描述引用文献层面的可见度，**不涉及任何个人头衔或荣誉**，也不把论文观点归于个人。

- 两篇代表作都被 LGESQL（ACL 2021，自身被引 277 次）与 SST（AAAI 2020，自身被引 175 次）同时引用，且两篇引用方分属文本到 SQL 与对话状态跟踪两个不同方向，说明影响跨越了原始任务边界，但均停留在相关工作列举层面 [E0001][E0002][E0003][E0004]。
- 被引形式呈现「综述/书目性覆盖」特征：在《Neural Approaches to Conversational AI》的 arXiv 提交版中，目标论文只出现在参考文献列表，正文无对应讨论句 [E0005]。
- 同一引用方常把两篇代表作合并引用（SST 以「2018b; 2019」并列，LGESQL 在同一句内并列 2018 与 2019a），提示二者的影响力在引用实践中被当作同一研究脉络处理，而非相互独立的贡献 [E0001][E0002][E0003][E0004]。

上表所述被引量均为检索时 OpenAlex 报告的**引用方自身**指标，用于说明引用来源的体量，不作为对陈露本人的作者层面评价。本次**未**引用任何作者层级指标（h-index、总被引等）：学术库返回的作者档案存在同名合并问题（见第 2 节），其聚合指标不能安全归给本人，故不采用。

## 5 覆盖统计与限制

| 项目 | 设定上限 | 实际完成 |
|---|---|---|
| 名录身份查证 | — | 1 次成功（另 1 次连接错误，单次重试） |
| 学术库作者确认 | — | 1 个候选，ORCID 精确匹配，confidence=high |
| 窗口内作品核对 | 全部 | 26 条逐一对照 DBLP 题名 |
| 选定代表作 | 2 | 2 |
| 引用记录扫描 | 16/篇 | 3.1：scanned=16（total 50）；3.2：scanned=16（total 34） |
| 纳入引用论文 | 4/篇 | 3.1：4 篇；3.2：4 篇；去重后 6 篇 |
| 全文获取 | 3 | 3（SST、LGESQL、Neural Approaches to Conversational AI） |
| 证据条目 | — | 8（5 条 fulltext 已验证，3 条 metadata_only 需复核） |

**关系分布**：`background` 5 条（E0001–E0005）；`unknown` 3 条（E0006–E0008）；`positive_evaluation`、`method_use`、`extension`、`data_reuse`、`limitation` 均为 0 条。

**主要限制**：

1. **引用语境缺失**：本会话禁用 Semantic Scholar，OpenAlex 路径不返回引用语境与引用意图（`contexts_available=false`），所有关系均依赖自采摘要/全文片段；未取得全文或摘要的引用方只能记为 `unknown` 并待复核，包括 ESWA 强化学习综述 [E0006]、RioGNN [E0007]、GNN for NLP 综述 [E0008]。
2. **全文配额**：`max_fulltexts=3` 全部用于 SST、LGESQL 与《Neural Approaches to Conversational AI》，导致上述三条引用无法判断，这直接压低了 `method_use`/`extension` 的可检出概率 [E0006][E0007][E0008]。
3. **选材口径缺口**：按「保留第一作者与非纯通讯共同作者」规则，被引量更高的 WebSRC（146 次引用）与 ShadowGNN（80 次引用）因陈露为唯一通讯作者的中间署名而被排除，本次报告不覆盖其引用影响（见第 2 节）。
4. **作者档案合并污染**：`openalex:A5100605093` 混入运筹学同名论文，已按 DBLP 题名剔除；但无法排除其余未核对作品中的少量同名噪声，亦因此不采用任何作者层级聚合指标。
5. **重复引用方**：LGESQL 与 SST 同时引用两篇代表作，分别作为独立证据记录，不计入「不同引用论文」的全文上限。
6. **语境内没有正向证据不代表无正向影响**：已核实的 5 条证据全部为背景性引用 [E0001][E0002][E0003][E0004][E0005]，但这只反映本次可读文本与配额下的检出结果。

## 6 证据表

| evidence_id | 目标论文 | 引用论文 | verification | relations | 摘要性结论 | 状态 |
|---|---|---|---|---|---|---|
| E0001 | AgentGraph (2019) | SST, AAAI 2020 (`doi:10.1609/aaai.v34i05.6250`) | fulltext | background | 与 COLING 2018 工作合并列举为 GNN 对话策略优化例子 | verified |
| E0002 | Structured Dialogue Policy with GNN (2018) | SST, AAAI 2020 (`doi:10.1609/aaai.v34i05.6250`) | fulltext | background | 「Chen et al. 2018b」列入 GNN 对话策略优化既有工作 | verified |
| E0003 | AgentGraph (2019) | LGESQL, ACL 2021 (`doi:10.18653/v1/2021.acl-long.198`) | fulltext | background | Related Work 将早期 arXiv 版（2019a）归入「类似思路已被采用」 | verified |
| E0004 | Structured Dialogue Policy with GNN (2018) | LGESQL, ACL 2021 (`doi:10.18653/v1/2021.acl-long.198`) | fulltext | background | 「Chen et al., 2018」列入对话策略学习的相关工作 | verified |
| E0005 | Structured Dialogue Policy with GNN (2018) | Neural Approaches to Conversational AI (`doi:10.1561/1500000074`) | fulltext | background | 仅见参考文献条目，正文无讨论句 | verified |
| E0006 | AgentGraph (2019) | Reinforcement learning algorithms: A brief survey (`doi:10.1016/j.eswa.2023.120495`) | metadata_only | unknown | 引用语境不可判断，需人工复核 | **未验证 / needs_review** |
| E0007 | AgentGraph (2019) | RioGNN, TOIS 2021 (`doi:10.1145/3490181`) | metadata_only | unknown | 引用语境不可判断，需人工复核 | **未验证 / needs_review** |
| E0008 | Structured Dialogue Policy with GNN (2018) | GNN for NLP: A Survey (`doi:10.1561/2200000096`) | metadata_only | unknown | 引用语境不可判断，需人工复核 | **未验证 / needs_review** |
