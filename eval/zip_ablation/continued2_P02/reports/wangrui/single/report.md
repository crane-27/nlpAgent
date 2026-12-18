# 王瑞（Rui Wang）学术引用影响力调研报告

## 1 调研范围与方法

**调研对象与身份确认。** 本次调研针对上海交通大学王瑞（Rui Wang，ORCID 0000-0001-8007-2503）。首先以 ORCID 与姓名、机构联合调用学者候选检索，返回唯一候选 openalex:A5100431149，匹配依据为“ORCID 精确匹配”，匹配置信度为 high；该档案的公开计量记录显示 h 指数为 43、总被引 7,046 次、收录作品 262 篇。身份得到确认后进入代表作筛选与被引核查，未在身份存疑的情况下继续。

**时间与角色范围。** 代表作发表年份限定在 2015–2026 年；被引检索年份上下界均为空值，即对两个方向都不设限制，凡数据库收录的后续引用均纳入扫描。作者角色策略设为“纳入全部署名角色（含通讯作者）”，即第一作者、通讯作者与共同作者署名均计入代表作候选与引用判断，不限于通讯作者。

**数据源模式。** 本次采用 `provider_mode = openalex_only`、`s2_enabled = false` 的配置，即仅依赖 OpenAlex 免费公开文献与多源开放获取（OA）全文核查，不依赖 Semantic Scholar 的引文上下文与引用意图标注。因此每一条引用语境都必须回到可获取的正文中逐句定位，不能用标题或摘要猜测。

**检索与排序参数。** 引用列表按被引量降序（`citation_sort = citation_count`）排序，单篇扫描上限 120 条、返回上限 30 条；每页取 3 条并按游标翻页，以避免响应截断。实际归档包内五篇代表作可检索到的引用记录分别为 13、9、13、5、9 条，合计 49 条，全部完成扫描。

**全文与证据标准。** 全文总额度 100 篇、单篇代表作 15 篇、新增下载额度为 0，全部正文均来自已缓存或公开 OA 版本，未触发新的下载尝试。正文定位方式为：先取得全文摘录，再在文内检索目标论文的引用语境；引用片段过于简略时扩大上下文窗口复读后再判断关系。只有能逐字回溯到工具返回文本的短引才登记为“已验证”证据；仅取得元数据、或虽取得全文但未能定位正文引用语境的条目，一律登记为“未验证·待复核”，不参与任何正向或过滤统计。

**关注方向响应。** 本次关注方向为机器翻译、自然语言处理、多模态实体链接、情感分析、阅读理解以及方法采用与扩展。入选的五篇代表作恰好分别落在情感分析（面向方面的情感分析）、机器翻译、阅读理解、多模态实体链接与多模态情感分析等方向，与关注方向一致。关注名单为空，无需响应特定名单约束。

**开源生态。** 因本次范围开启了开源生态维度，对部分代表作另行做了 GitHub／模型社区／技术社区的即时快照观测（结果见第 5 节），作为学术引用之外的工程生态补充维度，不直接等同于同行评审学术评价。

## 2 学者消歧与代表作

身份消歧依据为 ORCID 精确匹配与机构一致性：候选档案的 ORCID、姓名与上海交通大学归属均与请求一致，且其作品列表中有三篇代表作的目标学者署名单位分别为阿里巴巴集团、日本情报通信研究机构（NICT）与上海大学，与其在不同时期的多机构任职经历吻合，故按同一学者处理。需要说明的是，该档案在公开计量库中聚合了较多同名机构的附属记录，故消歧仅以 ORCID 为锚点。

代表作筛选方面，作品列表工具在 2015–2026 年窗口内共返回 5 篇作品（列表总数为 5），恰好等于本次设定的代表作上限 5 篇，因此按被引量降序全部纳入，未再作额外剔除或方向内二次分组。

| 序号 | 代表作标题 | 年份／发表场所 | 目标学者署名角色 | 总被引数 | 入选理由 |
| --- | --- | --- | --- | --- | --- |
| 3.1 | Relational Graph Attention Network for Aspect-based Sentiment Analysis | 2020／ACL | 末位作者（共同作者） | 874 | 窗口内被引最高，情感分析方向；窗口内作品总数等于上限，按被引降序全部纳入 |
| 3.2 | Exploring Human-Like Translation Strategy with Large Language Models | 2024／TACL | 中间作者兼通讯作者 | 298 | 被引第二，机器翻译方向；通讯作者角色 |
| 3.3 | SG-Net: Syntax-Guided Machine Reading Comprehension | 2020／AAAI | 末位作者（共同作者） | 221 | 被引第三，阅读理解方向 |
| 3.4 | RAFT: Robust Adversarial Fusion Transformer for multimodal sentiment analysis | 2025／Array | 第一作者 | 169 | 被引第四，多模态情感分析方向；第一作者角色 |
| 3.5 | WikiDiverse: A Multimodal Entity Linking Dataset with Diversified Contextual Topics and Entity Types | 2022／ACL | 中间作者（共同作者） | 86 | 被引第五，多模态实体链接方向；窗口内全部作品之一 |

## 3 逐篇被引分析

### 3.1 Relational Graph Attention Network for Aspect-based Sentiment Analysis（R-GAT，ACL 2020）

#### 3.1.1 影响力摘要与检索覆盖

