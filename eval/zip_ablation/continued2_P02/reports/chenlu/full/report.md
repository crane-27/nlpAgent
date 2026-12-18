# 陈露（Lu Chen）学术引用影响力调研报告

## 1 调研范围与方法

本报告针对上海交通大学陈露（Lu Chen，ORCID 0000-0001-8687-4806，个人主页 cs.sjtu.edu.cn）的学术引用影响力开展调研。数据源模式为 **`openalex_only`**，Semantic Scholar 上下文检索**未启用**（`s2_enabled=false`）：本次全部引文记录、施引论文元数据与作者计量信息均来自 OpenAlex 公开文献记录，**不依赖 Semantic Scholar 的引文上下文或引用意图字段**，所有引用关系判定均通过取得施引论文全文、在正文中逐句定位引文语境后自建（OpenAlex-only 模式，无 S2 contexts / intents 可用）。引文列表排序方式为按被引数排序。

时间窗口方面，**代表作的发表年份范围为 2015—2026 年**；**被引文献的年份上下界均不设限**（引用年份上下界为空，即不限）。代表作候选池为该作者在窗口内、署名角色符合策略要求的作品（本次可入选 5 篇），按被引数降序扫描并全部取用（eligible=5，scanned=5，shortlist=5，逐篇上限 30 条被引记录，实际每篇返回 9—15 条，均未触及上限）。作者角色策略设定为**包含通讯作者**（`include_corresponding`），即第一作者署名与通讯作者署名均纳入候选，**并非仅保留通讯作者论文**；5 篇代表作中 2 篇为第一作者署名、3 篇为通讯作者或主要合作者署名，详见表 2.1。

与本次调研相关的三项配置为：启用了独立外部他引去偏统计（独立性审计）、启用了开源与社区生态观测、未启用评审式批判复核。**关注方向**为自然语言处理、对话系统、语义解析、阅读理解、图神经网络以及"方法采用与扩展"；入选的 5 篇代表作分别落在阅读理解/网页文档理解、语义解析（Text-to-SQL）与对话管理三个方向，核心技术线索为图神经网络与结构化预测，与关注方向高度吻合。本次**未提供关注名单**（watchlist 为空），故不涉及名单式点名核验。

全文获取与核查标准：对每篇施引论文取得可公开获取的全文（PDF 或出版方版本），取得后按目标论文标题、方法简称与作者-年份三种形式在正文中检索引文语境；仅当正文中存在可定位的引用陈述时，才据以判定引用关系（方法采用、扩展、明确正面评价、纯数据复用、背景提及、局限批评），无法在正文定位者列为待复核。核查级别分为"正文全文／仅元数据"，核查状态分为"已验证／未验证·待复核"。

## 2 学者消歧与代表作

本次关注方向为自然语言处理、对话系统、语义解析、阅读理解、图神经网络、方法采用与扩展。

目标学者为 Lu Chen（openalex:A5100605093）。ORCID 精确匹配。

代表作发表年份为 2015–2026 年，纳入所有署名角色，包括通讯作者。共扫描 5 条发表记录，筛选并去重后保留 5 篇。

按被引量降序选取，被引量相同时优先选取发表时间较近的论文。

后续引用文献年份下限为 不限，上限为 不限。每篇代表作最多返回 30 篇，按相关性及影响力线索选取前 20 篇。按代表作轮流获取全文，每作首轮目标 15 篇。全局最多取得 100 篇（含缓存），新增获取最多尝试 0 篇。优先复用已校验的缓存。获取失败时可从入选候选中递补。

1. WebSRC: A Dataset for Web-Based Structural Reading Comprehension（2021，通讯作者，被引 146 次）
2. ShadowGNN: Graph Projection Neural Network for Text-to-SQL Parser（2021，通讯作者，被引 80 次）
3. AgentGraph: Toward Universal Dialogue Management With Structured Deep Reinforcement Learning（2019，第一作者，被引 52 次）
4. Structured Dialogue Policy with Graph Neural Networks（2018，第一作者，被引 36 次）
5. A Heterogeneous Graph to Abstract Syntax Tree Framework for Text-to-SQL（2023，共同作者，被引 18 次）

## 3 逐篇被引分析

### 3.1 WebSRC: A Dataset for Web-Based Structural Reading Comprehension（EMNLP 2021）

#### 3.1.1 影响力摘要与检索覆盖

> **单篇影响力摘要**　该数据集论文在后续研究中主要作为网页结构化阅读理解的标准评测基准被使用：Google DeepMind 的 ScreenAI 在 IJCAI 2024 上宣称取得 WebSRC 新 SoTA，构成可回溯的正面评价 [E0001]；另有 5 篇文献仅复用其数据集或评测设置，未采用其构建方法本身 [E0002、E0003、E0004、E0005、E0006]。其余 2 篇为背景列举与统计信息披露局限，已按规则过滤 [E0007、E0008、E0011]；2 篇正文未定位到引文语境，未纳入统计 [E0009、E0010]。本次结论严格限定于实际核查材料。

检索与去重覆盖：该代表作总被引 146 次（OpenAlex），本次返回并逐条扫描被引记录 9 条，去重后唯一引用论文 9 篇（入选 9 篇，无重复计入）；9 篇全部取得全文，其中 7 篇在正文中定位到可核实的引用语境并完成判定，2 篇已取得全文但仅在参考文献条目中命中、未检出引文语境（列为待复核）。独立正向引用论文 1 篇。同一施引论文多处引文按 1 篇独立支持论文计（如 ScreenAI 同时构成正面评价与数据复用，仅计 1 篇）。

#### 3.1.2 实质性正向引用（核心主体）

在可核实的正向引用中，最突出的形态是**以该数据集作为衡量模型能力的公开基准，并获得明确的优于既有结果的报告**。

Google DeepMind 团队的 ScreenAI（IJCAI 2024）在结果章节汇总时明确写出其在 WebSRC 上"报告了新的 SoTA 结果"，并把 WebSRC 与 MoTIF、MPDocVQA 并列为该结论的支撑基准，即把 WebSRC 视为 UI 与信息图理解任务的权威能力检验场 [E0001]。该文第一作者为 Gilles Baechler（Google DeepMind），通讯作者为 Jindong Chen（Google DeepMind），另有 Victor Cărbune、Abhanshu Sharma 等合作者；论文自身被引 217 次，属该方向的高关注度成果。需要说明的是，该项引用是对基准数据的正面使用与结果汇报，未对 WebSRC 论文本身作出学术性个人评价。

本次 9 篇唯一引用论文中，未见以 WebSRC 的构建方法（网页 DOM 结构化建模、元素-答案对齐策略）为出发点的直接方法采用或模块扩展类工作，故该篇的正向证据在数量上为 1 篇、性质上属"基准层面的正面验证"。

#### 3.1.3 规则过滤项汇总

