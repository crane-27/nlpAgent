# 只使用 ZIP 包内全文的三学者消融

沿用正式 CLI、Plan C 和每组最多两篇代表作的范围。身份、代表作候选与后续引用关系来自每个 ZIP 的原始记录。引用候选必须有该 ZIP 中可验证的全文，核查时只读取包内正文。仅摘要组关闭正文读取。历史证据表、报告与引用性质标签未进入新一轮提示。

| 学者 | 条件 | 全文短引回查 | 系统登记正向文献数 | 累计 Token（百万） | 状态与报告 |
| --- | --- | ---: | ---: | ---: | --- |
| 陈露 | 完整系统 | 4/4 | 0 | 0.540 | [完成](chenlu/full/report.md) |
| 陈露 | 仅摘要 | — | 0 | 0.283 | [完成](chenlu/abstract/report.md) |
| 陈露 | 通用提示 | 5/5 | 0 | 0.458 | [完成](chenlu/generic/report.md) |
| 陈露 | 极简 Harness | 5/5 | 0 | 0.433 | [完成](chenlu/single/report.md) |
| 王瑞 | 完整系统 | 4/4 | 1 | 1.127 | [完成](wangrui/full/report.md) |
| 王瑞 | 仅摘要 | — | 0 | 0.184 | [完成](wangrui/abstract/report.md) |
| 王瑞 | 通用提示 | 5/5 | 2 | 0.943 | [完成](wangrui/generic/report.md) |
| 王瑞 | 极简 Harness | 4/4 | 0 | 2.073 | [完成](wangrui/single/report.md) |
| 俞凯 | 完整系统 | 4/4 | 0 | 0.481 | [完成](yukai/full/report.md) |
| 俞凯 | 仅摘要 | — | 0 | 0.239 | [完成](yukai/abstract/report.md) |
| 俞凯 | 通用提示 | 4/4 | 1 | 0.410 | [完成](yukai/generic/report.md) |
| 俞凯 | 极简 Harness | 9/9 | 1 | 3.057 | [Token 达上限](yukai/single/report.md) |

俞凯极简组在达到原定 Token 上限前已写入通过规则校验的 Markdown 报告，上表采用停止时的原始证据。会话未执行完最后的导出步骤。王瑞和俞凯的通用组曾在报告阶段连接失败，表中使用相同包内候选池下重试成功的会话。

正向文献数是系统标签经过文献配对去重后的计数。王瑞完整组与通用组都登记了后续论文在实验中实际运行 R-GAT 并更换其依存树输入的证据。各组从相同包内目录独立选择具体代表作及引用候选，本批结果未计算引用意图分类准确率。

[指标 JSON](metrics.json)
