# 陈露（Lu Chen）学术引用影响力调研报告

## 1 调研范围与方法

本报告以**陈露（Lu Chen）**为调研对象。其身份依据为：上海交通大学计算机学院主页记录（cs.sjtu.edu.cn）、ORCID 0000-0001-8687-4806，以及 OpenAlex 作者实体 `openalex:A5100605093`；中文别名"陈露"一并纳入检索。需要说明的是，OpenAlex 中同名 "Lu Chen" 实体众多、机构字段差异极大，本次严格以选定作者实体下的署名记录为准，未与其他同名实体合并；凡机构列表呈明显跨领域合并者，其计量数据仅用于数量级参考。

**代表作与作者角色策略**：代表作池限定在 2015—2026 年间的作品，被引年份上下界均不设限（即不限引用的发表年份）。排序与取舍完全依据被引量（排序方式为被引计数）：满足条件的候选作品 5 篇、逐篇扫描 5 篇、入选 5 篇，即**全部合格作品入选，未按研究方向或署名角色做二次筛选**。作者角色策略为"第一作者与通讯作者均纳入"，其中通讯作者可位于中间署名位；最终 5 篇代表作中 2 篇为目标学者以通讯作者身份署名（WebSRC、ShadowGNN，署名位均为中间）、2 篇为第一作者署名（AgentGraph、Structured Dialogue Policy with Graph Neural Networks）、1 篇为中间署名作者（HG2AST）。

**关注方向**：本次调研对用户指定的自然语言处理、对话系统、语义解析、阅读理解、图神经网络、以及"方法采用与扩展"这六个方向作出直接响应——5 篇代表作正好落在这几条线索上：WebSRC 属网页/文档结构化阅读理解，ShadowGNN 与 HG2AST 属语义解析（text-to-SQL）中的图神经网络建模，AgentGraph 与 Structured Dialogue Policy 属对话管理与图神经网络；在证据分级上，则把"方法采用与扩展"单列为正向影响力的最高优先项。用户未提供特定关注名单，watchlist 为空。

**数据源与检索模式**：本次为 `provider_mode = openalex_only`、`s2_enabled = false`，即采用 **OpenAlex-only** 的免费公开文献记录，配合多源开放获取全文（会议/期刊官方 PDF、arXiv、机构仓储、开放获取解析地址）进行逐句核查；**不依赖 Semantic Scholar 的引文上下文与引用意图字段**，本报告也不声称拥有此类数据，所有引用意图判定均来自对论文正文的实际阅读与定位。

**全文获取与核查标准**：全文总额度 100 篇（每篇代表作 15 篇上限），5 篇代表作共返回并扫描被引记录 61 条，按代表作分别取得全文 9/15/12/15/10 篇，合计 54 篇（全部来自既有缓存命中，本轮无新增下载尝试，也无下载失败记录），其中 52 篇成功定位到可核实的正文短引。核查流程为：先通读全文定位引用语境，再对原文短句做逐字摘录与页码/段落下落定位，随后判定引用意图，区分"方法采用/方法扩展""明确正面评价""纯数据或评测协议复用""背景性提及""局限或批评"及"无法判定"。仅前两类以及第三类中的正面评价进入正向影响力统计；仅取得元数据、或无法在正文定位语境的条目，一律不进入任何正向统计。

**独立性审计**：本次启用了引用独立性去偏审计，把 61 条被引关系按署名与机构重叠情况分为：独立外部他引 11 条、合作者或同机构引用 46 条、自引 2 条、独立性待核 2 条。相关分布与解读见第 5 节。

---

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

### 3.1 WebSRC: A Dataset for Web-Based Structural Reading Comprehension

#### 3.1.1 影响力摘要与检索覆盖

> **单篇影响力摘要**：WebSRC 的后续影响以数据集复用为主，并伴有明确的正面评测性认可：Google 的 ScreenAI 在将其纳入微调数据混合的同时报告在其上刷新最先进结果 [E0002]；WebAgent 以其为静态 HTML 理解测试台，取得 75.50 EM / 85.75 F1 并据此论证自身的结构理解能力 [E0008]；WebFormer 则直接取用随数据集发布的官方 H-PLM 基线实现作为对比对象 [E0015]。此外，有 3 篇仅将其用作训练或评测数据而未涉及其方法本身 [E0003、E0004、E0009、E0010、E0011]，上文两篇亦复用了该数据集 [E0001、E0007]；3 篇属背景性提及或局限讨论，已按规则过滤未计入正向影响力证据 [E0005、E0006、E0012、E0013、E0014]。本次结论严格限定于实际核查材料。

检索与去重覆盖：该代表作总被引计量为 146 次；本次按被引量取回并扫描引用记录 9 条，取得全文 9 篇（均来自缓存），逐句核查后 9 篇全部定位到可核实的正文短引，去重后唯一引用论文为 9 篇（同一篇引用文献的多处引用只计 1 篇独立支持），待复核 0 篇。类型分布为：方法采用 1 篇、明确正面评价 2 篇、纯数据复用 3 篇、背景或局限 3 篇。

#### 3.1.2 实质性正向引用（方法采用 / 扩展 / 明确正面评价）

该代表作的正向影响沿两条线索展开：一是作为**网页与屏幕结构化理解的评测基准**被产业界多模态模型工作采用并在其上刷新成绩；二是**随数据集一并发布的官方基线实现**被后续工作直接取作对比系统。两条线索的共性在于，后续研究并非引用其论文叙述本身，而是把该工作的产出物（基准协议与基线代码）当作可直接使用的公共资源。

**其一，"在 WebSRC 上刷新最先进结果"型正面使用。** Google 与 Google DeepMind 的 ScreenAI（IJCAI 2024）在其微调任务设置中使用了该数据集，并在摘要与结果部分报告仅 5B 参数规模即在 MPDocVQA、WebSRC、MoTIF 等界面与信息图类任务上取得新的最先进结果 [E0002]。这一"以该基准为统一比较口径并刷新成绩"的做法，是对基准本身有效性的一次正面验证；不过需要区分的是，该文的正面表述指向"自身模型在该基准上的成绩"，而非对该数据集或其中所附模型方法的定性评价（该文对数据集的复用细节按规则归入 3.1.3 讨论）。

**其二，以该基准作为结构理解能力的正面证据。** Google DeepMind 等的 WebAgent（ICLR 2024）在附录中把 WebSRC 作为静态 HTML 理解测试台，并把该论文原文报告的 T-PLM、H-PLM、V-PLM 三种基线一并列出作为对比对象，报告 WebAgent 在其开发集上达到 75.50 EM / 85.75 F1、超过 MarkupLM-Large、TIE-Large 等结构化文档专用模型，并将这一提升明确作为其 HTML 结构理解能力的正面依据 [E0008]。这属于典型的"以目标论文的基准和基线衬托自身收益"的评测性使用，其正面含义在于确认该数据的难度分层与比较价值仍然成立。

**其三，对官方基线实现的直接调用。** WebFormer（WWW 2022）在实验部分直接把 H-PLM 列为对比基线，并以脚注给出 WebSRC 官方基线代码仓库地址，说明其代码公开可得 [E0015]。这是本次核查中唯一一处对目标论文所发布模型实现的直接调用，属"方法层面的资源沿用"；但需如实说明，其目的不是扩展官方基线，而是把官方基线作为被超越的参照系统，因此正面意味有限，更接近于"可用性确认"。（该文在相关工作对该论文思路的概括属背景性提及，已按规则过滤，见 3.1.3。）

#### 3.1.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

