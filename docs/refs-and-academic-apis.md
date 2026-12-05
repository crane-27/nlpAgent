# 参考文献与学术接口调研：refs 四项目 × 四类学术 API

> 调研日期：2026-12-05  
> 调研对象：`refs/` 下的 OpenScholar、paper-qa、scicite、storm，以及 Semantic Scholar、OpenAlex、GROBID、arXiv 四个接口/工具。  
> 证据口径：仓库部分以本地代码为准（行号对应当前 checkout），接口部分以官方文档 + 实际 curl 为准；无法实机验证之处在附录中单独标注。

---

## 0. 结论速览

### 0.1 四个参考项目的定位差异

| 项目 | 一句话定位 | 与“引用查找”的关系 |
|---|---|---|
| **OpenScholar** | 科学文献检索 + 重排 + 带引用生成的完整 RAG pipeline | 最接近课程目标：有查询扩展、S2 检索、BGE 重排、引用编号、后置归因 |
| **paper-qa (PaperQA2)** | 面向本地 PDF 库的 Agentic RAG | 工具化 Agent 循环、chunk 级证据打分、稳定 `pqac` 引用键非常可复用 |
| **STORM** | 网络检索 + 多视角提问 + Wikipedia 风格长文写作 | 不是学术引用系统；可借鉴多视角 query 扩展与引用编号重映射 |
| **scicite** | 引用意图分类器（background / method / result） | 可作为引用候选的后置过滤/重排信号，也可迁移为“该句是否需要引用”的判别器 |

### 0.2 四个接口的定位差异

| 接口 | 类型 | 核心价值 | 主要代价 |
|---|---|---|---|
| **Semantic Scholar** | 托管学术图谱 API | 检索、引文网络、**引用原句 `contexts` 与引用意图 `intents`** | 匿名池频繁 429，生产使用需申请 key（默认 1 RPS） |
| **OpenAlex** | 开放学术知识图谱 API | 大规模元数据、ID 对齐、OA 全文链接、参考文献 | 2026 年起按美元预算计费，深翻页需 key |
| **GROBID** | 可自部署 PDF → TEI XML 工具 | 页眉/正文/参考文献结构化、引用上下文、PDF 坐标 | 需 Docker/Java 部署与运维，TEI 解析成本高 |
| **arXiv** | 预印本检索 API | 免 key、按 ID/标题精确取元数据与 PDF 链接 | 无引文网络；限流 1 请求 / 3 秒；仅 Atom XML |

### 0.3 对课程作业的推荐组合

```
查询规划/扩展
   ↓
S2 paper/search/bulk 宽召回（申请 key，串行 + 指数退避）
   ↓
OpenAlex 单条 work 查询做元数据/ID/OA 链接补全（单条免费）
   ↓
需要全文时：OpenAlex 缓存的 GROBID TEI，或本地 GROBID 解析 PDF
   ↓
S2 citations?fields=contexts,intents,isInfluential 构造“引用支持”证据
   ↓
scicite 风格的 intent 分类做候选过滤（可选）
   ↓
LLM/NLI 做最终支持度校验（四个参考项目都没有严格实现，是主要空白）
```

**一句话结论**：四个仓库提供了“检索 → 重排 → 生成 → 引用编号 → 反馈迭代”的工程骨架，但没有一个实现了严格的引用事实校验；四个接口中只有 S2 直接提供引用语境，OpenAlex 适合元数据与全文，GROBID 适合本地 PDF，arXiv 只适合兜底。

---

# 第一部分：refs/ 四个参考实现

## 1. OpenScholar

### 1.1 定位与整体架构

面向科学文献的检索增强生成系统。入口是 `run.py`，核心类为 `src/open_scholar.py:101` 的 `OpenScholar`。整体数据流：

```
输入 JSON（问题 + 可选 contexts）
  → process_input_data 归一化/去重（run.py:66-98）
  → 可选 BGE cross-encoder 重排（src/open_scholar.py:40-58）
  → max_per_paper 限制单篇论文段落数（src/open_scholar.py:616-630）
  → generate_response 拼 context 并生成带 [n] 的答案（src/open_scholar.py:173-254）
  → 可选 feedback 迭代：LLM 提反馈 → 抽关键词 → 再检索 → 改写（src/open_scholar.py:639-700）
  → 可选 posthoc attribution：逐句补引用（src/open_scholar.py:527-604）
```

它有两种工作模式：

1. **离线检索结果 + 在线补充**：默认从 `retriever/` 产出的 peS2o passages 中取上下文，再调用 Semantic Scholar / arXiv / PubMed / 网页搜索补充。
2. **纯 context 输入**：`--use_contexts` 时直接使用输入 JSON 中的 `ctxs`，适合已有检索结果的评测。

### 1.2 检索实现细节

**（1）查询构造**

- 初始 query 直接来自输入问题。
- 反馈阶段由 LLM 生成检索词：`retrieve_keywords()`（`src/open_scholar.py:142-170`）使用 `keyword_extraction_prompt`，最多产出 3 个 query。
- 反馈解析在 `process_feedback()`（`src/open_scholar.py:257-260`），要求模型输出 `Feedback` 和可选的 `Question`。

**（2）检索源**

| 来源 | 实现位置 | 关键参数/行为 |
|---|---|---|
| 本地 peS2o 稠密检索 | `retriever/src/search.py:208-310` | Contriever 编码 + FAISS `Indexer.search_knn`；`retriever/ric/conf/pes2o.yaml` 中 `chunk_size: 256`、`index_type: PQ` |
| Semantic Scholar Graph API | `src/use_search_apis.py:96-119` | `limit=10`、`minCitationCount=10`、`sort=citationCount:desc` |
| arXiv 全文 | `src/use_search_apis.py:229-246` | 抓取 `https://ar5iv.labs.arxiv.org/html/{id}`，BeautifulSoup 解析段落 |
| PubMed | `src/use_search_apis.py:248-276` | NCBI eutils `efetch.fcgi` |
| Google / you.com | `src/use_search_apis.py:279-325` | 限定 `site:arxiv.org OR pubmed...`；`search_youcom_non_restricted` 使用未定义的 `YOUR_API_KEY`（`src/use_search_apis.py:21,329`），不能直接运行 |

注意：在线检索是**补充**而非替代离线索引；OpenScholar 的默认 pipeline 更依赖预构建的 peS2o 检索结果。

**（3）召回与重排**

- `rerank_paragraphs_bge()`（`src/open_scholar.py:40-48`）把 `title + text` 或 `title + abstract + text` 作为 passage，交给 `FlagReranker`/BGE cross-encoder 打分。
- `norm_cite=True` 时，把 `citation_counts / max_citations` 加到重排分数上（`src/open_scholar.py:53-58`）。这是**特征加权**，不是硬过滤。
- `max_per_paper`（`src/open_scholar.py:616-630`）按标题计数，防止单篇论文的多个 chunk 霸屏。

