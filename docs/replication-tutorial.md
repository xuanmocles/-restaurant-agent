# 《电商问数（shopkeeper-agent）》源码精读与“从设计到落地”复刻教程

> 面向软件工程学生。目标：读懂本项目 **为什么这样设计**、**每一层在做什么**、**数据如何流动**，然后照着同一套骨架，做出一个属于你自己的智能体项目。

---

## 0. 先花 3 分钟抓住项目的本质

这个项目本质上解决一个问题：

> 业务同学不会写 SQL，数据分析同学记不住所有表结构、字段含义、指标口径和真实取值。能不能让用户用自然语言提问，系统自己检索“该用哪些表和字段、按哪个指标口径计算”，再生成 SQL、校验、执行并流式返回结果？

本项目把答案拆成**两条主线**：

| 主线 | 解决的问题 | 产物 |
| --- | --- | --- |
| 1. 元数据知识库构建 | “模型怎么知道库里有什么表、字段、指标、取值？” | MySQL（权威元数据）+ Qdrant（字段/指标向量）+ Elasticsearch（真实取值全文索引） |
| 2. 自然语言问数 Agent | “拿到问题后怎么稳定地把自然语言变成 SQL 并执行？” | LangGraph 编排的多阶段工作流 + FastAPI SSE + React 前端 |

一句话概括它的设计哲学：

> **不要让大模型“裸写 SQL”，而是先构建领域知识库，再让模型在检索出来的、受约束的上下文里做选择、生成和修正。**

所有代码（后端 65 个 Python 文件约 2500 行，前端约 900 行）都是为这句话服务的。

---

## 1. 技术栈与分工

| 角色 | 技术 | 在这个项目里承担什么 |
| --- | --- | --- |
| 教学数仓 | MySQL（`dw` 库） | 模拟电商事实表/维度表，是“要被查询的数据” |
| 元数据库 | MySQL（`meta` 库）+ SQLAlchemy | 保存权威结构：表、字段、指标、字段-指标关系 |
| 语义召回 | Qdrant | 保存“字段”“指标”的向量点，用语义相似度召回 |
| 全文召回 | Elasticsearch + IK 分词 | 保存字段真实取值（华北、黄金会员等），解决“值域匹配” |
| Embedding | TEI + BAAI/bge-large-zh-v1.5 | 把字段名/描述/别名/问题文本变成 1024 维向量 |
| 关键词抽取 | jieba（TF-IDF + 词性过滤） | 从中文问题里先抽第一轮关键词 |
| Agent 编排 | LangGraph | 用图把“抽取-召回-合并-过滤-生成-校验-执行”串成工作流 |
| LLM 接入 | LangChain（LCEL + OpenAI 兼容接口） | 关键词扩展、表/指标过滤、SQL 生成、SQL 修正 |
| API | FastAPI | 路由、依赖注入、应用生命周期 |
| 流式协议 | SSE（`text/event-stream`） | 实时把 progress / result / error 推给前端 |
| 前端 | React + Vite + Tailwind + TypeScript | 聊天式问数界面 + 节点流程动画 + 结果表格 |
| 配置 | OmegaConf + dataclass + YAML | 基础设施配置和领域元数据配置分开管理 |
| 日志/链路 | loguru + ContextVar | 每个请求注入 `request_id`，并发下日志不串 |
| 工程规范 | uv / pnpm / ruff / pre-commit | 依赖、格式与提交检查 |

注意：配置文件里的 LLM 是“OpenAI 兼容接口”，README 与本地配置示例可能不同，你换 `model_name/base_url/api_key` 即可。

---

## 2. 目录结构解剖（每个目录为什么存在）

