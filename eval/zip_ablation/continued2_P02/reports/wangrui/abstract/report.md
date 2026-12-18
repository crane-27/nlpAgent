# Rui Wang（王瑞，上海交通大学）学术引用影响力调研报告

## 1 调研范围与方法

**调研对象与身份基准。** 本次调研对象为上海交通大学计算机学院 Rui Wang（王瑞，ORCID 0000-0001-8007-2503，个人主页 https://cs.sjtu.edu.cn/cse/PeopleDetail.aspx?id=430），OpenAlex 作者标识以 openalex:A5100431149 作为唯一归属基准。代表作发表年份窗口限定为 2015–2026 年；被引检索年份上下界均为空（citation_year_from 与 citation_year_to 均未设限），即引用记录不限制发表年份。代表作选取采用被引数排序（citation_sort 为 citation_count），每篇代表作最多取回 30 条引用记录。

**数据源模式。** 本次配置为 provider_mode = openalex_only、s2_enabled = false，即采用 **OpenAlex-only** 免费公开文献与开放摘要/题录核查模式。由于未启用 Semantic Scholar，本次不存在 citation contexts 或 citation intents 数据，被引用途的判断完全依赖 OpenAlex 返回的摘要文本与题录信息，报告中不出现基于引文上下文语境的判断。

**代表作筛选与作者角色策略。** 在合格代表作中按公开总被引数排序取前 5 篇（eligible = 5、scanned = 5、shortlist_size = 5，两处均未发生截断），本次不作按研究方向分组抽样，也不存在"按方向各取最高被引"的选取方式。作者角色策略为包含通讯作者在内的全部署名角色（include_corresponding），该策略允许第一作者、通讯作者与其他署名角色一并入选，并不表示仅保留通讯作者论文。逐篇核对作者归属时，只承认作者标识匹配或已记录的合著关系，不因引用文献中出现同名作者而推断自引。

**对关注方向的响应。** 用户设定的关注方向为机器翻译、自然语言处理、多模态实体链接、情感分析、阅读理解，以及方法采用与扩展六项。本次 5 篇代表作分别落在方面级情感分析、大语言模型机器翻译策略、机器阅读理解、多模态情感分析、多模态实体链接，与关注方向一致；关注名单（watchlist）为空，无指定名单需要逐一追踪。前述方向一致性仅为观察性说明，不构成选取依据。

**全文获取与证据核查标准。** 本次全文获取配额为 0（max_fulltexts 与 max_fulltext_downloads 均为 0），因此未尝试任何全文下载，49 条引用记录全部停留在摘要与题录层面。核查判定标准为：摘要中出现可定位的明确表述者记为"已验证（摘要级）"；仅题录可得、摘要未涉及目标论文者记为"待复核"。按规则，摘要级证据不足以支撑"方法采用/扩展/明确正面评价"等正向关系判定，因此本次经核实的正向引用论文数为 0。

## 2 学者消歧与代表作

本次关注方向为机器翻译、自然语言处理、多模态实体链接、情感分析、阅读理解、方法采用与扩展。

目标学者为 Rui Wang（openalex:A5100431149）。ORCID 精确匹配。

代表作发表年份为 2015–2026 年，纳入所有署名角色，包括通讯作者。共扫描 5 条发表记录，筛选并去重后保留 5 篇。

按被引量降序选取，被引量相同时优先选取发表时间较近的论文。

后续引用文献年份下限为 不限，上限为 不限。每篇代表作最多返回 30 篇，按相关性及影响力线索选取前 20 篇。按代表作轮流获取全文，每作首轮目标 15 篇。全局最多取得 0 篇（含缓存），新增获取最多尝试 0 篇。优先复用已校验的缓存。获取失败时可从入选候选中递补。

1. Relational Graph Attention Network for Aspect-based Sentiment Analysis（2020，共同作者，被引 874 次）
2. Exploring Human-Like Translation Strategy with Large Language Models（2024，通讯作者，被引 298 次）
3. SG-Net: Syntax-Guided Machine Reading Comprehension（2020，共同作者，被引 221 次）
4. RAFT: Robust Adversarial Fusion Transformer for multimodal sentiment analysis（2025，第一作者，被引 169 次）
5. WikiDiverse: A Multimodal Entity Linking Dataset with Diversified Contextual Topics and Entity Types（2022，共同作者，被引 86 次）

## 3 逐篇被引分析

统计口径统一以"唯一引用论文"计数，同一论文多处引用不重复计入。本次共取回并扫描 49 篇唯一引用论文（与各篇返回值合计一致，无重复计数、无检索错误记录）。其中经摘要级核实的 5 篇、待复核 44 篇；经核实属于方法采用、模块扩展或明确正面评价的正向引用为 0 篇；成功取得全文 0 篇。按独立外部他引去偏口径，49 篇中独立外部他引 5 篇、合作者/同机构引用 42 篇、自引 1 篇、独立性待核 1 篇。

### 3.1 Relational Graph Attention Network for Aspect-based Sentiment Analysis（ACL 2020）

#### 3.1.1 影响力摘要与检索覆盖

