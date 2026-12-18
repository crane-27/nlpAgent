# 运行与配置

[文档目录](README.md) · [示例配置](../config.example.json) · [示例请求](../request.example.json)

## 环境检查

在仓库根目录运行。项目使用 Conda 环境 `nlp` 和 Python 3.11 及以上版本。Web 前端使用仓库自带的静态文件，浏览报告和启动服务均无需 Node.js。

```powershell
conda activate nlp
python --version
python -m src --help
```

[依赖清单](../requirements.txt)列出了 OpenAI 客户端、MCP、PyMuPDF 和 pytest。若环境尚未准备好，在获得安装许可后，使用该环境的 `python -m pip install -r requirements.txt`。MCP 子进程默认沿用当前 Python 解释器。

## 使用网页

```powershell
python -m src web
```

本地地址为 [127.0.0.1:8000](http://127.0.0.1:8000)。如端口被占用，可改用 `python -m src web --port 8090 --no-browser`，再手动访问对应地址。

1. 打开「设置 → 模型配置」，填写支持工具调用的模型服务地址、准确的模型名和 API Key。
2. 在「数据源与密钥」启用 OpenAlex，按实际配置填写密钥和联系邮箱。若使用 Unpaywall，填写可用的联系邮箱。
3. 输入姓名或 ORCID。在开始前查看解析出来的年份、作者范围、代表作数量和全文预算。第一次试跑可把代表作设为 1 篇。
4. 确认同名候选后，留意任务阶段和剩余预算。完成后点击证据编号，核对短引指向哪篇论文。

模型配置、项目列表、UI 偏好和密钥保存在本机。网页显示脱敏不代表本地文件可以分享。不要将 `.citeagent.*.json`、`config.local.json` 或原始调用日志上传到公开仓库。

## 使用命令行

命令行按显式 `--config`、本机 `config.local.json`、`config.example.json` 的顺序查找配置。相对目录以配置文件所在目录为基准。首次配置时可复制样例，已有文件则保留。

```powershell
if (-not (Test-Path -LiteralPath config.local.json)) {
    Copy-Item -LiteralPath config.example.json -Destination config.local.json
}
```

编辑本机配置的 `llm.base_url`、`llm.model`。将密钥放入 `llm.api_key_env` 指定的环境变量，默认名称为 `OPENAI_API_KEY`。CLI 直接读取环境变量，不能假设它已加载网页保存的密钥。若使用自定义模型服务，确认当前终端没有旧的 `OPENAI_BASE_URL`、`OPENAI_MODEL` 等变量覆盖本机配置。

```powershell
python -m src run --config config.local.json --request request.example.json
```

示例请求调研俞凯的 1 篇代表作。若要使用 5 篇代表作的完整实验范围和预算，请将请求文件换成 [yukai_request.json](../eval/sjtu_e2e_v2/yukai_request.json)。在线运行会发起真实检索与模型请求，不保证与历史快照完全一致。

### 请求参数

| 字段 | 作用 |
|---|---|
| `scholar.name`、`scholar.orcid` | 至少一个非空。机构、别名与主页可辅助核对 |
| `scope.year_from`、`year_to` | 代表作发表时间窗，默认 2015–2026 |
| `scope.citation_year_from`、`citation_year_to` | 后续引用论文的时间窗，留空不限，允许只给一侧边界 |
| `scope.work_author_role_policy` | 默认 `plan_c`。三学者实验使用 `include_corresponding` |
| `scope.max_works`、`max_citations_per_work`、`triage_top_k` | 代表作数量、每作取回上限、每作优先核查的候选数量 |
| `scope.max_fulltexts`、`max_fulltext_downloads` | 全文成功篇数和新增获取尝试次数，详见[全文预算](core.md#retrieval) |
| `focus`、`watchlist` | 请求顶层的关注方向和作者或机构名单 |
| `budget` | 限制用时、模型调用、Token、工具调用和数据源消耗 |

完整默认值与取值范围见[请求模型](../src/core/models.py)。网页设置、样例请求和已保存的实验请求可能覆盖模型默认值。

<a id="verify"></a>

## 确认身份、取消和离线检查

将下面的会话编号替换为实际输出。前三个命令分别用于查看状态、检查完整会话轨迹、生成 Markdown 记分卡。公开的报告快照缺少全套日志，不能直接用作 `verify` 的输入。

```powershell
$sid = "ses_yukai5whv"
Get-Content -Encoding utf8 "runs/$sid/status.json"
python -m src verify --session "runs/$sid" --config config.local.json
python -m src evaluate --session "runs/$sid" --markdown "runs/$sid/scorecard.md"
```

- 仅在 `NEEDS_DISAMBIGUATION` 时使用 `python -m src disambiguate --session $sid --author-id <候选作者ID> --resume`。替换尖括号及其内容，使用本次返回的候选 ID。
- 取消进行中的任务使用 `python -m src cancel --session $sid`。这与删除历史记录不同。
- 检查结果时同时看 `status.json` 的终态、`verify` 的 `ok` 和 `stats.quotes_unavailable`。缺失缓存时部分原文无法回查。轨迹一致也不能证明关系分类正确。

## 常见问题

| 现象 | 建议检查 |
|---|---|
| 已取回论文，但正文很少 | 在 `citations.json` 查看缓存命中、尝试失败和未尝试数量。没有开放来源、返回 HTML、超时和额度不足的处理方式不同 |
| 模型配置不完整 | 核对当前进程能否读取指定密钥变量、模型名和接口地址。网页和 CLI 的配置入口不同 |
| 接口返回 402 | 检查服务商账户余额和模型计费配置。该错误与全文获取次数无关 |
| 头衔核验不全 | 查看公开来源和身份匹配情况。外部站点受限时保留待核，不能推断学者没有该项荣誉 |
| 需要 PDF | 打开本地 `report.html`，通过浏览器打印并另存为 PDF |