纯数据/基准复用 5 篇，需与"数据集构建方法被采用"明确区分：ScreenAI 将 WebSRC 纳入其微调数据混合中的屏幕问答任务并使用 SQuAD F1 作为指标 [E0002]；WebAgent 在附录中将 WebSRC 作为静态 HTML 理解评测基准，微调 HTML-T5 在 dev 集上预测答案元素并与原论文基线（T-PLM/H-PLM/V-PLM）比较 [E0003]；WebGUM 同样在附录中以 WebSRC 作为 HTML 理解测试床并报告 EM/F1 [E0004]；UDOP 把 WebSRC 列入其监督预训练的问答类数据集 [E0005]；MM-RLHF 则把 WebSRC 作为 OCR 类评测项之一报告得分变化 [E0006]。上述 5 篇均只取用了数据集与评测指标，未采用或改进数据集构建方法本身。

其余 2 篇经核查属背景性提及与局限性指摘，已按规则过滤不再逐篇展开：TAT-DQA 既在相关工作中把 WebSRC 列为现有 Document VQA 数据集之一作背景列举 [E0007]，又直指"WebSRC 原论文未提供数据集统计信息"，属对其披露方式的局限批评 [E0008]；WebFormer 仅在相关工作用单句概述该文把网页信息抽取表述为结构化阅读理解，其自身实验使用 SWDE 与 Common Crawl，未复用 WebSRC [E0011]。

#### 3.1.4 未核查材料边界

2 篇（MMSearch，ICLR 2025；mPLUG-DocOwl 1.5，Findings of EMNLP 2024）虽已取得全文并在篇内多次检索目标论文名称与相关主题词，但正文未定位到引用语境，仅参考文献列表出现条目，故无法判断引用用途，已列为待复核并未纳入上述统计 [E0009、E0010]。

**开源与社区生态补充（外部快照）**：以方法简称检索未命中与之对应的主仓库，Hacker News 命中的 3 条讨论在标题层面对应去中心化身份、暗网等话题，与数据集本身无主题关联，属关键词层面的巧合匹配，不能作为生态采用证据。开源与社区观测时点为 2026-12-16，HuggingFace 接口因域名解析失败未能返回模型/数据集下载数据，故模型侧生态数据缺失。以上为外部开源社区即时快照，作为学术引用之外的工程生态补充维度，不直接等同于同行评审学术评价。

### 3.2 ShadowGNN: Graph Projection Neural Network for Text-to-SQL Parser（NAACL-HLT 2021）

#### 3.2.1 影响力摘要与检索覆盖

> **单篇影响力摘要**　该文的图投影神经网络在 Text-to-SQL 的 schema 建模方向上获得 1 项可核实正面评价：2024 年一篇 LLM 增强 Text-to-SQL 综述在方法回顾中称其图投影思路"是一个有前景的想法"，有助于提升 schema 引用与解析准确率 [E0024]。本次未发现后续研究直接采用或扩展其图投影机制的实证工作；其余 14 篇唯一引用论文均为技术脉络中的谱系列举、综述式机制描述或基线对比，已按规则过滤未计入正向证据（代表条目 [E0015、E0025、E0026]）。15 篇均取得全文并完成正文核查，无待复核条目。本次结论严格限定于实际核查材料。

检索与去重覆盖：总被引 80 次（OpenAlex），返回并扫描被引记录 15 条，去重后唯一引用论文 15 篇；15 篇全部取得全文且均在正文定位到引用语境（正文核查确认 15 篇）；独立正向引用论文 1 篇，待复核 0 篇。

#### 3.2.2 实质性正向引用（核心主体）

在 Text-to-SQL 由深度神经网络时代向预训练语言模型时代过渡的语境中，该文的贡献被一篇综述明确正面定性。综述《Large Language Model Enhanced Text-to-SQL Generation: A Survey》（arXiv 2024）在正文方法回顾部分写道，ShadowGNN"建议使用图投影神经网络，这是一个有前景的想法，因为它能够提升 schema 引用与 Text-to-SQL 准确率" [E0024]。该评述属概括性正面判断，未附具体实验数字，性质为同行综述层面的认可。

引用者署名与机构：第一作者 Xiaohu Zhu（山东大学），最后作者 Yongkang Liu，共同作者中包含 Lizhen Cui（公开档案身份匹配为高可信，记录 h 指数 53、总被引约 1.31 万，机构记录含山东大学与上海大学）。该文自身被引 121 次。

除上述综述评述外，本次核查未发现任何施引论文在其模型中复现、改进或扩展 ShadowGNN 的图投影编码器与词法无关抽象层；多篇工作在实验表中把 ShadowGNN 作为对比基线逐项列出，属比较性使用而非方法采用。

#### 3.2.3 规则过滤项汇总

其余 14 篇唯一引用论文均为背景性提及，已按规则过滤，此处仅按技术脉络归并说明：一类是综述与展望式描述，客观复述其以抽象层/语义层与词法无关表示处理 schema 的机制，并将其列入 Graph-based 方法汇总表（如 [E0025、E0026]）；一类是图编码器谱系列举，将其与 GNNSQL、RAT-SQL 等并列为"用 GNN 编码数据库 schema"的代表（[E0012、E0013、E0015、E0016、E0017、E0019、E0021、E0023]）；一类是将其作为实验对比基线并在结果表中给出数值，如 S2SQL 在 Spider 上与 ShadowGNN+RoBERTa 并列比较 [E0014]，或把其归入"小型编码器/解码器"与"神经网络类方法"的分类描述（[E0018、E0023]）。上述引用均未出现对其方法的采用、扩展或针对性好评，其中有 2 条出自与该文作者团队同源的自家后续工作（属合作者/同机构维度）。本次未发现纯数据复用类引用，也未发现针对该文的负向批评证据。

#### 3.2.4 未核查材料边界

该篇 15 篇唯一引用论文全部取得全文并完成正文核查，不存在因缺少正文而无法确认用途的条目，待复核为 0。

**开源与社区生态补充（外部快照）**：GitHub 上检索到 1 个与该简称对应的仓库候选（WowCZ/shadowgnn，Python，4 Stars / 0 Forks，2 个未决议题，最后更新于 2022 年 7 月），未检索到衍生或下游仓库，仓库未标注许可证；Hacker News 未命中相关讨论；HuggingFace 接口因域名解析失败未能返回模型与数据集数据。仓库匹配仅为线索，依赖声明不能证明生产部署。以上为外部开源社区即时快照，作为学术引用之外的工程生态补充维度，不直接等同于同行评审学术评价。

### 3.3 AgentGraph: Toward Universal Dialogue Management With Structured Deep Reinforcement Learning（IEEE/ACM TASLP 2019）

#### 3.3.1 影响力摘要与检索覆盖

> **单篇影响力摘要**　本次核查未在该文的后续引用中发现可核实的实质采用、方法扩展或明确正面评价。12 篇唯一引用论文全部属背景性提及：其中 7 篇来自对话与图神经网络研究中的谱系式列举，4 篇来自 LLM 推理与智能体调度方向把"AgentGraph"当作同名编排框架并列的举例，1 篇为其他领域泛引，均已按规则过滤未计入正向证据 [E0027、E0028、E0031、E0033]。12 篇均取得全文并完成正文核查，无待复核条目，亦未发现纯数据复用或针对该文的负向批评证据。本次结论严格限定于实际核查材料。

