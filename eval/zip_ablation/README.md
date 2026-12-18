# P02 配对消融复现指南

[实验概览](../../README.md) · [最终结果](continued2_P02/README.md) · [误判复核](continued2_P02/positive_audit.md) · [15 份报告与证据](continued2_P02/reports/README.md)

以下命令均在仓库根目录的 `nlp` Conda 环境执行。只核对已发布的结果时，第一节就足够了。

## 1. 从已有标签复算假阳性率

```powershell
conda activate nlp
python -m eval.zip_ablation.recompute_fpr
```

[复算脚本](recompute_fpr.py)只依赖 Python 标准库，读取 [positive_audit.csv](continued2_P02/positive_audit.csv)。它统计已有复核标签，不重新判断论文。可对照[已发布的指标表](continued2_P02/fpr_metrics.csv)。输出的前两行数据采用严格口径，后两行将 8 对集体评价也计作有支持。

| 字段 | 样本与含义 |
| --- | --- |
| `matched_n`、TP、FP、TN、FN | 仅取 `both_verified=1` 的 160 对，严格口径以 `strict_reference` 为参照 |
| `FPR`、`precision`、`recall`、`F1` | 同一批 160 对上计算，FPR 的分母为 FP + TN |
| `all_*` | 覆盖各组所有正向预测，含仅 Generic 核实正文的额外 1 对；末列为未获支持数除以全部标正向数 |

从复核表的 `pair_index` 可以定位到 [pairs.csv](continued2_P02/pairs.csv) 的对应数据行，首行为 1。再用学者、组别和证据编号查询 [evidence.csv](continued2_P02/evidence.csv)。同一编号可在不同会话中重复。

## 2. 准备固定候选池

重新运行需要项目依赖和三份原始全量调研包。将 `chenlu.zip`、`wangrui.zip`、`yukai.zip` 放在本地 `tmp/`。[P02 结果目录](continued2_P02/README.md)只包含用于浏览和复算的材料，没有完整论文缓存和调用轨迹。根目录的 [request.example.json](../../request.example.json) 是俞凯的单篇调研示例，配对回放使用各原始包内的请求。

```powershell
python -m eval.zip_ablation.prepare --zip-dir tmp --output runs/paired-new
```

[prepare.py](prepare.py) 离线检查 [SHA-256 清单](zip-sha256.json)，并逐篇核对已选引用的正文哈希。原始轨迹保存在各学者目录的 `old/` 中供统计。回放使用单独的候选索引、作者和工具快照，排除旧报告和旧判断。预期俞凯 70 对、陈露 61 对、王瑞 49 对，每人 5 篇代表作。代表作年份为 2015–2026，引用论文年份不限。

P02 直接使用 ZIP 请求中的范围和预算。`--legacy` 只适用于早期两篇代表作的试跑。

## 3. 运行四组实验并汇总

在已配置项目依赖的 `nlp` 环境中，按 [config.example.json](../../config.example.json) 准备本机 `config.local.json`，填写 `llm.base_url`、`llm.model` 和 `llm.api_key_env`，在对应环境变量中提供密钥。P02 使用 `deepseek-flash`。请为每轮实验使用新的输入目录、字母数字标签和输出目录。

**运行 batch 会请求模型并计费。** 三位学者各四组，共 12 个会话。`--jobs` 限制并发数。下例使用新标签 P03。

```powershell
python -m eval.zip_ablation.batch runs/paired-new --tag P03 --jobs 3
python -m eval.zip_ablation.compare runs/paired-new runs/paired-results-P03 --tag P03
```

[batch.py](batch.py) 为每个会话建立隔离缓存，结束后调用 [verify.py](verify.py) 核对来源、短引、报告和轨迹。[compare.py](compare.py) 离线生成 `metrics.csv`、`pairs.csv`、`evidence.csv` 和 `paired.json`。检查会话终态、报告及轨迹校验后再比较各组。缺测与未核实正文分别标记为 `missing`、`no_verified_fulltext`，均不能直接算作负例。

分歧表、复核标签及分析文字为 P02 的事后分析。新回放可能产生不同的预测，需要对新证据重新复核。

## 4. 中断恢复和 P02 原始记录

[resume.py](resume.py) 支持因 HTTP 402 中断的已有检查点。下例第一行只检查本地会话，第二行复制检查点并**继续调用模型**，第三行离线汇总。会话编号、模型、工具和输入应与中断前一致，目标目录不能已有同名会话。已消耗的预算和已完成批次都会保留。

```powershell
python -m eval.zip_ablation.resume runs/paired-new/chenlu ses_chenluP03full
python -m eval.zip_ablation.batch runs/paired-new --tag P03 --scholars chenlu --conditions full --resume-to runs/resumed-P03 --jobs 1
python -m eval.zip_ablation.compare runs/paired-new runs/paired-results-resumed-P03 --tag P03 --runs runs --resumed runs/resumed-P03
```

若持有原始 P02 会话及缓存，可直接执行下列离线命令。第二次续跑目录提供俞凯的 Full 和 Generic，其余 10 个会话取自第一次续跑目录。输出保存在本地 `runs/`，不会覆盖已发布结果。

```powershell
python -m eval.zip_ablation.compare runs/paired01 runs/paired-results-P02 --tag P02 --runs runs/continued-P02 --resumed runs/continued2-P02
```

[第一次中断快照](https://github.com/crane-27/nlpAgent/tree/cf6da16d0c173426f0cf6a42a7d6e37ef5d110b4/eval/zip_ablation/paired_P02) · [第二次中断快照](https://github.com/crane-27/nlpAgent/tree/cf6da16d0c173426f0cf6a42a7d6e37ef5d110b4/eval/zip_ablation/continued_P02) · [早期小样本](https://github.com/crane-27/nlpAgent/tree/cf6da16d0c173426f0cf6a42a7d6e37ef5d110b4/eval/zip_ablation/results)