```text
shopkeeper-agent/
├── main.py                        # FastAPI 入口：挂 lifespan + router + request_id 中间件
├── pyproject.toml                 # Python 依赖（uv 管理）
├── conf/
│   ├── app_config.yaml            # 基础设施配置：日志/MySQL/Qdrant/ES/Embedding/LLM
│   └── meta_config.yaml           # 【领域知识配置】：声明要纳管哪些表、字段、指标、别名
├── docker/
│   ├── docker-compose.yaml        # MySQL/ES/Kibana/Qdrant/TEI 一键启动
│   ├── mysql/meta.sql             # 元数据库建表 DDL
│   ├── mysql/dw.sql               # 教学数仓建表 + 造数
│   └── elasticsearch/             # 内置 IK 中文分词插件的 ES 镜像
├── prompts/                       # 【提示词资产】：按文件名加载，集中管理
│   ├── generate_sql.prompt
│   ├── correct_sql.prompt
│   ├── filter_table_info.prompt
│   ├── filter_metric_info.prompt
│   └── extend_keywords_for_{column,metric,value}_recall.prompt
├── app/
│   ├── conf/
│   │   ├── app_config.py          # 把 YAML 变成类型化 dataclass 单例 app_config
│   │   └── meta_config.py         # meta_config.yaml 的类型定义
│   ├── entities/                  # 纯业务对象（dataclass）
│   │   ├── table_info.py          #   表：id/name/role/description
│   │   ├── column_info.py         #   字段：id/name/type/role/examples/alias/table_id
│   │   ├── metric_info.py         #   指标：id/name/description/relevant_columns/alias
│   │   ├── value_info.py          #   取值：id/value/column_id
│   │   └── column_metric.py       #   关系：column_id + metric_id
│   ├── models/                    # SQLAlchemy ORM 模型（与 meta 库 4 张表一一对应）
│   ├── clients/                   # 客户端管理器（单例，只在 init() 里建连接）
│   │   ├── mysql_client_manager.py      # 同一份代码管 meta / dw 两套库
│   │   ├── qdrant_client_manager.py
│   │   ├── es_client_manager.py
│   │   └── embedding_client_manager.py
│   ├── repositories/              # 【数据访问层】
│   │   ├── mysql/meta/            #   权威元数据：实体 -> Mapper -> ORM 入库；运行时按 id 补全
│   │   │   └── mappers/           #   实体与 ORM 模型的双向转换
│   │   ├── mysql/dw/              #   教学数仓：show columns / distinct 取值 / EXPLAIN / 执行
│   │   ├── qdrant/                #   字段、指标各自一个 collection：建集合/批量 upsert/相似检索
│   │   └── es/                    #   字段取值 index：mapping/IK 分词/bulk 写入/match 检索
│   ├── services/
│   │   ├── meta_knowledge_service.py  # 主线一：组织元数据构建
│   │   └── query_service.py           # 主线二：包装一次 LangGraph 执行并转 SSE
│   ├── agent/
│   │   ├── graph.py               # 图的装配：节点 + 边 + 条件边，编译为全局 graph
│   │   ├── state.py               # State：节点间共享的业务中间结果（TypedDict）
│   │   ├── context.py             # Context：本次图执行的外部依赖（仓储/客户端）
│   │   ├── llm.py                 # 全局复用的 ChatModel
│   │   └── nodes/                 # 每个节点只做一件清晰的事（见第 5 节）
│   ├── api/
│   │   ├── lifespan.py            # 启动 init 客户端 / 关闭 close 客户端
│   │   ├── dependencies.py        # 请求级 Session + Repository + Service 的依赖组装
│   │   ├── routers/query_router.py
│   │   └── schemas/query_schema.py
│   ├── core/
│   │   ├── context.py             # ContextVar 存放 request_id
│   │   └── log.py                 # loguru 配置，日志里注入 request_id
│   ├── prompt/prompt_loader.py    # 按逻辑名读取 prompts/*.prompt
│   └── scripts/build_meta_knowledge.py  # 元数据构建的命令行入口
└── frontend/                      # 见第 8 节
```

观察它的分层原则，这是最值得模仿的地方：

1. **基础设施配置在 `conf/`，业务领域配置也在 `conf/`，但文件分开**（app_config vs meta_config）。
2. **连接对象由 Client Manager 统一管生命周期**：初始化很重，所以放在应用 lifespan / 构建脚本入口，不在模块导入时创建。
3. **业务对象先变成 dataclass 实体**，入库时才通过 Mapper 转成 ORM 模型；仓储不直接暴露 ORM。
4. **仓储只描述“数据怎么读写”，Service 决定“业务顺序”**，API 层再通过依赖注入把这些对象组装起来。
5. **Agent 节点不 import 全局仓储，而是从 `runtime.context` 拿依赖**，便于测试与复用。

---

## 3. 领域模型设计：先想清楚“要纳管什么”

本项目把企业问数最需要的知识抽象成 4 类对象：

### 3.1 表（Table）

- `role = dim / fact`：维表 / 事实表
- `description`：表业务含义
- 真实表结构在数仓中，元数据表只记录“纳管声明”。

### 3.2 字段（Column）

- `id = 表名.字段名`，全库唯一且稳定，是跨 MySQL/Qdrant/ES 的统一主键
- `role = primary_key / foreign_key / measure / dimension`
- `examples`：从数仓抽样的真实值
- `alias`：中文业务别名，例如 `order_amount` 的别名是“销售额/订单金额/收入”
- `type` 从数仓 `show columns` 真实读取，不在配置里手写