检索与去重覆盖：总被引 52 次（OpenAlex），返回并扫描被引记录 12 条，去重后唯一引用论文 12 篇；12 篇全部取得全文且均在正文定位到引用语境（正文核查确认 12 篇）；独立正向引用论文 0 篇，待复核 0 篇。

#### 3.3.2 实质性正向引用（核心主体）

本次未发现可核实的正向引用证据。

#### 3.3.3 规则过滤项汇总

12 篇唯一引用论文全部为背景性提及，已按规则过滤，仅作归并说明：在对话与图神经网络脉络中，该文被与同组 2018—2019 年系列工作一同列为"GNN 用于对话策略优化"的示例，或作为异构图思想在对话任务上的应用例证（[E0029、E0030、E0031、E0032、E0035、E0036、E0038]），其中 2 条来自与该文同源的自家后续工作，另有 1 篇在展望段落提出可将 GNN 用于结构化逻辑式建模，未实际采用（[E0036]）；在 LLM 系统与服务方向，4 篇文献把"AgentGraph"与 LangChain、DSPy、SGLang 等并列作为"支持复杂多工具/多模型组合的编排框架"的举例（[E0027、E0033、E0034、E0037]），其引用对象与该文的对话管理主题并不对应，属名称层面旁及，其中一篇更明确以"支持多智能体工作流的框架"指称；另有 1 篇来自推荐与图神经网络方向的泛引，把该文归入传统强化学习类方法的既有工作序列 [E0028]。本次未发现纯数据复用类引用，也未发现针对该文的负向批评证据。

#### 3.3.4 未核查材料边界

该篇 12 篇唯一引用论文全部取得全文并完成正文核查，不存在因缺少正文而无法确认用途的条目，待复核为 0。

**开源与社区生态补充（外部快照）**：该方法简称未命中对应的代码仓库；Hacker News 命中的 5 条讨论（最高 10 赞）在 2024—2026 年集中指向第三方产品发布的"Agent Graph System"与个人技术随笔，内容为图式上下文管理与多步函数调用调度，与本文的对话管理方法无关，属同名匹配，不能视为对该文的工程采用。HuggingFace 接口因域名解析失败未能返回模型与数据集数据。以上为外部开源社区即时快照，作为学术引用之外的工程生态补充维度，不直接等同于同行评审学术评价。

### 3.4 Structured Dialogue Policy with Graph Neural Networks（COLING 2018）

#### 3.4.1 影响力摘要与检索覆盖

> **单篇影响力摘要**　该文获得了本次调研中最明确的实质影响：同团队的 STRAC 直接以其图结构化对话策略为基础，将训练方式由 DQN 扩展为更适合多任务数据的 off-policy actor-critic，属方法采用与扩展 [E0047、E0048]；综述《Neural Approaches to Conversational AI》在讨论 Q 函数替代建模时正面举例，指其以槽位为图节点、跨槽位共享参数从而加快学习 [E0041]。本次未发现纯数据复用；其余 12 篇为背景性提及，1 篇将包含该文在内的一类方法归入手工特征路线并指出其持续学习局限，均已按规则过滤 [E0039、E0053、E0059]。15 篇均取得全文并完成正文核查，无待复核条目。本次结论严格限定于实际核查材料。

检索与去重覆盖：总被引 36 次（OpenAlex），返回并扫描被引记录 15 条，去重后唯一引用论文 15 篇；15 篇全部取得全文且均在正文定位到引用语境（正文核查确认 15 篇）；独立正向引用论文 2 篇（STRAC 的 2 条证据按 1 篇计，另一篇为综述性正面举例），待复核 0 篇。

#### 3.4.2 实质性正向引用（核心主体）

该文在下游研究中的贡献形态集中体现为"以槽位/本体结构为图节点、跨槽位共享参数的策略表示"这一建模范式，被同方向后续工作直接承接，并被权威综述正面举例。

**（1）方法采用与扩展：STRAC（IEEE/ACM TASLP 2020）**。该文在解决可扩展性问题时明确写道"我们利用了最近提出的结构化对话策略，其中对话策略由图神经网络表示"，并在此基础上做了两处扩展：一是把原工作的 DQN 与域内数据训练替换为更高效、更稳定的 off-policy actor-critic 算法，用来自不同对话任务的数据训练通用策略 [E0047]；二是把该策略范式推进到分布式（多任务）训练场景，形成可跨任务统一的策略学习流程 [E0048]。需要客观指出，STRAC 的第一作者与末位作者均为本代表作署名作者、通讯作者即目标学者本人，属同一研究团队的延续性工作，其证据强度应归于团队自研脉络而非独立外部背书。

**（2）明确正面评价：综述《Neural Approaches to Conversational AI》（Foundations and Trends in Information Retrieval, 2019）**。该综述在讨论 DQN 中 Q 函数的替代建模时以本文为正面示例，指出"Chen 等人（2018）用图神经网络建模 Q 函数，图中节点对应该领域的各个槽位；节点可在多个槽位间共享部分参数，从而提升学习速度" [E0041]。第一作者为 Jianfeng Gao（公开档案记录 h 指数 113、总被引约 8.49 万，身份匹配为高可信；作者机构记录含 Microsoft 与 Google），合作者为 Michel Galley 与 Lihong Li。该文被引 490 次，是本代表作获得的最高影响力来源引用。

#### 3.4.3 规则过滤项汇总

其余 12 篇为背景性提及，已按规则过滤，仅作归并说明：《Towards Universal Dialogue State Tracking》在介绍对话流程时仅以该文支撑"对话策略依据对话状态选择机器动作"的一般性描述 [E0042]；《Schema-Guided Natural Language Generation》在说明语义表示可跨对话任务通用时把该文列为策略学习的示例 [E0046]；多篇工作把该文与同组 2019—2020 年成果并列为"GNN 用于对话策略优化"的类别列举（[E0039、E0040、E0043、E0044、E0045]），或作为异构图/结构化强化学习的技术脉络提及（[E0049、E0050、E0059]）；另有一篇把其作为"用相邻话语边表示常规时序关系"的建图惯例示例 [E0051]，一篇在离散图结构学习一节以编号形式泛引 [E0052]。

局限性方面，仅 1 篇：持续强化学习取向的工作把该文归入"使用手工设计的领域无关特征集"一类，并指出该路线可能削弱底层强化学习算法的可塑性，且特征设计需人工投入、未必适用于所有领域——该批评针对的是包括本文在内的一整类方法，而非单独针对本文 [E0053]。本次未发现纯数据复用类引用。

#### 3.4.4 未核查材料边界

该篇 15 篇唯一引用论文全部取得全文并完成正文核查，不存在因缺少正文而无法确认用途的条目，待复核为 0。