> **单篇影响力摘要** 该文提出的关系图注意力网络（R-GAT）以带标签依存边编码面向方面的依存树。后续 ABSA 研究主要把它当作句法图建模的代表性方法：或沿用其双仿射解析器与依存树构造设置 [E0002、E0004]，或在相关工作中将其概括为“扩展图注意力以编码带标签边”的方法 [E0001、E0003]，或直接列为图神经网络类对比基线并引用其已发表数值 [E0005、E0006]。本次未发现可核实的方法采用、扩展或明确正面评价；另 6 篇虽取得全文但未能定位正文引用语境 [E0023、E0024、E0025、E0026、E0027、E0028]，3 篇未纳入全文核查，均未计入上述统计。本次结论严格限定于实际核查材料。

检索覆盖：本篇代表作总被引 874 次；归档包内可检索到的引用记录 13 条（列表总数 13），已全部扫描（13 条），无去重合并损失。其中 10 篇取得了可检索的正文全文，4 篇成功定位到可逐字回查的正文短引并登记为已验证证据（共 6 条：2 条实验设置复用、4 条背景）；独立正向引用论文数为 0；6 篇属已取得全文但未能定位正文语境的待复核条目；另有 3 篇未纳入全文核查。唯一引用论文口径按“不同引用论文”去重，同一论文多处引文只计 1 篇。

#### 3.1.2 实质性正向引用（方法采用 / 扩展 / 明确正面评价）

本次未发现可核实的正向引用证据。

#### 3.1.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

有 2 篇属于实验设置层面的复用，需要与“方法采用”区分开来：BiSyn-GAT+ 明确声明沿用包括 R-GAT 在内的既有做法，使用深层双仿射解析器获取依存树 [E0002]；“Does syntax matter?” 则依据目标论文报告的结论采用双仿射解析器标定依存树，并把 R-GAT 作为受测的三类树模型之一 [E0004]。这两处复用的是评测与实验配置，不是 R-GAT 的关系图注意力结构本身。

其余 4 篇为泛泛背景或基线列举，已按规则过滤、未计入正向影响力证据：包括把 R-GAT 概括为“构造面向方面的依存树并扩展图注意力网络以编码带标签边” [E0001]、在方法章节把 RGAT 作为依存树建模范式之一的代表加以介绍 [E0003]、在基线段落将其列入图神经网络类对比方法 [E0005]、在相关工作与基线设置中概述其编码依存边类型的做法 [E0006]。本次未发现针对该文的局限性对比或负向批评记录。

#### 3.1.4 未核查材料边界

6 篇引用文献虽已在缓存全文中检索，但未能定位到正文引用语境（仅见参考文献条目或数字编号引用），其引用性质暂不作判断，未计入任何统计 [E0023、E0024、E0025、E0026、E0027、E0028]。另有 3 篇（RESDSQL、Graphix-T5、RASAT）因全文额度优先分配给与情感分析最相关的候选，未纳入本次全文核查，其引用性质未作判断；这 3 篇与前 6 篇共同构成本篇代表作的未核实边界。

### 3.2 Exploring Human-Like Translation Strategy with Large Language Models（MAPS，TACL 2024）

#### 3.2.1 影响力摘要与检索覆盖

> **单篇影响力摘要** 该文提出的 MAPS 框架让大模型“先分析再翻译”，在被引研究中主要被当作类人翻译策略与类思维链提示的代表。最实质的一项来自同一研究团队的多智能体辩论工作：其把 MAPS 复现为常识机器翻译的对比方法，并报告 MAPS 相对 GPT-3.5-Turbo 基线带来提升，构成明确的正向收益报告 [E0007]。另有研究分别在方法流程复述、相关工作概括、并列文献列举、类人基线对比以及质量估计指导解码的用途上对它作背景性提及 [E0008、E0009、E0010、E0011、E0012、E0013]；本次未发现数据集或评测集的单独复用。3 篇虽取得全文但未能定位正文引用语境 [E0029、E0030、E0031]，未纳入上述统计。本次结论严格限定于实际核查材料。

检索覆盖：本篇代表作总被引 298 次；归档包内可检索引用记录 9 条（列表总数 9），已全部扫描（9 条）。其中 9 篇全部取得可检索全文，6 篇成功定位可逐字回查的正文短引（登记 7 条已验证证据：1 条明确正面评价、6 条背景）；独立正向引用论文数为 1；3 篇为已取得全文但未能定位正文语境的待复核条目；无未纳入核查的引用文献。

#### 3.2.2 实质性正向引用（方法采用 / 扩展 / 明确正面评价）

该代表作最实质的正向影响来自多智能体辩论（Multi-Agent Debate）框架一文。该文在常识机器翻译（Common MT）评测上把 MAPS 复现为对比方法，并先在方法设置中把 MAPS 的流程复述为“让大模型模仿人类翻译过程：先分析再翻译”，随后在结果分析段落直接写明 MAPS 相对 GPT-3.5-Turbo 基线取得了改进：

> “MAPS and Self-Reflec achieve improvements over baseline GPT-3.5-Turbo.” [E0007]

与该判断对应的结果表同时显示 Turbo + MAPS 相对 Turbo 基线在词法项自动指标上由 80.3 升至 81.9、人工直接评估项由 3.14 升至 3.43，属于“报告收益、验证有效”意义上的正向评价，而非仅作背景罗列。需要客观交代的是，该引用论文与目标论文共享多位作者（包括目标学者本人），属于同一研究团队的自引性质引用，其独立性有限，不宜等同于独立第三方的外部背书。

#### 3.2.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