**（4）去重**

以 `text[:100] + title` 为 key（`run.py:92`）；反馈阶段新增文献也做同样处理（`src/open_scholar.py:679`）。这个 key 比较粗糙：同一论文的不同段落只要开头不同就会保留，而不同论文若标题/开头巧合相同会被误合并。

**（5）上下文拼接**

按 `[i] Title: ... Text: ...` 格式拼接 top_n 个 passage（`src/open_scholar.py:191-196`），提示词中要求模型用 `[i]` 指代这些 passage。

**（6）迭代策略**

- 生成后让 LLM 给出 `Feedback`；若 feedback 带问题，则抽关键词 → S2 检索 → 去重 → 重排 → `edit_with_feedback_retrieval()` 基于新 passage 改写（`src/open_scholar.py:657-700`）。
- 最多处理 3 条 feedback；改写后答案长度必须大于原答案的 90%，否则丢弃改写结果（`src/open_scholar.py:651`）。

### 1.3 引用生成与归因

- **生成时约束**：提示词要求每个“值得引用”的句子末尾加 `[n]`，并说明 `[n]` 对应 References 中的编号（`src/instructions.py:80-93`）。提示词明确要求“只引用能完全支持该陈述的 passage”。
- **后置归因**：`insert_attributions_posthoc_paragraph_all()`（`src/open_scholar.py:527-604`）先把无引用句子替换为 `[replace_i]`，再逐句/逐段让 LLM 在给定 passages 中选择引用并插入。提示词见 `src/instructions.py:239-258`，核心规则是“若 passage 完全支持则插入编号，否则保持原句”。
- **关键局限**：这是 **LLM 归因**，没有程序化的 entailment / NLI 校验；引用是否正确完全取决于生成模型对 passage 的判断。`[n]` 编号也没有稳定的全局 ID，后续重编号需要额外处理。

### 1.4 LLM 调用与提示词组织

- 支持本地 vLLM 或 OpenAI-compatible client；Llama3 chat template 手工拼接（`src/open_scholar.py:67-74`），温度 0.7，stop token `128009`。
- 提示词集中在 `src/instructions.py`，包含零样本/少样本 QA、rerank、feedback、posthoc attribution 多套模板。
- 生成、反馈、归因可以共用同一个模型，也可以按阶段替换。

### 1.5 数据、训练与评测

- 仓库内**没有评测脚本**；README 指向外部的 ScholarQABench 和 ExpertEval。
- 训练代码是修改版 torchtune；训练数据为外部 `OpenScholar/OS_Train_Data`（约 13k instruction-tuning 数据）。
- embedding 用 peS2o + Contriever 继续预训练，reranker 用 FlagEmbedding/BGE 训练；本地 `training/` 只有框架，没有数据。

### 1.6 安装与运行

```bash
conda create -n os_env python=3.10.0
conda activate os_env
pip install -r requirements.txt
python -m spacy download en_core_web_sm
export S2_API_KEY=...

# 标准 RAG：直接使用输入中的 contexts
python run.py \
  --input_file YOUR_INPUT_FILE \
  --model_name OpenScholar/Llama-3.1_OpenScholar-8B \
  --use_contexts \
  --output_file OUTPUT_FILE_PATH \
  --top_n 10 --llama3 --zero_shot

# Retriever + Reranker
python run.py \
  --input_file YOUR_INPUT_FILE \
  --model_name OpenScholar/Llama-3.1_OpenScholar-8B \
  --use_contexts --ranking_ce \
  --reranker OpenScholar/OpenScholar_Reranker \
  --output_file OUTPUT_FILE_PATH \
  --top_n 10 --llama3 --zero_shot
```

README 中完整 pipeline 的命令写作 `--feedack`，但 `run.py:118` 实际参数是 `--feedback`，照抄 README 会报错；`--posthoc` 实际参数是 `--posthoc_at`（`run.py:119`）。

### 1.7 可复用点与局限

**可复用**

- “检索 → 重排 → 生成 → 反馈再检索 → 后置归因”的完整阶段拆分。
- citation count 作为重排特征（`norm_cite`），而非硬阈值。
- `max_per_paper` 控制单篇论文的上下文占比。
- 按句补引用的 posthoc attribution 思路，适合“先生成、再补引用”的两阶段方案。

**局限**

- 依赖 GPU / vLLM / FlagEmbedding；peS2o 索引极大，不适合课程环境从零构建。
- S2 匿名限流会直接卡住在线补充链路。
- 去重 key 粗糙；引用正确性无程序化校验。
- you.com 分支有未定义变量，网页检索不能开箱即用。

---

## 2. paper-qa (PaperQA2)

### 2.1 定位与整体架构

面向**本地 PDF/文本库**的高精度 Agentic RAG。入口为 `pqa ask`（`pyproject.toml:121-122`），核心在 `src/paperqa/agents/`。数据流：

```
本地 PDF
  → tantivy 目录索引 + 元数据增强（Crossref / S2 / 期刊质量等）
  → paper_search 选论文（BM25）
  → aadd_texts 切块入内存索引
  → gather_evidence 向量召回 + LLM 逐块摘要打分
  → gen_answer 用 context 生成带 pqac 引用的答案
  → Agent 循环，直到 Complete 或超时
```

与 OpenScholar 最大的不同：paper-qa **不负责开放文献发现**，它假定论文已经在本地库中；它的强项是“在已有论文里找证据并写出可追溯的答案”。

### 2.2 检索实现细节

**（1）查询构造**

- 真实 Agent 由 LLM 选择工具并填写 `paper_search(query, min_year, max_year)`（`src/paperqa/agents/tools.py:120-211`）。
- `fake` 模式会用 `litellm_get_search_query()` 预生成 3 条 LLM query（`src/paperqa/agents/main.py:240`，`src/paperqa/agents/helpers.py:28-83`）。

**（2）检索源**

| 层次 | 实现 | 说明 |
|---|---|---|
| 候选论文召回 | 本地 tantivy 全文索引，`SearchIndex.query()` 做 BM25（`src/paperqa/agents/search.py:399-430`） | 字段含 `file_location/body/title/year`；`get_directory_index()` 建索引（`src/paperqa/agents/search.py:624`） |
| 元数据增强 | Crossref、Semantic Scholar、JournalQuality 默认启用（`src/paperqa/clients/__init__.py:27-30`） | OpenAlex、Unpaywall、Retraction 为可选（`src/paperqa/clients/__init__.py:31-36`） |
| 撤稿检测 | `RetractionDataPostProcessor`（`src/paperqa/clients/retractions.py:82`） | 用 DOI 查撤稿表 |
| PDF 解析 | pymupdf / pypdf / docling 等 reader 包 | **不使用 GROBID** |