### 3.3 指标（Metric）

- `relevant_columns`：指标依赖哪些字段，例如 GMV 依赖 `fact_order.order_amount`
- 指标告诉模型“口径是什么”，依赖字段告诉模型“怎么算”

### 3.4 字段取值（Value）

- `id = 字段id.取值`，例如 `dim_region.region_name.华北`
- 用真实取值帮模型写出正确的 `WHERE` 条件（`华北` 而不是 `华北地区`）

### 3.5 三种存储的职责切分

这是本项目最核心的设计决策：

| 存储 | 保存什么 | 为什么 | 谁来读写 |
| --- | --- | --- | --- |
| Meta MySQL | 表/字段/指标/关系，结构化权威数据 | 需要精确查询、事务、补全 | MetaMySQLRepository |
| Qdrant（2 个 collection） | 字段、指标的名称/描述/别名的向量 | 用户问法是“语义”，要按相似度召回 | Column/MetricQdrantRepository |
| Elasticsearch | 字段真实取值 | 枚举值需要分词与关键词命中，用 IK 做中文匹配 | ValueESRepository |

MySQL 是“事实源”，Qdrant/ES 是“检索投影”。所有结果都带同一个业务 id，召回后可以回 MySQL 补全细节。重新构建时按稳定 id 覆盖写入，所以**构建可重复执行**。

> 一个字段在 Qdrant 里可能拆成多个 point：`字段名` 一个向量点、`字段描述` 一个、每个 `别名` 各一个，payload 都指向同一份 ColumnInfo。这样无论用户怎么叫它，都能命中。

---

## 4. 配置系统：为什么需要两份 YAML

`app_config.yaml`：环境相关，例如数据库地址、密钥、日志级别。
`meta_config.yaml`：领域相关，描述“这次要往知识库里装什么”，例如：

```yaml
tables:
  - name: dim_region
    role: dim
    description: 地区维度表
    columns:
      - name: region_name
        role: dimension
        description: 订单所属的大区名称
        alias: [地区, 区域, 大区]
        sync: true        # true 表示真实取值要同步进 ES
metrics:
  - name: GMV
    description: 所有订单成交金额总和
    relevant_columns: [fact_order.order_amount]
    alias: [成交总额, 订单总额]
```

关键点：

1. **配置即知识**：加一张表、一个指标，不需要改 Python 代码，改 YAML 后重新构建即可。
2. `sync` 决定要不要把字段取值倒进 ES（省得把主键、金额这类值也建全文索引）。
3. 加载时用 `OmegaConf.structured(AppConfig)` 做 schema 校验，然后 merge 成类型化 dataclass，整项目共享 `app_config` 单例。
4. 密钥不写进 YAML，用 `${oc.env:LLM_API_KEY}` + `.env` 解决。

---

## 5. Agent 工作流精读（项目的心脏）

### 5.1 State 与 Context 的分工（LangGraph 最重要的概念）

```python
class DataAgentState(TypedDict):
    query: str
    keywords: list[str]
    retrieved_column_infos: list[ColumnInfo]
    retrieved_metric_infos: list[MetricInfo]
    retrieved_value_infos: list[ValueInfo]
    table_infos: list[TableInfoState]
    metric_infos: list[MetricInfoState]
    date_info: DateInfoState
    db_info: DBInfoState
    sql: str
    error: str

class DataAgentContext(TypedDict):
    column_qdrant_repository: ColumnQdrantRepository
    embedding_client: HuggingFaceEndpointEmbeddings
    metric_qdrant_repository: MetricQdrantRepository
    value_es_repository: ValueESRepository
    meta_mysql_repository: MetaMySQLRepository
    dw_mysql_repository: DWMySQLRepository
```

设计理由：

- **State** 放“会参与图节点合并、需要被记录/展示的业务数据”。
- **Context** 放“一次执行内复用的外部依赖（仓储、客户端）”，不参与 state 合并。
- 连接类对象不塞进 State，避免序列化/合并出问题，也方便每个请求用不同的仓库。

### 5.2 完整节点图

```text
START
  └─> extract_keywords ────────────── 并行 ───────────────────────┐
        ├─> recall_column  （Qdrant 字段向量召回）                │
        ├─> recall_metric  （Qdrant 指标向量召回）                │
        └─> recall_value   （Elasticsearch 取值全文召回）         │
        ┌──────────────────────────────────────────────────────────┘
        ▼
  merge_retrieved_info ──> 并行: filter_table + filter_metric
        ▼
  add_extra_context ──> generate_sql ──> validate_sql
                                               │
                    error 为空 ──────────────► run_sql ──> END
                    error 非空 ──► correct_sql ──> run_sql ──> END
```