**纯数据/评测协议复用（不含方法采用）**：MM-RLHF 把 WebSRC 归入其评测基准的 OCR（光学字符识别）类别 [E0003]，并在 WebSRC 验证集上报告对齐前后的成对数值，仅作定量评测之用 [E0004]；WebGUM 用 WebSRC 训练集微调 T5-XL 与 Flan-T5-XL，并报告微调后的 EM/F1 作为其 HTML 理解能力分析的依据 [E0009、E0010]；UDOP 把 WebSRC 与 VisualMRC、DocVQA、InfographicsVQA、WTQ 一并纳入其有监督预训练中的"问答"任务数据 [E0011]。此外，两篇给出正面评价的工作也各自复用了该数据集——ScreenAI 把它列入微调数据混合 [E0001]，WebAgent 在附录中用它做比较评测并与 T-PLM/H-PLM/V-PLM 等专用模型对照 [E0007]。上述工作都只使用了数据集及其划分、指标，未采用原论文提出的模型结构或训练方法，故按规则不计入正向影响力。

**背景性提及与局限批评（已按规则过滤）**：MMSearch 在讨论纯文本检索系统难以应对现代网站图文交错信息的局限时随文引用 [E0005]；mPLUG-DocOwl 1.5 在综述视觉文档理解所覆盖的图像类型时，把 WebSRC 列为"网页截图"类的代表性数据资源 [E0006]；TAT-DQA 一方面在相关工作中简述该数据集的网页截图属性 [E0012]，另一方面明确指出"WebSRC 原论文未提供数据集统计信息"，属对该工作的局限批评，并以此作为构建新数据集的动机 [E0013]；WebFormer 在相关工作把该论文概括为"把网页信息抽取表述为结构化阅读理解并构建 BERT 模型" [E0014]。上述引用均不构成方法采用或正面背书，已按规则过滤。

#### 3.1.4 未核查材料边界

该代表作 9 条被引记录全部取得全文并完成逐句核查，无因缺少正文而无法判定的条目，也未出现检索失败记录。

---

### 3.2 ShadowGNN: Graph Projection Neural Network for Text-to-SQL Parser

#### 3.2.1 影响力摘要与检索覆盖

> **单篇影响力摘要**：ShadowGNN 的后续引用数量分散、形态单一，绝大多数出现在 text-to-SQL 相关工作的"相关工作"或基线表格中，属对图投影建模思路的概括性引用；可在全文核查中确认的正向表述有两条——一篇多轮 text-to-SQL 工作把它列为当时 Spider 上可达 70% 以上精确匹配的先进方法之一 [E0027]，一篇大模型时代的 text-to-SQL 综述则明确称其图投影神经网络思路"有前景"、可提升 schema 指代与 SQL 生成准确率 [E0029]。本次未发现直接沿用其图投影模块或在其实体结构上做扩展的工作。其余 12 篇属背景性提及（含基线表格对比），已按规则过滤未计入正向影响力证据 [E0016、E0017、E0018、E0019、E0020、E0022、E0023、E0024、E0025、E0026、E0028、E0030、E0031]；1 篇仅能定位到参考文献条目、未能确认正文引用语境，未纳入上述统计 [E0021]。本次结论严格限定于实际核查材料。

检索与去重覆盖：该代表作总被引计量为 80 次；本次取回并扫描引用记录 15 条，取得全文 15 篇（缓存命中），其中 14 篇成功定位到可核实的正文短引，去重后唯一引用论文 15 篇，待复核 1 篇 [E0021]。类型分布为：明确正面评价 2 篇、背景性提及 12 篇、无法判定 1 篇；本次未发现纯数据复用型或方法采用型引用。

#### 3.2.2 实质性正向引用（方法采用 / 扩展 / 明确正面评价）

该代表作的正面表述都属于"对已报告性能或方法思路的正面转述"，而不是方法被沿用或扩展；两条证据的表述强度不同，需分别看待。

**其一，作为当时先进水平的并列代表被正面转述。**《Decoupled Dialogue Modeling and Semantic Parsing for Multi-Turn Text-to-SQL》（Findings of ACL 2021）在引言梳理单轮 text-to-SQL 进展时，把该论文与另外三项工作并列为当时的先进方法，并陈述这类方法"在 Spider 上可达到 70% 以上的精确匹配精度" [E0027]。这是一处对目标论文已报告性能的对外转述，客观上把它纳入了当时该任务的代表性成果之列。但必须如实提示：该文的通讯作者即目标学者本人，署名作者中还包含目标论文的合作者，属课题组内部对自身成果的承接性转述，独立性折扣较大，不宜视为第三方独立背书。

**其二，被综述明确评价为有前景的技术思路。**《Large Language Model Enhanced Text-to-SQL Generation: A Survey》（2024）在"传统方法—图神经网络分支"中介绍该论文提出图投影神经网络，并明确写道这是一个"有前景的想法，因为它能够提升 schema 指代与 text-to-SQL 的准确率"，同时把该文列入其方法总览表的图神经网络类传统方法 [E0029]。该表述是综述作者作出的定性判断，不含量化实验，但属于本次核查中对该论文方法思路最直接的一处正面评价。

#### 3.2.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

**背景性提及（12 篇，已按规则过滤）**。这些引用可归为三种语境：一是把该论文列入"以图结构/schema 图增强编码"的谱系中概括表述，如 RSL-SQL 将其与 RAT-SQL、SchemaGNN 并列为采用关系感知自注意力的方法 [E0016]，Graphix-T5 与其并列讨论构造 schema 图的工作 [E0022]，Proton 把它列为 Spider 上编码器方向的进展之一 [E0025]，两篇 text-to-SQL 综述分别概述其"抽象化问题与 schema 表示以提升对未见 schema 的泛化"与"忽略表名/列名、使用抽象 schema 的去词汇化表征" [E0030、E0031]；二是把它作为被超越的基线在正文或表格中报告数值，如 S2SQL 报告其 Spider dev/test 精确匹配 72.3 / 66.1 并在相关工作中概述其表示抽象机制 [E0018、E0019]，LGESQL 在基线比较表中把它列为任务自适应预训练语言模型一档的强基线 [E0020]；三是在列举图神经网络在自然语言处理各任务的应用时一并引用，如 ACT-SQL 把它作为"精心设计深度神经网络"路线的代表之一 [E0017]、HIE-SQL 将其列为用图神经网络编码数据库 schema 的上下文无关工作 [E0026]、N-Best 重排工作与大模型提示研究均属此类并列列举 [E0023、E0024]、TiInsight 把它归入神经网络类 text-to-SQL 方法 [E0028]。需要特别说明：本次核查中**未发现任何针对该论文的明确负向批评**，上述基线型引用虽以"被超越"为语境，但均未对其方法设定作出批评性论断，故统一归入背景类过滤，不计入正向证据。

#### 3.2.4 未核查材料边界

1 篇文献（Text2SQL-Flow，ICDE 2026）在被引元数据层面被列为该论文的引用者，且其参考文献表中可见对应条目，但在可获取的全文文本中未能定位到正文引用语境，因此引用用途无法判定，暂记待复核 [E0021]，未计入上述任何统计。其余 14 篇均取得全文。

---

### 3.3 AgentGraph: Toward Universal Dialogue Management With Structured Deep Reinforcement Learning

#### 3.3.1 影响力摘要与检索覆盖

> **单篇影响力摘要**：本次核查未在 AgentGraph 的 12 篇唯一被引文献中发现可核实的正向引用证据——没有工作采用其结构化深度强化学习对话管理框架，也没有给出针对其方法本身的正面评价。引用形态集中在两类：一类是在"图神经网络在自然语言处理各任务上的应用"或"强化学习用于对话系统"的综述性段落中与其他工作并列枚举 [E0033、E0034、E0035、E0038、E0039、E0040、E0041、E0043]；另一类是把 "AgentGraph" 与 LangChain、DSPy、Gorilla、SGLang 并列为"支持复杂编排的大模型框架"举例 [E0032、E0036、E0037、E0042]，从这些段落对其功能的描述看，与本文的对话管理主题并不吻合，存在名称相近导致误引的可能。上述 12 篇均属背景性提及，已按规则过滤未计入正向影响力证据。本次结论严格限定于实际核查材料。

