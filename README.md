<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/figures/citetrace-yinbao-dark.svg">
    <img src="docs/figures/citetrace-yinbao-light.svg" alt="CiteTrace，吉祥物引宝站在末尾的 e 上" width="384">
  </picture>
  <h2 align="center">面向真实学术影响力的学者引用调研智能体</h2>
  <p>从一位学者出发，找到使用、扩展和评价其工作的后续论文，回到原文核对每一条判断。</p>
  <p>
    <a href="#demo">演示视频</a> ·
    <a href="#design">系统架构</a> ·
    <a href="#results">实验结果</a> ·
    <a href="#start">快速开始</a> ·
    <a href="docs/README.md">中文文档</a>
  </p>
</div>

## 🔍 一篇论文被引用之后，发生了什么？

后续论文提到了 F5-TTS。它是把 F5-TTS 放进对比表，复用它的测试集，还是把它的架构用进了自己的语音合成系统？

CiteTrace 从学者姓名或 ORCID 开始，沿着代表作的**后续引用**查找答案。它检索引用论文的正文，记录原句、页码和来源版本，再把证据编号写进调研报告。读者可以从一条结论直接查回原文。

例如，[俞凯的调研报告](eval/sjtu_e2e_v2/results/yukai/report.md)中，Fanar 论文第 8 页说明了语音合成系统采用的架构。`E0008` 和 `E0009` 分别记录架构与训练方法，统计时合并为 **1 篇**正向引用论文。[查看原始证据表](eval/sjtu_e2e_v2/results/yukai/evidence.csv)

<a id="demo"></a>

## 🎬 演示视频

[![点击观看 CiteTrace 演示，画面为俞凯调研中的方法采用证据表](demo/preview.jpg)](demo/citetrace_yukai_demo.mp4)

<p align="center">
  <a href="https://github.com/crane-27/nlpAgent/raw/refs/heads/main/demo/citetrace_yukai_demo.mp4"><b>▶ 观看或下载演示视频</b></a>　·　约 68 秒　·　1080p　·　<a href="demo/citetrace_yukai_demo.mp4">仓库内 MP4</a>
</p>

视频以俞凯为例，在本地界面中回放已保存的调研事件，展示同名消歧、任务进度、引用图谱与证据回查。视频时长不代表实际检索耗时。

<a id="design"></a>

## 🧠 系统架构

![CiteTrace 系统架构，状态机协调规则与智能体，经 MCP 工具访问数据、记录证据并生成报告](docs/figures/fig1_citetrace_architecture.png)