> **单篇影响力摘要** 该文发表于 ACL 2020，提出面向方面级情感分析的关系图注意力建模。本次核查未取得任何可核实的方法采用、模块扩展或明确正面评价证据。已核实的 4 篇文献仅在摘要层面把"依存句法配合图神经网络"概括为领域主流做法，均未点名目标论文，已按规则过滤 [E0001、E0002、E0003、E0004]。本次未发现仅复用其数据集或评测划分的文献。另有 9 篇引用文献只取得题录信息，无法确认引用用途，未纳入上述统计 [E0005]。本次结论严格限定于实际核查材料。

| 公开总被引 | 取回并扫描 | 入选核查 | 取得全文 | 摘要级已核实 | 待复核 |
|---|---|---|---|---|---|
| 874 | 13 | 13 | 0 | 4 | 9 |

该篇公开总被引为 874 次，本次实际取回并扫描 13 篇唯一引用论文，检索错误 0 条；全文获取 0 篇（本次全文配额为 0，全部为"未尝试"）。按独立性口径，该篇 13 篇引用论文均属合作者/同机构引用，独立外部他引与自引均为 0 篇。需要说明的是，13 篇样本仅对应公开被引记录的很小一部分，本节结论只对已取回并扫描的样本成立。

#### 3.1.2 实质性正向引用（方法采用 / 扩展 / 明确正面评价 / 知名学者正向引用）

本次未发现可核实的正向引用证据。

#### 3.1.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

覆盖说明：该篇已按规则过滤的背景性提及 4 篇，未发现纯数据复用条目，也未发现负向批评条目。这 4 篇文献均在摘要层面把"依存句法配合图神经网络"概述为该任务的主流路线，并据此提出"既有方法未利用依存标签信息""过度依赖外部解析器会引入噪声"等动机，表述均为不点名的泛化概括，未与目标论文建立可核实对应，已按规则过滤、不计入正向影响力证据 [E0001、E0002、E0003、E0004]。

#### 3.1.4 未核查材料边界

覆盖说明：该篇另有 9 篇引用论文仅取得题录信息，未取得正文，未纳入上述统计 [E0005、E0006、E0007、E0008、E0009、E0010、E0011、E0012、E0013]。这些文献的摘要信息分别围绕隐式情感思维链提示、Text-to-SQL 关系建模、常识问答联合推理、隐式情感对比预训练、成对方面-观点词抽取与文档级关系抽取等主题，均未出现目标论文名称，无法判断具体引用用途。全文获取本次未尝试，不属获取失败。

### 3.2 Exploring Human-Like Translation Strategy with Large Language Models（TACL 2024）

#### 3.2.1 影响力摘要与检索覆盖

> **单篇影响力摘要** 该文 2024 年发表于 TACL，探索大语言模型的类人翻译策略。本次可核查的 9 篇引用文献均未取得正文，因此本次未发现可核实的方法采用、模块扩展或明确正面评价证据，也未确认任何数据集复用关系。其中一篇 WMT 2024 长文档分步翻译工作在摘要中把"此前的类人翻译基线策略"作为对比对象，但未注明来源归属，暂作待复核处理 [E0015]；其余 8 篇的摘要未涉及类人翻译策略 [E0014、E0016、E0017、E0018、E0019、E0020、E0021、E0022]。本次结论严格限定于实际核查材料。

| 公开总被引 | 取回并扫描 | 入选核查 | 取得全文 | 摘要级已核实 | 待复核 |
|---|---|---|---|---|---|
| 298 | 9 | 9 | 0 | 0 | 9 |

该篇公开总被引 298 次，本次取回并扫描 9 篇唯一引用论文，检索错误 0 条，全文获取 0 篇。独立性口径下，9 篇中 1 篇为独立外部他引、8 篇属合作者/同机构引用；独立外部他引的 1 篇（关于提示注入检测的 2025 年工作）摘要与机器翻译无交集，同样处于待复核状态 [E0020]。

#### 3.2.2 实质性正向引用（方法采用 / 扩展 / 明确正面评价 / 知名学者正向引用）

本次未发现可核实的正向引用证据。

#### 3.2.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

覆盖说明：该篇经核实的背景提及、纯数据复用与负向批评条目均为 0 篇。存在 1 篇摘要层面出现类人翻译基线对比表述的文献，但其状态为待复核、未取得正文语境，按规则不作为已过滤条目计入本节，详见 3.2.4。

#### 3.2.4 未核查材料边界

覆盖说明：该篇 9 篇引用论文均未取得正文，未纳入上述统计 [E0014、E0016、E0017、E0018、E0019、E0020、E0021、E0022]。其中 WMT 2024 的长文档分步翻译工作在摘要中以"此前的类人翻译基线策略（earlier human-like baseline strategies）"作为对比对象，与目标论文标题主题吻合，但摘要未指明来源归属，需经正文参考文献核对，目前保留为待复核、未计入正向影响力证据 [E0015]。另有 1 篇多智能体辩论工作在摘要中提到在"常识机器翻译"数据上评测，同样未注明数据集来源，不作复用判断 [E0014]。全文获取本次未尝试，不属获取失败。