检索与去重覆盖：该代表作总被引计量为 52 次；取回并扫描引用记录 12 条，取得全文 12 篇（缓存命中），12 篇全部定位到正文短引，去重后唯一引用论文 12 篇，待复核 0 篇。类型分布：背景性提及 12 篇，正向型（方法采用/扩展/正面评价）0 篇，数据复用 0 篇。

#### 3.3.2 实质性正向引用（方法采用 / 扩展 / 明确正面评价）

本次未发现可核实的正向引用证据。

#### 3.3.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

12 篇背景性提及已按规则过滤，其中 1 篇为自引（引用论文即本报告 3.2 节的 ShadowGNN，其通讯作者为目标学者本人，引用形式是对包含该文在内的多项工作做集体编号引用 [E0039]）；其余为跨任务场景的并列枚举与框架举例，例如作为图神经网络在"对话策略优化"方向的应用例证 [E0035、E0040]、作为异构图编码思想在对话策略学习中应用的相关工作 [E0034]、作为对话系统的策略模块代表 [E0038]、作为"用强化学习微调对话生成模型"的一串并列引文之一 [E0043]、作为传统强化学习类方法的引用对象 [E0033]、作为"可将图神经网络用于建模结构化逻辑形式"的展望性引用 [E0041]。本次核查**未发现纯数据复用型引用，也未发现针对该论文的局限批评**。值得一提的是，多篇大模型系统类工作把 "AgentGraph" 理解为一种多智能体编排框架并与 LangChain 等并列 [E0032、E0036、E0037、E0042]，其中一篇在核查记录中被明确标注了名称混淆型误引的可能；这类同名异指引用不应计入任何形式的学术影响，也是本报告在统计口径上把它们压入背景类的原因。

#### 3.3.4 未核查材料边界

该代表作 12 条被引记录全部取得全文并完成逐句核查，无未核查条目。

---

### 3.4 Structured Dialogue Policy with Graph Neural Networks

#### 3.4.1 影响力摘要与检索覆盖

> **单篇影响力摘要**：该文提出的"以图神经网络表示结构化对话策略"的思路，在本次核查中获得 1 篇明确的方法沿用与扩展：STRAC 采用其结构化对话策略作为通用对话管理模型的基础（策略由图神经网络表示），并自述在原文 Q-learning 训练之上改用更稳定的 actor-critic 方法，构成模型与训练算法的双重承接 [E0053、E0056]。其余 14 篇唯一被引文献均属背景性提及或局限批评——或为"图神经网络在对话任务上的应用"的并列枚举，或将其归入手工域无关特征一类方法并指出泛化性与工程成本问题 [E0059、E0061]。本次未发现纯数据复用型引用，也未发现该方法的其他扩展工作。本次结论严格限定于实际核查材料。

检索与去重覆盖：该代表作总被引计量为 36 次；取回并扫描引用记录 15 条，取得全文 15 篇（缓存命中），15 篇全部定位到正文短引，去重后唯一引用论文 15 篇，待复核 0 篇。类型分布：方法采用 1 篇（同时构成方法扩展）、背景性提及 14 篇（其中 2 篇同时含局限批评）。

#### 3.4.2 实质性正向引用（方法采用 / 扩展 / 明确正面评价）

这是 5 篇代表作中"方法被真正沿用"最清楚的一例，但证据基础只来自 1 篇论文，且其独立性需要折扣。

《Distributed Structured Actor-Critic Reinforcement Learning for Universal Dialogue Management》（IEEE-ACM TASLP 2020）在引言中明确写道"我们采用了近期提出的结构化对话策略，其中对话策略由图神经网络表示"，据此用一套共享参数适配多个对话任务，并在 PyDial 基准的 18 个任务上评测 [E0053]。该文进一步在方法比较处自述："我们的结构化通用策略模型是在该工作基础上的改进，其中原文使用的是 Q-learning 方法"，并说明"我们改用更稳定的 actor-critic 方法训练结构化策略模型" [E0056]。两处引用合起来构成一条完整的承接链条：**模型结构被直接沿用 → 训练算法被替换与扩展**，是本报告中"方法采用"与"方法扩展"关系并存的唯一案例。此外，正文多处依赖该文的图结构设定（子智能体作为图节点、消息传递刻画槽位间关系），并引用其结论指出忽略子智能体之间的关系会降低性能 [E0053]。

**独立性提示**：该文的通讯作者为目标学者本人，第一作者亦为目标论文的合作者，因此本次核查把它归为"合作者/同机构引用"，属课题组内部的延续性工作；它能证明该结构化策略范式可被承接，但不宜等同于外部同行的独立采用。

#### 3.4.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

**背景性提及（14 篇，已按规则过滤）**。这类引用以"把该文列为图神经网络在对话任务上的应用例证"为主：LGESQL 在异构图编码的相关工作中把它与对话状态跟踪、文本匹配工作并列 [E0044]；SST（AAAI 2020）、LET、SG-NLG 分别在"图神经网络已被广泛用于对话策略优化"、"对话任务应用场景"、"意义表示并非自然语言生成独有"的论述中把它作为并列例证 [E0045、E0051、E0052]；StateNet 用它支撑"依据对话策略选择机器动作"这一背景界定 [E0047]；MedPIR 把它列为依据对话状态转移构建对话结构图的代表工作 [E0048]；DynaEval 将其作为对话图建模的早期示例 [E0049]；网络层析成像工作把它归入图结构学习中的变分推断路线，属跨领域背景 [E0057]；身份欺诈检测工作把它作为图神经网络与对话策略结合的对照工作 [E0055]；语义解析对偶学习论文在"未来工作"中提出可将图神经网络用于建模结构化逻辑形式 [E0054]；两篇对话策略相关工作分别把它列为"深度强化学习＋模仿学习/结构化强化学习"路线与"手工域无关特征"路线的既有方法 [E0058、E0059]；本报告 3.2 节的 ShadowGNN 在相关工作中列举图神经网络在对话策略方向的应用时一并引用 [E0050]，该篇属同一课题组自引；另有综述性著作以案例形式介绍其图神经网络 Q 函数建模思路 [E0046]，核查记录按背景性综述引用登记。

**局限批评（2 篇）**：一篇 ReAct 提示研究在列举该类结构化/深度强化学习对话管理方法后紧接着批评："这些方法需要彼此分离的专门组件，涉及大量工程工作，还需要语义标注数据以及工作在语义层面的用户模拟器" [E0060]；一篇面向持续学习的动态对话策略工作在列举"手工设计的域无关特征"一类方法后指出，此类方法虽然前向/后向迁移表现可能不错，但底层强化学习算法的可塑性可能被削弱，且开发这类特征需要人工投入、是否适用于任意领域也不明确 [E0061]。两处均针对包含该论文在内的一组方法，已按规则过滤。

本次核查**未发现纯数据复用型引用**。

#### 3.4.4 未核查材料边界

该代表作 15 条被引记录全部取得全文并完成逐句核查，无未核查条目。

---

### 3.5 A Heterogeneous Graph to Abstract Syntax Tree Framework for Text-to-SQL

#### 3.5.1 影响力摘要与检索覆盖

> **单篇影响力摘要**：该框架在后续工作中获得 1 篇明确的方法沿用与 1 篇正面评价：ErrorLLM 在构造 question–schema 结构表示时直接沿用其以主键、外键在 schema 节点间建立结构边的做法，并称此类连接结构可由既有的基于图的方法构建 [E0064]；一篇语义解析模型比较工作评价其"细化了异构图神经网络与抽象语法树构建之间的交互，提升了 SQL 生成能力" [E0068]。其余 7 篇唯一被引文献属背景性提及，包括把它列为依赖图结构的 text-to-SQL 代表技术、作为 AST 中间表示的示例以及作为对比基线报告数值 [E0062、E0063、E0065、E0066、E0067、E0069、E0070、E0071]，已按规则过滤。另有 1 篇仅有元数据可检索、在可见预印本全文中未定位到对应引用，未纳入上述统计 [E0072]。本次结论严格限定于实际核查材料。

