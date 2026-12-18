# 配对回放共用脚本

目录名沿用早期的王瑞 Plan C 实验。当前三人实验从 [P02 复现指南](../zip_ablation/README.md) 进入，汇总结果见[最终报告](../zip_ablation/continued2_P02/README.md)。

- [run.py](run.py) 启动单个条件的会话，隔离缓存，限制正文来源，并为仅摘要组移除全文。
- [summarize.py](summarize.py) 提供四组条件名称、数据读取和会话统计，供批量执行与验证脚本复用。
- [request.json](request.json) 是早期两篇代表作的模板。准备脚本会读取该文件，默认配对模式随后用对应学者原始 ZIP 内的请求替换模板。

[查看旧版 Plan C 在线试跑记录](https://github.com/crane-27/nlpAgent/tree/cf6da16d0c173426f0cf6a42a7d6e37ef5d110b4/eval/wangrui_plan_c)。其样本范围和预算与 P02 不同。