**开源与社区生态补充（外部快照）**：以论文标题检索未命中对应的代码仓库，亦未命中相关社区讨论；HuggingFace 接口因域名解析失败未能返回模型与数据集数据。该篇的生态观测为阴性结果，且受公开接口限流与命名差异限制，阴性结果不足以推断该工作无工程实现。以上为外部开源社区即时快照，作为学术引用之外的工程生态补充维度，不直接等同于同行评审学术评价。

### 3.5 A Heterogeneous Graph to Abstract Syntax Tree Framework for Text-to-SQL（IEEE TPAMI 2023）

#### 3.5.1 影响力摘要与检索覆盖

> **单篇影响力摘要**　该文在图到抽象语法树框架方向获得 1 篇明确正面评价：2025 年一篇领域问句转 SQL 研究在文献综述中称其通过细化异构图神经网络与抽象语法树构建之间的交互推进了该方向，并改进了自然语言到 SQL 的生成 [E0060]。本次未发现直接采用其双图编码器或语法解码器模块的实证工作；其余 8 篇唯一引用论文属背景列举、基线描述或语法严格性论点的泛引，已按规则过滤 [E0054、E0055、E0058、E0061]。1 篇文献全文可获取但正文与参考文献均未检出目标论文，疑为文献链接误挂，列为待复核未纳入统计 [E0065]。本次结论严格限定于实际核查材料。

检索与去重覆盖：总被引 18 次（OpenAlex），返回并扫描被引记录 10 条，去重后唯一引用论文 10 篇；10 篇全部取得全文，其中 9 篇在正文定位到引用语境并完成判定（正文核查确认 9 篇），1 篇已取得全文但未检出目标论文（列为待复核）；独立正向引用论文 1 篇。同一施引论文多处引用按 1 篇独立支持论文计（该篇综述同时贡献正面评价与模块描述性背景，仅计 1 篇）[E0060、E0061]。

#### 3.5.2 实质性正向引用（核心主体）

在可核实的正向证据中，该文被一篇同类研究综述作为该方向的推进性成果正面概括。《Domain Specific Question to SQL Conversion with Embedded Data Balancing Technique》（arXiv 2025）在文献比较章节写道，该方法"细化了异构图神经网络与抽象语法树构建之间的交互，从而改进了从自然语言到 SQL 查询的生成"，并将其列为该方向的重要进展 [E0060]。该施引论文另在相邻章节概述了其双图消息传递编码器、语法受限解码器、值识别与图剪枝等模块，属描述性背景，已在 3.5.3 归类。

引用者署名与机构：第一作者 Jyothi（公开档案 h 指数 1），末位作者 T. Satyanarayana Murthy（公开档案记录 h 指数 13、总被引约 515，机构记录含 Andhra University 等）。该施引论文自身被引 1 次，属低关注度综述性文献，故本条正面评价的证据权重有限，宜作为"综述层面认可"而非"高影响力背书"理解。

除上述评述外，本次核查未发现有任何施引论文复现或扩展其异构图到抽象语法树的解码框架；多篇工作在实验表中将其作为对比基线（如 ASTRES 在结果表中列出 HG2AST 作为微调类基线）逐项比较，属比较性使用而非方法采用。

#### 3.5.3 规则过滤项汇总

其余 8 篇唯一引用论文均为背景性提及，已按规则过滤，仅作归并说明：一类是方法类别列举，将该文与同类深度网络模型或 AST 类方法并列（[E0054、E0062、E0063]）；一类是将该文作为技术背景描述或机制概述，如同一施引论文在相邻章节介绍其统一框架的模块构成（[E0061]），以及综述对比表将其归纳为"引入 HG2AST 将异构图表示转换为抽象语法树并融合结构知识" [E0064]；一类是以该文支撑一般性论断，如"SQL 查询必须严格遵守语法规则" [E0057]；还有将其作为模式图中列间主外键结构关系的引用来源，并列入"构造链接结构的既有图算法"群体引用 [E0056]，或作为"解析为抽象语法树的中间表示"的举例 [E0058]。ASTRES 的基线描述已见上节 [E0055]。本次未发现纯数据复用类引用，也未发现针对该文的明确负向批评证据。

#### 3.5.4 未核查材料边界

1 篇（《Decoupling SQL query hardness parsing for text-to-SQL》，Neurocomputing 2024）虽已取得全文并完成篇内检索，但正文与参考文献列表均未检出本目标论文，篇内编号实指同组作者的 LGESQL，疑为 OpenAlex 引用链接的作者消歧误挂，故引用性质无法判断，列为待复核并未纳入上述统计 [E0065]。待复核为 1 篇。

**开源与社区生态补充（外部快照）**：GitHub 检索到 1 个与该文标题完全一致的仓库候选（rhythmcao/text2sql-graph2tree，Python，3 Stars / 0 Forks，描述标注为 TPAMI 2023 版论文的实现，主题标签含 text-to-sql、abstract-syntax-tree、grammar-based-decoder 等，最后更新于 2024 年 11 月），未检索到衍生或下游仓库；Hacker News 未命中相关讨论；HuggingFace 接口因域名解析失败未能返回模型与数据集数据。以上为外部开源社区即时快照，作为学术引用之外的工程生态补充维度，不直接等同于同行评审学术评价。

## 4 高影响力与知名学者正向引用观察

本次调研中，经核验流程确认的正式荣誉记录为 0 条，因此本节**不以任何未获核实的荣誉为依据立论**，仅依据施引者的署名角色、所属机构与公开计量记录描述可核实的正向引用；凡仅在背景性提及或局限批评语境中出现的高计量作者，不纳入正向背书叙事。

**（1）Google DeepMind 团队在 WebSRC 上的正向结果汇报。**该代表作最受关注的正面引用来自产业界一流研究团队：ScreenAI（IJCAI 2024）第一作者为 Gilles Baechler（Google DeepMind），通讯作者为 Jindong Chen（Google DeepMind），合作者含 Victor Cărbune、Abhanshu Sharma、Srinivas Sunkara 等，论文自身被引 217 次（OpenAlex），在结果汇报中把 WebSRC 作为其取得新 SoTA 的基准之一 [E0001]。需注意该引用是"团队在基准上报告优于既有结果"，属对数据集价值的使用型认可；且通讯作者的公开身份匹配置信度偏低、无已核实荣誉记录，故此处仅记述机构与署名角色，不作任何荣誉性表述。

**（2）权威综述的正面举例（正面评价，非自研方法采用）。**《Neural Approaches to Conversational AI》（Foundations and Trends in Information Retrieval, 2019）第一作者 Jianfeng Gao 的公开档案身份匹配为高可信，记录 h 指数 113、总被引约 8.49 万，作者机构记录含 Microsoft 与 Google；合作者 Michel Galley（h 指数 60、总被引约 2.56 万）与 Lihong Li（h 指数 36、总被引约 1.39 万）。该综述以本代表作（COLING 2018）为正面示例说明以图节点对应槽位、跨槽位共享参数可提升 Q 函数学习速度 [E0041]。这是本次调研中获得最高计量影响力的独立正向引用，但须说明其形态为综述性肯定，未附实证对比。