本次核查未发现纯数据复用或局限性对比记录；6 篇已验证文献均属背景性提及，已按规则过滤未计入正向影响力证据。其形态包括：对该文方法流程的复述 [E0008]、在综述后续工作时把它概括为“类思维链框架以生成类人翻译” [E0009]、与其他研究并列作为“对话式大模型具优秀翻译能力”的佐证 [E0010]、作为“类人基线策略”与之对比并按统计显著性簇报告自身优势 [E0011]、作为“质量估计模型用于指导解码过程”的例证 [E0012]，以及仅在引言列举大模型应用场景时以参考文献标记“机器翻译” [E0013]。其中最后一类属典型的泛泛背景引用，本条仅为统计口径而保留，不作影响力解读。

#### 3.2.4 未核查材料边界

3 篇（大模型类比推理提示、多语言大模型的跨语言能力与知识壁垒、大模型议价能力评测）已取得全文并检索，但未能定位到正文引用语境，暂未计入任何统计 [E0029、E0030、E0031]。本次该篇代表作的引用文献均已纳入全文核查范围，无因额度原因未尝试的条目。

### 3.3 SG-Net: Syntax-Guided Machine Reading Comprehension（AAAI 2020）

#### 3.3.1 影响力摘要与检索覆盖

> **单篇影响力摘要** 该文提出的语法引导注意力（SDOI-SAN）把依存句法约束注入 Transformer 自注意力。最实质的影响来自作者团队自身的 TPAMI 期刊扩展版，其明确声明把该会议方法扩展至自然语言理解、推理与生成任务并补充了更全面的实验与泛化性验证 [E0014]。其余已验证引用多为背景与榜单对比：或被概括为“在微调阶段以句法引导 Transformer 忽略冗余词”的代表工作 [E0015]，或在 SQuAD 2.0 榜单对比表与结果表中引用其成绩作为参照 [E0016、E0017]。本次未发现方法采用或明确正面评价。另 7 篇虽取得全文但未能定位正文引用语境 [E0032、E0033、E0034、E0035、E0036、E0037、E0038]，2 篇未纳入全文核查，均未计入上述统计。本次结论严格限定于实际核查材料。

检索覆盖：本篇代表作总被引 221 次；归档包内可检索引用记录 13 条（列表总数 13），已全部扫描（13 条）。其中 11 篇取得可检索全文，4 篇成功定位可逐字回查的正文短引（登记 4 条已验证证据：1 条方法扩展、3 条背景）；独立正向引用论文数为 1（方法扩展）；7 篇为已取得全文但未能定位正文语境的待复核条目；2 篇未纳入全文核查。

#### 3.3.2 实质性正向引用（方法采用 / 扩展 / 明确正面评价）

**方法扩展。** 该代表作最实质的影响来自同团队随后发表的 TPAMI 期刊论文《SG-Net: Syntax Guided Transformer for Language Representation》。该文在引言与脚注中明确交代其与会议版的关系，并界定扩展范围：

> “This paper extends the previous syntax-guided attention method to natural language comprehension, inference, and generation tasks.” [E0014]

该扩展版把原方法从机器阅读理解扩展到自然语言推理与神经机器翻译等任务，并补充实验以验证有效性、在多个基准上的泛化能力与案例分析。需要说明：两文作者高度重叠（第一作者、通讯作者与末位作者均相同），因此这是一次“同团队自扩展”，反映方法的可延伸性，而非独立第三方的方法采纳。

**方法采用与明确正面评价。** 在已验证材料中，本次未发现独立第三方对 SG-Net 的方法采用或明确正面评价；SemBERT 与 Retrospective Reader 两文虽在表格中引用其成绩，但均以自身模型超越该成绩为结论，不构成对 SG-Net 的正面评价，已归入下一小节处理。

#### 3.3.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

3 篇已验证文献属背景或榜单对比性提及，已按规则过滤：语法增强预训练工作在相关工作段落把该文作为“在微调阶段用句法引导 Transformer 忽略冗余词以提升阅读理解”的代表 [E0015]；SemBERT 在 SQuAD 2.0 单模型榜单对比表中把 SG-Net 列为当时榜上前三系统之一（EM 85.2／F1 87.9）[E0016]；Retrospective Reader 在结果表中引用 SG-Net 的官方榜单成绩（EM 87.2／F1 90.1）作为参照 [E0017]。本次未发现针对该文的局限性对比或负向批评，也未发现独立的数据集或评测集专用复用记录（榜单条目仅为成绩引用）。

#### 3.3.4 未核查材料边界

7 篇（DUMA 多选项阅读理解、多跳问答子问题评测、文档级关系抽取判别式推理、表格问答行列语义、对抗词替换防御、主题感知多轮对话、多轮对话话语与说话人表征）已取得全文并检索，但均只在参考文献列表定位到条目，正文引用语境未能确认，暂未计入任何统计 [E0032、E0033、E0034、E0035、E0036、E0037、E0038]。另有 2 篇（DCMN+ 多选项阅读理解、教育人工智能平台部署案例）未纳入本次全文核查，其引用性质未作判断。

### 3.4 RAFT: Robust Adversarial Fusion Transformer for multimodal sentiment analysis（Array 2025）

#### 3.4.1 影响力摘要与检索覆盖

> **单篇影响力摘要** 该文提出面向多模态情感分析的鲁棒对抗融合 Transformer（RAFT），发表时间为 2025 年。归档包内可检索到的后续引用仅 5 条，集中在 2025–2026 年的多模态与联邦情感计算文献。本次核查未能从任何一篇引用文献的正文中定位到对应引用语境：4 篇取得全文并检索，只在参考文献列表中见到条目 [E0039、E0040、E0041、E0042]，1 篇未纳入全文核查；因此未发现可核实的方法采用、扩展或明确正面评价，也未发现可核实的数据复用、背景或局限表述。本次结论严格限定于实际核查材料。

