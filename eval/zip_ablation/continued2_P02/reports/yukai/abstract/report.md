# 俞凯（Kai Yu）学术引用影响力调研报告

## 1 调研范围与方法

本报告以 OpenAlex 作者标识 `openalex:A5043098653`（姓名 Kai Yu，别名 俞凯、K. Yu、Yu Kai，ORCID 0000-0002-7102-9826，机构上海交通大学）为目标学者，考察其代表性论文在后续文献中的被引情况与引用性质。代表作筛选窗口为 2015—2026 年，被引检索年份上下界均未设限（即对被引文献的发表年份不作限制）；按被引量从高到低在符合条件的论文中选取 5 篇作为分析对象；署名角色策略采用"含通讯作者"口径，即第一作者、通讯作者与共同作者等全部署名角色均可入选，本次因此同时纳入了通讯作者论文与署名位次靠后的共同作者论文，并未限定只取通讯作者成果。

文献检索与核查配置为：`provider_mode = openalex_only`，`s2_enabled = false`。即本次完全采用 OpenAlex-only 的免费公开文献元数据模式，未启用 Semantic Scholar，不依赖其引文上下文（contexts）或引用意图（intents）字段；凡涉及引用用途的判断，均只能依据 OpenAlex 记录的题录信息与公开摘要文本展开。每篇代表作最多回取 30 条被引记录，5 篇共扫描并返回 70 条记录，去重后对应 69 篇唯一引用论文（同一篇引用论文在不同代表作处出现只计 1 篇）。本次全文额度配置为 0，70 条被引记录均未进入全文获取环节（属于未发起尝试，而非获取失败或来源不可达），因此没有任何条目达到"正文全文已核实"级别；经摘要级核实者 4 条，其余 65 条仅有题录与摘要线索，统一列为待复核。报告在识别引用性质时严格区分"摘要中明确指名该工作的引用"与"摘要未指名、无法判定用途的线索"：摘要未出现指名引用，不能反推论文正文未引用该工作，只能判定为本次证据不足以支撑归类。

本次启用了独立外部他引去偏统计，用以把引用者与目标学者之间的合作关系、同机构关系与自引从总量中区分出来。用户给定的关注方向为语音合成、语音识别、对话系统、语音表征，以及方法采用与扩展、正面评价两类引用性质；本次入选的 5 篇代表作恰好分别覆盖流匹配语音合成、噪声鲁棒语音识别、说话人识别表征学习、多域任务型对话与语音大语言模型综述，与关注方向一一对应。本次未提供关注名单（watchlist 为空），故不涉及指定学者的定向追踪。

## 2 学者消歧与代表作

本次关注方向为语音合成、语音识别、对话系统、语音表征、方法采用与扩展、正面评价。

目标学者为 Kai Yu（openalex:A5043098653）。ORCID 精确匹配。

代表作发表年份为 2015–2026 年，纳入所有署名角色，包括通讯作者。共扫描 5 条发表记录，筛选并去重后保留 5 篇。

按被引量降序选取，被引量相同时优先选取发表时间较近的论文。

后续引用文献年份下限为 不限，上限为 不限。每篇代表作最多返回 30 篇，按相关性及影响力线索选取前 20 篇。按代表作轮流获取全文，每作首轮目标 15 篇。全局最多取得 0 篇（含缓存），新增获取最多尝试 0 篇。优先复用已校验的缓存。获取失败时可从入选候选中递补。

1. F5-TTS: A Fairytaler that Fakes Fluent and Faithful Speech with Flow Matching（2025，共同作者，被引 773 次）
2. Very Deep Convolutional Neural Networks for Noise Robust Speech Recognition（2016，共同作者，被引 378 次）
3. Margin Matters: Towards More Discriminative Deep Neural Network Embeddings for Speaker Recognition（2019，共同作者，被引 198 次）
4. Schema-Guided Multi-Domain Dialogue State Tracking with Graph Attention Neural Networks（2020，通讯作者，被引 175 次）
5. A Survey on Speech Large Language Models for Understanding（2025，通讯作者，被引 163 次）

## 3 逐篇被引分析

在逐篇展开之前，先交代本次 69 篇唯一引用论文的独立性去偏分布：独立外部他引 22 篇（约 31.9%）、合作者或同机构引用 40 篇（约 58.0%）、目标学者自引 2 条记录（对应 1 篇论文，约 2.9%）、独立性待核 6 篇（约 8.7%）。下文各篇的检索、初筛与核实统计均在这一口径下给出，正向证据一律按唯一引用论文计数。

### 3.1 F5-TTS：流匹配零样本语音合成

#### 3.1.1 影响力摘要与检索覆盖

> **单篇影响力摘要** 在本次核查材料范围内，该文尚未获得可核实的方法采用、模块扩展或明确正面评价：15 篇引用文献均只有题录与摘要线索，摘要中未出现对该流匹配语音合成框架的具体引用陈述，引用用途无法确认，故不计入正向影响力证据。相应文献中也未发现可确认的评测集或数据集复用条目。15 篇均因未进入全文核查环节而列为待复核，未纳入上述统计 [E0001、E0003、E0005、E0014]。公开计量层面该文在窗口内累计被引 773 次，并已形成较活跃的开源实现生态，但这两类信号只能反映关注度与工程使用线索，不能替代正文核实。本次结论严格限定于实际核查材料。