**（3）综述层面的正面定性（ShadowGNN）。**《Large Language Model Enhanced Text-to-SQL Generation: A Survey》（arXiv 2024，被引 121 次）称该文的图投影神经网络是"有前景的想法"，可提升 schema 引用与解析准确率 [E0024]。该文第一作者 Xiaohu Zhu（山东大学），共同作者 Lizhen Cui 的公开档案身份匹配为高可信，记录 h 指数 53、总被引约 1.31 万，机构记录含山东大学与上海大学。该引用为综述性评述，无实验数据支撑。

**（4）同一研究团队的延续性工作（方法采用与扩展）。**STRAC（IEEE/ACM TASLP 2020）直接采用并扩展了 COLING 2018 的图结构化策略 [E0047、E0048]。该文末位作者 Kai Yu 的公开档案显示其长期任职于上海交通大学，记录 h 指数 66、总被引约 1.49 万，身份匹配为高可信，但未检索到任何已核实的正式荣誉记录，故不作荣誉性表述；且该文通讯作者即目标学者本人，属团队内部承接，其证据强度不等同于独立外部认可。

**（5）仅在背景或局限语境中出现的高计量学者（不作为正向背书）。**多篇施引论文包含高计量学者，但其引用语境均为类别列举、机制描述或局限批评，按规则一笔带过：Philip S. Yu（h 指数 193）等所在的 RioGNN 仅将 AgentGraph 归入传统强化学习类方法序列 [E0028]；Mohit Bansal（h 指数 100）等所在的 UDOP 仅把 WebSRC 列入预训练数据 [E0005]；Tat-Seng Chua、Fuli Feng 等所在的 TAT-DQA 仅对 WebSRC 作背景列举并指出其未披露统计信息 [E0007、E0008]；Michael Mitzenmacher（h 指数 83）等的两篇工作仅把"AgentGraph"与 LangChain 等并列 [E0033、E0034]；Yue Zhang（h 指数 98）、Fei Huang（h 指数 100）、Luo Si（h 指数 65）等所在的 Text-to-SQL 综述仅客观复述 ShadowGNN 机制 [E0020、E0025、E0026]；Dilek Hakkani-Tür（h 指数 67）等所在工作仅将其归入小型编解码器一类 [E0018、E0046]；Haizhou Li（h 指数 85）等所在的 DynaEval 仅作 GNN 应用列举 [E0043]；Milica Gašić 所在工作仅在局限段落批评该类特征方法的持续学习能力 [E0053]。这些高计量作者与本报告所列正向证据无关，不构成对该学者工作的背书。

最后须明确学术审慎边界：**某位知名学者出现在后续论文的共同作者或通讯作者名单中，仅表明其参与或指导了该项研究，不能自动等同于其本人的显性学术背书或个人评价**；本报告对第三方评价的判定一律以施引论文正文中可回溯的语句为限。

## 5 覆盖统计与限制

| 代表作序号 | 复用缓存 | 新增尝试 | 新增成功 | 失败 | 未尝试 | 缺编号 | 取得全文 | 已核实正文短引 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 3.1 | 9 | 0 | 0 | 0 | 0 | 0 | 9 | 7 |
| 3.2 | 15 | 0 | 0 | 0 | 0 | 0 | 15 | 15 |
| 3.3 | 12 | 0 | 0 | 0 | 0 | 0 | 12 | 12 |
| 3.4 | 15 | 0 | 0 | 0 | 0 | 0 | 15 | 15 |
| 3.5 | 10 | 0 | 0 | 0 | 0 | 0 | 10 | 9 |
| 全局去重 | 54 | 0 | 0 | 0 | 0 | 0 | 54 | 51 |

各项单位为篇。同一引用论文可覆盖多篇代表作，全局获取按论文编号去重。新增尝试包含失败，未尝试不代表全文不可得。取得全文仅表示已有可读文本。


本次数据源模式为 **`openalex_only`**，Semantic Scholar 上下文检索**未启用**（`s2_enabled=false`），故所有引用关系均来自全文逐句核查，**无 S2 引文上下文或引用意图字段参与判断**。被引记录排序为按被引数排序，被引年份上下界不限，代表作发表年份窗口为 2015—2026 年。

表 5.1 各代表作检索与核查覆盖（单位：篇）

| 代表作 | 被引返回/扫描 | 唯一引用论文 | 取得全文 | 正文核查确认 | 独立正向引用论文 | 待复核 |
| --- | --- | --- | --- | --- | --- | --- |
| WebSRC（EMNLP 2021） | 9 / 9 | 9 | 9 | 7 | 1 | 2 |
| ShadowGNN（NAACL-HLT 2021） | 15 / 15 | 15 | 15 | 15 | 1 | 0 |
| AgentGraph（TASLP 2019） | 12 / 12 | 12 | 12 | 12 | 0 | 0 |
| Structured Dialogue Policy with GNN（COLING 2018） | 15 / 15 | 15 | 15 | 15 | 2 | 0 |
| HG2AST（TPAMI 2023） | 10 / 10 | 10 | 10 | 9 | 1 | 1 |
| **合计** | **61 / 61** | **54** | **54** | **51** | **5** | **3** |

覆盖率与去重口径说明：5 篇代表作共返回并扫描被引记录 61 条，按唯一施引论文去重后为 54 篇（同一论文多处引用只计 1 篇独立支持论文；如 ScreenAI 同时贡献正面评价与数据复用证据，只计 1 篇）。全文获取以成功取得的不同论文计：54 篇唯一被引论文全部取得全文，其中 54 篇均命中已有缓存快照、新增下载尝试 0 次、获取失败 0 篇、缺编号 0 篇、未尝试 0 篇；在取得的 54 篇全文中，有 51 篇定位到可核实并已归类的正文短引，3 篇因正文未定位到引文语境（2 篇仅命中参考文献条目、1 篇全文未检出目标论文）列为待复核。因此**全文获取数（54 篇）与"取得已核实正文短引的论文数"（51 篇）应分开看待**。

独立外部他引去偏统计（引用记录维度，共 61 条）：独立外部他引 11 条，合作者/同机构引用 46 条，自引 2 条，独立性待核 2 条。需客观提示，该自动判定的机构字段存在明显噪声（部分施引论文被标注为与目标学者"同机构"，依据为 OpenAlex 的作者机构记录，而多人机构记录非常庞杂），因此该分布只能作为去偏参考的粗略指示，不宜据以推断真实的自引/合作引用比例；对证据强度的判断仍以正文语境与署名角色为准。据此，本次 5 篇独立正向引用论文中，STRAC 属团队内部承接，其余 4 篇（ScreenAI、Neural Approaches to Conversational AI、LLM Enhanced Text-to-SQL Survey、Domain Specific Q2SQL 综述）为团队外部来源。

