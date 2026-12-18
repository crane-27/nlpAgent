# MCP 工具契约

[文档目录](README.md) · [基础实现](core.md) · [注册表](../src/mcp_tools/registry.py) · [参数模型](../src/mcp_tools/schemas.py)

## 调用边界

每个会话由[客户端](../src/utils/mcp_client.py)通过标准输入输出连接[工具服务](../src/mcp_server.py)。阶段规定允许调用的工具，模型和确定性流程共用这些工具。注册层负责验证参数、分发调用和封装错误，服务层负责数据源选择与缓存。精确参数、默认值及范围以参数模型为准。

工具返回 `ok`、`meta` 和成功时的 `data` 或失败时的 `error`。元数据包含请求编号、来源、缓存标记、时间及成本，有上游用量时还会包含 `api_usage`。调用方先看 `ok` 再读取内容，防止把上游错误解释为空结果。

## 检索与核验工具

| 工具 | 主要输入 | 用途与限制 |
|---|---|---|
| `search_scholars` | `name` 或 `orcid` | 返回匹配候选及理由。可补充机构或主页 |
| `get_scholar` | `author_id` | 核对单名学者的身份资料 |
| `get_authors` | `author_ids` | 批量获取作者指标，一次 1–50 人 |
| `verify_scholar_prestige` | `name`，可加 ID、ORCID 或机构 | 返回荣誉、组织成员资格、来源及身份匹配情况 |
| `list_author_works` | `author_id`、年份、排序、游标 | 每页最多 100 篇。署名角色筛选由编排层执行 |
| `resolve_paper` | DOI、arXiv ID 或标题至少一项 | 从外部标识或书目信息解析论文 |
| `get_paper` | `paper_id` | 取得标准化论文元数据 |
| `list_citations` | `paper_id`、年份、排序、游标 | 查询谁引用了这篇论文。单次扫描默认取返回上限的 4 倍，最多 200 条 |
| `get_fulltext` | `paper_id`，可指定版本、来源哈希和解析器 | 获取或复用正文，返回版本、来源和文本片段 |
| `search_within_paper` | `paper_id`、`query` | 返回命中位置与上下文，默认上下文 300 字符，允许扩至 2,000 |
| `analyze_open_source_impact` | `paper_title`，可给仓库、关键词和学者 | 匹配代码、模型、数据集和社区讨论，检查来源警告 |

常见标识包括 `openalex:A…`、`openalex:W…`、`doi:…` 和 `arxiv:…`。使用工具返回的标准化标识和来源哈希。OpenAlex 被引记录缺少意图、引文上下文和影响力标签，字段不可用时不能据此把论文标为负面。

## 证据工具

| 工具 | 关键字段 | 行为 |
|---|---|---|
| `record_evidence` | `target_paper_id`、`citing_paper_id`、`claim_zh`、`relations`、`verification`、`source_sha256` | 检查引用关系、原文、来源版本及标签，分配会话内证据编号 |
| `list_evidence` | 可按目标、引用论文、关系和状态过滤 | 支持 `offset` 和 `limit` 分页 |
| `get_evidence` | `evidence_id` | 获取单条记录，例如 `E0008`。不同会话的编号不能直接互用 |

[证据服务](../src/mcp_tools/evidence.py)按版本核对原文。全文证据要给出对应文本哈希、短引和定位信息。PDF 文件哈希、解析文本哈希与元数据哈希不能互换。

| `verification` | 材料要求 | 可支持的判断 |
|---|---|---|
| `fulltext` | 有对应的正文版本、非空原句和定位 | 采用、扩展、明确评价或局限等。待复核记录不计入正向 |
| `abstract` | 非空摘要原句和摘要哈希 | 在有直接依据时记录背景或数据复用 |
| `metadata_only` | 元数据哈希、空短引 | 仅 `unknown`，状态为 `needs_review` |

来源版本不一致、短引无法回查、相同证据内容冲突时，检查工具响应中的 `SOURCE_MISMATCH`、`QUOTE_NOT_FOUND` 或 `EVIDENCE_CONFLICT`。定位失败应重新核查版本或降低证据等级。

## 报告工具与状态约束

| 工具 | 请求内容 | 行为 |
|---|---|---|
| `write_report` | `session_id`、`markdown` | 默认不覆盖，写入前检查章节及证据 |
| `read_report` | `session_id`、偏移和长度 | 读取报告，便于定位需要修订的片段 |
| `edit_report` | `session_id`、`find`、`replace`、`expected_count` | 按字面替换，检查匹配数及修改后的全文 |

报告绑定当前会话。[校验规则](../src/mcp_tools/report_rules.py)解析第 1–6 节，要求所引用的证据编号存在。第 3 节的第二级编号代表作品，第三级编号决定段落用途，例如 `3.2.2` 是第二篇代表作的正向证据段。

- 每篇代表作应有证据编号。若无返回，覆盖段可注明 `returned=0`。
- `3.x.2` 要求已核实全文且包含正向关系。背景或局限放在 `3.x.3`，待核记录放在 `3.x.4`。
- 覆盖段 `3.x.1`、待核段 `3.x.4`、第 5 和第 6 节允许引用未核实记录。第 4 节只允许已验证证据。
- 编号存在和短引可定位仅说明可以追溯。报告中的归因、评价对象和作者身份仍需分别审阅。

相关测试覆盖[注册契约](../test/test_mcp_server_contract.py)、[证据写入](../test/test_mcp_evidence.py)、[报告编辑](../test/test_mcp_writer.py)与[关系校验](../test/test_report_relations.py)。
