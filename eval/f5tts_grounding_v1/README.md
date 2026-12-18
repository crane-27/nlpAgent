# 陈谐 F5-TTS 引用核查 Benchmark

本评测沿用陈谐的历史调研样本，目标代表作为 [F5-TTS（ACL 2025）](https://aclanthology.org/2025.acl-long.313/)。12 篇候选是后续引用这篇代表作的论文。逐篇在固定版本 PDF 的参考文献中核对了目标论文条目，并用论文原文构造两条主张，其中一条有原文支持、一条与原文明确冲突。

样本来自公开文献搜索，按可读取全文及引用行为挑选，覆盖方法采用、扩展、实验对照、特定指标下的结果比较和局限讨论。题目为 AI 辅助设计，GT 由固定版本原文复核，尚无第二名组员独立复核。本集是固定样本的引用核查测试，课堂必做案例中的在线检索及知名引用者身份核验仍按各自证据记录。

| 文件 | 用途 |
| --- | --- |
| [cases.jsonl](cases.jsonl) | 12 个论文对、24 条主张、摘要和 PDF 来源 |
| [ground_truth.jsonl](ground_truth.jsonl) | 参考判断、短引、PDF 页码及理由，仅评分时读取 |
| [pdf-lock.jsonl](pdf-lock.jsonl) | 固定 PDF 文件的 SHA-256 |
| [全文访问消融结果](results/ablation/result.md) | 仅摘要与可查全文的对照、逐题评分及证据复核 |
| [通用智能体对照结果](results/generic/comparison.md) | 同模型、同全文检索条件下的对照 |
| [intent_ground_truth.jsonl](intent_ground_truth.jsonl) | 对齐 `citeAgent` 7 类 `Relation` 词表的引用意图标准标注（F01–F12） |
| [run_intent_eval.py](run_intent_eval.py) | 7 类引用意图多标签分类消融（`abstract` / `fulltext` / `generic`）与克制违规诊断 |
| [review_agreement.py](review_agreement.py) | 导出组员盲审表并计算双人独立复核 Cohen's κ 一致性 |

### 实验设置

两组都使用同一模型、相同提示词、相同摘要和相同证据编号输出协议。每条主张独立运行。摘要组只可选择摘要证据编号，全文组还可以通过 citeAgent 的 MCP 文内检索选择正文片段编号。两组跳过在线检索和候选筛选，GT 只在评分时进入。按实际输出分别计正确、错误、弃答、无效及回查结果。

### 复现

在仓库根目录执行。使用项目的 `nlp` 环境，参考[配置模板](../../config.example.json)填写本机 `config.local.json` 中的模型地址、模型名及密钥环境变量名。实验使用 OpenCode Go 的 `deepseek-v4.1-flash`、温度 0.2，限定每次生成 3500 tokens。摘要与 PDF 下载到本地缓存，完整模型输出和轨迹保存在 `runs/`。仓库的结果目录提供逐题计分和复核结论，原文片段可从准备好的固定版本 PDF 回查。

```powershell
$run = 'runs/f5tts_ablation_v1'
.\eval\f5tts_grounding_v1\prepare_inputs.ps1
conda run --no-capture-output -n nlp python -m eval.f5tts_grounding_v1.run_ablation --output $run --parallel 6
conda run -n nlp python -m eval.f5tts_grounding_v1.score_ablation --output $run
```

### 通用工具型智能体对照

通用组与 citeAgent 全文组共用模型、摘要基础文本、固定 PDF、文内检索后端和调用预算。通用组用通用研究助理提示词，自行提供摘录、来源类型和页码。citeAgent 组使用引用核查提示词和证据编号，由程序回填。比较时两个运行都取其全文组，摘要消融单独汇报。

```powershell
$generic = 'runs/f5tts_generic_agent_v1'
conda run --no-capture-output -n nlp python -m eval.f5tts_grounding_v1.run_ablation --output $generic --arm fulltext --evidence-format generic --parallel 6
conda run -n nlp python -m eval.f5tts_grounding_v1.score_ablation --output $generic
```