检索覆盖：本篇代表作总被引 169 次；归档包内可检索引用记录 5 条（列表总数 5），已全部扫描（5 条）。其中 4 篇取得可检索全文，但成功定位可逐字回查正文短引的论文数为 0；独立正向引用论文数为 0；4 篇为已取得全文但未能定位正文语境的待复核条目；1 篇未纳入全文核查。该篇是本报告中“全文可达但引用语境不可达”比例最高的一篇，原因在于四篇引用文献的正文引用均以数字编号形式出现，而抽取文本中编号与参考文献列表之间的对应关系不足以稳定复原。

#### 3.4.2 实质性正向引用（方法采用 / 扩展 / 明确正面评价）

本次未发现可核实的正向引用证据。

#### 3.4.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

本次未发现可核实的数据复用、背景提及或负向批评记录，故该小节无过滤条目可汇总。

#### 3.4.4 未核查材料边界

4 篇（联邦不确定性感知融合 FedUAF、图与大模型融合综述、可解释联邦语音情感识别、阿拉伯语门控跨模态注意力网络）已取得全文并检索，但只在参考文献列表见到条目、正文引用语境未能确认，暂未计入任何统计 [E0039、E0040、E0041、E0042]。另有 1 篇（动态双交叉注意力融合的仇恨言论检测）未纳入本次全文核查，其引用性质未作判断。

### 3.5 WikiDiverse: A Multimodal Entity Linking Dataset with Diversified Contextual Topics and Entity Types（ACL 2022）

#### 3.5.1 影响力摘要与检索覆盖

> **单篇影响力摘要** 该文发布的 WikiDiverse 多模态实体链接数据集，是其在后续研究中最核心的影响形态。4 篇已验证后续工作把它与 WikiMEL、RichpediaMEL 并列为三大公开基准，并直接用于模型训练与评测，属数据集层面的复用 [E0018、E0019、E0020、E0021]；1 篇在数据集体例对比中将其作为已有的多模态实体链接数据集列出，以衬托自身语料的规模与标注差异 [E0022]。本次未发现方法采用、扩展或明确正面评价——引用方复用的是评测基准而非原论文的方法本身，二者须严格区分。另 1 篇虽取得全文但未能定位正文引用语境 [E0043]，3 篇未纳入全文核查，均未计入上述统计。本次结论严格限定于实际核查材料。

检索覆盖：本篇代表作总被引 86 次；归档包内可检索引用记录 9 条（列表总数 9），已全部扫描（9 条）。其中 6 篇取得可检索全文，5 篇成功定位可逐字回查的正文短引（登记 5 条已验证证据：4 条数据复用、1 条背景）；独立正向引用论文数为 0；1 篇为已取得全文但未能定位正文语境的待复核条目；3 篇未纳入全文核查。

#### 3.5.2 实质性正向引用（方法采用 / 扩展 / 明确正面评价）

本次未发现可核实的正向引用证据。

#### 3.5.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

4 篇已验证文献属于数据集复用，须与“方法采用”严格区分：M3EL 把 WikiDiverse 作为三个主评测集之一用于其多级匹配模型的训练与评测 [E0018]；MMoE 在 WikiMEL、RichpediaMEL 与 WikiDiverse 三个基准上开展主实验与消融实验，并沿用既有训练／验证／测试划分 [E0019]；KGMEL 使用 WikiDiverse 等三个公开数据集，并据此统计知识库三元组的分布特性 [E0020]；MIMIC 选取 WikiDiverse 等三个公开数据集验证其多粒度交互网络，并沿用原始数据划分 [E0021]。

1 篇为背景性数据集对比：Grounded MNER 在数据集对比段落把 WikiDiverse 列为“由 Wang 等 2022 年提出的新数据集”，用以说明自身新语料规模更大且首次同时包含文本与视觉标注 [E0022]。本次未发现针对该数据集的局限性或负向批评记录。需要补充的是，即便有论文报告在该数据集上取得超越前人的成绩（例如 M3EL、MMoE 报告优于现有最好基线），被超越的对象也是当时的榜单最优方法，而非该论文自身提出的模型，故不能据此计为正向方法评价。

#### 3.5.4 未核查材料边界

1 篇（多模态实体集合扩展数据集 MESED）已取得全文并检索，但未能定位到正文引用语境，暂未计入任何统计 [E0043]。另有 3 篇（知识驱动足球解说视频描述基准 GOAL、开放域序列理解大模型 SeqGPT、生命科学知识图谱综述）未纳入本次全文核查，其引用性质未作判断。

## 4 高影响力与知名学者正向引用观察

本节只纳入核查状态为“已验证”、且引用关系属于方法采用、方法扩展或明确正面评价的条目。需要先明确一条审慎边界：**某位知名学者出现在后续论文的共同作者或通讯作者名单中，仅表明其参与或指导了该项研究，不能自动等同于其本人的显性学术背书或个人评价。** 本次可核实的正向条目共 2 条，分属两类形态。

**（一）方法扩展：SG-Net 的 TPAMI 期刊版（对应 3.3）。** 该扩展版把 AAAI 2020 会议方法推广至自然语言理解、推理与生成任务，并补充泛化性实验 [E0014]。第一作者张卓生（Zhuosheng Zhang）的身份核验置信度为 high，机构归属为上海交通大学，公开计量记录显示其 h 指数 46、总被引 13,378 次（核验来源：https://openalex.org/A5070962435 、https://bcmi.sjtu.edu.cn/~zhangzs/ ）。通讯作者赵海（Hai Zhao）的身份核验置信度为 high，机构归属为上海交通大学，公开计量记录显示其 h 指数 33、总被引 5,449 次（核验来源：https://openalex.org/A5100457332 、https://orcid.org/0000-0002-3392-2584 ）。同时应指出：该扩展版与目标论文作者高度重叠，属同团队自扩展，其影响主要来自期刊载体与实验规模的扩充，而非独立第三方的采纳。