检索覆盖：该文 2025 年发表，总被引 773 次；本次扫描 15 条、返回 15 条，全部入选并进入初筛，去重后唯一引用论文 15 篇；全文核查 0 篇，摘要级核实 0 篇，待复核 15 篇。引用文献集中出自 2024—2026 年的语音生成与多模态技术报告及系统论文，与研究关注方向一致，但取证深度受本次全文额度为 0 的限制。

#### 3.1.2 实质性正向引用（核心主体）

本次未发现可核实的正向引用证据。

#### 3.1.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

本次核查未取得经摘要或全文确认的数据复用、背景提及或局限性讨论条目，故本节无按规则过滤的篇目可列；相关条目的引用用途仍待核实，未计入任何一类的统计。

#### 3.1.4 未核查材料边界

该篇 15 篇引用文献均未取得正文（未发起全文获取尝试），摘要中亦无指名引用陈述，无法确认具体引用用途，全部列为待复核、未纳入上述统计 [E0001、E0002、E0003、E0004、E0005、E0006、E0007、E0008、E0009、E0010、E0011、E0012、E0013、E0014、E0015]。

### 3.2 极深卷积网络用于噪声鲁棒语音识别

#### 3.2.1 影响力摘要与检索覆盖

> **单篇影响力摘要** 在本次核查材料范围内，该噪声鲁棒语音识别工作未获得可核实的正向引用证据：13 篇引用文献的摘要均未指名其方法或结论，引用用途无法确认，其中 1 篇连摘要文本也未取得 [E0026]。核查中未发现可确认的数据集或评测集复用条目。13 篇文献均未进入全文核查环节，已列为待复核、未纳入上述统计 [E0016、E0019、E0028]。需要客观说明的是，该文被引列表中包含多项高被引的工业界语音识别系统报告与领域综述，但由于缺少正文语境，无法判定这些引用属于方法沿用还是背景铺垫，本次不作任何背书性表述。本次结论严格限定于实际核查材料。

检索覆盖：该文 2016 年发表，总被引 378 次；本次扫描 13 条、返回 13 条，全部入选并完成初筛，去重后唯一引用论文 13 篇；全文核查 0 篇，摘要级核实 0 篇，待复核 13 篇。引用文献时间跨度 2017—2022 年，涵盖声学模型系统报告、端到端识别、多说话人识别与鲁棒识别综述等方向。

#### 3.2.2 实质性正向引用（核心主体）

本次未发现可核实的正向引用证据。

#### 3.2.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

本次核查未取得经确认的数据复用、背景提及或局限性讨论条目，本节无可列篇目；少数摘要虽提到卷积或卷积—循环混合声学模型架构，但均为泛泛表述，未建立与本工作的对应关系，故不能归入任何一类过滤项。

#### 3.2.4 未核查材料边界

该篇 13 篇引用文献均未取得正文（未发起全文获取尝试），全部列为待复核、未纳入上述统计；其中 1 篇题录中亦无摘要文本，取证条件较其它条目更为薄弱 [E0016、E0017、E0018、E0019、E0020、E0021、E0022、E0023、E0024、E0025、E0026、E0027、E0028]。

### 3.3 Margin Matters：间隔类损失与说话人嵌入

#### 3.3.1 影响力摘要与检索覆盖

> **单篇影响力摘要** 在本次核查材料范围内，该说话人嵌入间隔方法尚未获得可核实的方法采用、模块扩展或明确正面评价。3 篇引用文献的摘要可确认与间隔类损失训练策略存在关联，但表述均为背景性提及，未指向本文提出的具体间隔方案，已按规则过滤 [E0030、E0033、E0034]；核查中亦未发现可确认的评测集或数据集复用条目。其余 12 篇引用文献仅有题录或摘要线索，无法确认引用用途，已列为待复核、未纳入上述统计 [E0029、E0036、E0041]。该文 2019 年发表、窗口内累计被引 198 次，关注度明确，但关注度并不等于正文层面的方法采用。本次结论严格限定于实际核查材料。

检索覆盖：该文 2019 年发表，总被引 198 次；本次扫描 15 条、返回 15 条，全部入选并完成初筛，去重后唯一引用论文 15 篇；全文核查 0 篇，摘要级核实 3 篇（均为背景性提及），已核实正向 0 篇，待复核 12 篇。引用文献多为 VoxCeleb 系列评测系统、说话人验证损失函数与自监督表征学习工作。

#### 3.3.2 实质性正向引用（核心主体）

本次未发现可核实的正向引用证据。

#### 3.3.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

