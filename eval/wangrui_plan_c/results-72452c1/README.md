# 王瑞 Plan C 消融复跑

运行基线是 [`old` 分支的 OpenAlex 补丁提交](https://github.com/crane-27/nlpAgent/commit/5e75fd5)，其父提交为 `72452c1`。实验从 [`9f6d02c`](https://github.com/crane-27/nlpAgent/commit/9f6d02c) 移植了四个 `src/core` 文件的改动与 `request.json`、`run.py`、`summarize.py`。四组均通过 `python -m src run` 独立运行，使用相同的王瑞身份输入、Plan C、代表作上限 2 和 DeepSeek-V4.1-Flash。仅摘要组将全文和下载额度设为零。四组的 HTML 报告和过程日志均通过校验。

| 条件 | 全文短引回查 | 系统报告的正向文献数 | 人工复核确认 | 累计 Token（百万） |
| --- | ---: | ---: | ---: | ---: |
| 完整系统 | 4/4 | 0 | 0 | 1.565 |
| 仅摘要与元数据 | — | 0 | 0 | 0.297 |
| 通用证据提示 | 7/7 | 1 | 1 | 0.725 |
| 极简 Harness | 5/5 | 0 | 0 | 2.588 |

短引以证据条数计，正向文献按代表作与后续引用论文的配对去重。人工复核范围为系统报告的正向记录。同一篇引用论文可产生多条不同证据。

## 同篇论文对照

完整系统与通用组选中相同的 R-GAT 和 SG-Net，也成功取得了相同的四篇引用论文全文。通用组在 DualGCN 的结果讨论第 7 页找到一条明确的分组比较。作者将 R-GAT 与其他句法方法并列，指出这组方法优于文中比较的注意力方法（E0006），并接着讨论这组方法的局限（E0007）。人工复核确认这是限定于该比较的正面评价。完整系统在同一篇论文中记录了两处背景讨论。 [DualGCN 原文](https://aclanthology.org/2021.acl-long.494.pdf)

这一轮没有重现上一轮 WIND 的误判，通用组在这次核查中多找到了一个有原文支持的正向案例。两轮是独立的端到端运行，个别案例不足以推断两种提示的整体准确率。

## 运行记录

- 完整系统第一次停在身份核验。随后用相同输入从 CLI 整轮重试，系统自动完成身份核验。结果取完成会话，首次暂停的日志单独保留。
- 完整系统与通用组的真实调用日志均记录了带 `search` 参数且成功返回的 OpenAlex 后续引文查询。
- 四组均选到 R-GAT。仅摘要组的第二篇与其余三组不同。

[指标 JSON](metrics.json) · [完整系统](full/report.md) · [仅摘要](abstract/report.md) · [通用证据提示](generic/report.md) · [极简 Harness](single/report.md)

[完整系统证据](full/evidence.csv) · [通用组证据](generic/evidence.csv) · [核查调用摘要](process.json)
