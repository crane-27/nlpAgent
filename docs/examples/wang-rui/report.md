# Rui Wang（OpenAlex A5100431149）代表作被引分析报告

## 1 调研范围与方法

调查年份为 2015–2026，数据模式为 provider_mode=openalex_only，s2_enabled=false。
每篇代表作最多保留 10 篇候选，选取前 10 篇，跨代表作去重后最多尝试获取 5 篇全文。
OpenAlex-only 模式按摘要线索、被引量、被引百分位及年份计算候选分数。

对候选池中的署名作者核对全名和论文署名机构，机构有差异时可补查 DBLP 题名和任职记录。已核实头衔的论文优先，其余按同组分数排序。头衔仅用于安排核查顺序。名录覆盖有限。

- [AAAI Fellow](https://aaai.org/about-aaai/aaai-awards/the-aaai-fellows-program/elected-aaai-fellows/)，解析出 379 条记录
- [ACL Fellow](https://www.aclweb.org/portal/content/acl-fellows-2024)，解析出 9 条记录
- [英国皇家学会院士](https://royalsociety.org/news/2024/05/new-fellows-2024/)，解析出 72 条记录
- [诺贝尔奖得主](https://api.nobelprize.org/2.1/laureates?limit=1500)，解析出 749 条记录

## 2 学者消歧与代表作

输入为「交大计算机 王瑞」。[校方页面](https://cs.sjtu.edu.cn/cse/PeopleDetail.aspx?id=430)与[DBLP 作者记录](https://dblp.org/pid/w/RuiWang15)指向 Rui Wang，机构为 Shanghai Jiao Tong University，ORCID 为 0000-0001-8007-2503。
研究主页与 DBLP 有 12 条按规范化题名去重的匹配记录。该数量用于身份核对。代表作从学术库作者记录按年份、作者角色与 DBLP 题名筛选，去重后按被引量排序。以下链接指向该作者在 DBLP 收录的版本，早期版本的署名可能有差异。

- [SG-Net: Syntax-Guided Machine Reading Comprehension](https://dblp.org/rec/conf/aaai/0001WZDZ020)，扫描 40 条，返回 10 条。
- [A Survey of Domain Adaptation for Machine Translation](https://dblp.org/rec/journals/jip/ChuW20)，扫描 40 条，返回 10 条。
- [Igniting Language Intelligence: The Hitchhiker’s Guide from Chain-of-Thought Reasoning to Language Agents](https://dblp.org/rec/journals/csur/ZhangYZTMHWGWLZ25)，扫描 40 条，返回 10 条。
- [Instance Weighting for Neural Machine Translation Domain Adaptation](https://dblp.org/rec/conf/emnlp/WangULCS17)，扫描 40 条，返回 10 条。
- [Neural Machine Translation with Universal Visual Representation](https://dblp.org/rec/conf/iclr/0001C0USLZ20)，扫描 40 条，返回 10 条。

## 3 逐篇被引分析

### 3.1 SG-Net: Syntax-Guided Machine Reading Comprehension（`doi:10.1609/aaai.v34i05.6511`，DBLP: https://dblp.org/rec/conf/aaai/0001WZDZ020）

#### 3.1.1 检索覆盖

覆盖说明：该文 OpenAlex 总被引 216，本次扫描 40 条、返回 10 条候选；本节纳入证据 10 条（E0001–E0008、E0024、E0025），其中 `verified/fulltext` 9 条、`needs_review/metadata_only` 1 条 [E0007]。

#### 3.1.2 实质性正向引用

覆盖说明：本节 1 条证据（E0024），关系标签含 `positive_evaluation`，`verified/fulltext`。

- 一篇 MRC 综述在介绍"以句法信息约束注意力"的技术路线时，具体描述 SG-Net 用"关注的句法依存"（SDOI）构成 SDOI-SAN，并称其在 SQuAD 上取得当时最优结果 [E0024]。这是本次全部证据中唯一带明确正向评价标签的引用，属于对方法有效性的第三方转述；评价出自综述作者，非本报告判断。

#### 3.1.3 背景 / 局限 / 数据复用

覆盖说明：本节 8 条证据（E0001–E0006、E0008、E0025），全部 `background`，其中 3 条为量化对照型背景引用（E0002、E0003、E0008）。

- **量化对照型**：Retrospective Reader 在 SQuAD2.0 结果表中把 SG-Net 列为对比系统，给出 EM 87.2 / F1 90.1 [E0002]；Semantics-Aware BERT 在 SQuAD 2.0 单模型对比表中将 SG-Net 列为当时排行榜前三提交之一（EM 85.2 / F1 87.9）[E0003]。两条说明该工作在发布期被当作 MRC 强基线使用，引用形式是数字对照而非方法沿用。
- **综述归类型**：一篇 MRC 系统综述在"高被引 MRC 论文"统计中把 SG-Net 归入"模型结构 + 知识迁移"类工作并给出被引次数 [E0008]。该条属二次计量性质引用，其计数口径与本报告的 OpenAlex 计数不同，不可直接混用。
- **纯参考文献列举**：Neural Module Networks for Reasoning over Text 参考文献列出 SG-Net 预印本，正文无论述 [E0001]；DCMN+ 参考文献列出 SG-Net（AAAI 2020）[E0004]；KGAN（方面级情感分析，TKDE）参考文献列出 SG-Net，属跨任务（情感分析）著录 [E0005]；Topic-Aware Multi-turn Dialogue Modeling 参考文献列出 SG-Net [E0006]；BiFlaG（嵌套命名实体识别）参考文献列出 SG-Net [E0025]。上述 5 条均属"参考文献可见、正文无实质使用"的弱引用。
- 数据复用/评测复用：本节证据中未发现。

#### 3.1.4 未核查 / 限制

覆盖说明：本节 1 条证据（E0007），`needs_review/metadata_only`，关系 `unknown`。

- 以 SG-Net 为被引目标、引用方为《Neural Machine Translation with Universal Visual Representation》（ICLR 2020）的一条引用，全文不可获取（`get_fulltext` 返回 FULLTEXT_UNAVAILABLE），仅有元数据，引用语境未知 [E0007]。该引用方同时也是本报告第 5 篇代表作，属同一作者群内部的跨主题引用，可能只是参考文献列举，也可能涉及方法关联，**取得全文前不作任何关系判断**。
- 另一限制：3.1.3 中参考文献列举的著录存在作者列表差异（见 2.4），影响"该文献到底引用了哪个版本"的判定，但不影响"存在引用"这一事实。

### 3.2 A Survey of Domain Adaptation for Machine Translation（`doi:10.2197/ipsjjip.28.413`，DBLP: https://dblp.org/rec/journals/jip/ChuW20）

#### 3.2.1 检索覆盖

覆盖说明：该文总被引 177，扫描 40 条、返回 10 条候选；本节纳入证据 9 条（E0009–E0015、E0030、E0031），其中 `verified/fulltext` 5 条、`needs_review/metadata_only` 4 条。

#### 3.2.2 实质性正向引用

覆盖说明：本节 2 条证据（E0010、E0013），关系标签均为 `background`。本节**不主张**存在方法沿用或效果背书；下列两条仅在"承认先行工作"意义上构成弱正向表述，为便于读者定位而在此列出。

- 一篇 NMT 域适应/多域适应综述在引言将该综述定位为该方向的**先行综述**："Chu and Wang (2018) previously performed a brief survey on domain adaptation for NMT, later extended with more recent references (Chu & Wang, 2020)" [E0010]。属学术谱系上的承认，但同句带有范围界定（详见 3.2.3）。
- 一篇 TACL 论文在回顾机器翻译经典挑战时，将该综述列为围绕这些挑战展开的研究之一 [E0013]，属并列式承认，未展开讨论。
- 本次 40 条样本中**未观察到** `method_use` 或独立 `positive_evaluation` 型引用；这与"综述类成果更多被当作文献入口"的一般预期一致，但概括仅限本节样本。

#### 3.2.3 背景 / 局限 / 数据复用

覆盖说明：本节 4 条证据（E0009、E0010、E0011、E0012），全部 `background`；E0010 兼有"局限界定"内容，已在 3.2.2 计入，此处说明其局限面。

- **范围局限的第三方表述（本节信息量最高）**：上述 NMT 域适应综述在承认先行性的同时指出，该综述"focuses on a handful of domain adaptation methods, primarily mixed fine-tuning, instance weighting and architectural domain control"，并称本文提供 "a more substantive overview" [E0010]。这是本次证据中对目标综述**最具体的方法覆盖范围评价**，属局限型引用；评价该综述影响力时应与被引次数分开看。
- **跨领域背景引用**：一篇联邦域泛化综述在参考文献列出该综述的 arXiv 预印本版本 [E0009]；一篇 IEEE Access 域适应综述将其列为 NMT 域适应代表性文献，但著录为 COLING 2018 会议版 [E0011]。两条均说明该综述被用作"域适应"大类下的通用入口文献，而非 NMT 专门讨论。
- **方法论文中的背景铺垫**：Simple, Scalable Adaptation for NMT 在引言以该综述为据，说明 NMT 域适应已有多种探索、全参数微调仍为主流但需为每个领域/语言维护独立模型 [E0012]。这是"以综述为背景、再提出自身方法"的典型用法。
- 数据复用：本节证据中未发现复用该综述整理的数据集或分类体系的具体表述。

#### 3.2.4 未核查 / 限制

覆盖说明：本节 4 条证据（E0014、E0015、E0030、E0031），均为 `needs_review/metadata_only`、关系 `unknown`。

- 全文获取失败、引用语境未知者 4 条：BioScience 的多语言学术交流论文（上游拒绝）[E0014]；扩散模型图像复原综述（摘要为空、仅有元数据）[E0015]；BigData 2018 的"先验领域知识注入深度网络"（无可用全文源）[E0030]；NAACL 2019 的课程学习域适应（无可用全文源）[E0031]。
- E0015 与 E0031 的引用合理性存疑（图像复原综述、课程学习论文引一篇 NMT 域适应综述），可能为参考文献顺带著录或引用记录噪声；**取得全文前不作判断**。
- E0011 的著录版本为会议版，"期刊版是否被引"无法从该条证据区分。

### 3.3 Igniting Language Intelligence: The Hitchhiker's Guide from Chain-of-Thought Reasoning to Language Agents（`doi:10.1145/3719341`，DBLP: https://dblp.org/rec/journals/csur/ZhangYZTMHWGWLZ25）

#### 3.3.1 检索覆盖

覆盖说明：该文总被引 160，扫描 40 条、返回 10 条候选；本节纳入证据 10 条（E0017、E0018、E0019、E0026、E0033–E0038），其中 `verified/fulltext` 3 条、`needs_review/metadata_only` 7 条。核查成功率是 5 篇中最低的一节。

#### 3.3.2 实质性正向引用

覆盖说明：本节 0 条正向证据。为说明"已核查但未发现"，此处引用 3 条已核查证据（E0017、E0018、E0019），其关系标签均为 `background`，本节**不主张**存在方法沿用、框架复用或效果背书。

- 已取得全文的 3 条引用**全部**是参考文献列举：AutoAct 在参考文献列出该文预印本 [E0017]；一篇 CoT 推理综述在参考文献列出该文 [E0018]；一篇知识编辑综述在参考文献第 [30] 条列出该文 [E0019]。三者正文均未见对该文框架、分类体系或结论的实质使用片段。
- 因此在本节样本内不能主张实质性正向引用。该文作为 2024–2025 年发表的综述，其被引更多体现"领域入口文献"角色；但该判断受 7 条未核查证据限制（见 3.3.4）。

#### 3.3.3 背景 / 局限 / 数据复用

覆盖说明：本节 3 条证据（E0017、E0018、E0019），均 `background`、均 `verified`。

- 三条引用均以**预印本 `CoRR abs/2311.11797`（2023）**著录，作者列表中 "Rui Wang" 位于 "Mark Gerstein" 与 "Gongshen Liu" 之间 [E0017]、[E0018]、[E0019]。说明在 2024 年引用实践中该文主要以预印本形态传播，正式 CSUR 版本尚未成为主要引用对象（与 2.4 的版本差异说明一致）。
- 三条均属"清单式背景引用"：出现在参考文献中但不承担论证功能。引用方分别属自动智能体学习 [E0017]、思维链综述 [E0018]、知识编辑 [E0019] 三个不同子方向，可观察到该文被用作**跨子方向的共同背景**，但没有证据表明其分类框架被任何一方采纳。
- 数据复用/评测复用：已核查证据中未发现。

#### 3.3.4 未核查 / 限制

覆盖说明：本节 7 条证据（E0026、E0033–E0038），均为 `needs_review/metadata_only`、关系 `unknown`。

- 失败原因分三类：上游拒绝（Nature Communications 的 AI 科学家风险论文）[E0026]；全文抓取超时（KnowAgent [E0033]、MetaGPT [E0034]）；仅元数据、无可用全文源（AndroidWorld [E0035]、AI Agents vs. Agentic AI 的两个载体版本 [E0036]、[E0037]、LLM 多智能体系统开放问题 [E0038]）。
- 这 7 条中含被引量很高的引用方（MetaGPT 在 OpenAlex 显示 4607 次被引 [E0034]）；若其引用为实质性使用，将显著改变本节结论，**当前无法判断，需人工复核全文**。
- E0036 与 E0037 为同一题名的两个不同载体版本（SuperIntelligence 与 Information Fusion），属重复计数风险，统计时应视为一项工作。

### 3.4 Instance Weighting for Neural Machine Translation Domain Adaptation（`doi:10.18653/v1/d17-1155`，DBLP: https://dblp.org/rec/conf/emnlp/WangULCS17）

#### 3.4.1 检索覆盖

覆盖说明：该文总被引 154，扫描 40 条、返回 10 条候选；本节纳入证据 4 条（E0027、E0029、E0032、E0039），其中 `verified/fulltext` 2 条、`needs_review/metadata_only` 2 条。纳入数偏少，原因是本节返回候选中可获取全文者比例较低。

#### 3.4.2 实质性正向引用

覆盖说明：本节 0 条正向证据。已核查证据仅 2 条（E0027、E0029），关系标签均为 `background`，本节**不主张**存在方法沿用或正向背书。

- 两条均为参考文献列举：In-context Examples Selection for MT 在参考文献完整列出该文（含 EMNLP 2017、pages 1482–1488）[E0027]；跨域故障诊断综述在参考文献第 [28] 条列出该文，作为域适应方法文献之一 [E0029]。二者正文均未见对该实例加权方法的具体沿用或效果引用片段。
- 若需确认该方法是否被后续 NMT 域适应工作直接沿用，需扩大扫描范围（见第 5 节限制）。

#### 3.4.3 背景 / 局限 / 数据复用

覆盖说明：本节 2 条证据（E0027、E0029），均 `background`、均 `verified`。

- **跨领域外溢**：机械故障诊断领域的跨域知识迁移综述将该文列为域适应方法文献 [E0029]。这是一条**跨学科**著录，说明"实例加权/样本重加权"作为一般域适应技术被非 NLP 领域记录；但仅为参考文献层面，不能据此主张方法被移植。
- **同领域背景**：机器翻译上下文示例选择工作在参考文献列出该文 [E0027]，属同领域著录式引用。
- 局限/批评性引用与数据复用：本节证据中均未发现。

#### 3.4.4 未核查 / 限制

覆盖说明：本节 2 条证据（E0032、E0039），均 `needs_review/metadata_only`、关系 `unknown`。

- 多语言 NMT 综述（ACM Computing Surveys）全文获取失败（上游拒绝），引用语境未知 [E0032]。该文本身为高被引综述（OpenAlex 490 次），若含实质性讨论会改变 3.4.2 的判断。
- HPSG 句法分析论文仅有元数据，引用关系无法判断 [E0039]；其作者群与目标作者机构存在重叠（证据中显示上海交通大学关联），不排除同机构顺带著录，**属推测，未核验**。

### 3.5 Neural Machine Translation with Universal Visual Representation（`openalex:W2995558462`，DBLP: https://dblp.org/rec/conf/iclr/0001C0USLZ20）

#### 3.5.1 检索覆盖

覆盖说明：该文总被引 150，扫描 40 条、返回 10 条候选；本节纳入证据 12 条（E0016、E0020、E0021、E0022、E0023、E0028、E0040–E0045），其中 `verified/fulltext` 6 条、`needs_review/metadata_only` 6 条。纳入数超过"返回 10 条"，是因为同一引用文献（Good for Misconceived Reasons、On Vision Features in MMT）各提供 2 条不同语境的证据。

#### 3.5.2 实质性正向引用

覆盖说明：本节 2 条证据（E0021、E0022），关系标签 `method_use`，均 `verified`。这是 5 篇代表作中**唯一出现明确方法沿用**的一节。

- **检索流程被直接沿用**：Good for Misconceived Reasons 在 IWSLT 无图像设置中明确 "follow (Zhang et al., 2020) and retrieve top-5 images from Multi30K corpus"，即复用该文的图像检索式视觉上下文构造流程 [E0021]。
- **训练策略被直接沿用**：On Vision Features in Multimodal Machine Translation 在实验设置中 "adopted the early-stop training strategy (Zhang et al., 2020) to avoid the overfitting issue" [E0022]。
- 两条均为"技术组件级"沿用（检索流程、早停策略），而非整体架构复用；属较实质的学术使用，但不构成对该文结论的验证或背书。

#### 3.5.3 背景 / 局限 / 数据复用

覆盖说明：本节 4 条证据（E0016、E0020、E0023、E0028），均 `background`、均 `verified`。

- **方法描述型背景（信息量最高）**：Good for Misconceived Reasons 在 Background 部分具体描述该文方法——用 TF-IDF 构建 token-图像查找表，为源句检索主题相近图像，从而在无图像语料上构造图像-双语标注实例 [E0020]。这是本次证据中对该文技术路线最完整的第三方转述。
- **技术归类型背景**：On Vision Features in MMT 在引言把该文与 Wu 等 (2021)、Lin 等 (2020)、Yin 等 (2020) 并列为"门控融合"表示融合技术的代表性工作 [E0023]。该归类是引用方的分类，不等于原文自我定位。
- **任务并列型背景**：Vokenization 在相关工作把该文列为"借助视觉信息改进特定语言任务（机器翻译）"的代表工作之一 [E0016]。
- **参考文献列举**：Topic-Aware Multi-turn Dialogue Modeling 参考文献列出该文（ICLR 2020），正文无讨论 [E0028]。该条与本报告 3.1.4 的 E0007 为同一引用方，构成同一篇论文对目标作者两篇不同代表作各产生一条引用记录，统计时应避免重复计为两项独立影响力证据。
- 数据复用：E0021 复用 Multi30K 检索设置，已在 3.5.2 计入方法沿用，本节不重复计。

#### 3.5.4 未核查 / 限制

覆盖说明：本节 6 条证据（E0040–E0045），均为 `needs_review/metadata_only`、关系 `unknown`。

- 全部因全文不可得（抓取超时或无可用全文源）而无法判断引用关系：Multimodal-CoT（TMLR）[E0040]、Auto-GUI（Findings ACL 2024）[E0041]、Scene Graph as Pivoting（ACL 2023）[E0042]、Beyond CoT: Graph-of-Thought（arXiv）[E0043]、检索增强文本生成综述（arXiv）[E0044]、GoT（Findings NAACL 2024）[E0045]。
- **值得关注的模式（仅作提示，不作结论）**：这 6 条中多条疑为**同一作者群的后续大模型/多模态工作**，例如 Multimodal-CoT 与 Auto-GUI 的第一作者均为 Zhuosheng Zhang [E0040]、[E0041]。若确认，则本节样本内引用包含相当比例的"作者自引/同组引用"，会高估外部影响力；但**当前证据不足以确认引用语境**，需获取全文后复核。
- 本节被引目标为 OpenAlex ID（DBLP 记录无 DOI），引用匹配依赖 OpenAlex 作品归并，存在把不同版本（ICLR 正式版 vs 预印本）拆为多个作品的残余风险。

## 4 高影响力引用者观察

以下记录仅说明署名与官方身份。引用用途见逐篇正文核查，论文观点归于作者团队。

- Dan Roth 是引用论文的署名作者，署名单位为 University of Pennsylvania，名录单位为 University of Illinois at Urbana/Champaign，经 [DBLP 机构记录](https://dblp.org/pid/r/DanRoth) 和 [论文](https://dblp.org/rec/conf/iclr/GuptaLR0020) 交叉核对。[2009 年 · AAAI Fellow](https://aaai.org/about-aaai/aaai-awards/the-aaai-fellows-program/elected-aaai-fellows/) [E0001]
- Mohit Bansal 是引用论文的署名作者，论文单位与官方名录均为 University of North Carolina at Chapel Hill。[2025 年 · AAAI Fellow](https://aaai.org/about-aaai/aaai-awards/the-aaai-fellows-program/elected-aaai-fellows/) [E0016]



说明：本节只陈述证据中**已核查**（`verified`）的引用方作者层面 OpenAlex 指标。指标来自 OpenAlex 作者记录，存在同名合并污染（见 2.2），因此不用于排序或评价个人；本节不涉及任何荣誉或头衔。

- 引用方中出现的高被引作者示例（OpenAlex 指标）：
  - Dan Roth：h-index 103、被引 46141、作品 681；Sameer Singh：h-index 69、被引 69728、作品 270；Matt Gardner：h-index 49、被引 33393、作品 128（引用方为 Neural Module Networks for Reasoning over Text）[E0001]；
  - Dacheng Tao：h-index 204、被引 185200、作品 2120；Bo Du：h-index 110、被引 49644、作品 1061（引用方为 KGAN，TKDE）[E0005]；
  - Schahram Dustdar：h-index 98、被引 50885、作品 1285（引用方为联邦域泛化综述）[E0009]；
  - Mohit Bansal：h-index 99、被引 42662、作品 421（引用方为 Vokenization）[E0016]；
  - Luke Zettlemoyer：h-index 148、被引 206077、作品 468（引用方为 In-context Examples Selection for MT）[E0027]。
- **载体分布观察**：可核查的引用出现在 AAAI、ACL、EMNLP、NAACL、TACL、TKDE、ACM Computing Surveys、IEEE Access、IEEE Proceedings、Natural Language Engineering、Applied Sciences、JAIR 等差异较大的载体上 [E0002]、[E0003]、[E0005]、[E0010]、[E0011]、[E0013]、[E0018]、[E0019]、[E0024]、[E0027]。跨载体、跨学科（故障诊断 [E0029]、联邦学习/域泛化 [E0009]）的记录说明这些代表作在文献计量上具"领域入口"属性；但如 3.1.3、3.2.3、3.4.3 所示，多数为著录式而非实质使用。
- **自引/同组引用信号**：SG-Net 的引用方中有多篇含相同作者群（Hai Zhao / Zhuosheng Zhang 等共同作者）[E0001]、[E0002]、[E0003]、[E0004]、[E0006]、[E0025]；UVR-NMT 亦被同组工作著录 [E0028]。这提示被引计数中含可观的自引/同组引用成分，量化影响力时应予折扣。该判断基于证据中作者列表的重叠，属模式观察而非逐条确认。
- 未能纳入本节者：部分引用方为高影响载体或高被引论文，但对应条目仅取得元数据（`needs_review`），按本节规则不予引用，其引用语境留待人工复核。

## 5 覆盖统计与限制

### 5.1 数据源与工具口径

- `provider_mode = openalex_only`；`s2_enabled = false`。本次为 **OpenAlex-only** 分析；`s2_contexts_available = false`，因此**没有** S2 contexts/intents 数据，全部"实质性正向 / 背景 / 方法沿用"判断均来自 OpenAlex 元数据与可获取 PDF 片段的模型判读。
- 排序口径 `citation_sort = citation_count`。
- 官方名录：查询已启用，共 4 个名录（`checked_at` 约 2026-12-13T12:29:58Z），**本次无失败记录**。各名录记录数：AAAI Fellow 379、ACL Fellow 9、英国皇家学会院士 72、诺贝尔奖得主 749。官方名录为独立来源，正文未将任何名录条目归为 OpenAlex 字段；排序时优先核查身份已确认的候选。

### 5.2 逐篇覆盖统计

| 代表作 | 总被引 | 扫描 | 返回 | 纳入证据 | verified | needs_review | 核查成功率 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SG-Net | 216 | 40 | 10 | 10 | 9 | 1（E0007） | 90% |
| DA for MT 综述 | 177 | 40 | 10 | 9 | 5 | 4（E0014、E0015、E0030、E0031） | 56% |
| Igniting Language Intelligence | 160 | 40 | 10 | 10 | 3 | 7（E0026、E0033–E0038） | 30% |
| Instance Weighting | 154 | 40 | 10 | 4 | 2 | 2（E0032、E0039） | 50% |
| UVR-NMT | 150 | 40 | 10 | 12 | 6 | 6（E0040–E0045） | 50% |
| **合计** | **857** | **200** | **50** | **45** | **25** | **20** | **56%** |

关系标签分布（45 条）：`background`（不含 E0024 的正向面）22 条、`background + positive_evaluation` 1 条（E0024）、`method_use` 2 条（E0021、E0022）、`unknown` 20 条，合计 45 条。`unknown` 与 `needs_review` 完全重合（20 条），说明"未取得全文"是当前唯一未能定性引用关系的成因；同一引用文献可在不同章节产生多条证据（Good for Misconceived Reasons 提供 E0020 与 E0021、On Vision Features in MMT 提供 E0022 与 E0023），因此"引用文献数"少于"证据条数"。

### 5.3 主要限制

1. **采样截断**：每篇仅取被引列表前 40 条、返回 10 条，5 篇合计纳入 45 条证据，占 857 次被引的极小比例。本报告所有"未观察到某类引用"的表述均为**样本内判断**，不可外推为该文献全部被引的性质。
2. **全文可得性偏差**：20/45 条仅有元数据（上游拒绝、抓取超时、无可用全文源）。这类失败并非随机分布——近年发表在商业出版商平台的引用方失败率更高，因此**时间上偏新近、载体上偏商业出版的引用被系统性低估计**。
3. **OpenAlex-only 无 S2 上下文**：无法使用现成的引用意图标注，所有关系标签由模型依据片段判断，粒度为"参考文献条目"或"单句语境"，不能排除同一引用文献在不同章节有不同用法。
4. **作者消歧噪声**：OpenAlex 作者记录存在合并（见 2.2），影响第 4 节引用方指标的解读，也可能影响目标作者作品集合的完整性（题名匹配 12 条，实际可能更多或更少）。
5. **版本混淆**：被引论文以预印本/会议版/期刊版混合形式被引用（见 2.4），本报告按 OpenAlex 作品 ID 归并计数，可能把同一工作的不同版本引用合并，或把早期版本引用归到正式版名下。
6. **关系判断非人工通读**：所有引用关系由模型结合检索片段判断，未逐篇通读；`needs_review` 条目的最终定性需人工复核。

## 6 证据表

| 证据 ID | 被引代表作 | 引用文献 | 年份 | 关系标签 | 核查状态 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| E0001 | SG-Net | Neural Module Networks for Reasoning over Text | 2020 | background | verified / fulltext | 参考文献列预印本 arXiv:1908.05147，5 作者，无 Wang |
| E0002 | SG-Net | Retrospective Reader for Machine Reading Comprehension | 2021 | background | verified / fulltext | SQuAD2.0 对比表 EM 87.2 / F1 90.1 |
| E0003 | SG-Net | Semantics-Aware BERT for Language Understanding | 2020 | background | verified / fulltext | SQuAD2.0 单模型表列排行榜前三（85.2 / 87.9） |
| E0004 | SG-Net | DCMN+: Dual Co-Matching Network for Multi-Choice RC | 2020 | background | verified / fulltext | 参考文献 6 作者版，含 "Wang, R." |
| E0005 | SG-Net | KGAN: KG-Augmented Network for Aspect-Based Sentiment Analysis | 2023 | background | verified / fulltext | 参考文献含 "H. Zhao, and R. Wang"；跨任务著录 |
| E0006 | SG-Net | Topic-Aware Multi-turn Dialogue Modeling | 2021 | background | verified / fulltext | 参考文献含 "Zhao, H.; and Wang, R." |
| E0007 | SG-Net | Neural Machine Translation with Universal Visual Representation | 2020 | unknown | needs_review / metadata_only | 全文不可得；引用方同属目标作者另一代表作 |
| E0008 | SG-Net | A Survey on Machine Reading Comprehension Systems | 2022 | background | verified / fulltext | 综述"高被引 MRC 论文"归类统计 |
| E0009 | DA for MT 综述 | Federated Domain Generalization: A Survey | 2025 | background | verified / fulltext | 引 arXiv:1806.00258 预印本版 |
| E0010 | DA for MT 综述 | DA and Multi-DA for NMT: A Survey (JAIR) | 2022 | background | verified / fulltext | 承认先行性并指出方法覆盖有限（局限型） |
| E0011 | DA for MT 综述 | Domain Adaptation: Challenges, Methods, Datasets, Applications | 2023 | background | verified / fulltext | 著录为 COLING 2018 会议版 |
| E0012 | DA for MT 综述 | Simple, Scalable Adaptation for NMT | 2019 | background | verified / fulltext | 引言以该综述为背景铺垫 |
| E0013 | DA for MT 综述 | Salute the Classic (TACL) | 2025 | background | verified / fulltext | 并列列举于 MT 挑战相关研究 |
| E0014 | DA for MT 综述 | Overcoming Language Barriers in Academia | 2022 | unknown | needs_review / metadata_only | 上游拒绝，语境未知 |
| E0015 | DA for MT 综述 | Diffusion Models for Image Restoration and Enhancement: A Survey | 2025 | unknown | needs_review / metadata_only | 摘要缺失，引用合理性待核 |
| E0016 | UVR-NMT | Vokenization | 2020 | background | verified / fulltext | 相关工作列举为视觉辅助语言任务代表 |
| E0017 | Igniting | AutoAct | 2024 | background | verified / fulltext | 引 CoRR abs/2311.11797 预印本 |
| E0018 | Igniting | A Survey of Chain of Thought Reasoning (ACL) | 2024 | background | verified / fulltext | 参考文献列举，引预印本 |
| E0019 | Igniting | A Comprehensive Study of Knowledge Editing for LLMs | 2024 | background | verified / fulltext | 参考文献第 [30] 条，引预印本 |
| E0020 | UVR-NMT | Good for Misconceived Reasons（ACL） | 2021 | background | verified / fulltext | 具体转述 TF-IDF token-图像检索方法 |
| E0021 | UVR-NMT | Good for Misconceived Reasons（ACL） | 2021 | method_use | verified / fulltext | 沿用 top-5 图像检索流程（Multi30K） |
| E0022 | UVR-NMT | On Vision Features in Multimodal MT | 2022 | method_use | verified / fulltext | 沿用 early-stop 训练策略 |
| E0023 | UVR-NMT | On Vision Features in Multimodal MT | 2022 | background | verified / fulltext | 归入"门控融合"代表工作 |
| E0024 | SG-Net | A Survey on MRC—Tasks, Evaluation Metrics and Benchmark Datasets | 2020 | background + positive_evaluation | verified / fulltext | 描述 SDOI-SAN，称取得 SQuAD 当时最优 |
| E0025 | SG-Net | Bipartite Flat-Graph Network for Nested NER | 2020 | background | verified / fulltext | 参考文献列举 |
| E0026 | Igniting | Risks of AI scientists | 2025 | unknown | needs_review / metadata_only | 上游拒绝 |
| E0027 | Instance Weighting | In-context Examples Selection for MT | 2023 | background | verified / fulltext | 参考文献完整著录 EMNLP 2017 |
| E0028 | UVR-NMT | Topic-Aware Multi-turn Dialogue Modeling | 2021 | background | verified / fulltext | 参考文献列举 |
| E0029 | Instance Weighting | Cross-Domain Fault Diagnosis Using Knowledge Transfer Strategy: A Review | 2019 | background | verified / fulltext | 跨学科著录（故障诊断综述） |
| E0030 | DA for MT 综述 | Incorporating Prior Domain Knowledge into DNNs | 2018 | unknown | needs_review / metadata_only | 无可用全文源 |
| E0031 | DA for MT 综述 | Curriculum Learning for DA in NMT | 2019 | unknown | needs_review / metadata_only | 无可用全文源 |
| E0032 | Instance Weighting | A Survey of Multilingual NMT | 2020 | unknown | needs_review / metadata_only | 上游拒绝 |
| E0033 | Igniting | KnowAgent | 2025 | unknown | needs_review / metadata_only | 抓取超时 |
| E0034 | Igniting | MetaGPT | 2024 | unknown | needs_review / metadata_only | 抓取超时；被引量高，结论敏感 |
| E0035 | Igniting | AndroidWorld | 2025 | unknown | needs_review / metadata_only | 仅元数据 |
| E0036 | Igniting | AI Agents vs. Agentic AI（SuperIntelligence） | 2025 | unknown | needs_review / metadata_only | 仅元数据；与 E0037 同题重复版本 |
| E0037 | Igniting | AI Agents vs. Agentic AI（Information Fusion） | 2025 | unknown | needs_review / metadata_only | 仅元数据；与 E0036 同题重复版本 |
| E0038 | Igniting | LLM Multi-Agent Systems: Challenges and Open Problems | 2024 | unknown | needs_review / metadata_only | 仅元数据 |
| E0039 | Instance Weighting | HPSG Parsing on Penn Treebank | 2019 | unknown | needs_review / metadata_only | 仅元数据 |
| E0040 | UVR-NMT | Multimodal Chain-of-Thought Reasoning in Language Models | 2024 | unknown | needs_review / metadata_only | 仅元数据；疑同组引用 |
| E0041 | UVR-NMT | You Only Look at Screens（Auto-GUI） | 2024 | unknown | needs_review / metadata_only | 抓取超时；疑同组引用 |
| E0042 | UVR-NMT | Scene Graph as Pivoting | 2023 | unknown | needs_review / metadata_only | 抓取超时 |
| E0043 | UVR-NMT | Beyond Chain-of-Thought: Graph-of-Thought Reasoning | 2023 | unknown | needs_review / metadata_only | 仅元数据 |
| E0044 | UVR-NMT | A Survey on Retrieval-Augmented Text Generation | 2022 | unknown | needs_review / metadata_only | 仅元数据 |
| E0045 | UVR-NMT | GoT: Effective Graph-of-Thought Reasoning | 2024 | unknown | needs_review / metadata_only | 仅元数据 |
