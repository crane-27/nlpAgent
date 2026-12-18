# CiteTrace 中文文档

[项目首页](../README.md) · [演示视频](../demo/citetrace_yukai_demo.mp4) · [课程任务说明](homework.md)

| 阅读目的 | 文档 | 代码入口 |
|---|---|---|
| 第一次运行、配置模型、查看会话状态 | [运行与配置](setup.md) | [命令行](../src/__main__.py) · [配置加载](../src/config.py) |
| 追踪一篇代表作如何形成引用证据 | [基础实现](core.md) | [编排器](../src/core/orchestrator.py) · [九阶段处理](../src/core/phases.py) |
| 理解身份核验、独立性、二次审稿、开源生态和交互界面 | [拓展实现](extensions.md) | [检索服务](../src/mcp_tools/search/) · [Web](../src/web/) |
| 查找具体工具、输入约束和错误 | [MCP 工具契约](mcp-contracts.md) | [工具注册](../src/mcp_tools/registry.py) · [参数模型](../src/mcp_tools/schemas.py) |
| 查三位学者的逐篇统计和计算口径 | [最终结果与评测](evaluation.md) | [记分卡](../src/eval_metrics.py) · [轨迹校验](../src/verify.py) |
| 重跑实验或对比不同评测 | [评测说明](../eval/README.md) | [端到端](../eval/sjtu_e2e_v2/) · [固定样本](../eval/f5tts_grounding_v1/) |

## 架构图与工作流

| 图 | 查看 | 矢量源文件 |
|---|---|---|
| 控制编排、规则与智能体、工具和产物 | [架构图 PNG](figures/fig1_citetrace_architecture.png) | [SVG](figures/fig1_citetrace_architecture.svg) |
| 九个阶段与证据核查循环 | [工作流 PNG](figures/fig2_citetrace_workflow.png) | [SVG](figures/fig2_citetrace_workflow.svg) |

浏览文档直接使用 PNG。调整图形时修改 SVG，再用[图形导出脚本](figures/render_figures.mjs)生成展示版本。该脚本依赖演示目录中的 Playwright 和本机浏览器，运行主程序无需生成图片。

## 设计变更

- **检索与证据分离**　候选的论文指标决定优先阅读顺序。进入实质性正向统计还需正文短引与关系标签，详见[证据规则](core.md#evidence)。
- **全文成功数与尝试数分离**　[双额度改动](https://github.com/crane-27/nlpAgent/commit/9456c1d)让缓存命中和下载失败分别计数，减少下载失败对后续候选的影响。
- **引文优先级与公开快照**　[三学者实验](https://github.com/crane-27/nlpAgent/commit/72452c1)引入高价值引用挖掘和综述降权，保留了逐条证据与记分卡。
- **OpenAlex 检索范围**　[当前实现](https://github.com/crane-27/nlpAgent/commit/5e75fd5)保留被引查询的年份与关联约束，取消标题、摘要关键词过滤。

## 背景资料

[初版系统设计](history_docs/initialPlan.md)和[学术接口调研](history_docs/refs-and-academic-apis.md)保留了早期的技术选型依据。阶段交接、迭代清单和旧版王瑞样例可在[整理前的文档快照](https://github.com/crane-27/nlpAgent/tree/5e75fd55435939b51a02d90a03091f99fbed43bd/docs)查阅。当前行为以主分支源码、请求模型和上述模块说明为准。