S2 在 paper-qa 中主要提供 `citationCount` 与期刊质量信号（`src/paperqa/clients/semantic_scholar.py:48-49`），不承担主检索。

**（3）召回与重排**

- `Docs.retrieve_texts()` 用 embedding + MMR，`fetch_k=2*k`，`texts_index_mmr_lambda` 默认 1.0（纯相关性）（`src/paperqa/docs.py:456-490`，`src/paperqa/settings.py:814`）。
- 默认 `evidence_k=10`、`answer_max_sources=5`（`src/paperqa/settings.py:98-127`）。
- **RCS（retrieval-conditioned summarization）**：`aget_evidence()` 对每个 chunk 调 `map_fxn_summary()`，提示词要求“不要直接回答，只总结证据，并给 1-10 相关性分”（`src/paperqa/prompts.py:3-17`，`src/paperqa/core.py:383`）。证据收集阶段先过滤 `score > 0` 并用 set 去重（`src/paperqa/docs.py:575-586`）；拼装答案上下文时再过滤 `score >= evidence_relevance_score_cutoff`（默认 1，`src/paperqa/settings.py:1200`）。

**（4）上下文拼接**

按 `(-score, name)` 排序，取前 `answer_max_sources` 条，每条格式为 `{name}: {text}\nFrom {citation}`（`src/paperqa/settings.py:1179-1250`，`src/paperqa/prompts.py:164-167`）。

**（5）引用验证/归因**

- 每个 Context 有稳定 ID：`pqac-<8位hash>`（`src/paperqa/types.py:238-282`），`REFERENCE_TEMPLATE = "pqac-{id}"`。
- 最终 prompt 要求只用 context 中的 key，并给出合法/非法引用示例（`src/paperqa/prompts.py:36-69`）。
- **没有后置引用支持度校验**；主要靠 prompt 约束和 `valid_keys` 列表。相比 OpenScholar 的 `[n]`，`pqac-*` 是更稳定的引用键，适合做机器可验证的引用 ID。

### 2.3 Agent 迭代与终止

- Agent 可反复调用 `paper_search` / `gather_evidence` / `gen_answer`；`GatherEvidence` 只把 top `agent_evidence_n` 条证据回显给 Agent（`src/paperqa/agents/tools.py:225-313`）。
- `Complete` 负责正常终止；超时/截断时自动强制调用 `gen_answer`（`src/paperqa/agents/main.py:160-180`）。
- 这比 OpenScholar 的固定 feedback 轮数更灵活，但也更依赖 LLM 的工具选择质量。

### 2.4 LLM 调用与提示词

- 通过 `lmi` 的 `LiteLLMModel` 调任意 LiteLLM 模型；生成、摘要、嵌入模型分离（`src/paperqa/settings.py:915-944`）。
- 提示词可整体替换：`src/paperqa/prompts.py` 中的 `summary_prompt`、`qa_prompt`、`select_paper_prompt`，以及 `context_serializer`。

### 2.5 数据与评测

- 无训练代码。
- 评测用 LitQA2 划分，问题 ID/论文 DOI 在 `docs/2024-10-16_litqa2-splits.json5`；README 指向 aviary 的 LitQA 评测。

### 2.6 安装与运行

```bash
pip install paper-qa>=5     # Python 3.11+
export OPENAI_API_KEY=...
export CROSSREF_API_KEY=...          # 可选
export SEMANTIC_SCHOLAR_API_KEY=...  # 可选
pqa ask 'What is PaperQA2?'
```

### 2.7 可复用点与局限

**可复用**

- 工具化 Agent 循环：`paper_search` / `gather_evidence` / `gen_answer` 职责清晰，适合直接映射为课程 Agent 的三个工具。
- chunk 级 LLM 摘要 + 相关性分数，比单纯向量相似度更适合“证据是否相关”的判断。
- 稳定的 `pqac-*` 引用键，可做引用去重、回链和程序化校验。
- 元数据质量、撤稿检测、期刊质量过滤，适合作为引用候选的排序特征。

**局限**

- 只检索本地已有 PDF，不能做开放文献发现。
- tantivy 全文召回与 embedding 质量决定上限。
- 无引用事实校验；依赖较多 API 与异步并发，课程环境需精简。

---

## 3. STORM

### 3.1 定位与整体架构

从网络检索生成 Wikipedia 风格长文，**不是学术引用查找系统**。`knowledge_storm/interface.py` 定义 `Engine/Retriever/Information/InformationTable`；`knowledge_storm/storm_wiki/engine.py:171-209` 组装四个模块：

1. `knowledge_curation.py`：多视角提问 + 模拟对话 + 检索；
2. `outline_generation.py`：生成/细化大纲；
3. `article_generation.py`：按 section 检索并写作；
4. `article_polish.py`：写 lead、去重润色。

数据流：

```
topic
  → persona 生成（persona_generator.py）
  → WikiWriter 提问 / TopicExpert 检索回答（knowledge_curation.py）
  → InformationTable
  → 大纲
  → 每节向量召回
  → 带 [n] 引用写 section
  → 合并/重编号引用
  → polish
```

### 3.2 检索实现细节

**（1）查询构造**

- `WikiWriter` 用 `AskQuestion/AskQuestionWithPersona` 生成下一个问题（`knowledge_storm/storm_wiki/modules/knowledge_curation.py:128-151`）。
- `TopicExpert` 用 `QuestionToQuery` 把问题拆成最多 `max_search_queries_per_turn=3` 条搜索词（`knowledge_storm/storm_wiki/modules/knowledge_curation.py:154-164, 204-216`）。
- 默认 `max_conv_turn=3`、`search_top_k=3`、`retrieve_top_k=3`、`max_perspective=3`（`engine.py:134-165`）。

**（2）检索源**

- web search RM，支持 `YouRM/BingSearch/SerperRM/BraveRM/SearXNG/DuckDuckGoSearchRM/TavilySearchRM/GoogleSearch/AzureAISearch/VectorRM`（`rm.py`）。
- `Retriever.retrieve()` 并发查询并排除 `ground_truth_url`（`interface.py:288-319`），用于防止评测泄漏。

**（3）召回与重排**

- 每个 query 取 `search_top_k=3` 条结果；回答时只用每条结果的**第一个 snippet**，并限制 1000 词（`knowledge_curation.py:217-226`）。
- `StormInformationTable` 按 URL 合并，snippets 用 `set` 去重（`storm_dataclass.py:48-90`）。
- 写作阶段对已收集 snippet 用 `paraphrase-MiniLM-L6-v2` 编码，按 cosine 取每节 top `retrieve_top_k=3`（`storm_dataclass.py:109-165`）。