### 5.3 每个节点“负责什么 + 访问什么 + 输出什么”

| 节点 | 一句话职责 | 外部依赖 | 写回 State |
| --- | --- | --- | --- |
| extract_keywords | jieba 按词性抽关键词，并把完整问题兜底加入 | 无（纯本地） | keywords |
| recall_column | LLM 把问题扩展成“字段语义词”→ embedding → Qdrant 检索 → 按 column_id 去重 | LLM、Embedding、Qdrant | retrieved_column_infos |
| recall_metric | 同上，但面向“指标概念”，检索指标 collection | LLM、Embedding、Qdrant | retrieved_metric_infos |
| recall_value | LLM 扩展成“可能出现在字段值里的词”→ ES match 检索 | LLM、ES | retrieved_value_infos |
| merge_retrieved_info | 合并三路结果：补指标依赖字段、把真实取值并入 examples、按表分组、补主外键、回表取表信息 | Meta MySQL | table_infos / metric_infos（统一为 State 结构） |
| filter_table | 把表/字段候选 YAML 化交给 LLM，模型只返回“保留哪些”，程序负责裁剪 | LLM | table_infos（裁剪后） |
| filter_metric | 同上，模型返回指标名数组，程序裁剪 | LLM | metric_infos（裁剪后） |
| add_extra_context | 补当前日期/星期/季度 + 数据库方言/版本 | DW MySQL | date_info / db_info |
| generate_sql | 用完整上下文生成纯文本 SQL | LLM | sql |
| validate_sql | `EXPLAIN` 让数据库真实解析 SQL，错误写进 error 而非抛异常 | DW MySQL | error（None 或错误串） |
| correct_sql | 仅当 error 非空时进入：结合原问题+原 SQL+报错做最小修正 | LLM | sql |
| run_sql | 执行最终 SQL，把行数据作为 result 事件流出去 | DW MySQL | （通过 writer 输出） |

### 5.4 值得抄的三个“防幻觉”设计

1. **召回不等于够用**：`merge_retrieved_info` 会补齐三类“模型容易漏、但 SQL 必需”的信息——指标依赖字段、主外键、真实取值。这一步把“猜”变成“给”。
2. **LLM 只做选择题，程序做判断题**：filter 节点让模型返回 JSON 选择结果，然后由 Python 从原始结构里裁剪，不允许模型重写 schema。
3. **校验交给真实数据库**：生成 SQL 后先 `EXPLAIN`；只有校验失败才进 correct_sql。修正时把原问题、原 SQL、数据库报错、完整上下文一起给模型，并要求“最小必要修改”。

### 5.5 节点模板（复刻时每个节点照这个骨架写）

```python
async def your_node(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    writer = runtime.stream_writer
    writer({"type": "progress", "step": "节点名", "status": "running"})
    try:
        repo = runtime.context["your_repository"]   # 依赖从 context 拿
        # ... 业务逻辑，return 要写回 state 的字段
        writer({"type": "progress", "step": "节点名", "status": "success"})
        return {"some_key": some_value}
    except Exception as e:
        writer({"type": "progress", "step": "节点名", "status": "error"})
        raise
```

图装配：

```python
builder = StateGraph(state_schema=DataAgentState, context_schema=DataAgentContext)
builder.add_node("extract_keywords", extract_keywords)
builder.add_node("recall_column", recall_column)
...
builder.add_edge(START, "extract_keywords")
builder.add_edge("extract_keywords", "recall_column")   # 三条出边 = 并行
builder.add_conditional_edges(
    "validate_sql",
    path=lambda s: "run_sql" if s["error"] is None else "correct_sql",
)
graph = builder.compile()
```

---

## 6. 一条查询的完整生命周期（用例子跟一遍）

假设用户问：

> “统计 2025 年第一季度各大区的 GMV，并按 GMV 从高到低排序”

1. `extract_keywords`：jieba 抽出 `统计 / 第一季度 / 各大区 / GMV / 排序` 等，并保留完整问题。
2. 三路并行召回：
   - 字段路：LLM 把问题扩展为字段语义词（大区→区域/地区；GMV→成交金额），Embedding 后在 Qdrant 命中 `dim_region.region_name`、`fact_order.order_amount` 等。
   - 指标路：扩展成“成交总额/GMV”，Qdrant 指标集合命中 GMV，payload 里带着 `relevant_columns = [fact_order.order_amount]`。
   - 取值路：扩展出“华北/华东/华南…”等值，ES 里命中 `dim_region.region_name` 的取值。