检索与去重覆盖：该代表作总被引计量为 18 次；取回并扫描引用记录 10 条，取得全文 10 篇（缓存命中），其中 9 篇成功定位到可核实的正文短引，去重后唯一引用论文 10 篇，待复核 1 篇 [E0072]。类型分布：方法采用 1 篇、明确正面评价 1 篇、背景性提及 7 篇、无法判定 1 篇；未发现纯数据复用型引用。

#### 3.5.2 实质性正向引用（方法采用 / 扩展 / 明确正面评价）

**其一，结构建模范式的直接沿用。** ErrorLLM（KDD 2026）在构造 question–schema 结构表示时写明：其 schema 图的边集合包含 schema 内部的结构关系，包括列与列之间的主键与外键关系，并直接引用该论文为依据；论文另一处还指出，question 与 schema 之间的连接结构可以用现有基于图的方法（其中包括该论文）来构建 [E0064]。此外，该文同样把 SQL 表示为抽象语法树以做错误建模，与目标论文"异构图 → 抽象语法树"的整体范式一致，属本次核查中对目标论文技术路线最实质的一次沿用。该文署名单位与目标学者所在机构存在记录层面的重叠，独立性审计将其归入"合作者/同机构引用"，这一判定同样受到机构字段噪声的影响，需在解读时保留余地。

**其二，综述中的正面定性评价。** 一篇面向特定领域问题到 SQL 转换的研究（2025）在方法回顾中概述了该框架的设计（双图消息传递编码器、基于语法的抽象语法树解码器、以金树导向学习消除排列偏置），随后给出正面判断："该方法通过细化异构图神经网络与抽象语法树构建之间的交互，推进了该领域，提升了生成效果" [E0068]。该表述不含量化对比，属综述作者的评价性论断，但它是本次核查中对该论文最直接的一处正面评价。

#### 3.5.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

**背景性提及（7 篇，已按规则过滤）**。语境包括：ACT-SQL 把它作为"精心设计深度神经网络"路线的代表工作之一，用以对照其自身的上下文学习路线 [E0062]；Align-SQL 将其列为"依赖图结构"的 text-to-SQL 代表技术（指向解码策略）[E0070]；一篇检索增强的 text-to-SQL 工作在方法清单中概述其"将异构图转换为抽象语法树以注入结构知识"，并在实验表格中以该框架作为对比基线报告数值 [E0063]；一篇面向细粒度强化学习的 text-to-SQL 工作在梳理评测方法时把它作为"将 SQL 解析为抽象语法树等中间形式再做等价性判定"的示例 [E0066]；临床领域 SQL 生成工作引用它支撑"SQL 查询必须严格遵守语法规则"这一论断 [E0065]；FuncEvalGMN 把它列为从抽象语法树中抽取句法与结构信息的代表工作 [E0069]；一篇语义解析模型比较工作在对比表中概述该框架（含双图消息传递与金树导向学习），并把"仅针对 text-to-SQL 任务与 AST 构建"记为其局限 [E0071]（该处局限提示与背景描述同处一条记录，按背景类过滤）；一篇面向特定领域的 SQL 转换研究也对该框架的设计作了综述性介绍 [E0067]。本次核查**未发现独立成条的负向批评，也未发现纯数据复用型引用**。

#### 3.5.4 未核查材料边界

1 篇文献（Neurocomputing 2024）在元数据层面被列为该论文的引用者，但在可获取的预印本全文中既检索不到该论文的正文引用，也检索不到对应的参考文献条目（其参考文献表中 Cao 相关条目对应的是另两篇工作），无法据现有材料判定引用用途，暂记待复核 [E0072]，未计入上述统计。该文正式发表版可能补充了引用，需人工核对。其余 9 篇均取得全文。

---

## 4 高影响力与知名学者正向引用观察

先作两点方法说明。第一，本次核查未取得任何可公开核实的学术荣誉记录，因此全篇不对任何学者附加荣誉性称谓，仅以机构署名情况与公开计量指标描述。第二，以下只呈现落在"方法采用""方法扩展""明确正面评价"三类的已核实证据；任何仅出现在背景性提及中的学者，无论其计量指标高低，均不作为正向背书叙事。

**（一）产业研究机构对评测型基准的正面使用（WebSRC）**。本次核查中署名最集中的正向引用来自 Google / Google DeepMind 团队。ScreenAI（IJCAI 2024，第一作者 Gilles Baechler，通讯作者 Jindong Chen，公开计量显示其 h 指数约 20、总被引约 2.7 千）在把 WebSRC 纳入微调数据混合的同时，报告在该基准上取得新的最先进结果 [E0001、E0002]。WebAgent（ICLR 2024，第一作者 İzzeddin Gür）则把 WebSRC 用作静态 HTML 理解测试台；其合作者中包括公开计量显示 h 指数约 68（总被引约 1.75 万）的 Yutaka Matsuo、h 指数约 49（总被引约 3.48 万）的 Douglas Eck 以及 h 指数约 43（总被引约 2.14 万）的 Aleksandra Faust [E0007、E0008]。需要注意，这些学者均以**共同作者**身份出现在引用论文中，其所在团队的报告行为属于机构层面的评测采用。

**（二）高计量学者在正向引用论文中的署名角色**。WebFormer（WWW 2022）把目标论文发布的官方 H-PLM 基线取作对比对象 [E0015]，其作者中包括第一兼通讯作者 Qifan Wang（公开计量 h 指数约 14）、通讯作者 Dongfang Liu（h 指数约 37）与合作者 Fuli Feng（h 指数约 73、总被引约 2.08 万）。在 ShadowGNN 的正面引用中，一篇大模型时代 text-to-SQL 综述把该论文的图投影网络评价为"有前景的思路"，其合作者包括公开计量显示 h 指数约 53（总被引约 1.31 万）的 Lizhen Cui [E0029]。在 HG2AST 的方法沿用证据中，ErrorLLM 的合作者包括公开计量显示 h 指数约 69（总被引约 1.88 万）的 Yangqiu Song [E0064]。

**（三）需折扣解读的团队内部正向转述**。有两条正向证据来自与目标学者存在署名重叠的研究组：一篇多轮 text-to-SQL 工作把 ShadowGNN 列为 Spider 上 70% 以上精确匹配的先进方法之一，其通讯作者即目标学者本人，合作者中还包含 h 指数约 66（总被引约 1.49 万）的 Kai Yu [E0027]；STRAC 采用并改进了目标论文的结构化对话策略，其通讯作者同样是目标学者本人，第一作者为合作者、末位作者为 Kai Yu [E0053、E0056]。这两处应理解为课题组自身的延续与自我引述，不能作为独立第三方的学术背书。独立性审计亦把这两条以及同类情形归入"合作者/同机构引用"。

**（四）一条被过滤的高影响力综述线索**。需要如实说明的是，Jianfeng Gao、Michel Galley、Lihong Li 合著的《Neural Approaches to Conversational AI》（第一作者公开计量 h 指数约 113，总被引约 8.49 万）在"任务型对话强化学习策略学习"一节中以案例形式介绍了 Structured Dialogue Policy 用图神经网络建模 Q 函数、以槽位为图节点并跨槽位共享参数以加快学习速度的做法 [E0046]。该处为综述性案例介绍，虽含方法描述，但核查记录将其登记为背景性引用，故**不计入**正向影响力统计，此处仅作为线索提及。