**（4）引用管理**

- `WriteSection` 要求 `[1][2]...` 行内引用（`article_generation.py:162-176`）。
- `update_section()`（`storm_dataclass.py:249`）解析引用编号，删除越界引用，裁掉未被引用的资料，再用 `_merge_new_info_to_references()`（`storm_dataclass.py:174`）把局部编号映射为全局编号。
- **没有事实验证**，只保证编号合法；引用与陈述是否匹配不在检查范围内。

### 3.3 LLM 调用与提示词

- 基于 DSPy Signature；不同阶段用不同 LM：`conv_simulator_lm / question_asker_lm / outline_gen_lm / article_gen_lm / article_polish_lm`（`engine.py:21-124`）。
- 支持 `LitellmModel`、`OpenAIModel`、`ClaudeModel` 等（`lm.py`）。
- 示例脚本用 GPT-3.5 做对话、GPT-4o 做写作（`examples/storm_examples/run_storm_wiki_gpt.py:50-70`）。

### 3.4 数据与评测

- FreshWiki：100 篇高编辑量 Wikipedia 文章，外链 HuggingFace（`README.md:296-299`）。
- 仓库**没有本地评测脚本**；论文评测在外部。`ground_truth_url` 仅用于排除泄漏。

### 3.5 安装与运行

```bash
pip install knowledge-storm
# 或源码安装
conda create -n storm python=3.11 && conda activate storm
pip install -r requirements.txt

python examples/storm_examples/run_storm_wiki_gpt.py \
  --output-dir $OUTPUT_DIR \
  --retriever bing \
  --do-research \
  --do-generate-outline \
  --do-generate-article \
  --do-polish-article
```

密钥放 `secrets.toml`：`OPENAI_API_KEY`、`BING_SEARCH_API_KEY` / `YDC_API_KEY` 等。

### 3.6 可复用点与局限

**可复用**

- 多视角 query 扩展：用 persona 生成不同检索视角，适合“同一论断需要多角度证据”的场景。
- 模拟对话式迭代检索：Writer 提问、Expert 检索回答，可迁移为 Agent 的“追问”机制。
- 大纲驱动、按节召回，适合结构化综述。
- **引用编号的合并/裁剪/重映射逻辑**（`update_section`）非常适合长文引用一致性。

**局限**

- 面向网页而非学术 API；不解析 PDF 全文/章节。
- 引用只保证编号存在，不保证支持陈述。
- LLM 调用多、成本高；评测依赖外部。

---

## 4. scicite

### 4.1 定位与整体架构

引用意图分类（citation intent classification），**无检索、无 LLM**。基于 AllenNLP：

- `scicite/data.py`：`Citation` 对象与 S2/ACL-ARC reader；
- `scicite/dataset_readers/`：AllenNLP DatasetReader；
- `scicite/models/scaffold_bilstm_attention_classifier.py`：BiLSTM + attention；
- `scicite/training/`：多任务训练器；
- `scicite/predictors/`：`predictor_scicite`、`predictor_aclarc`。

### 4.2 数据与实现细节

- **数据格式**：JSONL，每条含 `string/context/sectionName/label/citingPaperId/citedPaperId`（`README.md:11-32`）。
- **标签**：`scicite/constants.py:33` 定义三分类 `{"background": 0, "method": 1, "result": 2}`；`constants.py:24` 另定义 S2 的 methodology/comparison 及负类。
- **上下文构造**：
  - S2 数据直接取 `excerpt_obj['string']`，用正则去掉 `[1,4]` 等引用标记（`scicite/data.py:455`）；
  - ACL-ARC 用 `window=1` 的句子窗口、section title、citation worthiness 等辅助信息（`scicite/data.py:328`）。
- **模型**：citation 文本 → GloVe 100d（或 ELMo）→ 2 层双向 GRU → attention → 主分类 3 类；另有 `classifier_feedforward_2`（5 类 section title）和 `classifier_feedforward_3`（2 类 citation worthiness）作为辅助任务（`scicite/models/scaffold_bilstm_attention_classifier.py:96-176`；配置见 `experiment_configs/scicite-experiment.json`）。
- **训练**：多任务损失，`mixing_ratio/mixing_ratio2` 控制辅助任务权重；`scripts/train_local.py` 固定 `elmo=true`。

```bash
pip install -r requirements.in -c constraints.txt

python scripts/train_local.py train_multitask_2 \
  [path-to-config-file.json] -s [serialization-dir] \
  --include-package scicite

allennlp predict [path-to-model.tar.gz] [path-to-data.jsonl] \
  --predictor predictor_scicite --include-package scicite
```

- **评测**：逐标签 P/R/F1 + `average_F1`（`scicite/models/scaffold_bilstm_attention_classifier.py:199-250`）；配置 `validation_metric: "+average_F1"`。

### 4.3 可复用点与局限

**可复用**

- 把 citation intent 作为引用候选的“功能标签”（method / result / background），可按章节或论证角色筛选引用。
- 辅助任务（section title、citation worthiness）可迁移为“该句是否需要引用”的判别器。
- 数据格式简单，适合作为轻量分类基线。

**局限**

- Python 3.6 + 旧 AllenNLP，依赖老版本，安装成本高。
- 数据需从 S3 外下；仓库不含数据。
- 只分类引用句，不检索、不生成、不验证支持关系。

---

## 5. 四个仓库横向对比与可复用设计

### 5.1 横向对比

| 维度 | OpenScholar | paper-qa | STORM | scicite |
|---|---|---|---|---|
| 目标 | 科学 QA + 引用生成 | 本地 PDF 证据问答 | 网页长文写作 | 引用意图分类 |
| 检索源 | peS2o + S2 + arXiv + PubMed + web | 本地 tantivy + 元数据 API | web search | 无 |
| 查询扩展 | feedback → LLM 关键词（≤3） | Agent 自主 `paper_search` | persona + QuestionToQuery（≤3） | 无 |
| 重排 | BGE cross-encoder + citation bonus | embedding + MMR + LLM 证据打分 | 向量 cosine（按 section） | 无 |
| 引用形式 | `[n]` | `pqac-*` | `[n]`，局部→全局重映射 | 无 |
| 引用验证 | LLM 后置归因 | prompt 约束 | 仅编号合法性 | 引用意图标签 |
| 迭代 | feedback 最多 3 条 | Agent 循环直到 Complete | 对话最多 3 轮 | 无 |
| 可运行性 | 需 GPU + 大索引 | 需本地 PDF + API key | 需 web search key | 旧 AllenNLP，需外下数据 |

### 5.2 对“自主引用查找 Agent”的设计清单