3. `merge_retrieved_info`：
   - 以字段 id 去重；发现 GMV 依赖的 `order_amount` 没被字段召回命中，就从 Meta MySQL 补进来；
   - 把“华北”等真实值并入对应字段的 examples；
   - 按表分组得到候选表（fact_order、dim_region、dim_date 等），并为每张表补主外键；
   - 输出规整的 TableInfoState / MetricInfoState。
4. `filter_table`：LLM 从候选表/字段里选出真正需要的（fact_order + dim_region + dim_date 及日期、大区、金额字段）；程序裁剪。
5. `filter_metric`：LLM 只留下 GMV。
6. `add_extra_context`：注入“今天是几号、星期几、第几季度”以及 MySQL 版本/方言。
7. `generate_sql`：提示词里给出表结构（YAML）、指标口径、日期、方言，要求只输出纯 SQL。
8. `validate_sql`：`EXPLAIN` 真实解析；失败则把错误串放进 state。
9. 条件边：error 为空 → `run_sql`；error 非空 → `correct_sql` 最小修正，再进 `run_sql`。
10. `run_sql`：把 `list[dict]` 结果作为 `{"type":"result","data":[...]}` 写出。

SSE 事件序列大致是：

```text
data: {"type":"progress","step":"抽取关键词","status":"running"}
data: {"type":"progress","step":"抽取关键词","status":"success"}
... 并行三个 recall 的 running/success ...
data: {"type":"progress","step":"合并召回信息","status":"success"}
... filter / add context / generate / validate ...
data: {"type":"progress","step":"执行SQL","status":"success"}
data: {"type":"result","data":[{"大区":"华东","GMV":12345}, ...]}
```

前端就是根据这些 step 字符串，把 SVG 流程图节点逐个点亮。

---

## 7. API / SSE / 依赖注入：后端如何“接线”

### 7.1 生命周期

`lifespan` 在应用启动时初始化 5 类客户端，关闭时释放。客户端是应用级共享资源，Session 才是请求级资源。

### 7.2 依赖注入

`dependencies.py` 里每个依赖函数只做一件事：

```python
async def get_meta_session():
    async with meta_mysql_client_manager.session_factory() as session:
        yield session

async def get_meta_mysql_repository(
    session: Annotated[AsyncSession, Depends(get_meta_session)],
) -> MetaMySQLRepository:
    return MetaMySQLRepository(session)

async def get_query_service(
    meta_repo: Annotated[MetaMySQLRepository, Depends(get_meta_mysql_repository)],
    ...
) -> QueryService:
    return QueryService(...)
```

路由只声明自己需要 `QueryService`，FastAPI 递归组装。这样 HTTP 层完全不感知 MySQL/Qdrant/ES 细节。

### 7.3 SSE 流式封装

```python
async def query(self, query: str):
    state = DataAgentState(query=query)
    context = DataAgentContext(...)      # 放入本次请求的仓储
    try:
        async for chunk in graph.astream(state, context=context, stream_mode="custom"):
            yield f"data: {json.dumps(chunk, ensure_ascii=False, default=str)}\n\n"
    except Exception as e:
        yield f"data: {json.dumps({'type':'error','message':str(e)})}\n\n"
```

要点：

- `stream_mode="custom"` 会收集节点里 `writer(...)` 写的内容。
- 流已经发出后无法改 HTTP 状态码，所以全局异常也包装成一条 SSE error 消息。
- `default=str` 兜底日期等不可序列化类型；`ensure_ascii=False` 保留中文。

### 7.4 request_id 日志追踪

中间件在请求进入时 `uuid.uuid4()` 写入 `ContextVar`；loguru 通过 `logger.patch()` 把当前值注入每行日志。并发请求各拿各的 request_id，排查问题时有链路可查。

---

## 8. 前端：SSE 消费与流程可视化

前端目录：

```text
frontend/src/
├── App.tsx                  # 会话状态：消息列表、SSE 事件归并、发送/停止/清空
├── types/agent.ts           # AgentEvent = progress | result | error
├── lib/agentApi.ts          # fetch + ReadableStream + TextDecoder 解析 SSE
├── lib/format.ts            # 小工具
└── components/
    ├── StepRail.tsx         # 把节点状态画成流程图（running/success/error/pending）
    ├── ResultTable.tsx      # 把任意 list[dict] 归一化成表格
    ├── MessageBubble.tsx
    ├── Composer.tsx
    └── EmptyState.tsx
```

SSE 解析的核心写法（值得记住）：