本节按规则过滤的背景性提及共 3 篇。其一，一份面向零样本多说话人语音合成的摘要把"基于可学习字典编码并配合角度 softmax 损失的说话人嵌入"列为所用先进说话人表征之一，属于对间隔类嵌入技术脉络的背景性引述，而非对本文方法本身的采用或评价 [E0030]。其二，某 VoxCeleb 说话人识别挑战系统报告在摘要中说明部分网络使用加性间隔角度 softmax 进行微调，同样停留在间隔类损失的背景性描述层面 [E0033]。其三，一篇关于说话人验证二分类损失的论文在摘要中提到大间隔微调策略与其方法兼容并可带来增益，属背景性提及 [E0034]。核查中未发现经确认的数据集/评测集复用条目，也未发现负向批评条目。

#### 3.3.4 未核查材料边界

该篇 12 篇引用文献均未取得正文（未发起全文获取尝试），无法确认引用用途，全部列为待复核、未纳入上述统计 [E0029、E0031、E0032、E0035、E0036、E0037、E0038、E0039、E0040、E0041、E0042、E0045]。

### 3.4 Schema 引导的多域对话状态跟踪（图注意力网络）

#### 3.4.1 影响力摘要与检索覆盖

> **单篇影响力摘要** 在本次核查材料范围内，该 schema 引导多域对话状态跟踪工作尚未获得可核实的方法采用、模块扩展或明确正面评价。1 篇引用文献的摘要逐字引用了 Schema-Guided Dialogue 数据资源并在此基础上扩展闲聊标注，属数据集层面的复用而非方法采用，已单独区分 [E0043]。其余 10 篇引用文献仅有题录或摘要线索，其中多篇同属任务型对话与对话状态跟踪方向，但摘要均未指名本文的图注意力 schema 编码方案，引用用途无法确认，已列为待复核、未纳入上述统计 [E0044、E0051、E0054]。该文 2020 年发表、窗口内累计被引 175 次。本次结论严格限定于实际核查材料。

检索覆盖：该文 2020 年发表，总被引 175 次；本次扫描 12 条、返回 12 条，全部入选，去重后唯一引用论文 11 篇（记录数与去重后篇数存在 1 条差异）；全文核查 0 篇，摘要级核实 1 篇（数据集复用），已核实正向 0 篇，待复核 10 篇。引用文献集中于任务型对话预训练、对话状态跟踪建模与对话数据构建等方向。

#### 3.4.2 实质性正向引用（核心主体）

本次未发现可核实的正向引用证据。

#### 3.4.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

本节按规则单独区分的数据复用条目 1 篇：一篇关于任务型对话中引入闲聊标注的论文在摘要中说明其新增标注覆盖"Schema-Guided Dialogue 与 MultiWOZ 2.1 两个常用数据集的 23.8K 段对话"，即复用了与本文同源的 schema 引导对话数据资源，而非采用本文提出的图注意力跟踪模型 [E0043]。需要说明的是，本次未能核实该数据资源是否由本文首发，故仅表述为"数据集层面的复用"而不作首发归属判断。核查中未发现经确认的背景性提及或负向批评条目。

#### 3.4.4 未核查材料边界

该篇 10 篇引用文献均未取得正文（未发起全文获取尝试），无法确认引用用途，全部列为待复核、未纳入上述统计 [E0044、E0046、E0047、E0048、E0049、E0050、E0051、E0052、E0053、E0054]。

### 3.5 面向理解的语音大语言模型综述

#### 3.5.1 影响力摘要与检索覆盖

> **单篇影响力摘要** 在本次核查材料范围内，该综述尚未获得可核实的方法采用、模块扩展或明确正面评价。15 篇引用文献中多篇同为语音大模型、语音—文本集成或评测方向的综述与系统工作，但摘要均未出现对该综述的具体引用陈述，引用用途无法确认，故不计入正向影响力证据。核查中未发现可确认的评测集或数据集复用条目。15 篇均未进入全文核查环节，已列为待复核、未纳入上述统计 [E0055、E0064、E0065、E0069]。该文 2025 年发表、窗口内累计被引 163 次，对一份新近综述而言关注度较高，但新近文献的引用语境尚未沉淀，同样需要正文核实。本次结论严格限定于实际核查材料。

检索覆盖：该文 2025 年发表，总被引 163 次；本次扫描 15 条、返回 15 条，全部入选并完成初筛，去重后唯一引用论文 15 篇；全文核查 0 篇，摘要级核实 0 篇，待复核 15 篇。引用文献以 2025—2026 年的语音大模型系统、链式推理与语音大模型评测工作为主，并含数篇同年度综述，属典型的综述互引与同期跟进结构。

#### 3.5.2 实质性正向引用（核心主体）

本次未发现可核实的正向引用证据。

#### 3.5.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

本次核查未取得经确认的数据复用、背景提及或局限性讨论条目，本节无可列篇目；相关条目的引用用途仍待核实。

#### 3.5.4 未核查材料边界

该篇 15 篇引用文献均未取得正文（未发起全文获取尝试），无法确认引用用途，全部列为待复核、未纳入上述统计 [E0055、E0056、E0057、E0058、E0059、E0060、E0061、E0062、E0063、E0064、E0065、E0066、E0067、E0068、E0069]。

## 4 高影响力与知名学者正向引用观察

