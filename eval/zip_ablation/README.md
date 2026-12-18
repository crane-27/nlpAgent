# 包内全文消融复现

本分支的运行代码采用 `5e75fd5`（`old`）的运行基线及本轮消融改动。历史结果仍可从 [王瑞实验说明](../wangrui_plan_c/README.md) 查阅。本页对应三份 ZIP 上的最新实验。

## 所需输入

准备课程组提供的 `chenlu.zip`、`wangrui.zip` 和 `yukai.zip`。原始 ZIP 随课程数据分发，仓库保留 [SHA-256 校验值](zip-sha256.json)。从仓库根目录运行，使用 `nlp` Conda 环境和项目依赖。配置正常的 `config.local.json`，选择 `deepseek-v4.1-flash` 并通过对应环境变量提供模型凭据。实验模型调用仍需连接模型服务，头衔等补充工具也可能查询其常规来源。

```powershell
conda activate nlp
python -m eval.zip_ablation.prepare --zip-dir path/to/bundles --output runs/zip-inputs
```

准备脚本将缓存解到隔离目录，以 ZIP 内的学者与代表作记录构建发现索引。只有原引用记录中同时存在可校验全文的论文才能成为候选。旧的证据标签和报告不会进入运行输入。每组独立选择最多两篇代表作，保留 Plan C。三组允许读取正文的条件都只能使用各自 ZIP 缓存中的源文本。仅摘要组的正文调用额度是零。

## 运行并核对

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

## 直接验证已归档结果

完成准备后，可用 ZIP 的原文复核已提交的报告和证据，无需再次调用模型。下例检查王瑞完整组的引用配对、短引、页码、哈希和报告规则。

```powershell
python -m eval.zip_ablation.verify --published --archive runs/zip-inputs/wangrui --session eval/zip_ablation/results/wangrui/full
```

`--published` 复核归档中的报告与原文证据。默认模式另外验证新运行的原始调用日志。
