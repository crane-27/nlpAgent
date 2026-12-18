# 包内全文消融复现

本分支以 `5e75fd5`（`old`）为代码基线。[P02 最终报告与 24 对正向分歧核查](continued2_P02/README.md)使用三位学者的原始 ZIP 和四个新条件，12 个会话均已完成。另保留[第一次中断记录](paired_P02/README.md)和[第二次中断记录](continued_P02/README.md)。旧的 [Plan C 小样本结果](results/README.md) 采用不同选文和额度，不应直接合并。

## 配对实验

在项目根目录使用 `nlp` 环境、原始三个 ZIP 及配置好的 `config.local.json`。本轮使用 `deepseek-flash`。准备和统计均为离线操作。批量实验会实际调用模型并计费，默认最多同时运行三个会话。每次新实验选用新的输入目录和标签。

```powershell
conda activate nlp
python -m eval.zip_ablation.prepare --zip-dir . --output runs/paired-new
python -m eval.zip_ablation.batch runs/paired-new --tag P03 --jobs 3
python -m eval.zip_ablation.compare runs/paired-new eval/zip_ablation/paired_P03 --tag P03
```

准备程序检查 ZIP 哈希，提取原始缓存及工具快照。旧轨迹放在各学者目录的 `old/`，仅供离线统计。以 15 篇代表作和已获取正文的 180 个引用配对构建回放池。摘要组没有正文读取权限。比较程序对调用轨迹、实际来源和配对范围做检查，同时保留失败状态与缺测。只有状态完成、报告通过、证据和轨迹校验通过的组才算完整成功。正向指标只含已验证全文的采用、扩展及明确评价。

## 本机 P02 最后一次续跑与最终汇总

第一条命令已经执行完毕，会调用模型并计费。复核现有结果只需使用第二条离线汇总命令，优先读取新目录中俞凯的两个会话，其余沿用已完成的 10 个会话。汇总生成 metrics.csv、pairs.csv、evidence.csv 和 paired.json。分歧复核表与报告为另行整理的分析。

```powershell
python -m eval.zip_ablation.batch runs/paired01 --tag P02 --source-runs runs/continued-P02 --resume-to runs/continued2-P02 --scholars yukai --conditions full generic --jobs 2
python -m eval.zip_ablation.compare runs/paired01 eval/zip_ablation/continued2_P02 --tag P02 --runs runs/continued-P02 --resumed runs/continued2-P02
```

## 第一次续跑的命令记录

恢复依赖本机原始 `runs/ses_*P02*` 会话、`runs/wangrui_plan_c/` 中的独立缓存和 `runs/paired01/` 输入。第一条命令仅离线检查一个会话。第二条命令会复制原会话、恢复已完成批次以及中断时的单对话，继续计入已有日志与预算，并实际请求模型。第三条命令在独立目录汇总结果。续跑前需确保同一模型可用并有足够额度。输出目录中不可已有同名会话。

```powershell
python -m eval.zip_ablation.resume runs/paired01/chenlu ses_chenluP02full
python -m eval.zip_ablation.batch runs/paired01 --tag P02 --resume-to runs/continued-P02 --jobs 2
python -m eval.zip_ablation.compare runs/paired01 eval/zip_ablation/continued_P02 --tag P02 --runs runs/continued-P02
```

可在 batch 指定 `--scholars chenlu` 或 `--conditions abstract` 先续跑一部分。仅当已提交的输入、工具和模型与检查点一致时才恢复已有对话。会话自身的步数、上下文和 Token 预算仍然有效。

## 旧版两篇代表作实验

### 所需输入

准备课程组提供的 `chenlu.zip`、`wangrui.zip` 和 `yukai.zip`。原始 ZIP 随课程数据分发，仓库保留 [SHA-256 校验值](zip-sha256.json)。从仓库根目录运行，使用 `nlp` Conda 环境和项目依赖。配置正常的 `config.local.json`，选择 `deepseek-v4.1-flash` 并通过对应环境变量提供模型凭据。实验模型调用仍需连接模型服务，头衔等补充工具也可能查询其常规来源。

```powershell
conda activate nlp
python -m eval.zip_ablation.prepare --legacy --zip-dir path/to/bundles --output runs/zip-inputs
```

准备脚本将缓存解到隔离目录，以 ZIP 内的学者与代表作记录构建发现索引。只有原引用记录中同时存在可校验全文的论文才能成为候选。旧的证据标签和报告不会进入运行输入。每组独立选择最多两篇代表作，保留 Plan C。三组允许读取正文的条件都只能使用各自 ZIP 缓存中的源文本。仅摘要组的正文调用额度是零。

### 运行并核对

以下命令按学者和条件串行执行，便于控制启动和服务限流。每次复跑使用新的会话编号。启动脚本实际执行 `python -m src run`，在每个会话的独立缓存副本中处理请求。

```powershell
foreach ($scholar in @("chenlu","wangrui","yukai")) {
  foreach ($condition in @("full","abstract","generic","single")) {
    $inputRoot = "runs/zip-inputs/$scholar"
    $session = "ses_${scholar}ZipRepro01${condition}"
    python eval/wangrui_plan_c/run.py $condition --request "$inputRoot/request.json" `
      --seed-cache "$inputRoot/cache" --archive-index "$inputRoot/archive-index.json" --session-id $session
    python -m eval.zip_ablation.verify --archive $inputRoot --session "runs/$session" `
      --output "runs/zip-inputs/$session-metrics.json"
  }
}
```

验证脚本对照归档索引复核每条证据的引文配对，对照原始缓存核对引用文本哈希，再复用正式短引回查、报告和调用日志校验。独立运行的工具轨迹、分类标签和 token 消耗可能变化。运行状态单独记录，预算耗尽且已有可校验报告的会话可保留原始产物并注明状态。

[本轮结果表、原始报告、证据与输入](results/README.md)

### 直接验证已归档结果

完成准备后，可用 ZIP 的原文复核已提交的报告和证据，无需再次调用模型。下例检查王瑞完整组的引用配对、短引、页码、哈希和报告规则。

```powershell
python -m eval.zip_ablation.verify --published --archive runs/zip-inputs/wangrui --session eval/zip_ablation/results/wangrui/full
```

`--published` 复核归档中的报告与原文证据。默认模式另外验证新运行的原始调用日志。