**（二）明确正面收益报告：多智能体辩论一文对 MAPS 的验证（对应 3.2）。** 该文报告 MAPS 相对 GPT-3.5-Turbo 基线在常识机器翻译上取得改进，属“报告收益、验证有效”意义上的正向评价 [E0007]。该文第一作者为梁天（Tian Liang），末位作者为涂兆鹏（Zhaopeng Tu，腾讯）。更需注意的是，该文与目标论文共享多位作者（含目标学者本人），属团队自引，独立性有限，不宜写成外部学者的独立背书。

**（三）未出现在正向一侧的高计量团队（仅作口径说明）。** 本次核验中另有若干身份置信度为 high 的高计量学者出现在引用链上，但其引用关系属数据集复用而非方法采用或正面评价，故不计入本节正向叙事：MIMIC 一文末位作者陈恩红（Enhong Chen，中国科学技术大学）的公开计量记录为 h 指数 102、总被引 49,114 次（核验来源：https://openalex.org/A5048237545 ），对应证据 [E0021]；M3EL 与 MMoE 两文末位作者 Jeff Z. Pan（爱丁堡大学）的公开计量记录为 h 指数 57、总被引 12,602 次（核验来源：https://openalex.org/A5066422711 ），对应证据 [E0018、E0019]。三者对 WikiDiverse 的使用属于对评测基准的选择，不构成对其方法的正面评价，也不构成个人学术背书。

除以上之外，本次已验证材料中未出现其他高计量学者给出方法采用、扩展或明确正面评价的情形。

## 5 覆盖统计与限制

**数据源与模式（再次明确）。** 本次全程采用 `provider_mode = openalex_only`、`s2_enabled = false`，即 OpenAlex 免费公开文献配合多源开放获取全文核查，不依赖 Semantic Scholar 引文上下文；由于该模式下引用记录不带引用意图与是否高影响的标注，全部引用关系判断均来自正文逐句定位。代表作年份区间为 2015–2026，被引检索年份上下界均为空（不限）。

**逐篇代表作引用覆盖。**

| 代表作 | 年份 | 总被引 | 包内可检索引用记录 | 已扫描 | 取得全文的引用论文 | 取得已核实正文短引的论文 | 独立正向引用论文 | 待复核 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3.1 Relational Graph Attention Network for ABSA | 2020 | 874 | 13 | 13 | 10 | 4 | 0 | 6 |
| 3.2 Exploring Human-Like Translation Strategy with LLMs | 2024 | 298 | 9 | 9 | 9 | 6 | 1 | 3 |
| 3.3 SG-Net: Syntax-Guided Machine Reading Comprehension | 2020 | 221 | 13 | 13 | 11 | 4 | 1 | 7 |
| 3.4 RAFT: Robust Adversarial Fusion Transformer | 2025 | 169 | 5 | 5 | 4 | 0 | 0 | 4 |
| 3.5 WikiDiverse | 2022 | 86 | 9 | 9 | 6 | 5 | 0 | 1 |
| 合计 | — | 1,648 | 49 | 49 | 40 | 19 | 2 | 21 |

**检索入选情况说明。** 五篇代表作合计扫描 49 条引用记录，全部纳入核查；其中 40 篇取得可检索全文（单篇均未超过 15 篇上限，合计未触及 100 篇总额度），19 篇成功定位到可逐字回查的正文短引并登记为已验证证据（共 22 条：1 条明确正面评价、1 条方法扩展、6 条数据复用、14 条背景），21 篇属已取得全文但未能定位正文语境的待复核条目，另有 9 篇因全文额度优先分配给最相关候选而未纳入全文核查。上述 40 篇全文全部来自缓存或公开 OA 版本，新增下载尝试次数为 0。

**已核实正向支持的分布。** 独立正向支持论文仅 2 篇，且分别来自同团队（3.2 的团队自引与 3.3 的期刊自扩展），独立第三方的方法采用或明确正面评价在本次核查范围内为 0 篇。与之相对，数据集／实验设置复用（6 篇，集中在 3.1 的解析器配置与 3.5 的评测基准）与背景及基线对比（14 篇）构成了该学者代表作被引的绝大部分。这一形态说明，被引总量与“方法层面的实质影响力”在本组数据中并不同步，本报告不将高被引数直接换算为正向影响力。

**开源与社区生态补充观测（独立于学术引用核查，不直接等同于同行评审学术评价）。** 按本次范围开启的开源生态维度做了即时快照：R-GAT 代表作在公开代码托管平台按方法简称与论文标题检索共匹配到 2 个相关仓库，其中 1 个德语方面级情感分析比较研究明确把关系图注意力网络与方面特定图卷积网络并列为对比方法，另有 1 个复现类仓库同时复现该文与另一双 MRC 框架工作；相关仓库星标与分叉均为个位数低位，未观测到模型或数据集的社区托管条目，总体呈现为“基线复现对象”形态。WikiDiverse 代表作匹配到 6 个相关仓库，累计星标 269、分叉 21，其中包含作者方发布的官方数据仓库（约 38 星，Apache-2.0 许可），以及多个在自身论文中把该数据集作为基准的第三方实现仓库（星标约 37、30、28、17），与 3.5.3 的数据集复用证据相互印证。模型社区接口在本次抓取时出现域名解析失败，故模型与数据集下载量等指标未获取，此处不作推断；仓库匹配与依赖声明仅为线索，不能证明生产部署或实际使用。