1. **两段式检索**：宽召回（S2 / OpenAlex / arXiv / 本地索引）+ 强重排（cross-encoder 或 LLM rerank）。可直接借鉴 OpenScholar 的 BGE rerank + citation-count bonus、paper-qa 的 MMR + RCS、STORM 的 section-level cosine。
2. **查询扩展**：OpenScholar 的 feedback→关键词→S2；STORM 的 QuestionToQuery 多 query；paper-qa 的 LLM 预生成 query。课程作业建议至少实现“问题 → 多查询”与“检索后反馈 → 新查询”两段。
3. **证据单元与稳定引用键**：优先采用 paper-qa 的 `pqac-*` 风格稳定 ID；OpenScholar 的 `[n]` 简单但需要后处理重编号；STORM 的 `update_section` 重映射逻辑可直接复用。
4. **引用归因**：生成时强约束“只引用给定 passage”，生成后按句补引用（OpenScholar posthoc）。若要更严谨，应加 NLI / LLM entailment 校验——这是四个仓库共同的空白。
5. **去重**：优先用 DOI / S2 `paperId` / OpenAlex `W...`，text hash 兜底；避免 OpenScholar 的 `text[:100]+title` 误合并。
6. **质量信号**：paper-qa 的撤稿检测、期刊质量、citation count 适合作为排序特征；scicite 的 intent 可作为“引用功能”过滤。
7. **评测指标**：建议同时评 retrieval recall、citation precision/recall、citation support（NLI/人工）、answer correctness；四个仓库只提供零散评测入口，需要自己搭。

---

# 第二部分：四个学术接口/工具

## 6. Semantic Scholar Academic Graph API

### 6.1 功能定位

论文/作者/venue 检索、引文网络（citations/references）、引用语境与引用意图、SPECTER2 向量、推荐、全文片段检索、批量数据集。官方口径约 2.14 亿论文、24.9 亿引用。

### 6.2 认证与配额

- **匿名可用，但所有匿名用户共享一个 1000 RPS 的池子**，并不存在每人 1000 RPS 的额度；高峰期会额外限流。
- **API Key** 通过表单邮件申请，入门配额 **1 RPS（全端点）**，可申请提额；请求头 `x-api-key`。
- 实测：`/paper/{id}` 基本稳定 200；`/paper/search`、`/snippet/search` 连续 429。**不申请 key 基本不可用于 Agent 的检索主链路。**
- 429 之外还可能用 5xx 表示限流；重试需同时覆盖 429/5xx 并指数退避。

### 6.3 核心端点

Base：`https://api.semanticscholar.org/graph/v1`

| 端点 | 用途 | 关键参数 |
|---|---|---|
| `GET /paper/search` | 相关性检索 | `query`、`limit` ≤100、`offset`、`fields`、`year`、`venue`、`fieldsOfStudy` |
| `GET /paper/search/bulk` | 批量检索 | `query`、`token` 游标、`sort`、`year`、`minCitationCount`；支持 `+` / `-` / `""` / `*` / `~` 等查询语法 |
| `GET /paper/search/match` | 标题匹配（消歧） | `query`、`fields` |
| `GET /paper/{paper_id}` | 单篇详情 | `fields=` 白名单裁剪，支持嵌套如 `authors.name` |
| `POST /paper/batch` | 按 ID 批量取详情 | body `{"ids":[...]}`，单次 ≤500 |
| `GET /paper/{id}/citations` | 被引列表 | `limit` ≤1000、`offset`、`fields` |
| `GET /paper/{id}/references` | 参考文献列表 | 同上 |
| `GET /paper/{id}/full-document` | PDF 解析全文（较新） | 默认解析器 `paddleocr-vl-1.6` |
| `GET /snippet/search` | 全文片段检索（带原文引用） | `query`、`limit` ≤1000 |
| `GET /recommendations/v1/papers/forpaper/{id}` | 相关论文推荐 | `limit` ≤500 |
| `POST /recommendations/v1/papers` | 基于正/负例推荐 | body 含 `positivePaperIds` / `negativePaperIds` |

**ID 形式**：`DOI:10.48550/arXiv.1706.03762`、`ARXIV:1706.03762`、`CorpusId:13756489`、`PMID:...`、`MAG:...`、40 位 `paperId`。

### 6.4 请求与响应示例

```bash
# 单篇详情（带字段裁剪）
curl "https://api.semanticscholar.org/graph/v1/paper/DOI:10.48550/arXiv.1706.03762?fields=title,year,citationCount,referenceCount,externalIds"
```

```json
{
  "paperId": "204e307...",
  "title": "Attention is All you Need",
  "year": 2017,
  "referenceCount": 41,
  "citationCount": 207249,
  "externalIds": {
    "ArXiv": "1706.03762",
    "DOI": "10.48550/arXiv.1706.03762",
    "CorpusId": 13756489
  }
}
```

```bash
# 引用语境 + 引用意图（引用核查的关键）
curl "https://api.semanticscholar.org/graph/v1/paper/204e.../citations?fields=title,contexts,intents,isInfluential&limit=2"
```

```json
{
  "offset": 0,
  "next": 2,
  "data": [
    {
      "citingPaper": { "paperId": "...", "title": "..." },
      "contexts": ["... the Transformer architecture ..."],
      "intents": ["methodology"],
      "isInfluential": true
    }
  ]
}
```

返回结构多为 `{offset, next, data}`；`fields` 是白名单式裁剪，不传则只返回少量默认字段。

### 6.5 特色与坑

- **`contexts`（引用原句）和 `intents`（methodology/background 等）是引用核查的杀手锏**，可直接支撑“引用是否支持该论断”。
- `isInfluential` 是模型判断，不等于事实，不能单独作为正确性证据。
- 推荐接口实测对 `Attention` 返回 `{"recommendedPapers": []}`（HTTP 200），建议视为不可靠/待观察。
- `/paper/batch` 对个别合法 DOI 返回 `null`，必须容错。
- 引用计数与 OpenAlex 差异很大（同一篇 Attention：S2 约 20.7 万，OpenAlex 约 13.0 万），**跨库引用数不可直接比较**，只能用于各自库内排序。

### 6.6 Agent 集成建议

- 用 `paper/search/bulk` 做宽召回，`paper/{id}` 做详情，`citations?fields=contexts,intents` 做证据链。
- 必须申请 key，并在客户端做串行队列（1 RPS）+ 指数退避；建议本地缓存 `paperId → 元数据/引用`，避免重复请求。
- 适合作为“主检索 + 引用语境”接口；不适合做大规模批量下载（应改用 Datasets API 或 OpenAlex）。

---

## 7. OpenAlex

### 7.1 功能定位

