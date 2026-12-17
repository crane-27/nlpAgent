# 陈露引用调研的阶段编排消融

## 自然查询的端到端对照

两组收到的目标输入都是「交大计算机 陈露」。请求模板只提供年份、篇数和预算。校方名录、DBLP 与 OpenAlex 的查询均在运行中执行。分阶段组由编排器调用名录解析，极简组在单段工具对话中调用同一名录解析器对应的 `resolve_faculty`，同时可以调用全部其他 MCP 工具。两组自行筛选最多 2 篇代表作，每篇最多返回 4 篇后续引文，整次运行最多查 3 篇全文。

```powershell
conda run --no-capture-output -n nlp python -m src run --query "交大计算机 陈露" --request eval/harness_chenlu_query_scope.json --identity-mode directory --harness staged
conda run --no-capture-output -n nlp python -m src run --query "交大计算机 陈露" --request eval/harness_chenlu_query_scope.json --identity-mode directory --harness single
```

对照时从 `resolution.json` 核对目标学者，从 `citations.json` 或极简组的工具日志核对代表作与候选，从 `evidence.json` 和 `report.md` 核对全文证据与交付情况。模型调用、工具调用和 token 以同一会话的事件日志为准。

这次两组都自动定位到上海交大的陈露，选中 *AgentGraph* 和 *Structured Dialogue Policy with Graph Neural Networks*，并完成报告及日志校验。原流程使用 16 次模型调用、509,398 token、37 次 MCP 调用，用时约 347 秒。极简组使用 25 次模型调用、1,120,605 token、33 次 MCP 调用，用时约 415 秒。两组都覆盖 3 篇全文和 5 对去重后的被引论文与引用论文组合。极简组首次调用名录工具失败，随后重试成功。原流程的预取额度为 3 篇，其中 1 篇失败，证据阶段又成功获取另一篇，因此全流程实际尝试了 4 个不同的论文 ID。极简组共尝试 3 个。证据账本的全文记录均归为背景性引用，报告结构通过校验，两组均存在章节措辞相关的校验警告。

[原流程报告](../eval/harness_chenlu_results/staged/report.md) · [极简组报告](../eval/harness_chenlu_results/single/report.md) · [对照指标](../eval/harness_chenlu_results/metrics.json)

发布的指标是原实验实际运行的快照，两组当时使用 deepseek-v4.1-flash。移植到 ablation 分支时保留该分支已有的作者头衔与开源生态工具，极简组在该分支会开放 18 个工具。重新运行将生成新的会话和指标。