本次未发现来自高影响力学者或高影响力团队的正向引用，因此本节不构成正向背书的主叙事。经摘要级核实的 4 条证据全部属于数据集复用或背景性提及，均不构成对目标工作的正面评价 [E0030、E0033、E0034、E0043]。另有若干待复核记录出自知名机构与资深学者团队，但其引用关系尚未确认、亦未取得正文，本次不对其引用性质作任何推断，也不据此列出任何个人荣誉或头衔表述（本次核查未取得与正向引用相绑定的已核实头衔记录）。

需要强调一项学术审慎边界：某位知名学者若出现在后续论文的共同作者或通讯作者名单中，仅表明其参与或指导了该项研究，不能自动等同于其本人的显性学术背书或个人评价。综合来看，本节结论为"本次未找到可核实的高影响力正向引用证据"，与 3.1.2—3.5.2 各节的判断一致。

## 5 覆盖统计与限制

| 代表作序号 | 复用缓存 | 新增尝试 | 新增成功 | 失败 | 未尝试 | 缺编号 | 取得全文 | 已核实正文短引 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 3.1 | 0 | 0 | 0 | 0 | 15 | 0 | 0 | 0 |
| 3.2 | 0 | 0 | 0 | 0 | 13 | 0 | 0 | 0 |
| 3.3 | 0 | 0 | 0 | 0 | 15 | 0 | 0 | 0 |
| 3.4 | 0 | 0 | 0 | 0 | 12 | 0 | 0 | 0 |
| 3.5 | 0 | 0 | 0 | 0 | 15 | 0 | 0 | 0 |
| 全局去重 | 0 | 0 | 0 | 0 | 70 | 0 | 0 | 0 |

各项单位为篇。同一引用论文可覆盖多篇代表作，全局获取按论文编号去重。新增尝试包含失败，未尝试不代表全文不可得。取得全文仅表示已有可读文本。


各代表作检索、初筛与核查覆盖如下（去重口径：同一篇引用论文在多篇代表作处被引只计 1 篇独立论文；"已核实"指摘要级确认了引用语境）：

| 代表作 | 发表年 | 总被引 | 扫描记录 | 返回记录 | 唯一引用论文 | 已核实（摘要级） | 已核实正向 | 待复核 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| F5-TTS | 2025 | 773 | 15 | 15 | 15 | 0 | 0 | 15 |
| 极深卷积网络噪声鲁棒识别 | 2016 | 378 | 13 | 13 | 13 | 0 | 0 | 13 |
| Margin Matters | 2019 | 198 | 15 | 15 | 15 | 3 | 0 | 12 |
| Schema 引导多域对话状态跟踪 | 2020 | 175 | 12 | 12 | 11 | 1 | 0 | 10 |
| 语音大语言模型综述 | 2025 | 163 | 15 | 15 | 15 | 0 | 0 | 15 |
| 合计 | — | 1687 | 70 | 70 | 69 | 4 | 0 | 65 |

数据源配置与检索边界：本次 `provider_mode = openalex_only`、`s2_enabled = false`，即采用 OpenAlex-only 的免费公开文献模式，不具备 Semantic Scholar 的引文上下文与引用意图数据，引用用途只能由题录与公开摘要推断。全文额度为 0，70 条被引记录全部未发起全文获取尝试（属"未尝试"，而非获取失败或来源不可访问），因此全文取得数为 0、含已核实正文短引的论文数为 0，判断深度上限停留在摘要级。按本次配置，成功取得全文的论文数上限同时也是缓存可占用上限，本次缓存命中与新增获取尝试均为零，与"未尝试"状态一致。摘要级核实 4 篇、待复核 65 篇，报告未出现任何"正文级正向引用"结论。

独立外部他引去偏结果（针对 69 篇唯一引用论文）：独立外部他引 22 篇（约 31.9%）、合作者或同机构引用 40 篇（约 58.0%）、目标学者自引 2 条记录（对应 1 篇论文，约 2.9%）、独立性待核 6 篇（约 8.7%）。该分布说明本次回取的引用记录中合作者与同机构来源占比较高，独立外部他引仅约三成；在以引用量衡量影响力的口径下，这一结构提示总量指标需按独立性折扣后解读。

开源与社区生态补充维度（快照边界：以下为按方法简称与论文标题检索的即日快照，仅反映工程生态与社区活跃度，不直接等同于同行评审学术评价，也不能替代正文引用核查；依赖声明与演示线索不能证明生产部署或实际使用）：F5-TTS 对应官方仓库 SWivid/F5-TTS（MIT 许可、Python，约 1.58 万星标、约 2312 分支），另检索到 1 个高星衍生态项目将其作为零样本音色克隆后端集成，并见到 2 条技术社区讨论；这说明该文在工程实践中的传播广度明显超出本次学术引用核查所能确认的范围。Margin Matters 一侧的开源检索结果需谨慎解读：星标最高的候选仓库实际对应另一篇标题相近、任务不同的论文（少样本分类方向的负间隔研究），社区讨论命中的亦是一篇商业分析文章，两者均与方法本身无关，故本报告不将其计为本文的开源实现。极深卷积网络、Schema 引导 DST 与语音大语言模型综述 3 篇未在公开开源与社区接口中检索到显著匹配记录。模型社区（HuggingFace）数据在本次快照中因域名解析失败未能取得，属客观失败记录，故模型下载量记为未知而非零。