### 3.3 SG-Net: Syntax-Guided Machine Reading Comprehension（AAAI 2020）

#### 3.3.1 影响力摘要与检索覆盖

> **单篇影响力摘要** 该文发表于 AAAI 2020，提出以句法信息引导的机器阅读理解模型 SG-Net。本次核查未取得任何可核实的方法采用、模块扩展或明确正面评价证据。唯一经摘要核实的引用来自目标学者同时参与的期刊扩展版（TPAMI 2020），其摘要描述了显式句法约束引导文本建模的同一方法线，因仅有摘要无法确认正文语境，已按规则记为背景性提及并计入自引 [E0023]。本次未发现仅复用数据集或评测划分的文献。其余 12 篇引用文献只取得题录信息，摘要中均未出现目标论文，未纳入上述统计 [E0024]。本次结论严格限定于实际核查材料。

| 公开总被引 | 取回并扫描 | 入选核查 | 取得全文 | 摘要级已核实 | 待复核 |
|---|---|---|---|---|---|
| 221 | 13 | 13 | 0 | 1 | 12 |

该篇公开总被引 221 次，本次取回并扫描 13 篇唯一引用论文，检索错误 0 条，全文获取 0 篇。独立性口径下，13 篇中 12 篇属合作者/同机构引用、1 篇为自引，独立外部他引为 0 篇。

#### 3.3.2 实质性正向引用（方法采用 / 扩展 / 明确正面评价 / 知名学者正向引用）

本次未发现可核实的正向引用证据。

#### 3.3.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

覆盖说明：该篇已按规则过滤的背景性提及 1 篇，未发现纯数据复用与负向批评条目。该条为 SG-Net 的 TPAMI 期刊版，摘要描述以显式句法约束融入注意力机制引导文本建模的同一方法线，未点名目标论文，且属自引，已按规则过滤 [E0023]。

#### 3.3.4 未核查材料边界

覆盖说明：该篇另有 12 篇引用论文仅取得题录信息，未取得正文，未纳入上述统计 [E0024、E0025、E0026、E0027、E0028、E0029、E0030、E0031、E0032、E0033、E0034、E0040]。这些文献的摘要信息分别涉及阅读理解验证模块设计、多轮对话建模、语义角色标注增强的预训练表示、多项选择阅读理解的共匹配网络、表格问答、多跳问答解释、文档级关系抽取与对抗词替换防御等主题，摘要均未出现目标论文名称，无法确认引用用途；其中多篇来自与目标学者存在合著或机构重叠的团队，但合著关系不构成对目标论文的个人评价。全文获取本次未尝试，不属获取失败。

### 3.4 RAFT: Robust Adversarial Fusion Transformer for multimodal sentiment analysis（Array 2025）

#### 3.4.1 影响力摘要与检索覆盖

> **单篇影响力摘要** 该文 2025 年发表于 Array，提出面向多模态情感分析的鲁棒对抗融合框架 RAFT。本次可核查的 5 篇引用文献全部只取得题录信息，未取得正文，因此本次未发现可核实的方法采用、模块扩展或明确正面评价证据，也未确认任何数据集复用关系。其中 4 篇为独立外部他引，1 篇涉及代表作历史合作者 [E0035]；主题集中在联邦多模态情感分析、跨模态注意力融合与多模态内容检测，发表时间为 2025—2026 年 [E0036、E0037、E0038、E0039]。本次结论严格限定于实际核查材料。

| 公开总被引 | 取回并扫描 | 入选核查 | 取得全文 | 摘要级已核实 | 待复核 |
|---|---|---|---|---|---|
| 169 | 5 | 5 | 0 | 0 | 5 |

该篇公开总被引 169 次，本次取回并扫描 5 篇唯一引用论文，检索错误 0 条，全文获取 0 篇。独立性口径下，5 篇中 4 篇为独立外部他引、1 篇属合作者引用；这 4 篇独立外部他引是全样本中独立外部他引的主要来源，但均仅停留在题录层面。

#### 3.4.2 实质性正向引用（方法采用 / 扩展 / 明确正面评价 / 知名学者正向引用）

本次未发现可核实的正向引用证据。

#### 3.4.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

覆盖说明：该篇经核实的背景提及、纯数据复用与负向批评条目均为 0 篇。部分引用文献虽在同名公开数据集上评测，但摘要未具名引用目标论文或数据集来源，不足以判定为数据复用。

#### 3.4.4 未核查材料边界

覆盖说明：该篇 5 篇引用论文均仅取得题录信息，未取得正文，未纳入上述统计 [E0035、E0036、E0037、E0038、E0039]。其中包含联邦多模态情感分析的不确定性感知融合方法、以"基准数据集"泛指评测数据的方法、面向阿拉伯语多模态情感分析的门控跨模态注意力网络、可解释联邦语音情感识别框架、动态双交叉注意力多模态仇恨言论检测框架，以及一篇图结构与语言模型融合的综述；上述摘要均未出现目标方法或论文名称，引用用途待正文核查。全文获取本次未尝试，不属获取失败。