主要方法学限制：（1）**被引抽样限制**——各篇返回的被引记录数（9/15/12/15/10，合计 61）显著小于 OpenAlex 报告的累计被引数（146/80/52/36/18，合计 332），说明本次扫描到的是可获取全文的可核查子集，正向引用计数（5 篇）应理解为下限而非全量，未扫描到的历史被引无法纳入判断；（2）**全文可达性**——全部 54 篇全文均通过已有缓存快照取得，未做新增下载，个别出版版本与预印本版本之间可能存在差异；（3）**时间窗口**——代表作按 2015—2026 年发表年筛选，被引年份不限，但被引记录的收录与全文可获取性随时间存在系统性偏差，早期被引中可获取全文的比例通常较低；（4）**核查语义边界**——本报告将引用关系严格限定于正文可定位语句，仅出现在参考文献表或无法定位语境的条目一律列为待复核，未作推测性归类；（5）**开源生态快照边界**——生态观测基于 2026-12-16 的公开接口即时抓取，仓库匹配仅是线索，星标与议题数反映社区活跃度而非采用强度，且 HuggingFace 接口因域名解析失败全部失败，模型/数据集侧数据缺失；（6）**荣誉核验限制**——本次未检索到任何经核实的正式荣誉记录，故报告不作任何荣誉性表述。

## 6 证据表

核查级别中"正文全文"指已在施引论文正文定位到引文语境；核查状态中"未验证·待复核"指已取得全文但正文未定位到引用语境、无法判定引用用途。位置信息为 PDF 页码与章节。

### 6.1 实质性正向引用（方法采用 / 扩展 / 明确正面评价）

| 编号 | 对应代表作 | 引用论文（年份） | 引用关系 | 核查级别 | 核查状态 | 位置信息 | 核心主张与来源链接 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [E0001] | WebSRC | ScreenAI（2024，IJCAI） | 明确正面评价 | 正文全文 | 已验证 | 第 8 页，Results | 结果汇报称在 WebSRC 上取得新的 SoTA，将其作为 UI/信息图理解能力的正面验证基准；https://www.ijcai.org/proceedings/2024/0339.pdf |
| [E0047] | Structured Dialogue Policy with GNN | STRAC（2020，IEEE/ACM TASLP） | 方法采用 | 正文全文 | 已验证 | 第 1 页 | 明确"利用最近提出的结构化对话策略，其对话策略由图神经网络表示"，以此为多域统一对话管理的基础；https://arxiv.org/pdf/2009.10326 |
| [E0048] | Structured Dialogue Policy with GNN | STRAC（2020，IEEE/ACM TASLP） | 方法扩展 | 正文全文 | 已验证 | 第 2 页 | 在原结构化 GNN 策略之上把 DQN + 域内数据训练替换为 off-policy actor-critic，并以多任务数据训练通用策略；https://arxiv.org/pdf/2009.10326 |
| [E0041] | Structured Dialogue Policy with GNN | Neural Approaches to Conversational AI（2019，FnT IR） | 明确正面评价 | 正文全文 | 已验证 | 第 45 页 | 综述正面举例：以槽位为图节点、跨槽位共享参数建模 Q 函数，从而提升学习速度；https://arxiv.org/pdf/1809.08267 |
| [E0024] | ShadowGNN | LLM Enhanced Text-to-SQL Generation: A Survey（2024，arXiv） | 明确正面评价 | 正文全文 | 已验证 | 第 8 页 | 称其图投影神经网络是"有前景的想法"，可提升 schema 引用与 text-to-SQL 准确率；https://arxiv.org/pdf/2410.06011 |
| [E0060] | HG2AST | Domain Specific Question to SQL Conversion（2025，arXiv） | 明确正面评价 | 正文全文 | 已验证 | 第 15 页，Evaluation | 称其细化了异构图神经网络与抽象语法树构建之间的交互，改进了自然语言到 SQL 的生成；https://arxiv.org/pdf/2504.08753 |

### 6.2 纯数据 / 基准复用（仅取用数据集或评测设置，未采用核心方法）

| 编号 | 对应代表作 | 引用论文（年份） | 引用关系 | 核查级别 | 核查状态 | 位置信息 | 核心主张与来源链接 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [E0002] | WebSRC | ScreenAI（2024，IJCAI） | 纯数据复用 | 正文全文 | 已验证 | 第 7 页，表 3 | 把 WebSRC（SQuAD F1）纳入微调数据混合的屏幕问答任务；https://www.ijcai.org/proceedings/2024/0339.pdf |
| [E0003] | WebSRC | WebAgent（2024，ICLR） | 纯数据复用 | 正文全文 | 已验证 | 第 19 页，附录 E | 以 WebSRC dev 集作静态 HTML 理解评测，与 T-PLM/H-PLM/V-PLM 等原论文基线比较；https://arxiv.org/pdf/2307.12856 |
| [E0004] | WebSRC | WebGUM（2024，ICLR） | 纯数据复用 | 正文全文 | 已验证 | 第 21 页，附录 | 以 WebSRC 作 HTML 理解测试床，报告 EM/F1，并称其为标准 HTML 理解基准；https://proceedings.iclr.cc/paper_files/paper/2024/file/7ef7d8359036afd8c2378d82c21058a4-Paper-Conference.pdf |
| [E0005] | WebSRC | UDOP（2023，CVPR） | 纯数据复用 | 正文全文 | 已验证 | 第 6 页，4.2 节 | 将 WebSRC 列入监督预训练的问答类数据集；https://arxiv.org/pdf/2212.02623 |
| [E0006] | WebSRC | MM-RLHF（2025，ICML） | 纯数据复用 | 正文全文 | 已验证 | 第 24 页，附录基准清单 | 将 WebSRC 列为 OCR 类评测基准并报告对齐前后得分；https://raw.githubusercontent.com/mlresearch/v267/main/assets/zhang25cs/zhang25cs.pdf |

### 6.3 已过滤·背景与局限（按规则过滤，压缩列示）