**方法学边界。** 其一，全文可达性：本次 OpenAlex-only 模式下的引用记录普遍采用数字编号或年份标注形式，抽取文本中参考文献区与正文的对应关系不稳定，这是 21 篇待复核条目的主因，属“已取得全文但无法定位语境”，不可与“全文获取失败”混同；9 篇未纳入核查者属“因额度未尝试”，亦不可归为无法访问。其二，时间窗口：3.4 的 RAFT 发表于 2025 年，其 5 条引用集中于 2025–2026 年，被引尚未充分累积，其低覆盖不具终局意义。其三，归档回放限制：本次为包内记录的回放，五篇代表作的引用候选池与工具返回内容固定，未能覆盖库中全部被引（例如 3.1 的 874 次总被引中仅可检索到 13 条引用记录），故所有比例性结论只在本次核查材料内成立。其四，开源快照时效性：开源生态观测为即时快照，且模型社区接口本次解析失败，相关指标缺失处已如实说明而未作推断。

## 6 证据表

下表按高价值优先排序：实质正向与方法扩展证据置顶，其后为纯数据复用证据，再列已按规则过滤的背景提及条目，最后为待复核的未验证条目。所有“未验证·待复核”行的核查级别为仅元数据，均在状态列显式标注。

| 证据编号 | 对应代表作 | 引用论文（年份） | 引用关系 | 核查级别 | 核查状态 | 位置信息 | 核心主张与来源链接 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [E0014] | 3.3 SG-Net | SG-Net: Syntax Guided Transformer for Language Representation（2020，TPAMI） | 方法扩展（extension） | 正文全文 | 已验证 | Introduction，第 1 页 | 明确声明把 AAAI 2020 会议版语法引导注意力方法扩展至自然语言理解、推理与生成任务，并补充有效性、泛化性实验与案例分析（同团队期刊扩展版）　https://doi.org/10.1109/tpami.2020.3046683 |
| [E0007] | 3.2 类人翻译策略（MAPS） | Encouraging Divergent Thinking in Large Language Models through Multi-Agent Debate（2024，EMNLP） | 明确正面评价（positive_evaluation） | 正文全文 | 已验证 | Results on Common MT，第 5 页 | 把 MAPS 复现为常识机器翻译对比方法，并写明“MAPS and Self-Reflec achieve improvements over baseline GPT-3.5-Turbo”　https://doi.org/10.18653/v1/2024.emnlp-main.992 |
| [E0002] | 3.1 R-GAT | BiSyn-GAT+: Bi-Syntax Aware Graph Attention Network for ABSA（2022，Findings of ACL） | 数据复用（data_reuse，实验设置） | 正文全文 | 已验证 | Experimental Setup，第 7 页 | 声明沿用包括目标论文在内的既有做法，用深层双仿射解析器获取依存树　https://doi.org/10.18653/v1/2022.findings-acl.144 |
| [E0004] | 3.1 R-GAT | Does syntax matter? A strong baseline for ABSA with RoBERTa（2021，NAACL） | 数据复用（data_reuse，实验设置） | 正文全文 | 已验证 | Experimental Setup，第 4 页 | 依据目标论文报告的结论采用双仿射解析器标定依存树，并把 R-GAT 作为受测树模型之一　https://doi.org/10.18653/v1/2021.naacl-main.146 |
| [E0018] | 3.5 WikiDiverse | Multi-level Matching Network for Multimodal Entity Linking（M3EL，2025，KDD） | 数据复用（data_reuse） | 正文全文 | 已验证 | Experimental Setup，第 6 页 | 把 WikiDiverse 与 WikiMEL、RichpediaMEL 并列为三个主评测集　https://doi.org/10.1145/3690624.3709306 |
| [E0019] | 3.5 WikiDiverse | Multi-level Mixture of Experts for Multimodal Entity Linking（MMoE，2025，KDD） | 数据复用（data_reuse） | 正文全文 | 已验证 | Experimental Setup，第 5 页 | 在 WikiDiverse 等三个基准上开展主实验与消融实验，并沿用既有训练／验证／测试划分　https://doi.org/10.1145/3711896.3737060 |
| [E0020] | 3.5 WikiDiverse | KGMEL: Knowledge Graph-Enhanced Multimodal Entity Linking（2025，SIGIR） | 数据复用（data_reuse） | 正文全文 | 已验证 | Experimental Settings，第 4 页 | 使用 WikiDiverse 等三个公开多模态实体链接数据集，并据此统计知识库三元组分布　https://doi.org/10.1145/3726302.3730217 |
| [E0021] | 3.5 WikiDiverse | Multi-Grained Multimodal Interaction Network for Entity Linking（MIMIC，2023，KDD） | 数据复用（data_reuse） | 正文全文 | 已验证 | Experimental Setup，第 6 页 | 选取 WikiDiverse 等三个公开数据集验证其模型，并沿用原始数据划分　https://doi.org/10.1145/3580305.3599439 |
| [E0001] | 3.1 R-GAT | BiSyn-GAT+（2022，Findings of ACL） | 已过滤·背景 | 正文全文 | 已验证 | Related Work，第 2 页 | 把目标论文概括为“构造面向方面的依存树，并扩展图注意力网络以编码带标签边”　https://doi.org/10.18653/v1/2022.findings-acl.144 |
| [E0003] | 3.1 R-GAT | Does syntax matter?（2021，NAACL） | 已过滤·背景 | 正文全文 | 已验证 | Method，第 4 页 | 在方法章节把 RGAT 作为三类依存树建模范式之一的代表加以介绍　https://doi.org/10.18653/v1/2021.naacl-main.146 |
| [E0005] | 3.1 R-GAT | Learning Implicit Sentiment in ABSA with Supervised Contrastive Pre-Training（2021，EMNLP） | 已过滤·背景 | 正文全文 | 已验证 | Baselines，第 5 页 | 把 RGAT 列入图神经网络类对比基线，并在结果表中引用其已发表数值　https://doi.org/10.18653/v1/2021.emnlp-main.22 |
| [E0006] | 3.1 R-GAT | Inducing Target-Specific Latent Structures for Aspect Sentiment Classification（2020，EMNLP） | 已过滤·背景 | 正文全文 | 已验证 | Related Work，第 2 页 | 概述目标论文以关系图注意力编码依存边类型并启发式重塑依存树，并列为基线　https://doi.org/10.18653/v1/2020.emnlp-main.451 |
| [E0008] | 3.2 类人翻译策略（MAPS） | Encouraging Divergent Thinking in LLMs through Multi-Agent Debate（2024，EMNLP） | 已过滤·背景 | 正文全文 | 已验证 | Compared Methods，第 4 页 | 把 MAPS 复述为“先分析再翻译、可视为应用于翻译的思维链方法”　https://doi.org/10.18653/v1/2024.emnlp-main.992 |
| [E0009] | 3.2 类人翻译策略（MAPS） | Towards Making the Most of ChatGPT for Machine Translation（2023，Findings of EMNLP） | 已过滤·背景 | 正文全文 | 已验证 | Related Work，第 8 页 | 在综述后续工作时概括为“类思维链框架以生成类人翻译”　https://doi.org/10.18653/v1/2023.findings-emnlp.373 |
| [E0010] | 3.2 类人翻译策略（MAPS） | ParroT: Translating during Chat using LLMs tuned with Human Translation and Feedback（2023，Findings of EMNLP） | 已过滤·背景 | 正文全文 | 已验证 | Related Work，第 8 页 | 与其他研究并列作为“对话式大模型具有优秀翻译能力”的佐证　https://doi.org/10.18653/v1/2023.findings-emnlp.1001 |
| [E0011] | 3.2 类人翻译策略（MAPS） | Translating Step-by-Step: Decomposing the Translation Process for Long-Form Texts（2024，WMT） | 已过滤·背景 | 正文全文 | 已验证 | Results，第 7 页 | 把 MAPS 作为类人基线策略对比，报告自身初稿阶段已可与 MAPS 处于同一统计显著性簇　https://doi.org/10.18653/v1/2024.wmt-1.123 |
| [E0012] | 3.2 类人翻译策略（MAPS） | Improving Machine Translation with Human Feedback: Quality Estimation as a Reward Model（2024，NAACL） | 已过滤·背景 | 正文全文 | 已验证 | Introduction，第 1 页 | 把目标论文列为“质量估计模型已被用于指导解码过程”的例证　https://doi.org/10.18653/v1/2024.naacl-long.451 |
| [E0013] | 3.2 类人翻译策略（MAPS） | Embedding-based classifiers can detect prompt injection attacks（2025） | 已过滤·背景 | 正文全文 | 已验证 | Introduction，第 1 页 | 仅在列举大模型应用场景时以参考文献[6]代表“机器翻译”，属泛泛背景引用　https://doi.org/10.48550/arxiv.2410.22284 |
| [E0015] | 3.3 SG-Net | Syntax-Enhanced Pre-trained Model（2021，ACL） | 已过滤·背景 | 正文全文 | 已验证 | Related Work，第 2 页 | 概括为“在微调阶段用句法引导 Transformer 忽略冗余词，从而提升机器阅读理解性能”的代表工作　https://doi.org/10.18653/v1/2021.acl-long.420 |
| [E0016] | 3.3 SG-Net | Semantics-Aware BERT for Language Understanding（SemBERT，2020，AAAI） | 已过滤·背景 | 正文全文 | 已验证 | Experiments，第 5 页 | 在 SQuAD 2.0 单模型榜单对比表中把 SG-Net 列为当时榜上前三系统之一（EM 85.2／F1 87.9）　https://doi.org/10.1609/aaai.v34i05.6510 |
| [E0017] | 3.3 SG-Net | Retrospective Reader for Machine Reading Comprehension（2021，AAAI） | 已过滤·背景 | 正文全文 | 已验证 | Experiments，第 5 页 | 在 SQuAD2.0 结果表中引用 SG-Net 的官方榜单成绩（EM 87.2／F1 90.1）作为对比参照　https://doi.org/10.1609/aaai.v35i16.17705 |
| [E0022] | 3.5 WikiDiverse | Grounded Multimodal Named Entity Recognition on Social Media（2023，ACL） | 已过滤·背景 | 正文全文 | 已验证 | Introduction，第 3 页 | 在数据集对比中把 WikiDiverse 列为已有的多模态实体链接数据集（新闻来源、约 7.8K 样本），以衬托自身语料的规模与视觉标注差异　https://doi.org/10.18653/v1/2023.acl-long.508 |
| [E0023] | 3.1 R-GAT | Investigating Typed Syntactic Dependencies for Targeted Sentiment Classification（2020，IEEE/ACM TASLP） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，仅见参考文献条目 | 引用性质暂无法确认　https://doi.org/10.1109/taslp.2020.3042009 |
| [E0024] | 3.1 R-GAT | Learn from Syntax: Improving Pair-wise Aspect and Opinion Terms Extraction（2021，IJCAI） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，仅见参考文献条目 | 引用性质暂无法确认　https://doi.org/10.24963/ijcai.2021/545 |
| [E0025] | 3.1 R-GAT | Discrete Opinion Tree Induction for Aspect-based Sentiment Analysis（2022，ACL） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，仅见参考文献条目 | 引用性质暂无法确认　https://doi.org/10.18653/v1/2022.acl-long.145 |
| [E0026] | 3.1 R-GAT | JointLK: Joint Reasoning with Language Models and Knowledge Graphs for Commonsense QA（2022，NAACL） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，仅见参考文献条目 | 引用性质暂无法确认　https://doi.org/10.18653/v1/2022.naacl-main.372 |
| [E0027] | 3.1 R-GAT | Reasoning Implicit Sentiment with Chain-of-Thought Prompting（2023，ACL Short） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，正文语境未定位 | 引用性质暂无法确认　https://doi.org/10.18653/v1/2023.acl-short.101 |
| [E0028] | 3.1 R-GAT | LGESQL: Line Graph Enhanced Text-to-SQL Model（2021，ACL） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，正文语境未定位 | 引用性质暂无法确认　https://doi.org/10.18653/v1/2021.acl-long.198 |
| [E0029] | 3.2 类人翻译策略（MAPS） | Large Language Models as Analogical Reasoners（2024，ICLR） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，仅见参考文献条目 | 引用性质暂无法确认　https://doi.org/10.48550/arxiv.2310.01714 |
| [E0030] | 3.2 类人翻译策略（MAPS） | Crosslingual Capabilities and Knowledge Barriers in Multilingual LLMs（2025） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，正文语境未定位 | 引用性质暂无法确认　https://doi.org/10.52202/087201-0329 |
| [E0031] | 3.2 类人翻译策略（MAPS） | Measuring Bargaining Abilities of LLMs: A Benchmark and A Buyer-Enhancement Method（2024，Findings of ACL） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，正文语境未定位 | 引用性质暂无法确认（目标学者为该引用论文末位／通讯作者）　https://doi.org/10.18653/v1/2024.findings-acl.213 |
| [E0032] | 3.3 SG-Net | DUMA: Reading Comprehension With Transposition Thinking（2021，IEEE/ACM TASLP） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，仅见参考文献条目 | 引用性质暂无法确认　https://doi.org/10.1109/taslp.2021.3138683 |
| [E0033] | 3.3 SG-Net | Do Multi-Hop Question Answering Systems Know How to Answer the Single-Hop Sub-Questions?（2021，EACL） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，仅见参考文献条目 | 引用性质暂无法确认　https://doi.org/10.18653/v1/2021.eacl-main.283 |
| [E0034] | 3.3 SG-Net | Discriminative Reasoning for Document-level Relation Extraction（2021，Findings of ACL） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，仅见参考文献条目 | 引用性质暂无法确认　https://doi.org/10.18653/v1/2021.findings-acl.144 |
| [E0035] | 3.3 SG-Net | Capturing Row and Column Semantics in Transformer Based QA over Tables（2021，NAACL） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，仅见参考文献条目 | 引用性质暂无法确认　https://doi.org/10.18653/v1/2021.naacl-main.96 |
| [E0036] | 3.3 SG-Net | Defending Pre-trained Language Models from Adversarial Word Substitution（2021，Findings of ACL） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，仅见参考文献条目 | 引用性质暂无法确认　https://doi.org/10.18653/v1/2021.findings-acl.287 |
| [E0037] | 3.3 SG-Net | Topic-Aware Multi-turn Dialogue Modeling（2021，AAAI） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，仅见参考文献条目 | 引用性质暂无法确认　https://doi.org/10.1609/aaai.v35i16.17668 |
| [E0038] | 3.3 SG-Net | Filling the Gap of Utterance-aware and Speaker-aware Representation for Multi-turn Dialogue（2021，AAAI） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，仅见参考文献条目 | 引用性质暂无法确认　https://doi.org/10.1609/aaai.v35i15.17582 |
| [E0039] | 3.4 RAFT | FedUAF: Uncertainty-Aware Fusion with Reliability-Guided Aggregation for Multimodal Federated Sentiment Analysis（2026，ICME） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，仅见参考文献第[3]条 | 引用性质暂无法确认（该文第一作者为目标论文通讯作者）　https://doi.org/10.1109/icme66108.2026.11791661 |
| [E0040] | 3.4 RAFT | Integrating graphs, large language models, and agents: Reasoning and retrieval（2026，Information Fusion） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，正文语境未定位 | 引用性质暂无法确认　https://doi.org/10.1016/j.inffus.2026.104586 |
| [E0041] | 3.4 RAFT | FedSER-XAI: PSO-optimized multi-stream cross-attention transformer（2025，Scientific Reports） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，正文语境未定位 | 引用性质暂无法确认　https://doi.org/10.1038/s41598-025-28686-z |
| [E0042] | 3.4 RAFT | GCMA-Net: A Gated Cross-Modal Attention Network for Arabic Multimodal Sentiment Analysis（2026，IEEE Access） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，仅见参考文献第[34]条 | 引用性质暂无法确认　https://doi.org/10.1109/access.2026.3667314 |
| [E0043] | 3.5 WikiDiverse | MESED: A Multi-Modal Entity Set Expansion Dataset（2024，AAAI） | 待核定（unknown） | 仅元数据 | 未验证·待复核 | 已取得全文并检索，正文语境未定位 | 引用性质暂无法确认　https://doi.org/10.1609/aaai.v38i8.28715 |