**边界说明**：某位知名学者出现在后续论文的共同作者或通讯作者名单中，仅表明其参与或指导了该项研究，不能自动等同于其本人的显性学术背书或个人评价；同时，公开计量指标只反映被引规模，不能替代荣誉认定或同行评议判断。由于本次未取得任何可复核的荣誉记录，报告中不对上述学者附加超出已核实材料的评价性称谓。

---

## 5 覆盖统计与限制

| 代表作序号 | 复用缓存 | 新增尝试 | 新增成功 | 失败 | 未尝试 | 缺编号 | 取得全文 | 已核实正文短引 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 3.1 | 9 | 0 | 0 | 0 | 0 | 0 | 9 | 9 |
| 3.2 | 15 | 0 | 0 | 0 | 0 | 0 | 15 | 14 |
| 3.3 | 12 | 0 | 0 | 0 | 0 | 0 | 12 | 12 |
| 3.4 | 15 | 0 | 0 | 0 | 0 | 0 | 15 | 15 |
| 3.5 | 10 | 0 | 0 | 0 | 0 | 0 | 10 | 9 |
| 全局去重 | 54 | 0 | 0 | 0 | 0 | 0 | 54 | 52 |

各项单位为篇。同一引用论文可覆盖多篇代表作，全局获取按论文编号去重。新增尝试包含失败，未尝试不代表全文不可得。取得全文仅表示已有可读文本。


**检索模式声明**：本次调研的 `provider_mode` 为 `openalex_only`、`s2_enabled` 为 `false`，即采用 **OpenAlex-only** 公开文献记录模式配合多源开放获取全文核查；本报告不依赖 Semantic Scholar 的引文上下文与引用意图字段，也不对其可用性作任何主张。

| 代表作 | 检索总数（计量被引） | 本次取回/扫描 | 全文取得 | 唯一引用论文 | 已核实正文短引 | 正向（独立论文） | 待复核 |
|---|---|---|---|---|---|---|---|
| 3.1 WebSRC | 146 | 9 / 9 | 9 | 9 | 9 | 3 | 0 |
| 3.2 ShadowGNN | 80 | 15 / 15 | 15 | 15 | 14 | 2 | 1 |
| 3.3 AgentGraph | 52 | 12 / 12 | 12 | 12 | 12 | 0 | 0 |
| 3.4 Structured Dialogue Policy | 36 | 15 / 15 | 15 | 15 | 15 | 1 | 0 |
| 3.5 HG2AST | 18 | 10 / 10 | 10 | 10 | 9 | 2 | 1 |
| 合计 | 332 | 61 / 61 | 54 | 54（跨篇去重后） | 52 | 8 | 2 |

说明：按代表作分别累计的已核实引用关系为 59 条，同一篇论文同时引用多篇代表作的情形去重后为 52 篇唯一已核实引用论文（LGESQL、SST、ShadowGNN、ACT-SQL、对偶学习、LET 各引用两到三篇代表作）；正向独立论文按"同一篇引用论文的多处引文只计 1 篇"的口径去重后为 8 篇（WebSRC 3 篇、ShadowGNN 2 篇、Structured Dialogue Policy 1 篇、HG2AST 2 篇）。本节的缓存命中、新增下载尝试、成功与失败、未尝试、缺编号、全文取得与已核实正文短引等统计由程序另行插表，此处不重复。

**独立性审计分布**：61 条被引关系中，独立外部他引 11 条、合作者或同机构引用 46 条、自引 2 条、独立性待核 2 条。这一分布需要两重解读：一方面，目标学者 5 篇代表作中有 4 篇由同一课题组持续产出（WebSRC、ShadowGNN、AgentGraph、Structured Dialogue Policy 均见上海交通大学署名），后续承接工作与师生、合作者重叠较多，因此"非独立"比例偏高有实质原因；另一方面，本次审计所依据的机构字段存在明显合并噪声——部分引用论文被判定为"同机构"，其理由是记录里出现了医院、电网公司等明显与本领域无关的同名机构——因此 46 条很可能是偏高的上限估计，实际独立外引应高于 11 条。基于这一不确定性，本报告不对"独立外引比例"作精确断言，只呈现原始分布。

**方法学边界与限制**：

1. **覆盖率是"可获取全文子集"，而非全部被引文献。** 5 篇代表作的总被引计量合计约 332 次，而本次实际取回并扫描的引用记录为 61 条（每篇代表作分别 9/15/12/15/10 条，均未触及每篇 30 条的检索上限），差距说明本次仅对"能取得开放全文、可用于逐句定位"的引用做了核查。因此本报告给出的正向证据数应理解为**下限估计**，不代表全部学术影响。
2. **全文核查深度与失败/未尝试情况**：本次 54 篇全文全部来自缓存命中，本轮无新增下载尝试、无下载失败记录、也无因缺少标识符而未尝试的条目；因此本报告不存在"检索失败被记为零被引"的情形。需注意"未尝试"与"无法访问"性质不同，本次未出现后者。
3. **全文取得不等于可核实正文短引**：54 篇取得全文中 52 篇定位到可核实的正文短引；另 2 篇（ShadowGNN 的 1 篇 2026 年 ICDE 论文、HG2AST 的 1 篇 2024 年 Neurocomputing 论文）虽在元数据层面被列为引用者，但在可见全文中无法定位引用语境或不存在对应参考文献条目，按规则列为待复核而非计入统计。
4. **时间窗口与快照性质**：代表作覆盖 2018—2023 年，被引记录覆盖至 2026 年（含若干 2025—2026 年新近文献），所有被引计量与引用清单均为检索时刻的即时快照，会随数据库更新而变化。
5. **意图判定口径**：由于不依赖结构化引文意图字段，全部关系判定来自全文阅读。判定中已尽量区隔"以该基准刷新成绩"与"采用其方法"、"基线对比"与"批评"、"数据集复用"与"方法复用"等易混情形，但此类判定仍存在人为裁量空间，尤其对仅做并列列举的引用一律从严归入背景类。

**开源与社区生态补充观察（即时快照，抓取时间 2026-12-16）**：以下为学术引用之外的工程生态补充维度，反映开源活跃度，**不能替代论文正文引用核查，也不等同于同行评审学术评价**；仓库匹配与社区讨论仅为线索，不能证明生产部署或实际使用。

- **WebSRC**：按方法简称与论文标题检索代码托管平台，未匹配到主仓库或衍生仓库（0 星标 0 分支）；模型与数据集托管平台的检索接口在抓取时出现 DNS 解析失败，模型下载量无法核实；技术社区命中 3 条讨论（最高 135 赞），但其内容分别涉及去中心化身份平台、报纸博客与"暗网"人物报道，与本数据集无关，属关键词匹配噪声。值得注意的是，WebFormer 在正文脚注中给出了该数据集官方基线代码仓库地址 [E0015]，而按名称检索并未命中，这说明本次开源探测的召回率有限，存在官方实现也会被漏检的情况。
- **ShadowGNN**：匹配到 1 个候选仓库（4 星标 / 0 分支，Python，2021 年创建，最后更新 2022 年），体量很小；模型托管平台接口不可用。
- **AgentGraph**：未匹配到代码仓库；技术社区命中 5 条讨论（最高 10 赞），但全部指向 2024 年以后出现的智能体编排类产品与博客，与这篇 2019 年的对话管理论文无关，属同名异指噪声，不能计为该工作的社区影响。
- **Structured Dialogue Policy with Graph Neural Networks**：按标题与方法名均未在公开开源与社区接口中检索到显著匹配记录（该文未公布方法简称，命名差异也降低了召回）。
- **HG2AST**：匹配到 1 个与论文同名的仓库（3 星标 / 0 分支，Python，2022 年创建、2024 年更新，仓库描述直接标注为 TPAMI 2023 工作）。