其他方法学限制：其一，"摘要未指名"不等于"正文未引用"，65 条待复核条目的真实引用用途需正文核查才能确定，本报告不对其方向作任何倾向性表述；其二，被引年份未设限，但各代表作被引记录的时间分布受数据快照时点影响，两篇 2025 年新近论文的引用语境尚未沉淀；其三，按每篇最多 30 条的上限配置，5 篇实际返回 11—15 条，均未触及上限，故不存在因抓取上限造成的截断；其四，Schema 引导 DST 一篇的记录数与去重后篇数存在 1 条差异，已按去重口径统计。

## 6 证据表

排序规则：实质性正向证据（本次为空）→ 数据集复用 → 已按规则过滤的背景提及 → 待复核条目。

| 证据编号 | 对应代表作 | 引用论文（年份） | 引用关系 | 核查级别 | 核查状态 | 位置信息 | 核心主张与来源链接 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [E0043] | 3.4 Schema 引导 DST | Adding Chit-Chat to Enhance Task-Oriented Dialogues（2021） | 数据复用 | 摘要 | 已验证 | 摘要句：Schema-Guided Dialogue 与 MultiWOZ 2.1 的 23.8K 段对话标注 | 逐字复用 Schema-Guided Dialogue 数据集资源做闲聊标注扩展，非方法采用；未核实数据首发归属。https://doi.org/10.18653/v1/2021.naacl-main.124 |
| [E0030] | 3.3 Margin Matters | Zero-Shot Multi-Speaker TTS with State-Of-The-Art Neural Speaker Embeddings（2020） | 已过滤·背景 | 摘要 | 已验证 | 摘要句：可学习字典编码 + 角度 softmax 的说话人嵌入类别 | 将间隔类说话人嵌入列为所用先进表征之一，属背景性引述，未指明本文方案。https://doi.org/10.1109/icassp40776.2020.9054535 |
| [E0033] | 3.3 Margin Matters | BUT System Description to VoxCeleb Speaker Recognition Challenge 2019（2019） | 已过滤·背景 | 摘要 | 已验证 | 摘要句：加性间隔角度 softmax 微调 | 系统报告说明部分网络用加性间隔角度 softmax 微调，属技术脉络背景提及。https://doi.org/10.48550/arxiv.1910.12592 |
| [E0034] | 3.3 Margin Matters | Exploring Binary Classification Loss for Speaker Verification（2023） | 已过滤·背景 | 摘要 | 已验证 | 摘要句：大间隔微调策略与其方法兼容 | 提及大间隔微调策略可带来进一步提升，属背景性提及。https://doi.org/10.1109/icassp49357.2023.10094954 |
| [E0001] | 3.1 F5-TTS | Qwen3-TTS Technical Report（2026） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标论文表述 | 摘要仅介绍自身模型与评测，引用用途待核。https://doi.org/10.48550/arxiv.2601.15621 |
| [E0002] | 3.1 F5-TTS | Qwen3.5-Omni Technical Report（2026） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标论文表述 | 摘要仅描述 MoE 架构与文本—语音对齐方法，用途待核。https://doi.org/10.48550/arxiv.2604.15804 |
| [E0003] | 3.1 F5-TTS | CosyVoice 3（2025） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标论文表述 | 摘要仅回顾自身 tokenizer 与数据规模扩展，用途待核。https://doi.org/10.48550/arxiv.2505.17589 |
| [E0004] | 3.1 F5-TTS | Qwen3-Omni Technical Report（2025） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标论文表述 | 摘要仅介绍多码本流式合成架构，用途待核。https://doi.org/10.48550/arxiv.2509.17765 |
| [E0005] | 3.1 F5-TTS | Llasa: Scaling Train-Time and Inference-Time Compute for Llama-based Speech Synthesis（2025） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标论文表述 | 摘要仅讨论训练/推理算力扩展与单层 VQ 编解码，用途待核。https://doi.org/10.48550/arxiv.2502.04128 |
| [E0006] | 3.1 F5-TTS | Recent Advances in Discrete Speech Tokens: A Review（2025，TPAMI） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标论文表述 | 离散语音 token 综述；目标学者亦在作者列，属自引，用途待核。https://doi.org/10.1109/tpami.2025.3643619 |
| [E0007] | 3.1 F5-TTS | Fanar: An Arabic-Centric Multimodal Generative AI Platform（2025） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标论文表述 | 摘要仅介绍平台多模态能力，用途待核。https://doi.org/10.48550/arxiv.2501.13944 |
| [E0008] | 3.1 F5-TTS | DiTAR: Diffusion Transformer Autoregressive Modeling for Speech Generation（2025） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标论文表述 | 摘要仅介绍 patch 级自回归 + 扩散框架，用途待核。https://doi.org/10.48550/arxiv.2502.03930 |
| [E0009] | 3.1 F5-TTS | Qwen2.5-Omni Technical Report（2025） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标论文表述 | 摘要仅介绍 Thinker-Talker 与滑动窗口 DiT，用途待核。https://doi.org/10.48550/arxiv.2503.20215 |
| [E0010] | 3.1 F5-TTS | MaskGCT: Zero-Shot Text-to-Speech with Masked Generative Codec Transformer（2025） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标论文表述 | 摘要仅介绍非自回归掩码—预测范式，用途待核。https://doi.org/10.48550/arxiv.2409.00750 |
| [E0011] | 3.1 F5-TTS | Spark-TTS（2025） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标论文表述 | 摘要仅介绍单流解耦语音 token 与 LLM 生成方案，用途待核。https://doi.org/10.48550/arxiv.2503.01710 |
| [E0012] | 3.1 F5-TTS | Zero-shot Voice Conversion with Diffusion Transformers（2024） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标论文表述 | 摘要仅介绍音色移位器与扩散 Transformer，用途待核。https://doi.org/10.48550/arxiv.2411.09943 |
| [E0013] | 3.1 F5-TTS | OmniVoice（2026，Interspeech） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标论文表述 | 摘要仅介绍离散扩散语言模型式 TTS，用途待核。https://doi.org/10.21437/interspeech.2026-3256 |
| [E0014] | 3.1 F5-TTS | IndexTTS2（2026，AAAI） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标论文表述 | 摘要仅介绍时长控制与情感—音色解耦，用途待核。https://doi.org/10.1609/aaai.v40i41.40820 |
| [E0015] | 3.1 F5-TTS | VoxCPM2 Technical Report（2026） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标论文表述 | 摘要仅介绍层次化扩散—自回归扩展，用途待核。https://doi.org/10.48550/arxiv.2606.06928 |
| [E0016] | 3.2 极深卷积网络 | SigNet: A Novel Deep Learning Framework for Radio Signal Classification（2021） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未指名目标论文 | 无线电信号分类框架，用途待核。https://doi.org/10.1109/tccn.2021.3120997 |
| [E0017] | 3.2 极深卷积网络 | Data-Driven Feature Extraction for Analog Circuit Fault Diagnosis Using 1-D CNN（2020） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未指名目标论文 | 1D-CNN 用于模拟电路故障诊断，用途待核。https://doi.org/10.1109/access.2020.2968744 |
| [E0018] | 3.2 极深卷积网络 | Improving Transformer-based Speech Recognition Using Unsupervised Pre-training（2019） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未指名目标论文 | 掩码预测编码预训练，用途待核。https://doi.org/10.48550/arxiv.1910.09932 |
| [E0019] | 3.2 极深卷积网络 | The Microsoft 2017 Conversational Speech Recognition System（2018） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要仅提及 CNN-BLSTM 声学模型 | 系统报告，未指明采用关系，用途待核。https://doi.org/10.1109/icassp.2018.8461870 |
| [E0020] | 3.2 极深卷积网络 | An Open-Source Speaker Gender Detection Framework for Monitoring Gender Equality（2018） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未指名目标论文 | 性别检测开源框架，用途待核。https://doi.org/10.1109/icassp.2018.8461471 |
| [E0021] | 3.2 极深卷积网络 | Toward Human Parity in Conversational Speech Recognition（2017） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要仅泛述卷积与长短期记忆架构 | 摘要为泛泛架构表述，未指向具体工作，用途待核。https://doi.org/10.1109/taslp.2017.2756440 |
| [E0022] | 3.2 极深卷积网络 | The Microsoft 2016 Conversational Speech Recognition System（2017） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要仅提及卷积/循环网络与 ResNet 声学模型 | 系统报告，未指明采用关系，用途待核。https://doi.org/10.1109/icassp.2017.7953159 |
| [E0023] | 3.2 极深卷积网络 | Recognizing Multi-Talker Speech with Permutation Invariant Training（2017） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未指名目标论文 | 多说话人置换不变训练，用途待核。https://doi.org/10.21437/interspeech.2017-305 |
| [E0024] | 3.2 极深卷积网络 | Single Channel Audio Source Separation Using Convolutional Denoising Autoencoders（2017） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未指名目标论文 | 卷积去噪自编码器源分离，用途待核。https://doi.org/10.1109/globalsip.2017.8309164 |
| [E0025] | 3.2 极深卷积网络 | Very Deep Convolutional Networks for End-to-End Speech Recognition（2017） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未指名目标论文 | 端到端识别中的深度卷积编码器，用途待核。https://doi.org/10.1109/icassp.2017.7953077 |
| [E0026] | 3.2 极深卷积网络 | Single-Channel Multi-Talker Speech Recognition with Permutation Invariant Training（2018） | 未判定 | 仅元数据 | 未验证·待复核 | 题录中无摘要文本 | 无可用摘要，用途待核。https://doi.org/10.1016/j.specom.2018.09.003 |
| [E0027] | 3.2 极深卷积网络 | A Survey on Deep Reinforcement Learning for Audio-Based Applications（2022） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未指名目标论文 | 音频领域强化学习综述，用途待核。https://doi.org/10.1007/s10462-022-10224-2 |
| [E0028] | 3.2 极深卷积网络 | Deep Learning for Environmentally Robust Speech Recognition: An Overview（2018） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要为方向性泛述，未指名目标论文 | 鲁棒识别综述，主题相关但无指名引用陈述，用途待核。https://doi.org/10.1145/3178115 |
| [E0029] | 3.3 Margin Matters | Wespeaker: A Research and Production Oriented Speaker Embedding Learning Toolkit（2023） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未指名目标论文 | 工具箱论文，未直接提及本文结论，用途待核。https://doi.org/10.1109/icassp49357.2023.10096626 |
| [E0031] | 3.3 Margin Matters | Improving Speaker Discrimination of Target Speech Extraction With Time-Domain SpeakerBeam（2020） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未指名目标论文 | 目标语音提取的说话人区分策略，用途待核。https://doi.org/10.1109/icassp40776.2020.9054683 |
| [E0032] | 3.3 Margin Matters | In Defence of Metric Learning for Speaker Recognition（2020） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未指名目标论文 | 损失函数大规模评测，未点名本文，用途待核。https://doi.org/10.21437/interspeech.2020-1064 |
| [E0035] | 3.3 Margin Matters | Clova Baseline System for the VoxCeleb Speaker Recognition Challenge 2020（2020） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未指名目标论文 | 摘要仅称尝试多种损失函数，未点名间隔损失，用途待核。https://doi.org/10.48550/arxiv.2009.14153 |
| [E0036] | 3.3 Margin Matters | ECAPA-TDNN（2020，Interspeech） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现间隔损失或目标论文表述 | 架构增强类工作，用途待核。https://doi.org/10.21437/interspeech.2020-2650 |
| [E0037] | 3.3 Margin Matters | Leveraging ASR Pretrained Conformers for Speaker Verification…（2024，TASLP） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未指名目标论文 | 迁移学习与知识蒸馏，用途待核。https://doi.org/10.1109/taslp.2024.3419426 |
| [E0038] | 3.3 Margin Matters | Self-Supervised Learning With Cluster-Aware-DINO for Speaker Verification（2023，TASLP） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未指名目标论文 | 自监督聚类感知训练，用途待核。https://doi.org/10.1109/taslp.2023.3331949 |
| [E0039] | 3.3 Margin Matters | Language-Independent Speaker Anonymization Approach Using Self-Supervised Pre-Trained Models（2022） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未指名目标论文 | 说话人匿名化方案，用途待核。https://doi.org/10.21437/odyssey.2022-39 |
| [E0040] | 3.3 Margin Matters | Augmentation Adversarial Training for Self-Supervised Speaker Representation Learning（2022） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未指名目标论文 | 增强对抗训练，用途待核。https://doi.org/10.1109/jstsp.2022.3200915 |
| [E0041] | 3.3 Margin Matters | Improving the Adversarial Robustness for Speaker Verification by Self-Supervised Learning（2021） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现间隔/嵌入损失表述 | 对抗鲁棒性研究，用途待核。https://doi.org/10.1109/taslp.2021.3133189 |
| [E0042] | 3.3 Margin Matters | Self-Supervised Learning Based Domain Adaptation for Robust Speaker Verification（2021） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未指名目标论文 | 自监督域自适应，用途待核。https://doi.org/10.1109/icassp39728.2021.9414261 |
| [E0045] | 3.3 Margin Matters | Adversarial Defense for Automatic Speaker Verification by Cascaded Self-Supervised Learning Models（2021） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现间隔/嵌入损失表述 | 级联自监督模型对抗防御，用途待核。https://doi.org/10.1109/icassp39728.2021.9413737 |
| [E0044] | 3.4 Schema 引导 DST | Dialogue Summaries as Dialogue States (DS2)（2022） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要仅提及 MultiWOZ 2.0/2.1 | 少样本 DST 方法，未提及 schema 引导方法，用途待核。https://doi.org/10.18653/v1/2022.findings-acl.302 |
| [E0046] | 3.4 Schema 引导 DST | Preview, Attend and Review: Schema-Aware Curriculum Learning for DST（2021） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未点名目标论文 | schema 感知课程学习，用途待核。https://doi.org/10.18653/v1/2021.acl-short.111 |
| [E0047] | 3.4 Schema 引导 DST | Slot Self-Attentive Dialogue State Tracking（2021，WWW） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未提及 schema 引导方法 | 槽位自注意力建模，用途待核。https://doi.org/10.1145/3442381.3449939 |
| [E0048] | 3.4 Schema 引导 DST | GODEL: Large-Scale Pre-Training for Goal-Directed Dialog（2022） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要仅泛述任务型对话基准 | 目标导向对话预训练，用途待核。https://doi.org/10.48550/arxiv.2206.11309 |
| [E0049] | 3.4 Schema 引导 DST | Multi-Task Pre-Training for Plug-and-Play Task-Oriented Dialogue System（2022） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未点名目标论文 | 多任务预训练对话系统，用途待核。https://doi.org/10.18653/v1/2022.acl-long.319 |
| [E0050] | 3.4 Schema 引导 DST | Soloist: Building Task Bots at Scale with Transfer Learning and Machine Teaching（2021） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未点名目标论文 | 任务型对话预训练框架，用途待核。https://doi.org/10.1162/tacl_a_00399 |
| [E0051] | 3.4 Schema 引导 DST | Dialogue State Tracking with a Language Model using Schema-Driven Prompting（2021） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要仅泛述任务专用架构分类器 | schema 驱动提示的 DST，未点名目标论文，用途待核。https://doi.org/10.18653/v1/2021.emnlp-main.404 |
| [E0052] | 3.4 Schema 引导 DST | UBAR: Towards Fully End-to-End Task-Oriented Dialog System with GPT-2（2021） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未点名目标论文 | 端到端对话系统，用途待核。https://doi.org/10.1609/aaai.v35i16.17674 |
| [E0053] | 3.4 Schema 引导 DST | MinTL: Minimalist Transfer Learning for Task-Oriented Dialogue Systems（2020） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未点名目标论文 | 迁移学习框架，用途待核。https://doi.org/10.18653/v1/2020.emnlp-main.273 |
| [E0054] | 3.4 Schema 引导 DST | A Sequence-to-Sequence Approach to Dialogue State Tracking（2021） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未点名目标论文 | 序列到序列 DST，用途待核。https://doi.org/10.18653/v1/2021.acl-long.135 |
| [E0055] | 3.5 语音大模型综述 | MMSU: A Massive Multi-Task Spoken Language Understanding and Reasoning Benchmark（2026） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标综述 | 口语理解基准，用途待核。https://doi.org/10.48550/arxiv.2506.04779 |
| [E0056] | 3.5 语音大模型综述 | Audio-CoT: Exploring Chain-of-Thought Reasoning in Large Audio Language Model（2025） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标综述 | 音频模型链式推理，用途待核。https://doi.org/10.1109/asru65441.2025.11434628 |
| [E0057] | 3.5 语音大模型综述 | DeSTA2.5-Audio（2026，TASLP） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标综述 | 通用音频语言模型与自生成跨模态对齐，用途待核。https://doi.org/10.1109/taslpro.2026.3675792 |
| [E0058] | 3.5 语音大模型综述 | Can Speech LLMs Think while Listening?（2026） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标综述 | 流式语音大模型推理，用途待核。https://doi.org/10.48550/arxiv.2510.07497 |
| [E0059] | 3.5 语音大模型综述 | UniCodec: Unified Audio Codec with Single Domain-Adaptive Codebook（2025） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标综述 | 统一音频编解码器，用途待核。https://doi.org/10.18653/v1/2025.acl-long.937 |
| [E0060] | 3.5 语音大模型综述 | SpeechPrune: Context-Aware Token Pruning for Speech Information Retrieval（2025） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标综述 | 语音信息检索与 token 剪枝，用途待核。https://doi.org/10.1109/icme59968.2025.11209113 |
| [E0061] | 3.5 语音大模型综述 | Low-Resource Domain Adaptation for Speech LLMs via Text-Only Fine-Tuning（2025） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标综述 | 仅文本微调的低资源域适应；目标学者在作者列，属自引，用途待核。https://doi.org/10.1109/asru65441.2025.11434627 |
| [E0062] | 3.5 语音大模型综述 | Closing the Modality Reasoning Gap for Speech Large Language Models（2026） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标综述 | 模态推理差距与强化学习对齐，用途待核。https://doi.org/10.18653/v1/2026.acl-long.857 |
| [E0063] | 3.5 语音大模型综述 | OpusLM: A Family of Open Unified Speech Language Models（2025） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标综述 | 开源统一语音语言模型，用途待核。https://doi.org/10.21437/interspeech.2025-1184 |
| [E0064] | 3.5 语音大模型综述 | On The Landscape of Spoken Language Models: A Comprehensive Survey（2025） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标综述 | 同期综述互引线索，用途待核。https://doi.org/10.48550/arxiv.2504.08528 |
| [E0065] | 3.5 语音大模型综述 | Recent Advances in Speech Language Models: A Survey（2025） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标综述 | 同期综述互引线索，用途待核。https://doi.org/10.18653/v1/2025.acl-long.682 |
| [E0066] | 3.5 语音大模型综述 | Towards Controllable Speech Synthesis in the Era of Large Language Models: A Systematic Survey（2025） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标综述 | 可控语音合成综述，用途待核。https://doi.org/10.18653/v1/2025.emnlp-main.40 |
| [E0067] | 3.5 语音大模型综述 | Towards Holistic Evaluation of Large Audio-Language Models: A Comprehensive Survey（2025） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标综述 | 音频语言模型评测综述，用途待核。https://doi.org/10.18653/v1/2025.emnlp-main.514 |
| [E0068] | 3.5 语音大模型综述 | Multimodal Large Language Models for Image, Text, and Speech Data Augmentation: A Survey（2025） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标综述 | 多模态数据增强综述，用途待核。https://doi.org/10.48550/arxiv.2501.18648 |
| [E0069] | 3.5 语音大模型综述 | When Large Language Models Meet Speech: A Survey on Integration Approaches（2025） | 未判定 | 仅元数据 | 未验证·待复核 | 摘要未出现目标综述 | 语音—语言模型集成综述，用途待核。https://doi.org/10.18653/v1/2025.findings-acl.1041 |
