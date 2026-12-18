# 评测与结果

[返回首页](../README.md) · [最终数据与统计口径](../docs/evaluation.md)

| 想核对的问题 | 数据与入口 | 适用范围 |
|---|---|---|
| 从学者姓名到报告，实际找到了多少证据？ | [三学者端到端实验](sjtu_e2e_v2/results/summary.json) | 15 篇代表作的真实会话。首页只使用这一组数据 |
| 给定同一批后续论文，能否从正文找到支持或反驳主张的原句？ | [F5-TTS 固定样本](f5tts_grounding_v1/README.md) | 12 篇引用论文、24 条主张。检索召回不在该测试范围内 |
| 分阶段编排、提示和正文访问如何影响结果？ | [ablation 分支的配对实验](https://github.com/crane-27/nlpAgent/tree/ablation/eval/zip_ablation/continued2_P02) | 冻结候选的回放实验，附 AI 辅助假阳性复核。结果与在线运行分开报告 |

## 核查三学者结果

在 `sjtu_e2e_v2/results/<学者>/` 中先看 `report.md`，再用同目录的 `evidence.csv` 查找证据编号。`scorecard.md` 供阅读，`scorecard.json` 及总表供程序处理。自动记分卡检查轨迹、证据完整性和统计约束，不提供人工分类准确率。

如需重新运行，推荐从仓库根目录使用单个请求文件。正常 CLI 会分配新会话编号，避免覆盖历史会话。先按[运行说明](../docs/setup.md)配置模型与环境，注意在线调用费用。

```powershell
python -m src run --request eval/sjtu_e2e_v2/yukai_request.json
```

也可替换为 [陈露](sjtu_e2e_v2/chenlu_request.json) 或 [王瑞](sjtu_e2e_v2/wangrui_request.json) 的请求。首次使用建议从根目录的 [1 篇代表作样例](../request.example.json) 开始。

> [批量脚本](sjtu_e2e_v2/run_three_scholars.py)使用固定会话编号，运行前会删除同名会话目录，并会更新结果快照。已有实验数据时请使用上面的单次命令。

## 数据管理

- [打包工具](sjtu_e2e_v2/pack_bundle.py)用于本地归档。原始压缩包放在根目录的 `tmp/`，不跟踪全文、原始调用日志和本地配置。
- `sjtu_auto_metrics_v1/` 和 `yukai_innovation_ablation/` 为本机探索实验，保留在本地并由 Git 忽略。
- 公开结果中的短引用于查验主张。若要复查页码、哈希和模型调用，需在持有对应原始会话及缓存的环境执行[离线核验](../docs/setup.md#verify)。