```ts
const reader = response.body.getReader();
const decoder = new TextDecoder();
let buffer = "";
while (true) {
  const { value, done } = await reader.read();
  if (done) break;
  buffer += decoder.decode(value, { stream: true });
  const chunks = buffer.split(/\n\n/);
  buffer = chunks.pop() ?? "";
  for (const chunk of chunks) onEvent(parseSseChunk(chunk));
}
```

App.tsx 对每条 assistant 消息维护 `steps[]`：收到 progress 时 `upsertStep`（按 step 名替换状态），收到 result 时记录 `result` 并置为 done。停止功能用 `AbortController` 实现。

> 前端有一个隐含约定：流程图节点名（“抽取关键词”“召回字段信息”…）必须和后端 writer 里的 step 完全一致，否则 UI 无法点亮。这是前后端协作契约，复刻时建议把 step 名做成常量共享/注释。

---

## 9. “从设计到落地”复刻路线图（共 12 阶段）

下面每一阶段都给出：目标、要写的代码、验收标准、对应原项目位置。

### Phase 0：选领域、定义范围（最重要的一步）

- 选定一个**窄而真**的业务域（不要选“通用数据分析”，选“某类店铺/学校/医院/仓库”）。
- 画出 3~6 张表的星型模型：1~2 张事实表 + 维度表 + 时间维。
- 定义 5~15 个指标，每个指标写下：名称、口径、依赖字段、别名。
- 圈出“能力边界”：先不做多轮记忆、权限、图表，把它们留到增强阶段。

### Phase 1：工程骨架

- `uv init`，pyproject 加入 langgraph/langchain/qdrant-client/elasticsearch/sqlalchemy[asyncio]/asyncmy/fastapi[standard]/omegaconf/python-dotenv/loguru/jieba。
- 建立 `app/conf/app_config.py` + `conf/app_config.yaml`，跑通类型化配置加载。
- 配置 loguru、ContextVar、ruff + pre-commit。
- 验收：`uv run python -c "from app.conf.app_config import app_config; print(...)"` 能打印。

### Phase 2：基础设施

- 写 `docker/docker-compose.yaml`：MySQL（挂载 init.sql）、Qdrant、ES（带 IK）、可选 Embedding。
- 写你的 `dw.sql`（数仓建表 + 造数脚本）和 `meta.sql`（元数据库 DDL）。
- 验收：`docker compose up -d` 后，`SHOW TABLES` 能看到自己的表。

### Phase 3：业务实体与 ORM

- `entities/`：Table/Column/Metric/Value 的 dataclass，id 全部用稳定命名（表名、表.字段、指标名、字段.值）。
- `models/`：对应 DDL 的 ORM。
- `mappers/`：实体 ↔ ORM 转换。
- 验收：写一段脚本能在 Meta MySQL 建表并往返读写一个 ColumnInfo。

### Phase 4：客户端管理器与仓储

- `clients/`：mysql（meta/dw 两个实例）、qdrant、es、embedding，全部“延迟 init + 显式 close”。
- `repositories/mysql/dw`：`show columns`、distinct 取样、`EXPLAIN`、执行查询。
- `repositories/mysql/meta`：批量保存 + 按 id 补全 + 按表补主外键。
- `repositories/qdrant`：字段/指标两个 collection 的 ensure/upsert/search。
- `repositories/es`：值索引的 ensure/index/search。
- 验收：每个仓库都有最小可运行测试，如“往 Qdrant 写入 3 个点并能召回”。

### Phase 5：元数据构建主线

- 写自己的 `conf/meta_config.yaml`（领域配置）。
- 写 `MetaKnowledgeService`：
  1. 从数仓读字段类型与示例值；
  2. 实体落入 Meta MySQL；
  3. 字段名/描述/别名各建向量点 → Qdrant；
  4. `sync=true` 的字段真实值 → ES；
  5. 指标 + 依赖关系入 Meta MySQL；
  6. 指标向量 → Qdrant。
- 写 `scripts/build_meta_knowledge.py` 命令行入口。
- 验收：同一份配置跑两遍不报错，Qdrant/ES/Meta 都能查到数据。

### Phase 6：提示词资产

- 在 `prompts/` 下先写三类扩展词提示词（字段、指标、取值）。每条都要求“只输出 JSON 数组 + 领域示例”。
- 再写表过滤、指标过滤（输出 JSON 选择结果）、SQL 生成与修正（只输出纯文本 SQL，禁止代码块）。
- 验收：把模板各自单独喂给 LLM，输出格式稳定可解析。

### Phase 7：LangGraph 工作流

