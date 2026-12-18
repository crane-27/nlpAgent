# P02 学者报告与证据

[实验概览](../../../../README.md) · [配对结果](../README.md) · [假阳性复核](../positive_audit.md) · [复现指南](../../README.md)

在 GitHub 上点选报告名称可直接阅读原文。每行的计数来自[会话指标表](../metrics.csv)，单位是代表作与引用论文组成的配对。正向数保留系统原判，复核意见单列在[逐对判定表](../positive_audit.csv)中。

## 俞凯

| 报告 | 已登记 | 核实正文 | 判为正向 | 材料 |
| --- | ---: | ---: | ---: | --- |
| [完整回放 · full](yukai/full/report.md) | 70 | 65 | 13 | [证据](yukai/full/evidence.csv) · [请求](yukai/full/request.json) · [全部文件](yukai/full/) |
| [通用提示 · generic](yukai/generic/report.md) | 70 | 61 | 22 | [证据](yukai/generic/evidence.csv) · [请求](yukai/generic/request.json) · [全部文件](yukai/generic/) |
| [单对话 · single](yukai/single/report.md) | 70 | 21 | 4 | [证据](yukai/single/evidence.csv) · [请求](yukai/single/request.json) · [全部文件](yukai/single/) |
| [仅摘要 · abstract](yukai/abstract/report.md) | 69 | 0 | 0 | [证据](yukai/abstract/evidence.csv) · [请求](yukai/abstract/request.json) · [全部文件](yukai/abstract/) |
| [历史全量 · old](yukai/old/report.md) | 70 | 66 | 12 | [证据](yukai/old/evidence.csv) · [请求](yukai/old/request.json) · [全部文件](yukai/old/) |

## 陈露

| 报告 | 已登记 | 核实正文 | 判为正向 | 材料 |
| --- | ---: | ---: | ---: | --- |
| [完整回放 · full](chenlu/full/report.md) | 61 | 58 | 5 | [证据](chenlu/full/evidence.csv) · [请求](chenlu/full/request.json) · [全部文件](chenlu/full/) |
| [通用提示 · generic](chenlu/generic/report.md) | 61 | 59 | 8 | [证据](chenlu/generic/evidence.csv) · [请求](chenlu/generic/request.json) · [全部文件](chenlu/generic/) |
| [单对话 · single](chenlu/single/report.md) | 61 | 8 | 0 | [证据](chenlu/single/evidence.csv) · [请求](chenlu/single/request.json) · [全部文件](chenlu/single/) |
| [仅摘要 · abstract](chenlu/abstract/report.md) | 61 | 0 | 0 | [证据](chenlu/abstract/evidence.csv) · [请求](chenlu/abstract/request.json) · [全部文件](chenlu/abstract/) |
| [历史全量 · old](chenlu/old/report.md) | 61 | 56 | 4 | [证据](chenlu/old/evidence.csv) · [请求](chenlu/old/request.json) · [全部文件](chenlu/old/) |

## 王瑞

| 报告 | 已登记 | 核实正文 | 判为正向 | 材料 |
| --- | ---: | ---: | ---: | --- |
| [完整回放 · full](wangrui/full/report.md) | 49 | 43 | 9 | [证据](wangrui/full/evidence.csv) · [请求](wangrui/full/request.json) · [全部文件](wangrui/full/) |
| [通用提示 · generic](wangrui/generic/report.md) | 49 | 43 | 9 | [证据](wangrui/generic/evidence.csv) · [请求](wangrui/generic/request.json) · [全部文件](wangrui/generic/) |
| [单对话 · single](wangrui/single/report.md) | 40 | 19 | 2 | [证据](wangrui/single/evidence.csv) · [请求](wangrui/single/request.json) · [全部文件](wangrui/single/) |
| [仅摘要 · abstract](wangrui/abstract/report.md) | 49 | 0 | 0 | [证据](wangrui/abstract/evidence.csv) · [请求](wangrui/abstract/request.json) · [全部文件](wangrui/abstract/) |
| [历史全量 · old](wangrui/old/report.md) | 49 | 42 | 6 | [证据](wangrui/old/evidence.csv) · [请求](wangrui/old/request.json) · [全部文件](wangrui/old/) |

## 如何回查一条证据

以[俞凯完整组](yukai/full/report.md)为例，在[证据表](yukai/full/evidence.csv)中搜索 `E0007` 和 `E0008`。这两条短引来自同一篇引用论文，指向同一篇代表作，合计为一个配对。证据编号只在各自会话内有效。

- 每个目录都保留 `report.md`、`report.html`、`request.json` 和 CSV、JSON 两种证据文件。
- 12 个回放目录另有 `archive-check.json`。历史全量及三个分阶段条件还保留 `citations.json` 与 `ecosystem.json`。单对话没有这两份阶段快照。
- 下载整个分支后，在浏览器中打开上一级的 `index.html` 即可离线浏览。网页报告使用相对路径，请保留目录结构。

[SHA-256 清单](SHA256SUMS.txt)收录 111 个原始文件，路径均相对于本目录。报告和数据与[归档版本](https://github.com/crane-27/nlpAgent/blob/a79517b0152f89e581ad4f56d7bf5a02860d42ee/P02_ablation_and_FPR.zip)逐字节一致。汇总表位于上一级，复现实验直接使用本分支代码。