| 编号 | 对应代表作 | 引用论文（年份） | 引用关系 | 核查级别 | 核查状态 | 位置信息 | 核心主张与来源链接 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [E0007] | WebSRC | TAT-DQA（2022，ACM MM） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页，相关工作 | 将 WebSRC 与 DocVQA 等并列为现有 Document VQA 数据集；https://arxiv.org/pdf/2207.11871 |
| [E0008] | WebSRC | TAT-DQA（2022，ACM MM） | 已过滤·局限 | 正文全文 | 已验证 | 第 2 页，相关工作 | 指 WebSRC 原论文未提供其数据集统计信息；https://arxiv.org/pdf/2207.11871 |
| [E0011] | WebSRC | WebFormer（2022，WWW） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页，相关工作 | 概述该文把网页信息抽取表述为结构化阅读理解；自身实验用 SWDE/Common Crawl；https://arxiv.org/pdf/2202.00217 |
| [E0012] | ShadowGNN | RSL-SQL（2024，arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页 | 与 RAT-SQL、SchemaGNN 并列列为关系感知自注意力的图模型；https://arxiv.org/pdf/2411.00073 |
| [E0013] | ShadowGNN | ACT-SQL（2023，Findings of EMNLP） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页，相关工作 | 归入"精心设计的深度神经网络"时期的 text-to-SQL 工作；https://aclanthology.org/2023.findings-emnlp.227.pdf |
| [E0014] | ShadowGNN | S2SQL（2022，Findings of ACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 4 页，实验 | 基线概述其为在抽象层与语义层处理 schema；结果表中作对比基线；https://aclanthology.org/2022.findings-acl.99.pdf |
| [E0015] | ShadowGNN | LGESQL（2021，ACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 9 页，相关工作 | 与 GNNSQL 并列为用 GNN 处理 schema 图结构的工作；结果表中作基线；https://arxiv.org/pdf/2106.01093 |
| [E0016] | ShadowGNN | Text2SQL-Flow（2026，ICDE） | 已过滤·背景 | 正文全文 | 已验证 | 第 3 页 | 在神经 seq2seq 模型的编号区间引用中涵盖该文；https://arxiv.org/pdf/2511.10192 |
| [E0017] | ShadowGNN | Graphix-T5（2023，AAAI） | 已过滤·背景 | 正文全文 | 已验证 | 第 7 页 | 回顾图编码器谱系时列为构建 schema 图以增强输入表示的工作；https://ojs.aaai.org/index.php/AAAI/article/download/26536/26308 |
| [E0018] | ShadowGNN | N-Best Hypotheses Reranking（2023，IEEE SLT） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页 | 与 GNN/Global-GNN 并归入小型编解码器模型；https://arxiv.org/pdf/2210.10668 |
| [E0019] | ShadowGNN | How to Prompt LLMs for Text-to-SQL（2023，arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 8 页，相关工作 | 列为用 GNN 表示表间关系以编码数据库 schema 的代表工作之一；https://arxiv.org/pdf/2305.11853 |
| [E0020] | ShadowGNN | Proton（2022，KDD） | 已过滤·背景 | 正文全文 | 已验证 | 第 8 页，相关工作 | 列为 Spider 上 encoder 侧进展之一；其自身基座为 RAT-SQL 与 LGESQL；https://arxiv.org/pdf/2206.14017 |
| [E0021] | ShadowGNN | HIE-SQL（2022，Findings of ACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页，相关工作 | 泛指其为应用 GNN 编码数据库 schema 的工作；https://aclanthology.org/2022.findings-acl.236.pdf |
| [E0022] | ShadowGNN | DELTA（2021，Findings of ACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页，引言 | 与 Shi 等、Yu 等并列为 Spider 上 EM 超 70% 的 SOTA 方法之一；https://aclanthology.org/2021.findings-acl.270.pdf |
| [E0023] | ShadowGNN | TiInsight（2025，VLDB） | 已过滤·背景 | 正文全文 | 已验证 | 第 12 页 | 与同类方法一并列为基于神经网络的 text-to-SQL 方法；https://arxiv.org/pdf/2412.07214 |
| [E0025] | ShadowGNN | A Survey on Text-to-SQL Parsing（2022，arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 8 页 | 客观描述其抽象化表示以提升对未见 schema 的泛化，并汇总 Spider 结果；https://arxiv.org/pdf/2208.13629 |
| [E0026] | ShadowGNN | Recent Advances in Text-to-SQL（2022，arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 4 页 | 描述其忽略表/列名以获得去词化表示，并在汇总表归入 Graph-based 类；https://arxiv.org/pdf/2208.10099 |
| [E0027] | AgentGraph | InferCept（2024，ICML） | 已过滤·背景 | 正文全文 | 已验证 | 第 3 页，引言 | 与 LangChain、DSpy、Gorilla、SGLang 并列为 LLM 编排编程模型框架；https://raw.githubusercontent.com/mlresearch/v235/main/assets/abhyankar24a/abhyankar24a.pdf |
| [E0028] | AgentGraph | RioGNN（2021，ACM TOIS） | 已过滤·背景 | 正文全文 | 已验证 | 第 11 页 | 列为其 RSRL 框架所承接的传统强化学习类方法之一；https://arxiv.org/pdf/2104.07886 |
| [E0029] | AgentGraph | LGESQL（2021，ACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 9 页，相关工作 | 列为异质图/类型化注意力思想在对话任务上的应用示例；https://arxiv.org/pdf/2106.01093 |
| [E0030] | AgentGraph | SST（2020，AAAI） | 已过滤·背景 | 正文全文 | 已验证 | 第 7 页 | 列为 GNN 用于对话策略优化的代表工作之一；https://ojs.aaai.org/index.php/AAAI/article/download/6250/6106 |
| [E0031] | AgentGraph | ShadowGNN（2021，NAACL-HLT） | 已过滤·背景 | 正文全文 | 已验证 | 第 8 页，相关工作 | 列为 GNN 用于对话策略的一组既有工作之一（同团队引用）；https://aclanthology.org/2021.naacl-main.441.pdf |
| [E0032] | AgentGraph | OPAL（2023，TACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 1 页 | 列为对话策略模块的代表性工作；https://arxiv.org/pdf/2209.04595 |
| [E0033] | AgentGraph | Queueing, Predictions, and Large Language Models（2025，Stochastic Systems） | 已过滤·背景 | 正文全文 | 已验证 | 第 23 页 | 与 LangChain、DSPy、Gorilla、SGLang 并列为复杂组合框架示例；https://arxiv.org/pdf/2503.07545 |
| [E0034] | AgentGraph | Fast Inference for Augmented Large Language Models（2025，NeurIPS） | 已过滤·背景 | 正文全文 | 已验证 | 第 3 页，引言 | 同上，作为复杂组合框架的并列举例；https://arxiv.org/pdf/2410.18248 |
| [E0035] | AgentGraph | LET（2021，AAAI） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页，背景 | 列为 GNN 在对话策略优化任务上的应用示例；https://arxiv.org/pdf/2102.12671 |
| [E0036] | AgentGraph | Semantic Parsing with Dual Learning（2019，ACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 9 页 | 在展望中将 GNN 用于建模结构化逻辑形式，并列引该文；https://www.aclweb.org/anthology/P19-1007.pdf |
| [E0037] | AgentGraph | Astraea（2025，arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页，背景 | 与 LangChain 并列为支持多智能体工作流的框架（主题不对应）；https://arxiv.org/pdf/2512.14142 |
| [E0038] | AgentGraph | Empathetic Persuasion（2022，Findings of NAACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页，引言 | 列为用 RL 微调对话模型以利用用户反馈奖励的代表之一；https://aclanthology.org/2022.findings-naacl.63.pdf |
| [E0039] | Structured Dialogue Policy with GNN | LGESQL（2021，ACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 9 页，相关工作 | 列为异质图思想在对话策略学习上的应用示例；https://arxiv.org/pdf/2106.01093 |
| [E0040] | Structured Dialogue Policy with GNN | SST（2020，AAAI） | 已过滤·背景 | 正文全文 | 已验证 | 第 7 页 | 列为对话策略优化方向的 GNN 工作之一；https://ojs.aaai.org/index.php/AAAI/article/download/6250/6106 |
| [E0042] | Structured Dialogue Policy with GNN | Towards Universal Dialogue State Tracking（2018，EMNLP） | 已过滤·背景 | 正文全文 | 已验证 | 第 1 页，引言 | 仅支撑"对话策略依据对话状态选择机器动作"的流程说明；https://www.aclweb.org/anthology/D18-1299.pdf |
| [E0043] | Structured Dialogue Policy with GNN | DynaEval（2021，ACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 3 页，相关工作 | 列为用 GNN 建模结构化对话策略的代表工作；https://aclanthology.org/2021.acl-long.441.pdf |
| [E0044] | Structured Dialogue Policy with GNN | ShadowGNN（2021，NAACL-HLT） | 已过滤·背景 | 正文全文 | 已验证 | 第 8 页，相关工作 | 归入"对话策略"类 GNN 应用列举（同团队自引）；https://aclanthology.org/2021.naacl-main.441.pdf |
| [E0045] | Structured Dialogue Policy with GNN | LET（2021，AAAI） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页，背景 | 归入对话策略优化的 GNN 应用之一；https://arxiv.org/pdf/2102.12671 |
| [E0046] | Structured Dialogue Policy with GNN | Schema-Guided NLG（2020，INLG） | 已过滤·背景 | 正文全文 | 已验证 | 第 1 页 | 作为策略学习一类任务的背景示例，说明语义表示跨任务通用；https://aclanthology.org/2020.inlg-1.35.pdf |
| [E0049] | Structured Dialogue Policy with GNN | Semantic Parsing with Dual Learning（2019，ACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 9 页 | 未来工作设想中将 GNN 用于结构化逻辑式建模，未实际采用；https://www.aclweb.org/anthology/P19-1007.pdf |
| [E0050] | Structured Dialogue Policy with GNN | Are You for Real?（2019，EMNLP） | 已过滤·背景 | 正文全文 | 已验证 | 第 9 页，相关工作 | 描述其用 GNN 提升强化学习样本效率，并与自身方法区分；https://www.aclweb.org/anthology/D19-1185.pdf |
| [E0051] | Structured Dialogue Policy with GNN | MedPIR（2022，KDD） | 已过滤·背景 | 正文全文 | 已验证 | 第 3 页，方法 | 列为用相邻话语边表示常规时序关系的建图惯例示例；https://arxiv.org/pdf/2206.08611 |
| [E0052] | Structured Dialogue Policy with GNN | Network Tomography with Path-Centric GNN（2026，WSDM） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页，相关工作 | 在离散图结构学习一节的编号引用中涵盖该文；https://arxiv.org/pdf/2502.16430 |
| [E0059] | Structured Dialogue Policy with GNN | Exploring ReAct Prompting for Task-Oriented Dialogue（2024，arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 1 页，相关工作 | 列为将结构强化学习用于多域多任务对话的经典方法之一；https://arxiv.org/pdf/2412.01262 |
| [E0053] | Structured Dialogue Policy with GNN | Dynamic Dialogue Policy for Continual Reinforcement Learning（2022，arXiv） | 已过滤·局限 | 正文全文 | 已验证 | 第 2 页，相关工作 | 将包含该文在内的一类方法归入手工领域无关特征路线，指出其持续学习局限；https://arxiv.org/pdf/2204.05928 |
| [E0054] | HG2AST | ACT-SQL（2023，Findings of EMNLP） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页，相关工作 | 与另一工作并列为精心设计深度神经网络的 text-to-SQL 示例；https://aclanthology.org/2023.findings-emnlp.227.pdf |
| [E0055] | HG2AST | Improving Retrieval-augmented Text-to-SQL（2024，EMNLP） | 已过滤·背景 | 正文全文 | 已验证 | 第 5 页，实验 | 列为微调类基线之一并中性描述其为异构图转抽象语法树；结果表中作对比基线；https://aclanthology.org/2024.emnlp-main.449.pdf |
| [E0056] | HG2AST | ErrorLLM（2026，KDD） | 已过滤·背景 | 正文全文 | 已验证 | 第 3 页 | 作为模式图中列间主外键结构关系的引用来源，并列入群体引用；https://arxiv.org/pdf/2603.03742.pdf |
| [E0057] | HG2AST | ProbGate at EHRSQL 2024（2024，ClinicalNLP） | 已过滤·背景 | 正文全文 | 已验证 | 第 1 页，引言 | 支撑"SQL 查询必须严格遵守语法规则"的一般性论断；https://aclanthology.org/2024.clinicalnlp-1.65.pdf |
| [E0058] | HG2AST | Beyond Query-Level Comparison（2025，arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页，相关工作 | 作为"解析为抽象语法树中间表示"的举例；https://arxiv.org/pdf/2511.22258 |
| [E0061] | HG2AST | Domain Specific Question to SQL Conversion（2025，arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 14 页，Evaluation | 概述其把 SQL 高阶语义与结构化知识整合进统一框架的模块构成；https://arxiv.org/pdf/2504.08753 |
| [E0062] | HG2AST | FuncEvalGMN（2024，arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 3 页，相关工作 | 与同类工作并列列为从 SQL 抽象语法树提取句法与结构信息的代表；https://arxiv.org/pdf/2407.14530 |
| [E0063] | HG2AST | Align-SQL（2026，arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页，相关工作 | 列为依赖图结构的定向解码策略一类工作；https://arxiv.org/pdf/2612.06867 |
| [E0064] | HG2AST | Enhancing database query interpretation（2025，IJ-ICT） | 已过滤·背景 | 正文全文 | 已验证 | 第 8 页，附录对比表 | 在模型对比表中概括其 HG2AST 贡献与适用条件；https://ijict.iaescore.com/index.php/IJICT/article/download/21225/13157 |