开放学术知识图谱，覆盖 works / authors / sources / institutions / topics / publishers / funders / locations，含引用、参考文献、OA 位置、主题分类、全文链接。默认 core 语料约 2.95 亿 works。

### 7.2 认证与配额（2026 年重要变化）

以 2026-12 实测响应头与官方计费说明为准：

- **无 key**：每天 **$0.10** 预算，且与同 IP 的所有匿名调用者共享（响应头 `x-ratelimit-limit-usd: 0.1`、`x-ratelimit-remaining-usd: ...`）。
- **免费 key**：每天 **$1** 预算（10 倍），且 **cursor 翻页超过第一页必须带 key**。
- 速率：无 key 10 req/s，免费 key 30 req/s；复杂布尔搜索、宽 `|` 过滤、语义搜索单独 1–2 req/s。
- 计费（按次）：单条 `/works/W...` **免费**；list 请求 `$0.0001`；`search=` 请求 `$0.001`；rerank 另加 `$0.001`；PDF 下载 `$0.01`。
- 取 key：`POST https://api.openalex.org/api-keys -d '{"email":"..."}'`，需用户点邮件激活；也可用 `?api_key=` 或 `Authorization: Bearer`。

> 旧教程中的 “`mailto` 进 polite pool、每天 10 万次” 已不适用；如果课程环境沿用旧文档，需要特别注意。

### 7.3 核心端点与查询语法

Base：`https://api.openalex.org`

```bash
# 检索（注意参数是 snake_case）
curl "https://api.openalex.org/works?search=attention%20is%20all%20you%20need&per-page=2&select=id,title,doi,cited_by_count"

# 单条（免费）
curl "https://api.openalex.org/works/https://doi.org/10.48550/arXiv.1706.03762?select=id,doi,title,publication_year,cited_by_count,referenced_works_count,ids"

# 参考文献（逐条含 raw_reference_string 与 work_id）
curl "https://api.openalex.org/works/W2963403868/references?per-page=2"
```

**分页**

- `page` + `per_page`（≤100，且 `page * per_page` ≤10000）。
- 深翻用 `cursor=*` + `meta.next_cursor`（需 key）。

**过滤**

- `filter=publication_year:2024,is_oa:true`
- `filter=type:article|book`
- `filter=cited_by_count:>100`
- `filter=doi:a|b|c`（≤100 个 OR）
- `filter=cites:W...`（谁引用了它）

**字段裁剪与聚合**

- `select=` 只返回指定字段。
- `group_by=` 做聚合。
- `sample=` 随机抽样。

**ID**：`W...`（work）、`A...`（author）、`S...`（source）、`I...`（institution）、`T...`（topic），以及 DOI / PMID / arXiv（在 `ids` 中）。

### 7.4 特色与坑

- **`abstract_inverted_index`**：摘要以“词 → 位置数组”存储，需客户端还原词序（OpenAlex 规避版权的方式）。
- **两段式查询**：不能按作者名直接过滤，必须先 `/authors?search=` 拿 `A...`，再 `filter=authorships.author.id:A...`。
- **计数差异**：同一篇 Attention，S2 报 207249 次引用，OpenAlex 报 129949，且 `referenced_works_count` 为 94、S2 为 41。跨库比对引用数没有意义，只用于排序/召回。
- `per_page=200` 是遗留行为，官方上限 100。
- OpenAlex 已缓存 6000 万+ OA 论文的 PDF 与 GROBID TEI XML（`content.openalex.org/works/{id}.pdf`，$0.01/篇），可与 GROBID 章节直接呼应。

### 7.5 Agent 集成建议

- 单条 work 查询免费，适合按 DOI/arXiv ID 精确取题录、OA 链接、`referenced_works`。
- 列表/搜索查询要控制预算：优先 `select`、优先单条、少用 `search=`。
- 深翻页必须带 key；大规模数据建议用快照（snapshot）而非逐页爬。

---

## 8. GROBID

### 8.1 功能定位

把 PDF 解析为结构化 TEI XML——页眉元数据（标题/作者/机构/摘要）、参考文献抽取与解析、正文分节、引用上下文识别、PDF 坐标。**它不做检索、不做引文网络**，只做“PDF → 结构化文本”。

### 8.2 认证与部署

- 无认证、无配额概念，**完全自部署**（Docker / Java）。
- 性能：8 线程下 header 约 36 PDF/s，全文约 2.5 PDF/s；单机可跑到约 10 PDF/s。

```bash
docker pull grobid/grobid:0.9.1-full   # 含 DL 模型，约 8GB，建议 GPU
# 或 grobid/grobid:0.9.1-crf           # 仅 CRF，约 500MB，CPU 友好
docker run --rm --init --ulimit core=0 -p 8070:8070 grobid/grobid:0.9.1-crf
curl http://localhost:8070/api/isalive   # 200 = 就绪；/api/health 为 readiness
```

### 8.3 核心端点

所有端点均为 `POST multipart/form-data`，文件字段名 `input`。

```bash
curl -H "Accept: application/xml" --form input=@paper.pdf \
  http://localhost:8070/api/processFulltextDocument \
  --form consolidateCitations=1 \
  --form includeRawCitations=1 \
  --form teiCoordinates=biblStruct
```

| 端点 | 输出 |
|---|---|
| `/api/processHeaderDocument` | 页眉元数据（可 `Accept: application/x-bibtex`） |
| `/api/processFulltextDocument` | header + body + references 全 TEI |
| `/api/processReferences` | 仅参考文献列表 |
| `/api/processCitation` / `/api/processCitationList` | 单条/多条裸引用字符串解析（无需 PDF） |
| `/api/processDate`、`/api/processHeaderNames`、`/api/processAffiliations` | 日期/人名/机构规范化 |

**关键参数**

- `consolidateHeader` / `consolidateCitations`：`0` 不补全、`1` 合并 Crossref/biblio-glutton 元数据、`2` 只补 DOI。
- `includeRawCitations=1`：保留原始引用串。
- `teiCoordinates=figure|biblStruct|ref|persName`：输出 PDF 包围盒。
- `segmentSentences=1`、`start`/`end`：分句、限定页范围。

### 8.4 特色与坑

- 输出是 **TEI XML**，结构丰富但解析成本高；Python 客户端可转 Markdown/JSON（有损，坐标会丢）。
- `consolidateCitations=1` 会外部调用 Crossref，**离线环境会变慢或失败**；批量时应设 0 或改用 biblio-glutton。
- 扫描版 PDF 无文本层会报 `NO_BLOCKS`；线程打满返回 503，官方建议等待 5–10 秒重试。
- 内存：header 约 2GB、引用约 3GB、全文约 4GB。
- **对本课程最省事的路径**：不部署 GROBID，直接取 OpenAlex 已缓存的 GROBID TEI（若有 OA 全文）。