总体看，5 篇代表作的开源与社区生态信号偏弱（可见仓库星标均为个位数），且探测接口同时存在解析失败与同名异指噪声两类问题，因此该维度只宜作为背景信息，不足以支撑任何关于工程影响力或工业落地的判断。

---

## 6 证据表

下表按证据价值排序：先列实质性正向证据（方法采用 / 方法扩展 / 明确正面评价），再列纯数据复用类，其次为已按规则过滤的背景与局限类条目，最后为未验证·待复核条目。

| 证据编号 | 对应代表作 | 引用论文（年份） | 引用关系 | 核查级别 | 核查状态 | 位置信息 | 核心主张与来源链接 |
|---|---|---|---|---|---|---|---|
| [E0002] | WebSRC | ScreenAI（2024, IJCAI） | 正面评价 | 正文全文 | 已验证 | 第 1 页摘要；正文 Results | 报告在 MPDocVQA、WebSRC、MoTIF 上取得新的最先进结果，仅 5B 参数 https://www.ijcai.org/proceedings/2024/0339.pdf |
| [E0008] | WebSRC | A Real-World WebAgent with Planning, Long Context Understanding, and Program Synthesis（2024, ICLR） | 正面评价 | 正文全文 | 已验证 | 第 19 页 附录表 6 | WebSRC 开发集 75.50 EM / 85.75 F1，超过结构化文档专用模型，并作为 HTML 理解能力的正面证据 https://arxiv.org/pdf/2307.12856 |
| [E0015] | WebSRC | WebFormer（2022, WWW） | 方法采用 | 正文全文 | 已验证 | 第 6 页实验对比；脚注 5 | 取用该论文发布的官方 H-PLM 基线实现（官方基线代码仓库）作为对比系统 https://arxiv.org/pdf/2202.00217 |
| [E0027] | ShadowGNN | Decoupled Dialogue Modeling and Semantic Parsing for Multi-Turn Text-to-SQL（2021, Findings of ACL） | 正面评价 | 正文全文 | 已验证 | 第 2 页引言 | 将其列为当时单轮先进方法之一，并称此类方法在 Spider 上可达 70% 以上精确匹配 https://aclanthology.org/2021.findings-acl.270.pdf |
| [E0029] | ShadowGNN | Large Language Model Enhanced Text-to-SQL Generation: A Survey（2024, arXiv） | 正面评价 | 正文全文 | 已验证 | 第 8 页 传统方法—GNN 分支 | 称其图投影神经网络"是有前景的想法，可提升 schema 指代与 text-to-SQL 准确率"，并列入方法总览表 https://arxiv.org/pdf/2410.06011 |
| [E0053] | Structured Dialogue Policy | Distributed Structured Actor-Critic RL for Universal Dialogue Management（2020, IEEE-ACM TASLP） | 方法采用 | 正文全文 | 已验证 | 第 1 页引言；另见后文多处图结构设定 | 明确采用该结构化对话策略，其中对话策略由图神经网络表示，用共享参数适配多任务 https://arxiv.org/pdf/2009.10326 |
| [E0056] | Structured Dialogue Policy | 同上（2020） | 方法扩展 | 正文全文 | 已验证 | 第 3 页 | 自述其结构化通用策略模型在该工作基础上改进：原文用 Q-learning，本文改用更稳定的 actor-critic 训练 https://arxiv.org/pdf/2009.10326 |
| [E0064] | HG2AST | ErrorLLM: Modeling SQL Errors for Text-to-SQL Refinement（2026, KDD） | 方法采用 | 正文全文 | 已验证 | 第 3 页 | schema 图的边包含主键/外键等结构关系并引用该文；并称 question–schema 连接结构可由现有基于图的方法（含该文）构建 https://arxiv.org/pdf/2603.03742.pdf |
| [E0068] | HG2AST | Domain Specific Question to SQL Conversion with Embedded Data Balancing Technique（2025, arXiv） | 正面评价 | 正文全文 | 已验证 | 第 15 页 | 评价其通过细化异构图神经网络与抽象语法树构建之间的交互推进了该领域、提升了生成效果 https://arxiv.org/pdf/2504.08753 |
| [E0001] | WebSRC | ScreenAI（2024, IJCAI） | 数据复用 | 正文全文 | 已验证 | 第 7 页 表 3 | 将 WebSRC 纳入微调数据混合（屏幕问答分组），以 SQuAD F1 评测 https://www.ijcai.org/proceedings/2024/0339.pdf |
| [E0003] | WebSRC | MM-RLHF（2025, ICML） | 数据复用 | 正文全文 | 已验证 | 第 24 页 附录 G.1 | 把 WebSRC 归入评测基准中的 OCR 类别 https://raw.githubusercontent.com/mlresearch/v267/main/assets/zhang25cs/zhang25cs.pdf |
| [E0004] | WebSRC | MM-RLHF（2025, ICML） | 数据复用 | 正文全文 | 已验证 | 第 29 页 | 在 WebSRC 验证集上报告三组模型对齐前后的成对数值 https://raw.githubusercontent.com/mlresearch/v267/main/assets/zhang25cs/zhang25cs.pdf |
| [E0007] | WebSRC | A Real-World WebAgent…（2024, ICLR） | 数据复用 | 正文全文 | 已验证 | 第 6 页；附录 E | 在 WebSRC 上评测并与 T-PLM/H-PLM/V-PLM 等结构化文档专用模型比较，使用开发集 https://arxiv.org/pdf/2307.12856 |
| [E0009] | WebSRC | Multimodal Web Navigation with Instruction-Finetuned Foundation Models（2024, ICLR） | 数据复用 | 正文全文 | 已验证 | 第 21 页 附录 E | 用 WebSRC 训练数据微调 T5-XL 与 Flan-T5-XL，作为 HTML 理解测试台 https://proceedings.iclr.cc/paper_files/paper/2024/file/7ef7d8359036afd8c2378d82c21058a4-Paper-Conference.pdf |
| [E0010] | WebSRC | 同上（2024） | 数据复用 | 正文全文 | 已验证 | 第 8 页 | 将其定位为标准 HTML 理解基准，报告微调后 T5-XL / Flan-T5-XL 的 EM/F1 对比 https://proceedings.iclr.cc/paper_files/paper/2024/file/7ef7d8359036afd8c2378d82c21058a4-Paper-Conference.pdf |
| [E0011] | WebSRC | Unifying Vision, Text, and Layout for Universal Document Processing（2023, CVPR） | 数据复用 | 正文全文 | 已验证 | 第 6 页 4.2 节 | 把 WebSRC 与 VisualMRC、DocVQA、InfographicsVQA、WTQ 一并纳入有监督预训练的问答任务数据 https://arxiv.org/pdf/2212.02623 |
| [E0005] | WebSRC | MMSearch（2025, ICLR） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页 引言 | 讨论纯文本检索系统局限时随文引用，属背景性提及 https://arxiv.org/pdf/2409.12959 |
| [E0006] | WebSRC | mPLUG-DocOwl 1.5（2024, Findings of EMNLP） | 已过滤·背景 | 正文全文 | 已验证 | 第 3 页 相关工作 | 将 WebSRC 列为网页截图类视觉文档理解的代表性数据资源 https://arxiv.org/pdf/2403.12895 |
| [E0012] | WebSRC | Towards Complex Document Understanding By Discrete Reasoning（2022, ACM MM） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页 相关工作 | 与 DocVQA、VisualMRC、InfographicVQA 并列梳理，并指出其文档为网页截图 https://arxiv.org/pdf/2207.11871 |
| [E0013] | WebSRC | 同上（2022） | 已过滤·局限 | 正文全文 | 已验证 | 第 2 页 相关工作 | 点名该数据集原论文未提供数据集统计信息，作为构建新数据集的动机 https://arxiv.org/pdf/2207.11871 |
| [E0014] | WebSRC | WebFormer（2022, WWW） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页 相关工作 | 概述其把网页信息抽取表述为结构化阅读理解并构建 BERT 模型 https://arxiv.org/pdf/2202.00217 |
| [E0016] | ShadowGNN | RSL-SQL（2024, arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页 | 与 RAT-SQL、SchemaGNN 并列为采用关系感知自注意力的方法 https://arxiv.org/pdf/2411.00073 |
| [E0017] | ShadowGNN | ACT-SQL（2023, Findings of EMNLP） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页 相关工作 | 作为"精心设计的深度神经网络"路线代表之一并引 https://aclanthology.org/2023.findings-emnlp.227.pdf |
| [E0018] | ShadowGNN | S2SQL（2022, Findings of ACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 4 页 实验 | 作为基线，概括其在抽象与语义两个层面用领域无关表示处理 schema，表格报告 72.3 / 66.1 https://aclanthology.org/2022.findings-acl.99.pdf |
| [E0019] | ShadowGNN | S2SQL（2022, Findings of ACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 5 页 相关工作 | 描述其用注意力抽象问题与 schema 的表示，随后声明自身路线与之不同 https://aclanthology.org/2022.findings-acl.99.pdf |
| [E0020] | ShadowGNN | LGESQL（2021, ACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 7 页 表 2 | 列为任务自适应预训练语言模型一档的强基线，报告 Spider dev/test 72.3 / 66.1 https://arxiv.org/pdf/2106.01093 |
| [E0022] | ShadowGNN | Graphix-T5（2023, AAAI） | 已过滤·背景 | 正文全文 | 已验证 | 第 7 页 相关工作 | 与 GNN-SQL 并列为构造 schema 图并增强输入表示的工作；未进入其基线列表 https://ojs.aaai.org/index.php/AAAI/article/download/26536/26308 |
| [E0023] | ShadowGNN | N-Best Hypotheses Reranking for Text-to-SQL Systems（2023, IEEE SLT） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页 相关工作 | 列为把 schema 编码进模型输入的小型编码器/解码器模型之一 https://arxiv.org/pdf/2210.10668 |
| [E0024] | ShadowGNN | How to Prompt LLMs for Text-to-SQL（2023, arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 8 页 相关工作 | 归入用图神经网络编码数据库 schema、刻画表间关系的既有工作 https://arxiv.org/pdf/2305.11853 |
| [E0025] | ShadowGNN | Proton（2022, KDD） | 已过滤·背景 | 正文全文 | 已验证 | 第 8 页 相关工作 | 列为 Spider 上编码器方向进展的代表工作之一；其基座为 RAT-SQL 与 LGESQL https://arxiv.org/pdf/2206.14017 |
| [E0026] | ShadowGNN | HIE-SQL（2022, Findings of ACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页 相关工作 | 列为用图神经网络编码数据库 schema 的上下文无关 text-to-SQL 代表 https://aclanthology.org/2022.findings-acl.236.pdf |
| [E0028] | ShadowGNN | Towards Automated Cross-Domain Exploratory Data Analysis through LLMs（2025, PVLDB） | 已过滤·背景 | 正文全文 | 已验证 | 第 12 页 | 归入神经网络类 text-to-SQL 方法的背景归类 https://arxiv.org/pdf/2412.07214 |
| [E0030] | ShadowGNN | A Survey on Text-to-SQL Parsing（2022, arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 8 页 | 概述其通过抽象化问题与 SQL 表示削弱领域信息影响以提升泛化，并在对比表中列其数值 https://arxiv.org/pdf/2208.13629 |
| [E0031] | ShadowGNN | Recent Advances in Text-to-SQL: A Survey（2022, arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 4 页 | 归入图方法一类，概述其忽略表名/列名、用抽象 schema 获得去词汇化表征 https://arxiv.org/pdf/2208.10099 |
| [E0032] | AgentGraph | InferCept（2024, ICML） | 已过滤·背景 | 正文全文 | 已验证 | 第 3 页 引言 | 与 LangChain、DSpy、Gorilla、SGLang 并列为增强大模型编排框架举例 https://raw.githubusercontent.com/mlresearch/v235/main/assets/abhyankar24a/abhyankar24a.pdf |
| [E0033] | AgentGraph | Reinforced Neighborhood Selection Guided Multi-Relational GNN（2021, ACM TOIS） | 已过滤·背景 | 正文全文 | 已验证 | 第 11 页 | 作为传统强化学习类方法之一被并列引用，用于引出其 RSRL 框架 https://arxiv.org/pdf/2104.07886 |
| [E0034] | AgentGraph | LGESQL（2021, ACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 9 页 相关工作 | 作为图神经网络用于对话策略学习以处理异构输入的应用例证 https://arxiv.org/pdf/2106.01093 |
| [E0035] | AgentGraph | Schema-Guided Multi-Domain DST with Graph Attention Neural Networks（2020, AAAI） | 已过滤·背景 | 正文全文 | 已验证 | 第 7 页 | 列为图神经网络在对话策略优化方向的应用实例之一 https://ojs.aaai.org/index.php/AAAI/article/download/6250/6106 |
| [E0036] | AgentGraph | Queueing, Predictions, and Large Language Models（2025, Stochastic Systems） | 已过滤·背景 | 正文全文 | 已验证 | 第 23 页 | 与 LangChain、DSPy、Gorilla、SGLang 并列为多模型/工具复合编排框架举例 https://arxiv.org/pdf/2503.07545 |
| [E0037] | AgentGraph | Fast Inference for Augmented Large Language Models（2025, NeurIPS） | 已过滤·背景 | 正文全文 | 已验证 | 第 3 页 引言 | 列为涉及多个大模型、模型与工具的复杂组合框架示例 https://arxiv.org/pdf/2410.18248 |
| [E0038] | AgentGraph | OPAL（2023, TACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 1 页 引言 | 与其它对话策略论文并列列为流水线式对话系统的策略模块代表 https://arxiv.org/pdf/2209.04595 |
| [E0039] | AgentGraph | ShadowGNN（2021, NAACL-HLT） | 已过滤·背景（自引） | 正文全文 | 已验证 | 第 8 页 相关工作 | 在图神经网络应用综述中列为对话策略方向工作；属同一课题组自引 https://aclanthology.org/2021.naacl-main.441.pdf |
| [E0040] | AgentGraph | LET（2021, AAAI） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页 背景 | 列为图神经网络在对话策略优化方向的代表工作之一 https://arxiv.org/pdf/2102.12671 |
| [E0041] | AgentGraph | Semantic Parsing with Dual Learning（2019, ACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 9 页 未来工作 | 在展望中提出可把图神经网络用于建模结构化逻辑形式，含该文 https://www.aclweb.org/anthology/P19-1007.pdf |
| [E0042] | AgentGraph | Astraea: A State-Aware Scheduling Engine for LLM-Powered Agents（2025, arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页 背景 | 与 LangChain 并列为支持复杂多智能体工作流的框架；语境与本文主题不吻合，疑为名称混淆 https://arxiv.org/pdf/2512.14142 |
| [E0043] | AgentGraph | Empathetic Persuasion（2022, Findings of NAACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页 引言 | 作为用强化学习微调对话生成模型的一串并列引文之一 https://aclanthology.org/2022.findings-naacl.63.pdf |
| [E0044] | Structured Dialogue Policy | LGESQL（2021, ACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 9 页 相关工作 | 作为异构图编码思想在对话策略学习中应用的相关工作提及 https://arxiv.org/pdf/2106.01093 |
| [E0045] | Structured Dialogue Policy | Schema-Guided Multi-Domain DST with GAT（2020, AAAI） | 已过滤·背景 | 正文全文 | 已验证 | 第 7 页 | 列为对话策略优化方向的图神经网络应用代表，并称自身首次把图神经网络引入对话状态追踪 https://ojs.aaai.org/index.php/AAAI/article/download/6250/6106 |
| [E0046] | Structured Dialogue Policy | Neural Approaches to Conversational AI（2019, Foundations and Trends in IR） | 已过滤·背景 | 正文全文 | 已验证 | 第 45 页 策略学习小节 | 以案例形式介绍其用图神经网络建模 Q 函数、槽位为图节点并跨槽位共享参数以加快学习；核查记录按背景性综述引用登记 https://arxiv.org/pdf/1809.08267 |
| [E0047] | Structured Dialogue Policy | Towards Universal Dialogue State Tracking（2018, EMNLP） | 已过滤·背景 | 正文全文 | 已验证 | 第 1 页 引言 | 用于界定依据对话状态按对话策略选择机器动作这一背景 https://www.aclweb.org/anthology/D18-1299.pdf |
| [E0048] | Structured Dialogue Policy | Medical Dialogue Response Generation with Pivotal Information Recalling（2022, KDD） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页 相关工作 | 列为依据对话状态转移构建对话结构图的代表工作之一 https://arxiv.org/pdf/2206.08611 |
| [E0049] | Structured Dialogue Policy | DynaEval（2021, ACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 3 页 相关工作 | 作为图神经网络应用于对话任务（结构化对话策略）的早期示例被罗列 https://aclanthology.org/2021.acl-long.441.pdf |
| [E0050] | Structured Dialogue Policy | ShadowGNN（2021, NAACL-HLT） | 已过滤·背景（自引） | 正文全文 | 已验证 | 第 8 页 相关工作 | 作为对话策略方向图神经网络工作被集体编号引用；属自引 https://aclanthology.org/2021.naacl-main.441.pdf |
| [E0051] | Structured Dialogue Policy | LET（2021, AAAI） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页 背景 | 列为对话策略优化方向的图神经网络应用之一 https://arxiv.org/pdf/2102.12671 |
| [E0052] | Structured Dialogue Policy | Schema-Guided Natural Language Generation（2020, INLG） | 已过滤·背景 | 正文全文 | 已验证 | 第 1 页 | 列为依赖意义表示追踪状态信息的策略学习任务示例 https://aclanthology.org/2020.inlg-1.35.pdf |
| [E0054] | Structured Dialogue Policy | Semantic Parsing with Dual Learning（2019, ACL） | 已过滤·背景 | 正文全文 | 已验证 | 第 9 页 未来工作 | 与 AgentGraph 并列，作为可将图神经网络用于建模结构化逻辑形式的展望性引用 https://www.aclweb.org/anthology/P19-1007.pdf |
| [E0055] | Structured Dialogue Policy | Are You for Real? Detecting Identity Fraud via Dialogue Interactions（2019, EMNLP） | 已过滤·背景 | 正文全文 | 已验证 | 第 9 页 相关工作 | 列为用图神经网络建模对话结构化信息以提升强化学习样本效率的工作，作为定位性对比 https://www.aclweb.org/anthology/D19-1185.pdf |
| [E0057] | Structured Dialogue Policy | Network Tomography with Path-Centric Graph Neural Network（2026, WSDM） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页 相关工作 | 在图结构学习综述中列为离散图结构/变分推断路线的代表方法（跨领域背景） https://arxiv.org/pdf/2502.16430 |
| [E0058] | Structured Dialogue Policy | Exploring ReAct Prompting for Task-Oriented Dialogue（2024, arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 1 页 相关工作 | 归入深度强化学习与结构化强化学习用于多域多任务对话一类既有方法 https://arxiv.org/pdf/2412.01262 |
| [E0059] | Structured Dialogue Policy | Dynamic Dialogue Policy for Continual Reinforcement Learning（2022, arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页 相关工作 | 归入使用手工设计的域无关特征集使策略可迁移到不同域的方法组 https://arxiv.org/pdf/2204.05928 |
| [E0060] | Structured Dialogue Policy | Exploring ReAct Prompting for Task-Oriented Dialogue（2024, arXiv） | 已过滤·局限 | 正文全文 | 已验证 | 第 2 页 相关工作 | 批评此类方法需要分离的专门组件、大量工程投入、语义标注数据与语义级用户模拟器 https://arxiv.org/pdf/2412.01262 |
| [E0061] | Structured Dialogue Policy | Dynamic Dialogue Policy for Continual Reinforcement Learning（2022, arXiv） | 已过滤·局限 | 正文全文 | 已验证 | 第 2 页 相关工作 | 指出手工特征类方法可能削弱底层强化学习算法的可塑性，且开发成本高、未必适用任意领域 https://arxiv.org/pdf/2204.05928 |
| [E0062] | HG2AST | ACT-SQL（2023, Findings of EMNLP） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页 相关工作 | 作为精心设计深度神经网络路线文献被引，用以对照其上下文学习路线 https://aclanthology.org/2023.findings-emnlp.227.pdf |
| [E0063] | HG2AST | Improving Retrieval-augmented Text-to-SQL with AST-based Ranking and Schema Pruning（2024, EMNLP） | 已过滤·背景 | 正文全文 | 已验证 | 第 5 页；第 6 页实验表 | 概述其将异构图转换为抽象语法树以注入结构知识，并作为对比基线报告数值 https://aclanthology.org/2024.emnlp-main.449.pdf |
| [E0065] | HG2AST | ProbGate at EHRSQL 2024（2024, ClinicalNLP） | 已过滤·背景 | 正文全文 | 已验证 | 第 1 页 引言 | 用于支撑 SQL 查询必须严格遵守语法规则这一论断 https://aclanthology.org/2024.clinicalnlp-1.65.pdf |
| [E0066] | HG2AST | Beyond Query-Level Comparison: Fine-Grained RL for Text-to-SQL（2025, arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页 相关工作 | 作为把 SQL 解析为抽象语法树等中间形式再做等价性判定的评测方法示例 https://arxiv.org/pdf/2511.22258 |
| [E0067] | HG2AST | Domain Specific Question to SQL Conversion with Embedded Data Balancing Technique（2025, arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 14 页 方法回顾 | 综述性介绍其双图消息传递编码器、基于语法的抽象语法树解码器与金树导向学习 https://arxiv.org/pdf/2504.08753 |
| [E0069] | HG2AST | FuncEvalGMN（2024, arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 3 页 相关工作 | 列为从抽象语法树抽取 SQL 句法与结构信息的代表工作之一 https://arxiv.org/pdf/2407.14530 |
| [E0070] | HG2AST | Align-SQL（2026, arXiv） | 已过滤·背景 | 正文全文 | 已验证 | 第 2 页 相关工作 | 列为依赖图结构的靶向解码策略代表技术之一 https://arxiv.org/pdf/2612.06867 |
| [E0071] | HG2AST | Enhancing database query interpretation: a comparative analysis of semantic parsing models（2025, IJ-ICT） | 已过滤·背景 | 正文全文 | 已验证 | 第 8 页 附录对比表 | 对比表中概述该框架，并记其局限为仅适用于 text-to-SQL 任务与抽象语法树构建 https://ijict.iaescore.com/index.php/IJICT/article/download/21225/13157 |
| [E0021] | ShadowGNN | Text2SQL-Flow（2026, ICDE） | 无法判定 | 仅元数据 | 未验证·待复核 | 第 13 页 参考文献（正文语境未定位） | 参考文献表含该文条目，但全文检索未定位正文引用语境，用途待人工复核 https://doi.org/10.1109/icde65706.2026.00267 |
| [E0072] | HG2AST | Decoupling SQL query hardness parsing for text-to-SQL（2024, Neurocomputing） | 无法判定 | 仅元数据 | 未验证·待复核 | 无（可见预印本全文中无对应引用） | 元数据层面被列为引用者，但可获取预印本中既无正文引用也无参考文献条目，正式版可能补充，待人工核对 https://doi.org/10.1016/j.neucom.2024.129293 |