- 先写 `state.py` / `context.py`。
- 按“抽取 → 三路并行召回 → 合并 → 双过滤 → 上下文 → 生成 → 校验 → 条件修正 → 执行”实现节点。
- 每个节点统一 writer 状态模板，让过程可观测。
- 先写一个 `__main__` 测试入口直接 `graph.astream`，用 `print(chunk)` 观察事件。
- 验收：对 3~5 条领域示例问题，能从控制台看到完整节点序列并拿到结果行。

### Phase 8：FastAPI + SSE

- lifespan、dependencies、schema、router、QueryService 按原项目分层抄骨架。
- 验收：`curl -N -X POST .../api/query -d '{"query":"..."}'` 能看到 SSE 文本流。

### Phase 9：前端

- Vite + React + TS + Tailwind 初始化。
- `agentApi.ts` 的 SSE 客户端 + `App.tsx` 消息状态机。
- 简单实现流程图/步骤列表 + 结果表格即可，视觉可后补。
- 验收：浏览器输入问题 → 看到逐步进度 → 看到表格。

### Phase 10：工程化收尾

- request_id 日志、错误兜底、README、.env.example。
- ruff/pre-commit、tsc 无类型错误。
- 按功能拆 commit/branch，把“增量开发”过程保留下来（学习价值极高）。

### Phase 11：质量与迭代

- 准备 20~30 条覆盖“单表/多表/指标口径/时间表达/枚举值/无结果/坏问题”的测试问题。
- 记录每一类失败，判断是召回漏了、过滤误删、口径没给全、还是 SQL 修正没兜住。
- 常用修复手段：补 alias、补相关字段、改提示词示例、放宽 score_threshold。

### Phase 12：创新增量（见第 11、12 节）

- 在闭环稳定后，按你的选题做差异化功能，而不是一上来就堆功能。

---

## 10. 仿照方法论：不抄代码，抄骨架

原项目可以理解为一套“**领域元数据 + 多路检索 + 受控生成**”的模板：

| 原项目模块 | 它解决的本质问题 | 你在新项目里替换/复用的方式 |
| --- | --- | --- |
| `meta_config.yaml` | 领域知识怎么声明 | 替换成你的表/字段/指标/别名 |
| `dw.sql` | 被查询的数据从哪来 | 替换成你的建表 + 造数脚本 |
| `entities/` | 业务对象长什么样 | 基本复用 4 类对象；如需新知识类型（如图表模板、权限规则）则加 dataclass |
| `clients/ + repositories/` | 各存储怎么连接读写 | 若存储没变，几乎原样复用；换 PG 就换 Repository 实现 |
| `MetaKnowledgeService` | 知识怎么从配置落库 | 逻辑不变，数据换成你的领域 |
| 三路召回节点 | 用户问法怎么映射到库 | 保持“LLM 扩展 + 向量/全文检索 + 按 id 去重”，检索对象换掉 |
| `merge/retrieved_info` | 上下文怎么补全 | 加自己的“补齐规则”：例如指标依赖字段、层级字段、过滤规则 |
| filter/generate/validate/correct | SQL 闭环怎么保持正确 | 复用；新领域只需改提示词示例与指标口径 |
| FastAPI + SSE + React | 怎么交付一个可演示的系统 | 原样复用骨架，改文案与流程节点名 |

**“创新”不一定要换框架，更值得做的是换场景 + 加一层原项目没有的能力**：

1. 换领域：电商 → 教务、门店、招聘、物流、医疗、内容平台。
2. 换产出：SQL 表格 → 表格 + 图表 + 一句“分析结论”。
3. 换边界：一次性问答 → 多轮会话/追问/历史记忆。
4. 换约束：无权限 → 用户角色 + 行级权限注入。
5. 换可靠性：只做 EXPLAIN → SQL 安全审计、结果缓存、评测集。

---

## 11. 三个可直接上手的新项目方案

### 方案 A（最贴近学生身份）：校园教务问数 Agent

**场景**：辅导员/教务老师用自然语言查学生成绩与学籍。

样例数据：

- `dim_student`（院系、专业、年级、民族、生源地）
- `dim_course`（课程、类型：必修/选修、学分）
- `dim_teacher`
- `dim_term`
- `fact_score`（学号、课程、学期、成绩）
- 可再建 `fact_attendance`（考勤）

指标示例：平均绩点、挂科率、优秀率、出勤率、重修人数、各院系平均分。

复刻映射：

- 把 `fact_order`/`dim_region` 换成上述表；
- `GMV`/`AOV` 换成 `平均绩点`/`挂科率`，relevant_columns 明确指向 `score` 等字段；
- 值域召回天然有意义：院系名、专业名、年级、生源地、课程类型，正好喂给 `WHERE`；
- 示例问题：“统计 2024 年秋季学期计算机学院各专业的平均绩点并排序”“查询近三年挂科率超过 20% 的课程”。