### 3.5 WikiDiverse: A Multimodal Entity Linking Dataset with Diversified Contextual Topics and Entity Types（ACL 2022）

#### 3.5.1 影响力摘要与检索覆盖

> **单篇影响力摘要** 该文发表于 ACL 2022，构建了主题与实体类型更多样的多模态实体链接数据集 WikiDiverse。本次可核查的 9 篇引用文献均未取得正文，摘要层面亦未具名引用该数据集，因此本次未发现可核实的方法采用、模块扩展或明确正面评价证据，也未确认数据集复用关系。其中一篇在摘要中提到在"基准数据集"上评测却未具名，不足以判定复用，暂作待复核 [E0043]。其余文献多为 2023—2025 年的多模态实体链接匹配网络与知识图谱增强方法 [E0041、E0042、E0046]。本次结论严格限定于实际核查材料。

| 公开总被引 | 取回并扫描 | 入选核查 | 取得全文 | 摘要级已核实 | 待复核 |
|---|---|---|---|---|---|
| 86 | 9 | 9 | 0 | 0 | 9 |

该篇公开总被引 86 次，本次取回并扫描 9 篇唯一引用论文，检索错误 0 条，全文获取 0 篇。独立性口径下，8 篇属合作者/同机构引用、1 篇独立性待核（作者身份或机构信息不足），独立外部他引与自引均为 0 篇。

#### 3.5.2 实质性正向引用（方法采用 / 扩展 / 明确正面评价 / 知名学者正向引用）

本次未发现可核实的正向引用证据。

#### 3.5.3 规则过滤项汇总（仅数据复用、背景提及与负向批评）

覆盖说明：该篇经核实的背景提及、纯数据复用与负向批评条目均为 0 篇。引用文献摘要中出现的"既有方法忽视同模态负样本""缺少双向跨模态交互""未利用知识图谱结构信息"等表述均为对多模态实体链接领域的泛化概括，未点名目标论文，且摘要级证据不足以支撑局限类判定，故不构成本报告的已过滤证据条目。

#### 3.5.4 未核查材料边界

覆盖说明：该篇 9 篇引用论文均仅取得题录信息，未取得正文，未纳入上述统计 [E0041、E0042、E0043、E0044、E0045、E0046、E0047、E0048、E0049]。其中一篇知识图谱增强的多模态实体链接工作在摘要中仅称在"基准数据集"上实验而未具名，无法判定是否复用本数据集 [E0043]；其余文献涵盖多粒度交互网络、多模态实体集合扩展数据集、足球解说视频描述基准、多模态命名实体识别与开放域序列理解模型等主题，摘要均未出现该数据集名称。全文获取本次未尝试，不属获取失败。

## 4 高影响力与知名学者正向引用观察

本次核查未取得任何经摘要或正文核实、且属于方法采用、模块扩展或明确正面评价的高影响力学者（或高被引团队）引用记录，因此本节不呈现任何正向背书结论，也不以背景性提及充作背书叙事。

在可核查材料范围内，若干高计量作者确实出现在部分引用论文的署名名单中，但相关条目均处于待复核状态（仅题录层面），且其角色为共同作者，未在任何摘要中形成针对目标论文的明确评价；本报告对此类条目不作正向解读，也未据此推断个人层面的学术态度。报告中涉及作者身份时，只采用可核实的署名角色与机构信息。

需要说明的学术边界是：某位知名学者出现在后续论文的共同作者或通讯作者名单中，仅表明其参与或指导了该项研究，不能自动等同于其本人的显性学术背书或个人评价。此外，若干高指标作者与目标学者存在同机构或历史合著重叠，按独立外部他引口径归入合作者/同机构引用，不能视为独立第三方的背书。

## 5 覆盖统计与限制

| 代表作序号 | 复用缓存 | 新增尝试 | 新增成功 | 失败 | 未尝试 | 缺编号 | 取得全文 | 已核实正文短引 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 3.1 | 0 | 0 | 0 | 0 | 13 | 0 | 0 | 0 |
| 3.2 | 0 | 0 | 0 | 0 | 9 | 0 | 0 | 0 |
| 3.3 | 0 | 0 | 0 | 0 | 13 | 0 | 0 | 0 |
| 3.4 | 0 | 0 | 0 | 0 | 5 | 0 | 0 | 0 |
| 3.5 | 0 | 0 | 0 | 0 | 9 | 0 | 0 | 0 |
| 全局去重 | 0 | 0 | 0 | 0 | 49 | 0 | 0 | 0 |

各项单位为篇。同一引用论文可覆盖多篇代表作，全局获取按论文编号去重。新增尝试包含失败，未尝试不代表全文不可得。取得全文仅表示已有可读文本。


**数据源与配置复核。** 本次 provider_mode 为 openalex_only、s2_enabled 为 false，属 **OpenAlex-only** 模式：未使用 Semantic Scholar，不存在引文上下文（citation contexts）与引用意图（citation intents）数据，全部引用用途判断只能依据 OpenAlex 摘要与题录。被引检索年份不限（上下界均为空），代表作年份窗口为 2015–2026。

