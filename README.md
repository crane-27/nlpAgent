<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/figures/citetrace-yinbao-dark.svg">
    <img src="docs/figures/citetrace-yinbao-light.svg" width="384" alt="CiteTrace，吉祥物引宝站在末尾的 e 上">
  </picture>
</p>

<h1 align="center">引用核查消融实验</h1>

<p align="center">
  <a href="eval/zip_ablation/continued2_P02/README.md">按学者查看结果</a> ·
  <a href="eval/zip_ablation/continued2_P02/positive_audit.md">假阳性复核</a> ·
  <a href="eval/zip_ablation/continued2_P02/reports/README.md">浏览 15 份报告</a> ·
  <a href="eval/zip_ablation/README.md">复现实验</a> ·
  <a href="https://github.com/crane-27/nlpAgent/tree/main">返回主项目</a>
</p>

CiteTrace 会定位引用论文里的原句，再判断作者是否采用、扩展或明确肯定了目标工作。`ablation` 分支用同一批论文回答三个问题。分阶段执行能多核查多少正文？专用提示能减少多少误判？只看摘要时还能拿到什么证据？

**P02 的主要发现**

- **分阶段执行覆盖了更多引用。** 在两组共同登记的 171 对中，完整组核实了 160 对正文，单对话组核实了 48 对，覆盖率分别为 **93.6% 和 28.1%**。
- **通用提示多报了正向引用。** 在两组都有正文证据的 160 对上，严格复核得到的假阳性率为 **完整组 2.27%、通用组 11.36%**。常见误判是把作者对一组方法的笼统肯定归给其中一篇论文。
- **仅摘要组留下 11 条摘要证据。** 其余 168 对仅有元数据，1 对未登记。系统要求正向判断有正文支持，因此该组的零正向由规则决定，不能据此评价摘要分类能力。

## 实验怎么做

从俞凯、陈露、王瑞三位学者的历史全量调研中，各固定 5 篇代表作。只保留已取得正文且能核对文本哈希的引用，得到 **180 个引用配对**，其中俞凯 70 对、陈露 61 对、王瑞 49 对。按学者分别去重后合计 173 篇引用论文。同一篇论文引用两篇代表作，计两对。

四组均使用 `deepseek-flash`，复用相同的候选论文和工具快照。历史报告和关系标签仅用于事后比较。每组分别为三位学者生成报告，共完成 12 次回放。

| 条件 | 相对完整组的变化 | 观察指标 |
| --- | --- | --- |
| **Full** · 完整组 | 分阶段执行，按批核查正文，每批最多 8 对，使用专用取证提示 | 作为回放基准 |
| **Generic** · 通用提示 | 只替换取证提示，保留正文工具、分批方式和校验规则 | 正向判断能否归到目标工作 |
| **Single** · 单对话 | 选文、检索、核查和写作共用一个对话，由模型分配步骤 | 有多少配对能完成正文核查 |
| **Abstract** · 仅摘要 | 移除正文文件、缓存索引和读取工具，保留摘要与元数据 | 缺少正文时能提交哪些证据 |

**计分规则**　同一配对有多条短引只计一次。只有已验证的正文支持方法采用、方法扩展或明确正面评价，系统才将该对计为正向。仅复用数据、罗列基线或在背景中提及均不够。作者是否独立于目标团队另行统计。

## P02 最终结果

| 条件 | 已登记 / 180 | 核实正文的配对 | 系统标正向的配对 | 正文短引条数 | 模型调用次数 | 累计 Token |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Full | 180 | 166 | 27 | 176 | 451 | 31,889,203 |
| Generic | 180 | 163 | 39 | 207 | 482 | 35,388,449 |
| Single | 171 | 48 | 6 | 51 | 179 | 26,719,877 |
| Abstract | 179 | 0 | 0 | 0 | 112 | 8,621,460 |
| 历史全量（同池） | 180 | 164 | 22 | 177 | 499 | 35,684,456 |

历史行来自三份原始在线调研，配对指标限制在同一候选池内，调用量和 Token 按整个会话统计。四组回放均只运行一次。Single 的单个对话最多 80 步，Full 的各阶段可分别使用对话，覆盖率差异也包含可用步数和上下文分配的影响。实验固定了已有正文的候选，无法衡量在线检索召回率或全文下载成功率。

[按学者拆分与原文案例](eval/zip_ablation/continued2_P02/README.md) · [15 个会话指标](eval/zip_ablation/continued2_P02/metrics.csv) · [180 对逐项预测](eval/zip_ablation/continued2_P02/pairs.csv) · [两两交集](eval/zip_ablation/continued2_P02/paired.json)

## 多出来的正向引用有多少可信？

Full 和 Generic 共同判正 21 对，仅 Full 判正 6 对，仅 Generic 判正 18 对。在这 18 对中，有 8 对把集体评价归给了单篇目标。例如，论文把包括 BERT+RGAT 在内的几种模型合称为表现最好的基线，表格中只出现了 BERT+RGAT 的列名。严格复核要求能把评价具体归到目标方法。

下表只比较两组**均已核实正文的 160 对**。按严格口径，28 对有正向证据，132 对未获支持。假阳性率的分母是这 132 对，即 `FP / (FP + TN)`。

| 条件 | TP | FP | TN | FN | 假阳性率 | 精确率 | 召回率 | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full | 24 | 3 | 129 | 4 | **2.27%** | 88.89% | 85.71% | 87.27% |
| Generic | 23 | 15 | 117 | 5 | **11.36%** | 60.53% | 82.14% | 69.70% |

若问“系统报出的全部正向中有多少未获支持”，分母要换成各组全部正向预测。Full 为 **3/27（11.11%）**，Generic 为 **16/39（41.03%）**。Generic 多出的 1 对在 Full 中没有核实正文，故未进入上表。

> 复核由 AI 在可见两组输出的情况下完成，缺少独立人工盲标。以上为探索性估计，证据不足也可能源于摘录不完整。若将 8 对集体评价全部视为有支持，Full 和 Generic 的假阳性率分别为 2.42% 和 5.65%。

[复核规则](eval/zip_ablation/continued2_P02/positive_audit.md) · [逐对判定理由](eval/zip_ablation/continued2_P02/positive_audit.csv) · [24 对分歧](eval/zip_ablation/continued2_P02/disagreements.csv) · [原始证据](eval/zip_ablation/continued2_P02/evidence.csv)

## 查看报告与复算

1. **浏览报告**　在[报告目录](eval/zip_ablation/continued2_P02/reports/README.md)按学者和条件打开 12 份回放报告、3 份历史报告及其证据。离线浏览时，下载本分支后用浏览器打开 `eval/zip_ablation/continued2_P02/index.html`。
2. **离线复算**　在仓库根目录运行下列命令，直接读取随仓库提供的复核标签。无需模型密钥或原始 ZIP。输出可与[假阳性指标表](eval/zip_ablation/continued2_P02/fpr_metrics.csv)逐行核对。
3. **重新运行 Agent**　按[复现指南](eval/zip_ablation/README.md)准备三份原始 ZIP 和模型配置。该步骤会实际调用模型并计费。

```powershell
conda activate nlp
python -m eval.zip_ablation.recompute_fpr
```

另有两套独立的固定主张评测，分别是 [F5-TTS 的 24 条主张](eval/f5tts_grounding_v1/README.md)和[陈露相关论文的 18 条主张](eval/chenlu_fulltext_v1/README.md)。它们检验给定主张能否从论文中得到支持，得分与 P02 分开报告。
