# 陈露引用核查全文访问消融

候选来自陈露的两轮真实调研记录。按可获得固定版本 PDF 且引用语境可定位的条件选出 9 个被引论文与引用论文配对，涉及 WebSRC、AgentGraph 和 Structured Dialogue Policy with Graph Neural Networks。依据固定版 PDF 的正文、表格和参考文献编写 18 条主张，每个配对包含一条原文支持的主张和一条与原文冲突的主张。评分依据与模型输入分开存放，尚无第二名组员独立复核。

沿用 F5-TTS 实验的执行和评分脚本。两组使用 `deepseek-v4.1-flash`、温度 0.2、单次输出上限 3500 tokens、相同提示词与摘要、相同证据编号协议。全文组额外开放针对当前论文的 MCP 文内搜索。两组均以固定论文对和主张为起点。

| 指标 | 仅摘要 | 摘要和全文 |
| --- | ---: | ---: |
| 判断正确 | 0/18 | 18/18 |
| 证据不足并弃答 | 18/18 | 0/18 |
| 错误判断 | 0/18 | 0/18 |
| 每组两道题均判对 | 0/9 | 9/9 |
| 提交摘录 | 0 | 18 |
| 摘录在声明页可回查 | 无摘录，比例不适用 | 18/18 |
| 模型调用 | 18 | 36 |
| 文内搜索调用 | 0 | 33 |
| 总 token | 17,212 | 97,961 |

复核 18 条返回摘录后，有 14 条可以单独说明判断，另 4 条涉及 LGESQL 和 Schema-Guided DST 的作者年份标记，需要结合参考文献核对该标记对应目标论文。相应参考文献片段已附在参考答案中。这里的自动指标是主张判断正确率与摘录页码回查。选题偏重评测划分、模型版本、引文归类等正文细节，因此不能将本次差距推广到所有论文和题型。

[样本与冻结摘要](cases.jsonl) · [原文核验依据](ground_truth.jsonl) · [PDF 校验和](pdf-lock.jsonl) · [自动汇总](results/metrics.json) · [逐题评分](results/scores.csv) · [运行设置](results/settings.json)

## 复现

`prepare_inputs` 优先使用本地按哈希索引的 PDF 缓存，缺失时尝试原公开链接并核对哈希。链接提供了不同版本时，需补齐哈希相同的 PDF 后再运行。

```powershell
$run = 'runs/chenlu-fulltext-ablation-v1'
conda run --no-capture-output -n nlp python -m eval.chenlu_fulltext_v1.prepare_inputs
conda run --no-capture-output -n nlp python -m eval.f5tts_grounding_v1.run_ablation --benchmark eval/chenlu_fulltext_v1 --data cache/chenlu_fulltext_v1 --output $run --parallel 6
conda run --no-capture-output -n nlp python -m eval.f5tts_grounding_v1.score_ablation --benchmark eval/chenlu_fulltext_v1 --data cache/chenlu_fulltext_v1 --output $run
```