| 代表作 | 公开总被引 | 取回并扫描唯一引用论文 | 入选核查 | 取得全文 | 摘要级已核实 | 正向支持论文 | 待复核 |
|---|---|---|---|---|---|---|---|
| 3.1 RGAT（ACL 2020） | 874 | 13 | 13 | 0 | 4 | 0 | 9 |
| 3.2 Human-Like Translation Strategy（TACL 2024） | 298 | 9 | 9 | 0 | 0 | 0 | 9 |
| 3.3 SG-Net（AAAI 2020） | 221 | 13 | 13 | 0 | 1 | 0 | 12 |
| 3.4 RAFT（Array 2025） | 169 | 5 | 5 | 0 | 0 | 0 | 5 |
| 3.5 WikiDiverse（ACL 2022） | 86 | 9 | 9 | 0 | 0 | 0 | 9 |
| 合计 | 1648 | 49 | 49 | 0 | 5 | 0 | 44 |

**检索入选情况。** 五篇代表作均未出现检索错误，引用记录全部按被引数排序取回；合计 49 篇唯一引用论文全部进入扫描与核查入选环节，未发生因上限截断而丢弃的情况（每篇返回数均低于 30 条上限）。但合计 1648 次公开被引仅对应 49 篇可核查唯一引用论文，说明取回的引用记录本身远少于公开被引总量，本节统计口径严格限于已取回并扫描的样本。

**已核实的正向支持与待复核情况。** 经核实属于方法采用、扩展或明确正面评价的引用论文为 0 篇，正向支持论文数为 0；经摘要级核实的 5 篇均为不点名的背景性提及或同团队版本关系，已按规则过滤。待复核 44 篇，均因未取得正文且摘要未出现目标论文名称而无法确定引用用途。独立性与状态分布一致：49 篇唯一引用论文中，独立外部他引 5 篇（3.4 的 4 篇与 3.2 的 1 篇，且全部处于待复核状态）、合作者/同机构引用 42 篇、自引 1 篇（3.3 的期刊扩展版）、独立性待核 1 篇（3.5）。

**方法学边界与限制。**

1. **全文获取全部未尝试。** 全文配额为 0，49 条引用记录均未发起全文获取尝试，因此本次不存在下载失败、缺标识或超时记录；按规范，"未尝试"不计为"无法访问"。已成功取得全文 0 篇，已核实正文短引 0 篇，取得的引用支持全部为摘要级。
2. **摘要证据的表达局限。** 摘要常以不点名的方式评述某条技术路线（如"依存句法配合图神经网络"），无法归因到具体论文，也无法区分方法采用、模块扩展与正面评价，这是本次正向证据为 0 的主要成因。
3. **独立性判定的保守性。** 独立外部他引分类基于 OpenAlex 作者机构列表的自动比对，当作者机构列表较长时，"同机构"判定可能偏宽，部分实际独立研究组会被归入合作者/同机构引用，因此独立外部他引 5 篇应视为下限而非精确值。
4. **同名作者风险。** 多篇引用论文中出现与目标学者同名的署名，本报告未据此计入自引；仅当作者标识匹配或存在已记录合著关系时才归入自引或合作者引用。
5. **开源生态快照时效与匹配误差。** 生态数据为 2026-12-16 的即时快照；HuggingFace 相关接口本次因域名解析失败未返回数据，模型与数据集下载量未知，属查询失败而非零使用；仓库与社区讨论匹配基于名称与主题检索，存在同名误配（详见 5.1）。

### 5.1 开源与社区生态补充观测（即时快照，2026-12-16）

以下为外部开源社区即时快照，作为学术引用之外的工程生态补充维度，不直接等同于同行评审学术评价。

- **RGAT（ACL 2020）**：按标题检索到 2 个相关仓库，均无星标与复刻记录，其中一个为德语方面级情感分析端到端方法的对比研究（Python、MIT 许可），在方法清单中包含关系图注意力网络；另一个为对本文与另一框架的复现实验仓库。未发现下游依赖仓库记录。HuggingFace 模型、数据集与 Space 查询均因域名解析失败未取得数据。
- **Human-Like Translation Strategy（TACL 2024）**：未检索到显著匹配的开源代码仓库、模型或社区讨论，与命名差异及接口限流有关；该项为"未检索到"，不等同于不存在。
- **SG-Net（AAAI 2020）**：唯一命中为一个阅读理解教程与代码整理仓库（360 星标 / 65 复刻），其内容为另一篇阅读理解的教程仓库，并非 SG-Net 官方实现，属主题检索命中，不能视为方法被工程采用。
- **RAFT（Array 2025）**：命中的高星标仓库（52739 星标 / 10667 复刻）与 5 条技术社区讨论（最高 411 赞）主题均为分布式共识协议 Raft，与多模态情感分析论文同名不同物，属检索误配，本报告不予采信，也不作为工业界采用信号。
- **WikiDiverse（ACL 2022）**：检索到 6 个相关仓库（合计 269 星标 / 21 复刻），其中包括一个与该数据集同名的仓库（38 星标、Apache-2.0 许可）以及若干 2023—2025 年多模态实体链接方法的实现仓库（17—37 星标）；上述匹配基于名称与主题检索，本次未逐一核验其数据使用声明，仅作生态线索，不计入学术引用证据。