| 模块 | 解决的问题 | 实现说明 |
|---|---|---|
| 学者与代表作 | 如何区分同名作者，限定署名角色和发表时间？ | [身份消歧与筛选](docs/core.md#selection) |
| 引用与全文 | 在有限预算下优先读哪些论文，下载失败后怎么办？ | [候选排序与全文获取](docs/core.md#retrieval) |
| 证据与报告 | 怎样区分方法采用、数据复用和背景提及？ | [证据判定与回查](docs/core.md#evidence) |
| 拓展分析 | 引用是否独立，相关代码和模型是否被社区采用？ | [作者核验与开源生态](docs/extensions.md) |
| 交互与复查 | 如何对照多份报告、追问选中文段或导出证据？ | [Web 工作区](docs/extensions.md#web) |

状态机管理阶段、工具权限和预算。规则负责去重、排序与校验，智能体根据检索结果决定是否扩读上下文、补查作者或修订报告。两者通过 [17 个 MCP 工具](docs/mcp-contracts.md)共享会话数据。

![九阶段工作流及证据核查循环](docs/figures/fig2_citetrace_workflow.png)

图中包含可选路径。当前默认使用 OpenAlex，定向检索的关键词不会作为 OpenAlex 被引列表的标题与摘要过滤条件。独立性审计、开源生态和二次审稿可分别开启。

<a id="results"></a>

## 📊 三位学者的实测结果

2026 年 12 月 16 日，使用 `deepseek-flash` 和 OpenAlex 完成三次调研。每人选取 2015–2026 年间的 5 篇代表作，纳入所有署名角色，引用论文不限发表年份。下表来自三份最终归档，点击学者姓名可阅读报告。

| 学者 | 代表作 | 扫描记录 | 取回记录 | 取得全文 | 有已核实正文短引 | 系统判为正向 | 证据表 |
|---|---:|---:|---:|---:|---:|---:|---|
| [俞凯](eval/sjtu_e2e_v2/results/yukai/report.md) | 5 | 900 | 150 | 70 | 66 | 12 | [CSV](eval/sjtu_e2e_v2/results/yukai/evidence.csv) |
| [陈露](eval/sjtu_e2e_v2/results/chenlu/report.md) | 5 | 299 | 137 | 54 | 49 | 4 | [CSV](eval/sjtu_e2e_v2/results/chenlu/evidence.csv) |
| [王瑞](eval/sjtu_e2e_v2/results/wangrui/report.md) | 5 | 564 | 150 | 49 | 42 | 6 | [CSV](eval/sjtu_e2e_v2/results/wangrui/evidence.csv) |
| **合计** | **15** | **1,763** | **437** | **173** | **157** | **22** | [汇总](eval/sjtu_e2e_v2/results/summary.json) |

- **如何读表**　扫描和取回按检索记录计。后三列按每位学者内部的引用论文去重后相加。173 篇已取得全文的论文中，157 篇定位到了已核实的正文短引，占 **90.8%**。
- **正向如何定义**　正文证据通过校验，且系统判定存在方法采用、扩展或明确正面评价。单纯数据复用、背景提及不计入。原文可回查仍可能存在语义误判，22 篇是系统输出，不能直接当作人工确认的独立背书。

[逐篇结果与统计口径](docs/evaluation.md) · [固定样本评测](eval/f5tts_grounding_v1/README.md) · [消融实验与假阳性复核](https://github.com/crane-27/nlpAgent/tree/ablation/eval/zip_ablation/continued2_P02)

<a id="start"></a>

## 🚀 快速开始

只想看结果，可以直接打开上表中的报告与证据。运行新调研需要支持工具调用的 OpenAI 兼容模型服务，并会产生模型调用费用。

### 1. 启动本地界面

在项目根目录使用已配置项目依赖的 `nlp` 环境。[环境与配置说明](docs/setup.md)列出了依赖、配置项和命令行用法。

```powershell
conda activate nlp
python -m src web
```

打开 [http://127.0.0.1:8000](http://127.0.0.1:8000)，进入「设置 → 模型配置」，填写接口地址、模型名称和密钥。在「数据源与密钥」中配置 OpenAlex。默认配置无需 Semantic Scholar。

### 2. 发起一次小规模调研

> 调研上海交通大学俞凯老师（ORCID 0000-0002-7102-9826）在 2015–2026 年间的 1 篇代表作，关注后续论文如何使用或扩展其方法。

启动前检查代表作数量、全文额度和时间范围。遇到同名候选时，确认机构和 ORCID 后再继续。若使用命令行，先按[命令行配置说明](docs/setup.md)设置模型和环境变量。下面的[独立样例](request.example.json)调研陈谐的 1 篇代表作。

```powershell
python -m src run --request request.example.json
```

### 3. 回查证据

完成后打开 `runs/<会话编号>/report.html`，点击报告里的 `[E0001]` 等编号查看原文与出处。需要逐条分析时使用 `evidence.csv`，需要检查轨迹与预算时使用 [verify 和 evaluate](docs/setup.md#verify)。

## 📚 项目导航

[基础实现](docs/core.md) · [拓展实现](docs/extensions.md) · [工具契约](docs/mcp-contracts.md) · [评测目录](eval/README.md) · [演示素材](demo/) · [测试](test/)
