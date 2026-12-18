# 最终结果与评测口径

[文档目录](README.md) · [三位学者的结果](../eval/sjtu_e2e_v2/results/summary.json) · [评测入口](../eval/README.md)

## 这组实验回答什么问题

在固定年份、署名范围和预算下，系统能从三位学者的代表作出发，找到多少可核实的后续引用？下文统计 2026 年 12 月 16 日三个最终会话的实际产物。三者均为 `COMPLETED`，运行模式为 `openalex_only`，模型为 `deepseek-flash`。每份归档的 Markdown 报告与证据 CSV 均已和仓库内快照核对。

| 学者 | 输入 | 会话 | 报告 | 证据 | 记分卡 |
|---|---|---|---|---|---|
| 俞凯 | [请求](../eval/sjtu_e2e_v2/yukai_request.json) | `ses_yukai5whv` | [报告](../eval/sjtu_e2e_v2/results/yukai/report.md) | [CSV](../eval/sjtu_e2e_v2/results/yukai/evidence.csv) | [指标](../eval/sjtu_e2e_v2/results/yukai/scorecard.md) |
| 陈露 | [请求](../eval/sjtu_e2e_v2/chenlu_request.json) | `ses_chenlu5whv` | [报告](../eval/sjtu_e2e_v2/results/chenlu/report.md) | [CSV](../eval/sjtu_e2e_v2/results/chenlu/evidence.csv) | [指标](../eval/sjtu_e2e_v2/results/chenlu/scorecard.md) |
| 王瑞 | [请求](../eval/sjtu_e2e_v2/wangrui_request.json) | `ses_wangrui5whv` | [报告](../eval/sjtu_e2e_v2/results/wangrui/report.md) | [CSV](../eval/sjtu_e2e_v2/results/wangrui/evidence.csv) | [指标](../eval/sjtu_e2e_v2/results/wangrui/scorecard.md) |

三人都选取 2015–2026 年的 5 篇代表作，纳入所有署名角色，不限制后续引用年份。每作最多取回 30 条、优先核查 20 条，首轮全文目标为 15 篇。每个会话最多取得 100 篇不同论文的全文，最多新增尝试 120 次，并发 5，超时 120 秒。允许缓存及候补，开启独立性审计和生态分析，关闭二次审稿。

## 从检索记录到正向论文

| 学者 | 扫描记录 | 取回记录 | 入选配对 | 取得全文的论文 | 有核实短引的论文 | 判为正向的论文 |
|---|---:|---:|---:|---:|---:|---:|
| 俞凯 | 900 | 150 | 100 | 70 | 66 | 12 |
| 陈露 | 299 | 137 | 97 | 54 | 49 | 4 |
| 王瑞 | 564 | 150 | 100 | 49 | 42 | 6 |
| 合计 | 1,763 | 437 | 297 | 173 | 157 | 22 |

“配对”按代表作 ID 和引用论文 ID 共同确定。“论文”按引用论文 ID 在每位学者的会话内去重，合计为三位学者分别去重后相加。扫描记录可包含重复结果。正向要求同一条证据满足全文核实和[关系规则](core.md#evidence)，多条符合条件的证据仅计一篇论文。

| 学者 | 全文缓存命中 | 新增获取成功 | 新增尝试失败 | 证据总条数 | 正文已验证条数 | 待复核条数 |
|---|---:|---:|---:|---:|---:|---:|
| 俞凯 | 27 | 43 | 21 | 78 | 70 | 8 |
| 陈露 | 13 | 41 | 32 | 65 | 58 | 7 |
| 王瑞 | 35 | 14 | 50 | 56 | 49 | 7 |
| 合计 | 75 | 98 | 103 | 199 | 177 | 22 |

- 75 篇缓存命中加 98 篇新增成功，共取得 173 篇全文。157 篇有已核实正文短引，比例为 157 / 173 ≈ 90.8%。该比例衡量取得全文后的定位覆盖，不能当作下载成功率或关系分类准确率。
- 177 条已核实短引可覆盖同一篇论文的多个片段。另有 22 条元数据待复核记录，与 22 篇正向论文的数值恰好相同，两者单位和含义不同。

## 逐篇核查

下表每行对应一篇代表作。后三列在各代表作内部计数，同一篇后续论文可能出现在不同代表作下。逐行相加得到有全文的引用配对 180 对、已核实正文的配对 164 对。跨作品去重后对应上表的 173 篇和 157 篇。

| 学者 | 代表作简称 | 取得全文 | 正文已核实 | 系统标正向 |
|---|---|---:|---:|---:|
| 俞凯 | F5-TTS | 15 | 15 | 1 |
| 俞凯 | Very Deep CNN | 13 | 11 | 2 |
| 俞凯 | Margin Matters | 15 | 15 | 9 |
| 俞凯 | Schema-Guided Multi-Domain Dialogue State Tracking | 12 | 12 | 0 |
| 俞凯 | Speech Large Language Models 综述 | 15 | 13 | 0 |
| 陈露 | WebSRC | 9 | 7 | 1 |
| 陈露 | ShadowGNN | 15 | 14 | 1 |
| 陈露 | AgentGraph | 12 | 12 | 0 |
| 陈露 | Structured Dialogue Policy | 15 | 14 | 2 |
| 陈露 | HG2AST | 10 | 9 | 0 |
| 王瑞 | RGAT | 13 | 13 | 4 |
| 王瑞 | Exploring Human-Like Translation Strategy | 9 | 9 | 0 |
| 王瑞 | SG-Net | 13 | 11 | 2 |
| 王瑞 | RAFT | 5 | 2 | 0 |
| 王瑞 | WikiDiverse | 9 | 7 | 0 |

## 如何解释这些结果

王瑞会话的 `E0001` 定位到 JointLK 论文第 4 页，作者明确交代图神经网络建立在 RGAT 上，可支持方法采用。陈露会话的 `E0001` 则展示了判定风险。ScreenAI 在 WebSRC 上报告自己的新成绩，系统将其标为正面评价，但该句单独只能证实使用了基准。本表保留实际运行标签，便于复核。

全文可得性、检索排序、重试和版本差异都会改变样本。三次会话含工具失败记录，特别是陈露和王瑞各有 4、5 次被引查询失败。完成态不保证所有检索都成功。正向数为当前检查范围中的系统结果，没有按全网被引总量外推，也未经全量人工盲标。

## 原始归档指纹

本地 `tmp/` 下的原始包不随仓库分发。持有原件时可用 `Get-FileHash -Algorithm SHA256 -LiteralPath tmp/yukai.zip` 核对，另两份替换文件名即可。

| 文件 | SHA-256 |
|---|---|
| `yukai.zip` | `ca76f3e4e6fc16f106871c270946ef92b58a5136f184635d3959eda558a3a1c0` |
| `chenlu.zip` | `c22aa653ec6bb430826e400d463c07e757ba53981565bfa60ea3a9a660864837` |
| `wangrui.zip` | `d271dca93f8ad95a237a52a42102f3a2ddded2bcb794c75991ec582df1662598` |