### 8.5 Agent 集成建议

- 若作业已有 PDF 语料，Docker 起一个 `-crf` 镜像即可；但集成成本最高，建议作为可选增强，而非主链路。
- 需要引用上下文时，优先 `/api/processFulltextDocument` 的 `<ref>` / `<biblStruct>` 与正文 `<div>`；需要坐标时加 `teiCoordinates`。
- 批量处理要控制并发，避免 503；对失败文件做重试队列。

---

## 9. arXiv API

### 9.1 功能定位

预印本检索与元数据（标题、作者、摘要、分类、DOI、journal_ref、PDF 链接）。**无引用网络、无被引数据**。

### 9.2 认证与限流

- 无需 key、无需邮箱。
- 官方 ToU：**每 3 秒最多 1 个请求，且只允许单连接**；结果按天更新，鼓励缓存。
- 商用项目需先阅读品牌与 API 政策，不得暗示 arXiv 背书。

### 9.3 核心端点与查询语法

Base：`https://export.arxiv.org/api/query`（`http://` 同样可用）。

```bash
# 标题精确检索
curl "https://export.arxiv.org/api/query?search_query=ti:%22attention+is+all+you+need%22&max_results=2&sortBy=submittedDate&sortOrder=descending"

# 按 ID 精确取
curl "https://export.arxiv.org/api/query?id_list=1706.03762"
```

**参数**

- `search_query`、`id_list`（逗号分隔，可带版本 `v2`）。
- `start`（0 基）、`max_results`（单次 ≤2000，总量 ≤30000）。
- `sortBy=relevance|lastUpdatedDate|submittedDate`、`sortOrder=ascending|descending`。

**`search_query` 语法**

- 字段前缀：`ti`（标题）、`au`（作者）、`abs`（摘要）、`co`（comment）、`jr`（journal ref）、`cat`（分类）、`rn`（arXiv ID）、`all`（全部）。
- 布尔：`AND`、`OR`、`ANDNOT`。
- 短语：`%22...%22`；括号：`%28 %29`。
- 日期：`submittedDate:[202301010600+TO+202401010600]`。

### 9.4 响应结构（Atom XML）

```xml
<feed xmlns="http://www.w3.org/2005/Atom"
      xmlns:arxiv="http://arxiv.org/schemas/atom">
  <opensearch:totalResults>36</opensearch:totalResults>
  <entry>
    <id>http://arxiv.org/abs/1706.03762</id>
    <published>2017-06-12T17:57:34Z</published>
    <updated>...</updated>
    <title>...</title>
    <summary>...</summary>
    <author><name>Ashish Vaswani</name></author>
    <link title="pdf" href="http://arxiv.org/pdf/1706.03762" rel="related"/>
    <arxiv:primary_category term="cs.CL"/>
    <arxiv:doi>10.48550/arXiv.1706.03762</arxiv:doi>   <!-- 可选 -->
    <arxiv:journal_ref>...</arxiv:journal_ref>          <!-- 可选 -->
  </entry>
</feed>
```

### 9.5 特色与坑

- 返回 **Atom XML** 而非 JSON，需 XML 解析。
- `<title>` 有换行与多余空白，需清洗。
- `arxiv:doi` / `journal_ref` 常缺失。
- `updated` 是版本更新时间，不是发表日期。
- 错误也以 Atom feed 返回，需检查 `<entry><title>Error</title>`。
- 单次 3 万条会耗时 2 分钟以上、响应 15MB+。
- 超过 1000 条建议缩小查询或改用 OAI-PMH。

### 9.6 Agent 集成建议

- 只做“已知 arXiv ID/标题 → 规范元数据”的兜底，3 秒节流下不适合做批量召回。
- 用 `id_list` 做批量精确查询比 `search_query` 更稳定；对结果做本地缓存。

---

## 10. 四接口对比与选型建议

### 10.1 对比表

| 维度 | S2 | OpenAlex | GROBID | arXiv |
|---|---|---|---|---|
| 类型 | 商业学术图谱 API | 开放知识图谱 API | PDF 解析工具（可自部署） | 预印本检索 API |
| 是否需部署 | 否 | 否 | **是**（Docker/Java） | 否 |
| 数据覆盖 | 2.14 亿论文、24.9 亿引用 | ~2.95 亿 works（core），全学科 | 取决于输入 PDF | 约 250 万预印本，以物理/CS/数学为主 |
| 引文网络 | **强**：citations/references + contexts/intents | 强：references、`cites:`、计数 | 仅从 PDF 抽取参考文献 | **无** |
| PDF 解析 | 有 `/full-document`（云端） | 提供 OA PDF 与缓存的 GROBID TEI | **核心能力**，TEI + 坐标 | 只给 PDF 链接，不解析 |
| 限流 | 匿名共享池（实测频繁 429）；key 1 RPS | 无 key $0.10/天共享、10 rps；key $1/天、30 rps | 自建，受 CPU/内存限制，503 表示线程满 | 1 req / 3s，单连接 |
| 认证 | `x-api-key` | `api_key` / Bearer | 无 | 无 |
| 适合场景 | 引用核查、引用语境、推荐、语义检索 | 大规模元数据、跨库 ID 对齐、OA 全文 | 本地 PDF 深度结构化 | 预印本精确元数据、最新版本 |

### 10.2 面向“自主引用查找 Agent”的选型建议

1. **主检索 + 引文网络：S2**
   - `paper/search/bulk` 召回，`citations?fields=contexts,intents,isInfluential` 做“引用是否支撑论断”的证据链。
   - 四者中唯一直接给引用语境的接口。
   - 代价：必须申请 key，1 RPS，需串行队列 + 退避。

2. **元数据补全与 ID 对齐：OpenAlex**
   - 单条查询免费，适合按 DOI/arXiv ID 精确取题录、OA 链接、`referenced_works`。
   - 注意预算与 `abstract_inverted_index` 还原。

3. **本地 PDF：GROBID**
   - 课程作业若已有 PDF 语料，Docker 起一个 `-crf` 镜像即可。
   - 集成成本最高，建议作为可选增强，而非主链路。

4. **arXiv**
   - 只做“已知 ID/标题 → 规范元数据”的兜底。
   - 3 秒节流下不适合做批量召回。

**推荐组合**：

```
S2（检索 + 引用语境）
  → OpenAlex（元数据 / ID 校验 / OA 全文）
  → GROBID（仅对本地 PDF 按需）
  → arXiv（预印本兜底）
```

### 10.3 与四个参考项目的对应关系

