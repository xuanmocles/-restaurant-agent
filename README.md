# 门店经营诊断 Agent（restaurant-agent）

> 用自然语言提问门店经营数据：系统检索领域知识、生成并执行 SQL，最终返回**数据表 + 图表 + 一句经营洞察**。

本项目以开源教程项目 `shopkeeper-agent`（电商问数）的工程骨架为起点，替换为**连锁餐饮门店经营**领域，并新增图表与洞察能力。领域设计见 [docs/domain-design.md](docs/domain-design.md)。

## 项目定位

- **目标用户**：连锁品牌运营负责人、单店店长、需要快速取数的数据分析师
- **典型问题**：上个月各门店营业额排名、哪些菜品毛利率低于 30%、周末客流转化率如何
- **核心思路**：先构建元数据知识库（MySQL + Qdrant + Elasticsearch），再让大模型在受约束的上下文里做选择与生成，而不是直接裸写 SQL

## 两条主线

| 主线 | 做什么 | 涉及模块 |
| --- | --- | --- |
| 元数据知识库构建 | 从教学数仓抽取表、字段、指标与真实取值，写入结构化库、向量库与全文索引 | `conf/meta_config.yaml`、`MetaKnowledgeService`、`app/scripts/build_meta_knowledge.py` |
| 自然语言问数 | 关键词抽取 → 多路召回 → 合并补全 → 过滤 → SQL 生成/校验/修正/执行 → 图表与洞察 | `app/agent/`、`QueryService`、FastAPI SSE、React 前端 |

## 技术栈

| 模块 | 技术 |
| --- | --- |
| 教学数仓 | MySQL 8（订单头 + 订单明细 + 门店客流三类事实表） |
| 元数据库 | MySQL + SQLAlchemy（表、字段、指标、字段-指标关系） |
| 语义召回 | Qdrant（字段、指标两个 collection） |
| 全文召回 | Elasticsearch + IK 分词（字段真实取值） |
| Embedding | TEI + `BAAI/bge-large-zh-v1.5`（1024 维） |
| 智能体编排 | LangGraph |
| 模型接入 | LangChain（OpenAI 兼容接口） |
| 后端接口 | FastAPI + SSE |
| 前端 | React + Vite + Tailwind CSS |

## 数据模型

```text
dim_date ──┐
dim_store ─┼── fact_order ── fact_order_item ── dim_dish ── dim_category
dim_member ┘       │
                   └── fact_store_traffic（门店 × 日期：客流、开台数）
```

共 8 张表、49 个字段、10 个指标（GMV、订单数、客单价、人均消费、桌均消费、毛利率、菜品销量、客流转化率、复购率、门店排名）。

## 当前进度

- [x] 领域设计与指标口径（docs/domain-design.md）
- [x] 数仓 DDL（docker/mysql/dw.sql）
- [x] 确定性造数脚本（app/scripts/generate_dw_data.py）
- [x] 元数据配置（conf/meta_config.yaml）
- [x] 领域提示词（prompts/）
- [x] 基础设施标识替换（端口、容器名、库名、collection、index）
- [x] 登录认证（用户表 + PBKDF2 密码哈希 + JWT + 前端登录页）
- [x] 评测集与自动评测脚本（20 条问题，输出成功率 / 召回率 / 耗时 / Token）
- [ ] 图表节点 `generate_chart_spec`
- [ ] 洞察节点 `generate_insight`
- [ ] 前端图表渲染
- [ ] 20 条问题的评测回归

## 快速开始

### 1. 安装后端依赖

```powershell
uv sync
```

### 2. 配置模型 API Key

```powershell
copy .env.example .env
```

编辑 `.env` 填入真实 `LLM_API_KEY`，并按需修改 `conf/app_config.yaml` 中的 `llm.model_name` 与 `llm.base_url`。

### 3. 启动基础服务

```powershell
docker compose -f docker/docker-compose.yaml up -d
```

`docker/mysql/dw.sql` 与 `docker/mysql/meta.sql` 会在 MySQL 容器首次启动时自动执行建库建表。

### 4. 生成教学数据

```powershell
uv run python -m app.scripts.generate_dw_data
```

先检查脚本行为可加 `--dry-run`，只想导出 SQL 可用 `--emit-sql docker/mysql/dw_data.sql`。

### 5. 构建元数据知识库

```powershell
uv run python -m app.scripts.build_meta_knowledge -c conf/meta_config.yaml
```

### 6. 启动后端与前端

```powershell
uv run fastapi dev main.py
```

```powershell
cd frontend
pnpm install
pnpm dev
```

## 登录认证

问数接口已接入登录校验：没有合法令牌时 `/api/query` 直接返回 `401`，
前端会自动回到登录页。

| 项 | 说明 |
| --- | --- |
| 默认账号 | `admin / admin123`（仅本地学习用，请尽快修改） |
| 用户表 | `restaurant_meta.user_info` |
| 密码存储 | PBKDF2-HMAC-SHA256 + 随机盐，数据库中只保存哈希 |
| 令牌 | 自实现的 HS256 JWT（`app/core/security.py`），默认有效期 12 小时 |
| 接口 | `POST /api/auth/login`、`GET /api/auth/me` |
| 传递方式 | 请求头 `Authorization: Bearer <token>` |
| 前端行为 | 令牌存 localStorage，刷新页面自动调 `/api/auth/me` 恢复登录态，收到 401 自动退出 |

令牌签名密钥从环境变量 `JWT_SECRET` 读取（见 `.env.example`），
未设置时会退回开发默认值，**部署前务必替换**。

### 已有数据卷补建用户表