**创新增量**：可加“按查询结果生成图表”（ECharts/Recharts）+ 成绩预警规则节点。

### 方案 B：门店/餐饮经营诊断 Agent（问数 + 图表 + 洞察）

**场景**：餐饮老板问“上周哪个品类毛利最低”“午市和晚市客流差异”。

样例数据：门店、菜品、品类、订单事实表、时间维。

复刻映射不变，创新点放在 **result 之后新增两个节点**：

1. `generate_chart_spec`：根据查询结果 + 问题意图返回图表配置（如柱状/折线/饼图）。
2. `generate_insight`：对结果做一句自然语言解读（“华东环比下降 8%，主要由手机品类贡献”）。

实现技巧：把 `run_sql` 的输出同时存进 state；图表与洞察节点在 SQL 执行之后追加，前端结果区既能渲染表格又能渲染图表。

### 方案 C：招聘漏斗问数 + 多轮对话

**场景**：HR 问招聘渠道转化。

样例数据：候选人、职位、投递/面试/offer/入职事件表。

指标示例：各渠道投递量、面试转化率、offer 接受率、平均到岗周期。

创新增量方向：

- **多轮记忆**：context 里放 session 历史，加 `rewrite_query` 节点，支持“那华南呢？”这类追问；
- **权限过滤**：把“当前用户只能看本部门/本层级”注入到 schema 上下文或 SQL 约束；
- **SQL 安全/审计**：新增 `audit_sql` 节点，白名单校验表名、拒绝多语句与写操作；
- **评测**：离线跑 50 条问题 + 期望 SQL，用执行结果一致性做回归。

---

## 12. 如果想把“项目经历”写进简历

建议按下面三层来总结，而不是只写“用了 LangGraph”：

1. **问题层**：自然语言问数为什么难——表选错、字段选错、口径错、值域不匹配、SQL 幻觉。
2. **方案层**：构建结构化元数据 + 向量/全文索引；用 LangGraph 编排“关键词抽取 → 并行多路召回 → 信息合并补全 → 受控过滤 → SQL 生成/校验/修正/执行”。
3. **工程层**：FastAPI 分层 + 依赖注入 + SSE 流式返回；ContextVar + loguru 链路追踪；Docker Compose 本地化整套依赖；React 可视化 Agent 过程。

你的“创新”可以是方案 A/B/C 的任何一个：换领域是差异化，加图表/多轮/权限是能力差异化，建评测集是工程化差异化。

---

## 13. 常见坑与提示

1. **Embedding 维度必须一致**：BGE-large-zh 是 1024 维，collection 的 vector size 配错会写不进去。
2. **换 embedding 模型后旧 collection 作废**：向量语义空间变了，要删掉重建再跑构建脚本。
3. **ES 需要 IK 分词插件**：没有插件，中文取值检索效果会很差；原项目通过自定义镜像安装。
4. **TEI 模型文件很大**：需要先下载到 compose 挂载目录再启动，README 有命令。
5. **LLM 输出格式要“双向约束”**：提示词要求 JSON，但代码里也要容忍解析失败或做重试/降级。
6. **SQL 生成后一定不要省 EXPLAIN**：这是成本最低的错误拦截点。
7. **演示项目里 SQL 是拼接配置内的表/字段**，生产环境必须加权限、白名单和只读账号。
8. **前端流程节点名要与 writer step 完全一致**。
9. **元数据 id 必须是稳定业务 id**（表名/表.字段/指标名/字段.值），跨存储才能去重与回补。
10. **按 Git 分支学**：这个仓库把每章都留了分支（`03-env-services` … `17-api-integration-logging`），先 main 通读，再挑分支 `git diff` 看演进。

---

## 14. 自检清单：什么时候算“读懂了”

- [ ] 能不看代码说出 State 和 Context 的区别；
- [ ] 能画出一张图说明 MySQL/Qdrant/ES 各自存什么、为什么；
- [ ] 能解释 merge 节点为什么必须补“指标依赖字段”和“主外键”；
- [ ] 能解释为什么 filter 节点让模型选、程序裁；
- [ ] 能说出 validate_sql 的错误为什么不抛异常而是写 state；
- [ ] 能在自己的新领域里写出 meta_config.yaml；
- [ ] 能在 3 分钟内给自己的面试官讲完一条 SSE 事件的完整旅程。

如果都能做到，说明你已经不是“跑通了 demo”，而是真的掌握了这一类 AI Agent 应用的工程骨架。