- **OpenScholar** 已经在用 S2 + arXiv（ar5iv）+ PubMed；它证明了“S2 检索 → BGE 重排 → 带引用生成”的可行性，但没有利用 S2 的 `contexts/intents`。
- **paper-qa** 用 S2/Crossref/OpenAlex 做元数据增强，证明“本地 PDF + 外部元数据”可以组合；它没有用 GROBID，PDF 解析走 pymupdf/docling。
- **scicite** 的数据直接来自 S2 的引用句（`citingPaperId/citedPaperId`），说明 S2 的 `contexts` 可以批量构造引用意图训练/评测数据。
- **STORM** 只用 web search，不涉及学术 API；它的引用编号重映射逻辑与具体检索源无关，可以平移到任何引用 Agent。

### 10.4 面向“著名学者引用调研”作业的落地映射

结合本课程作业的目标（给定学者 → 代表作 → 后续被引论文 → 正文语境核查 → 正向影响力证据表），四个接口可以这样分工：

| 作业环节 | 首选接口/方法 | 具体做法 | 兜底/注意 |
|---|---|---|---|
| 学者消歧 | OpenAlex Authors + ORCID；S2 Author | OpenAlex `authors?search=` 或 `filter=orcid:` 拿 `A...`；S2 用 `author/search` 拿 `authorId`，再取 `author/{id}/papers` | 同名作者必须结合机构、ORCID、主页、合作者网络交叉验证；不能只凭姓名 |
| 代表作筛选 | S2 / OpenAlex | 按 `citationCount`、年份、主题、作者排序取 top-N；保留筛选规则与阈值 | 高被引不等于实质影响；代表作名单要可解释 |
| 后续被引检索 | **S2 `paper/{id}/citations`** | `fields=title,year,authors,contexts,intents,isInfluential,externalIds`，直接拿到引用原句与意图 | 匿名限流；分页 `offset/next`；跨库引用数不可比 |
| 被引论文元数据 | OpenAlex 单条 work | 用 DOI/arXiv ID 取题录、OA 链接、`referenced_works`；单条免费 | `abstract_inverted_index` 需还原 |
| 正文核查 | OpenAlex OA PDF / arXiv PDF / GROBID | 优先找 OA 版本；本地 PDF 用 GROBID `processFulltextDocument` 抽 `<ref>` 与正文段落；无全文则标记“未知” | 扫描版 `NO_BLOCKS`；`consolidateCitations=1` 离线会慢 |
| 引用性质判定 | S2 `intents` + scicite + LLM/NLI | 先用 `intents`/`contexts` 粗筛 method/result 类；再用 scicite 三分类或 LLM 判断“采用/扩展/背景/负向”；最后做支持度校验 | `isInfluential` 只是模型判断；不能把“仅数据复用”写成“采用方法” |
| 高影响力引用者识别 | OpenAlex Authors + 公开头衔信息 | 查引用者机构、h-index、Fellow/院士等头衔；注意“共同作者 ≠ 个人评价” | 头衔信息需可追溯来源，不能凭模型记忆 |
| 证据记录 | 自定义 JSON/CSV | 每条记录至少含：证据 ID、目标论文 ID、引用论文 ID、引用原句、章节/位置、来源 URL、所读版本、引用性质、核验状态、判断依据 | 同一论文多版本/多处的引用去重；未取得全文与“无引用”要分开记 |

**关键实现判断**

1. **引用方向不能反**：作业调研的是目标学者论文的**被引**（`citations`），不是其论文的参考文献（`references`）。S2 的 `citations` 与 OpenAlex 的 `cites:` 都指向“谁引用了它”。
2. **“正文核查”不能只靠摘要**：S2 的 `contexts` 是引用原句，但仍可能过短；需要下载被引论文全文，用 GROBID 或 PDF 解析取引用所在段落/章节，才能区分“方法采用”“结果对比”“背景提及”。
3. **正向判定要克制**：建议采用“证据等级”而不是单一分数：`明确采用/扩展` > `明确正面评价` > `仅数据复用` > `背景提及` > `负向/局限` > `全文未知`。只有前两类进入正向影响力统计，后两类单独列出。
4. **限流是系统设计的一部分**：S2 1 RPS、arXiv 1/3s、OpenAlex 预算制，决定了 Agent 必须做缓存、去重、批量化与失败重试；报告中也应如实说明覆盖缺口。

---

## 附录 A：核验说明与未验证项

- **仓库部分**：所有路径/行号均来自当前本地 checkout；README 中的命令与实际 argparse 参数不一致处已在 1.6 节标注。
- **S2**：核验时 `/paper/{id}`、`/citations`、`/references`、`/paper/batch` 可用；`/paper/search`、`/snippet/search` 持续 429。端点名与参数取自官方 Swagger（`https://api.semanticscholar.org/graph/v1/swagger.json`）。
- **S2 推荐接口**：对 `Attention` 返回空数组，原因未明，标注为观察到的异常。
- **OpenAlex**：计费/预算模型为 2026 年新行为，已由响应头与官方 `help.openalex.org` 双向确认；旧教程中的 `mailto` polite pool 已不适用。
- **GROBID**：**未实机验证**。本机无 Docker，官方 HuggingFace 演示空间休眠；端点、参数、镜像标签均来自 readthedocs（0.9.1），未跑通实际 PDF。正式使用前应在本地启动容器，用一篇论文验证 `processFulltextDocument` 的 TEI 结构与耗时。
- **arXiv**：已实测 `export.arxiv.org/api/query` 的检索与 `id_list` 查询；Atom 字段以官方文档与实际响应为准。
- **引用计数**：S2 与 OpenAlex 对同一论文的引用数差异很大，跨库不可比；本报告中的数字仅用于说明差异，不作为事实基准。

## 附录 B：最小命令速查

```bash
# S2：单篇 + 字段裁剪
curl "https://api.semanticscholar.org/graph/v1/paper/ARXIV:1706.03762?fields=title,year,citationCount,externalIds"

# S2：引用语境
curl "https://api.semanticscholar.org/graph/v1/paper/ARXIV:1706.03762/citations?fields=title,contexts,intents,isInfluential&limit=5"

# OpenAlex：检索
curl "https://api.openalex.org/works?search=attention%20is%20all%20you%20need&per-page=5&select=id,title,doi,cited_by_count"

# OpenAlex：单条
curl "https://api.openalex.org/works/https://doi.org/10.48550/arXiv.1706.03762?select=id,doi,title,publication_year,ids"

# GROBID：全文 TEI
curl -H "Accept: application/xml" --form input=@paper.pdf \
  "http://localhost:8070/api/processFulltextDocument?consolidateCitations=0&includeRawCitations=1"

# arXiv：按 ID
curl "https://export.arxiv.org/api/query?id_list=1706.03762"

# arXiv：标题检索
curl "https://export.arxiv.org/api/query?search_query=ti:%22attention+is+all+you+need%22&max_results=2"
```