`docker/mysql/meta.sql` 只在数据卷首次初始化时执行。如果数据库已经在运行，
用这个幂等脚本补表并写入默认账号：

```powershell
uv run python -m app.scripts.ensure_auth_schema
```

### 新增用户或修改密码

先生成密码哈希（PBKDF2 格式）：

```powershell
uv run python -c "from app.core.security import hash_password; print(hash_password('你的新密码'))"
```

再把哈希写入用户表：

```sql
INSERT INTO user_info (username, password_hash, display_name, role, status)
VALUES ('analyst01', '<上一步生成的哈希>', '分析员一号', 'analyst', 'active');

-- 修改已有用户密码
UPDATE user_info SET password_hash = '<新哈希>' WHERE username = 'admin';
```

`role` 字段目前只用于展示与后续扩展，尚未参与行级数据权限过滤。

## 效果评测

`evals/golden_set.yaml` 定义了 20 条带期望标注的问题（期望召回的指标与字段），
`app/scripts/evaluate_agent.py` 会逐条跑完整链路并输出报告：

```powershell
uv run python -m app.scripts.evaluate_agent            # 全量评测
uv run python -m app.scripts.evaluate_agent --limit 3  # 快速验证
```

报告写入 `evals/report.md`（可读）与 `evals/report.json`（可回归对比）。

**评测结果（2026-09-13，20 条用例，deepseek-v4-flash）**

| 指标 | 修复前 | 修复后 |
| --- | --- | --- |
| SQL 一次通过率 | 100% | 100% |
| SQL 最终执行成功率 | 100% | 100% |
| 召回结果非空率 | 95% | **100%** |
| 期望字段召回命中率 | 90.3% | **100%** |
| 期望指标召回命中率 | 100% | 100% |
| 端到端平均耗时 | 39.0s | **36.0s** |
| 耗时 P50 / P95 | 35.0s / 64.6s | 36.8s / **58.2s** |
| 单次平均 Token | 18,943 | 19,451 |
| 单次平均 LLM 调用 | 6 次 | 6 次 |

修复前的基线报告保留在 `evals/baseline.md`，可随时做前后对比。

耗时瓶颈集中在 LLM 调用节点：召回字段信息 15.4s、召回字段取值 14.0s、
过滤表信息 9.0s、生成 SQL 7.5s，其余节点均在 100ms 级。

### 评测驱动的一次优化

评测暴露了两个问题，均已修复：

1. **时间粒度字段召回缺失**：`dim_date.year` / `dim_date.month` 在 6 条用例中未被召回，
   原因是关键词扩展提示词只产出"日期"。修复方式是在字段扩展提示词中显式要求输出
   年份、月份、季度、星期等时间粒度字段，命中率从 90.3% 提升到 100%。
2. **`EXPLAIN` 覆盖不到的静默空结果**：模型把存文本 `'Q1'` 的季度列与数字 `1` 比较，
   SQL 执行成功却返回 0 行。修复分两层：
   - 预防：SQL 生成提示词明确要求文本枚举必须使用带引号的文本值，并给出季度示例；
   - 兜底：新增 `review_empty_result` 节点，结果为空且未复核过时，把字段真实取值
     重新交给模型做一次最小修正，修正后的 SQL 重新校验执行（只复核一次，避免死循环）。
3. 同时移除了提示词中硬编码的全库表关联约定，改为按候选表主外键动态推导
   （`app/agent/joins.py`），使"只能使用检索过滤后的 schema"这一约束不再被绕过。

修复后 20 条用例全部返回非空结果，空结果复核节点未被触发，说明预防层已经生效。

## 端口占用（与参考项目并存）

| 服务 | shopkeeper-agent | restaurant-agent |
| --- | --- | --- |
| MySQL | 3306 | **3307** |
| Elasticsearch | 9200 | **9202** |
| Kibana | 5601 | **5602** |
| Qdrant | 6333 / 6334 | **6335 / 6336** |
| Embedding (TEI) | 8081 | **8082** |

## 目录结构

```text
restaurant-agent/
├── app/
│   ├── agent/            # LangGraph 图、状态、上下文与节点
│   ├── api/              # FastAPI 路由、依赖注入、生命周期
│   ├── clients/          # MySQL / Qdrant / Elasticsearch / Embedding 客户端管理
│   ├── conf/             # 配置 dataclass 与加载
│   ├── core/             # 日志与 request_id 上下文
│   ├── entities/         # 业务实体
│   ├── models/           # SQLAlchemy ORM 模型
│   ├── prompt/           # 提示词加载
│   ├── repositories/     # 数据访问层
│   ├── scripts/          # 造数与元数据构建脚本
│   └── services/         # 元数据构建服务与问数服务
├── conf/                 # app_config.yaml、meta_config.yaml
├── docker/               # Docker Compose、初始化 SQL、ES 插件、Embedding 模型
├── docs/                 # 领域设计说明书
├── frontend/             # React + Vite 前端
├── prompts/              # 提示词模板
└── main.py               # FastAPI 入口
```

## 示例问题

- 上个月各门店的营业额排名
- 统计 2025 年第一季度各大区的营业额，并按营业额从高到低排序
- 最近三个月堂食和外卖的客单价分别是多少
- 哪些菜品毛利率低于 30% 但销量排名前 20

完整 20 条评测问题见 [docs/domain-design.md](docs/domain-design.md) 第 8 节。

## 说明

- 本项目的数仓数据由脚本生成，仅用于学习与演示；
- 工程骨架来自 `shopkeeper-agent`，领域设计、数据模型与提示词为本项目重新设计；
- 图表与洞察能力正在开发中，对应 `docs/domain-design.md` 第 10 节。