## 6 证据表

排序口径说明：本次无实质性正向证据（方法采用/扩展/明确正面评价）与纯数据复用条目，故先列 5 条已核实但已按规则过滤的背景类条目，其后列全部 44 条待复核条目。待复核条目均未经正文核实，不计入任何正向结论。

| 证据编号 | 对应代表作 | 引用论文（年份） | 引用关系 | 核查级别 | 核查状态 | 位置信息 | 核心主张与来源链接 |
|---|---|---|---|---|---|---|---|
| [E0001] | 3.1 RGAT | Investigating Typed Syntactic Dependencies for Targeted Sentiment Classification Using Graph Attention Neural Network（2020，TASLP） | 已过滤·背景 | 摘要 | 已验证（摘要级） | 摘要段 | 以"图神经网络融合依存句法已达先进结果、但未利用依存标签"作路线背景，未点名目标论文；https://doi.org/10.1109/taslp.2020.3042009 |
| [E0002] | 3.1 RGAT | Discrete Opinion Tree Induction for Aspect-based Sentiment Analysis（2022，ACL） | 已过滤·背景 | 摘要 | 已验证（摘要级） | 摘要段 | "依存树配合图神经网络已被大量用于方面级情感分类"作动机背景，未点名目标论文；https://doi.org/10.18653/v1/2022.acl-long.145 |
| [E0003] | 3.1 RGAT | BiSyn-GAT+: Bi-Syntax Aware Graph Attention Network for Aspect-based Sentiment Analysis（2022，Findings of ACL） | 已过滤·背景 | 摘要 | 已验证（摘要级） | 摘要段 | "利用依存句法配合图神经网络为最流行趋势"，随后指出过度依赖依存树引入噪声；https://doi.org/10.18653/v1/2022.findings-acl.144 |
| [E0004] | 3.1 RGAT | Does syntax matter? A strong baseline for Aspect-based Sentiment Analysis with RoBERTa（2021，NAACL） | 已过滤·背景 | 摘要 | 已验证（摘要级） | 摘要段 | "已有工作表明依存树等句法信息可有效提升 ABSA 性能"概述，未点名目标论文；https://doi.org/10.18653/v1/2021.naacl-main.146 |
| [E0023] | 3.3 SG-Net | SG-Net: Syntax Guided Transformer for Language Representation（2020，IEEE TPAMI） | 已过滤·背景（自引） | 摘要 | 已验证（摘要级） | 摘要段 | 同团队期刊扩展版，摘要描述以显式句法约束引导文本建模的同一方法线；正文引用语境未核实；https://doi.org/10.1109/tpami.2020.3046683 |
| [E0005] | 3.1 RGAT | Reasoning Implicit Sentiment with Chain-of-Thought Prompting（2023，ACL Short） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要聚焦隐式情感三跳思维链提示，未出现目标论文；https://doi.org/10.18653/v1/2023.acl-short.101 |
| [E0006] | 3.1 RGAT | RASAT: Integrating Relational Structures into Pretrained Seq2Seq Model for Text-to-SQL（2022，EMNLP） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为 Text-to-SQL 关系感知自注意力模型；https://doi.org/10.18653/v1/2022.emnlp-main.211 |
| [E0007] | 3.1 RGAT | JointLK: Joint Reasoning with Language Models and Knowledge Graphs for Commonsense Question Answering（2022，NAACL） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为常识问答中语言模型与图网络联合推理；https://doi.org/10.18653/v1/2022.naacl-main.372 |
| [E0008] | 3.1 RGAT | LGESQL: Line Graph Enhanced Text-to-SQL Model with Mixed Local and Non-Local Relations（2021，ACL） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为线图增强的 Text-to-SQL 图编码模型；https://doi.org/10.18653/v1/2021.acl-long.198 |
| [E0009] | 3.1 RGAT | Learning Implicit Sentiment in Aspect-based Sentiment Analysis with Supervised Contrastive Pre-Training（2021，EMNLP） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要聚焦隐式情感与监督对比预训练；https://doi.org/10.18653/v1/2021.emnlp-main.22 |
| [E0010] | 3.1 RGAT | Learn from Syntax: Improving Pair-wise Aspect and Opinion Terms Extraction with Rich Syntactic Knowledge（2021，IJCAI） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要描述句法知识增强的成对方面-观点词抽取；https://doi.org/10.24963/ijcai.2021/545 |
| [E0011] | 3.1 RGAT | Inducing Target-Specific Latent Structures for Aspect Sentiment Classification（2020，EMNLP） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要泛述依存树图卷积已用于该任务，未点名目标论文；https://doi.org/10.18653/v1/2020.emnlp-main.451 |
| [E0012] | 3.1 RGAT | Graphix-T5: Mixing Pre-trained Transformers with Graph-Aware Layers for Text-to-SQL Parsing（2023，AAAI） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为 Text-to-SQL 的图感知层混合架构；https://doi.org/10.1609/aaai.v37i11.26536 |
| [E0013] | 3.1 RGAT | RESDSQL: Decoupling Schema Linking and Skeleton Parsing for Text-to-SQL（2023，AAAI） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为 schema linking 与骨架解析解耦框架；https://doi.org/10.1609/aaai.v37i11.26535 |
| [E0014] | 3.2 TACL 2024 | Encouraging Divergent Thinking in Large Language Models through Multi-Agent Debate（2024，EMNLP） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要提及"常识机器翻译"数据但未注明来源，未出现目标论文；https://doi.org/10.18653/v1/2024.emnlp-main.992 |
| [E0015] | 3.2 TACL 2024 | Translating Step-by-Step: Decomposing the Translation Process for Improved Translation Quality of Long-Form Texts（2024，WMT） | 未判定（待复核，摘要含类人基线对比表述） | 摘要 | 未验证·待复核 | 摘要段 | 摘要以"earlier human-like baseline strategies"作对比但未指明来源，归属待正文核对；https://doi.org/10.18653/v1/2024.wmt-1.123 |
| [E0016] | 3.2 TACL 2024 | Large Language Models as Analogical Reasoners（2024，ICLR） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为类比提示与推理任务表现；https://doi.org/10.48550/arxiv.2310.01714 |
| [E0017] | 3.2 TACL 2024 | Towards Making the Most of ChatGPT for Machine Translation（2023，Findings of EMNLP） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要讨论 ChatGPT 翻译能力与提示工程；https://doi.org/10.18653/v1/2023.findings-emnlp.373 |
| [E0018] | 3.2 TACL 2024 | ParroT: Translating during Chat using Large Language Models tuned with Human Translation and Feedback（2023，Findings of EMNLP） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为翻译指令微调与反馈数据框架；https://doi.org/10.18653/v1/2023.findings-emnlp.1001 |
| [E0019] | 3.2 TACL 2024 | Crosslingual Capabilities and Knowledge Barriers in Multilingual Large Language Models（2025） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要评估多语言模型跨语言知识迁移与壁垒；https://doi.org/10.52202/087201-0329 |
| [E0020] | 3.2 TACL 2024 | Embedding-based classifiers can detect prompt injection attacks（2025） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为基于嵌入分类器的提示注入检测，主题与机器翻译无交集；https://doi.org/10.48550/arxiv.2410.22284 |
| [E0021] | 3.2 TACL 2024 | Improving Machine Translation with Human Feedback: An Exploration of Quality Estimation as a Reward Model（2024，NAACL） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为质量估计作为奖励模型的翻译反馈训练；https://doi.org/10.18653/v1/2024.naacl-long.451 |
| [E0022] | 3.2 TACL 2024 | Measuring Bargaining Abilities of LLMs: A Benchmark and A Buyer-Enhancement Method（2024，Findings of ACL） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为议价能力评测基准，主题与机器翻译无关；https://doi.org/10.18653/v1/2024.findings-acl.213 |
| [E0024] | 3.3 SG-Net | Retrospective Reader for Machine Reading Comprehension（2021，AAAI） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为阅读理解验证模块与两阶段阅读设计；https://doi.org/10.1609/aaai.v35i16.17705 |
| [E0025] | 3.3 SG-Net | Topic-Aware Multi-turn Dialogue Modeling（2021，AAAI） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为检索式多轮对话的主题感知匹配；https://doi.org/10.1609/aaai.v35i16.17668 |
| [E0026] | 3.3 SG-Net | Semantics-Aware BERT for Language Understanding（2020，AAAI） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为融合语义角色标注的语义感知表示；https://doi.org/10.1609/aaai.v34i05.6510 |
| [E0027] | 3.3 SG-Net | DCMN+: Dual Co-Matching Network for Multi-Choice Reading Comprehension（2020，AAAI） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为多项选择阅读理解的共匹配网络；https://doi.org/10.1609/aaai.v34i05.6502 |
| [E0028] | 3.3 SG-Net | End-to-End Deployment of the Educational AI Hub for Personalized Learning and Engagement: A Case Study on Environmental Science Education（2025，IEEE Access） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为教育对话助手部署与文档解析，主题差异明显；https://doi.org/10.1109/access.2025.3554222 |
| [E0029] | 3.3 SG-Net | Syntax-Enhanced Pre-trained Model（2021，ACL） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要讨论预训练与微调阶段句法使用不一致，未点名目标论文；https://doi.org/10.18653/v1/2021.acl-long.420 |
| [E0030] | 3.3 SG-Net | Do Multi-Hop Question Answering Systems Know How to Answer the Single-Hop Sub-Questions?（2021，EACL） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为多跳问答的子问题评估分析；https://doi.org/10.18653/v1/2021.eacl-main.283 |
| [E0031] | 3.3 SG-Net | DUMA: Reading Comprehension With Transposition Thinking（2021，TASLP） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为多项选择阅读理解的共注意力模型；https://doi.org/10.1109/taslp.2021.3138683 |
| [E0032] | 3.3 SG-Net | Filling the Gap of Utterance-aware and Speaker-aware Representation for Multi-turn Dialogue（2021，AAAI） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为多轮对话检索的说话人感知表示解耦；https://doi.org/10.1609/aaai.v35i15.17582 |
| [E0033] | 3.3 SG-Net | Discriminative Reasoning for Document-level Relation Extraction（2021，Findings of ACL） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为文档级关系抽取的判别式推理框架；https://doi.org/10.18653/v1/2021.findings-acl.144 |
| [E0034] | 3.3 SG-Net | Capturing Row and Column Semantics in Transformer Based Question Answering over Tables（2021，NAACL） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为表格问答的行列语义交互建模；https://doi.org/10.18653/v1/2021.naacl-main.96 |
| [E0040] | 3.3 SG-Net | Defending Pre-trained Language Models from Adversarial Word Substitution Without Performance Sacrifice（2021，Findings of ACL） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为对抗词替换防御方法，未涉及句法引导阅读；https://doi.org/10.18653/v1/2021.findings-acl.287 |
| [E0035] | 3.4 RAFT | FedUAF: Uncertainty-Aware Fusion with Reliability-Guided Aggregation for Multimodal Federated Sentiment Analysis（2026，ICME） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为联邦多模态情感分析的不确定性感知融合，未提及目标方法；https://doi.org/10.1109/icme66108.2026.11791661 |
| [E0036] | 3.4 RAFT | Integrating graphs, large language models, and agents: Reasoning and retrieval（2026，Information Fusion） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 综述摘要覆盖图与语言模型融合主题，未提及目标方法；https://doi.org/10.1016/j.inffus.2026.104586 |
| [E0037] | 3.4 RAFT | GCMA-Net: A Gated Cross-Modal Attention Network for Arabic Multimodal Sentiment Analysis（2026，IEEE Access） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要列举其他基线，未出现目标方法；https://doi.org/10.1109/access.2026.3667314 |
| [E0038] | 3.4 RAFT | FedSER-XAI: PSO-optimized multi-stream cross-attention transformer with graph features for explainable federated speech emotion recognition（2025，Scientific Reports） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为可解释联邦语音情感识别框架，未提及目标方法；https://doi.org/10.1038/s41598-025-28686-z |
| [E0039] | 3.4 RAFT | DDCAF: dynamic dual cross-attention fusion framework for multimodal hate speech detection（2026，Int. J. Machine Learning and Cybernetics） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为多模态仇恨言论检测融合框架，未出现目标方法；https://doi.org/10.1007/s13042-026-03133-1 |
| [E0041] | 3.5 WikiDiverse | Multi-level Matching Network for Multimodal Entity Linking（2025，KDD） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要泛述多模态实体链接的普遍局限，未提及本数据集；https://doi.org/10.1145/3690624.3709306 |
| [E0042] | 3.5 WikiDiverse | Multi-level Mixture of Experts for Multimodal Entity Linking（2025，KDD） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要讨论指称歧义与模态内容动态选择，未提及本数据集；https://doi.org/10.1145/3711896.3737060 |
| [E0043] | 3.5 WikiDiverse | KGMEL: Knowledge Graph-Enhanced Multimodal Entity Linking（2025，SIGIR） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要仅称在"基准数据集"上实验而未具名，不足以判定复用；https://doi.org/10.1145/3726302.3730217 |
| [E0044] | 3.5 WikiDiverse | MESED: A Multi-Modal Entity Set Expansion Dataset with Fine-Grained Semantic Classes and Hard Negative Entities（2024，AAAI） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为多模态实体集合扩展数据集，未提及本数据集；https://doi.org/10.1609/aaai.v38i8.28715 |
| [E0045] | 3.5 WikiDiverse | GOAL: A Challenging Knowledge-grounded Video Captioning Benchmark for Real-time Soccer Commentary Generation（2023，CIKM） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为知识驱动视频描述基准，未涉及多模态实体链接数据集；https://doi.org/10.1145/3583780.3615120 |
| [E0046] | 3.5 WikiDiverse | Multi-Grained Multimodal Interaction Network for Entity Linking（2023，KDD） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要指出既有方法未充分利用缩略文本语境与隐式视觉指示，未点名本数据集；https://doi.org/10.1145/3580305.3599439 |
| [E0047] | 3.5 WikiDiverse | Knowledge Graphs for the Life Sciences: Recent Developments, Challenges and Opportunities（2023，TGDK） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 生命科学知识图谱综述摘要，未提及本数据集；https://doi.org/10.4230/tgdk.1.1.5 |
| [E0048] | 3.5 WikiDiverse | Grounded Multimodal Named Entity Recognition on Social Media（2023，ACL） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为社交媒体图文实体识别与区域 grounding，未提及本数据集；https://doi.org/10.18653/v1/2023.acl-long.508 |
| [E0049] | 3.5 WikiDiverse | SeqGPT: An Out-of-the-Box Large Language Model for Open Domain Sequence Understanding（2024，AAAI） | 未判定（待复核） | 仅元数据 | 未验证·待复核 | 题录筛查，未定位到目标论文语境 | 摘要为开放域序列理解模型与指令微调数据构建，未提及本数据集；https://doi.org/10.1609/aaai.v38i17.29917 |