### 6.4 未验证·待复核条目（正文未定位到引用语境，未纳入统计）

| 编号 | 对应代表作 | 引用论文（年份） | 引用关系 | 核查级别 | 核查状态 | 位置信息 | 核心主张与来源链接 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [E0009] | WebSRC | MMSearch（2025，ICLR） | 无法判定 | 仅元数据（篇内仅命中参考文献条目） | 未验证·待复核 | 第 14 页，参考文献 | 全文已取得并在篇内检索，正文未定位引文语境，引用用途无法判断；https://doi.org/10.48550/arxiv.2409.12959 |
| [E0010] | WebSRC | mPLUG-DocOwl 1.5（2024，Findings of EMNLP） | 无法判定 | 仅元数据（篇内仅命中参考文献条目） | 未验证·待复核 | 第 22 页，参考文献 | 全文已取得并在篇内检索，正文未定位引文编号，引用用途无法判断；https://doi.org/10.18653/v1/2024.findings-emnlp.175 |
| [E0065] | HG2AST | Decoupling SQL query hardness parsing for text-to-SQL（2024，Neurocomputing） | 无法判定 | 仅元数据（篇内未检出目标论文） | 未验证·待复核 | 全文检索未命中，篇内 [9] 实为 LGESQL | 全文已取得但正文与参考文献均未检出本目标论文，疑为文献链接误挂，需人工复核；https://doi.org/10.1016/j.neucom.2024.129293 |
