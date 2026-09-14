# 门店经营诊断 Agent 领域设计说明书

| 项目 | 内容 |
| --- | --- |
| 项目代号 | `restaurant-agent` |
| 文档版本 | v1.0 |
| 状态 | 已确认，进入实现 |
| 参考骨架 | `shopkeeper-agent`（复用工程骨架，替换全部领域内容） |
| 本阶段产出 | 领域设计、数仓 DDL、造数脚本、元数据配置、领域提示词 |

---

## 1. 项目定位

**一句话**：面向连锁餐饮门店的经营问数智能体——用户用自然语言提问，系统检索领域知识、生成并执行 SQL，最后返回**数据表 + 图表 + 一句经营洞察**。

**目标用户**

- 连锁品牌运营负责人：关心各大区、各门店的营业额、毛利、客流转化
- 单店店长：关心本店菜品销量、客单价、周末与工作日差异
- 数据分析师：用它做取数的第一跳，再决定是否深入分析

**与参考项目的关系**

| 维度 | shopkeeper-agent | restaurant-agent |
| --- | --- | --- |
| 领域 | 电商订单/大区/GMV | 餐饮门店/菜品/营业额与毛利 |
| 数据模型 | 订单事实表 + 地区/客户/商品/日期维 | 订单头 + 订单明细双事实表 + 门店/菜品/品类/会员/日期维 + 客流表 |
| 核心流程 | 召回 → 过滤 → 生成 SQL → 校验 → 执行 | 相同 |
| 新增能力 | 无 | `generate_chart_spec`（图表）+ `generate_insight`（洞察） |

---

## 2. 能力边界

**本期做**

- 10 个核心指标的自然语言问数
- 多表 Join（订单头 + 明细 + 门店 + 菜品 + 品类 + 日期 + 客流）
- 时间对比（同比/环比/区间）与门店排名
- 查询结果表格 + 自动图表 + 一句话洞察

**本期不做**（列入后续迭代）

- 用户登录、角色与行级数据权限
- 多轮对话与追问改写
- 真实 POS/外卖平台数据接入
- 分钟级实时数据

---

## 3. 业务术语表

| 术语 | 含义 |
| --- | --- |
| GMV / 营业额 | 已完成订单的成交金额之和，不含已取消、已退款订单 |
| 客单价 | GMV ÷ 订单数，衡量每单平均消费 |
| 人均消费 | GMV ÷ 就餐人数（`guest_count` 之和） |
| 桌均消费 | GMV ÷ 开台数（`fact_store_traffic.table_count` 之和） |
| 毛利率 | (GMV − 菜品成本) ÷ GMV |
| 客流转化率 | 堂食订单数 ÷ 进店客流，仅对堂食渠道有效 |
| 复购率 | 统计期内下单 ≥ 2 次的会员数 ÷ 下单会员总数 |
| 渠道 | 堂食 / 外卖 / 自取 |
| 开台数 | 门店当日实际接待的桌次数 |

---

## 4. 数据模型总览

```text
                 dim_date ───┐
                             │
  dim_store ──┐              │
              ├── fact_order ──┬── fact_order_item ── dim_dish ── dim_category
 dim_member ──┘       │        │
                      │        └── (成本、销量按菜品统计)
                      │
       fact_store_traffic（门店 × 日期：客流、开台数）
```

- `fact_order`：一行 = 一个订单（订单头）
- `fact_order_item`：一行 = 一个订单中的一道菜（订单明细）
- `fact_store_traffic`：一行 = 一个门店一天的客流与开台
- 维度表：门店、菜品、品类、会员、日期

> 采用「订单头 + 订单明细」而不是一张宽表，是为了同时支撑订单级指标（客单价）与菜品级指标（销量、毛利率），也让 Agent 必须真正处理多表 Join。

---

## 5. 表结构明细

### 5.1 `dim_store` 门店维度

| 字段 | 类型 | 角色 | 说明 | 别名 |
| --- | --- | --- | --- | --- |
| store_id | VARCHAR(20) | primary_key | 门店唯一标识 | 门店ID |
| store_name | VARCHAR(100) | dimension | 门店名称 | 门店、店铺、店名 |
| city | VARCHAR(50) | dimension | 所在城市 | 城市、市 |
| province | VARCHAR(50) | dimension | 所在省份 | 省份、省 |
| region | VARCHAR(20) | dimension | 所属大区 | 大区、区域、片区 |
| store_type | VARCHAR(20) | dimension | 直营 / 加盟 | 门店类型、经营类型 |
| open_date | DATE | dimension | 开业日期 | 开店日期 |
| status | VARCHAR(20) | dimension | 营业 / 停业 / 装修 | 门店状态 |

### 5.2 `dim_category` 品类维度

| 字段 | 类型 | 角色 | 说明 | 别名 |
| --- | --- | --- | --- | --- |
| category_id | VARCHAR(20) | primary_key | 品类唯一标识 | 品类ID |
| category_name | VARCHAR(50) | dimension | 品类名称 | 品类、分类、类别 |
| parent_category | VARCHAR(50) | dimension | 上级品类 | 一级品类、大类 |

### 5.3 `dim_dish` 菜品维度

| 字段 | 类型 | 角色 | 说明 | 别名 |
| --- | --- | --- | --- | --- |
| dish_id | VARCHAR(20) | primary_key | 菜品唯一标识 | 菜品ID、商品ID |
| dish_name | VARCHAR(100) | dimension | 菜品名称 | 菜品、商品、菜名 |
| category_id | VARCHAR(20) | foreign_key | 所属品类 | 品类ID |
| price | DECIMAL(10,2) | measure | 菜单标价 | 标价、原价、售价 |
| status | VARCHAR(20) | dimension | 在售 / 停售 | 菜品状态 |
| is_signature | TINYINT | dimension | 是否招牌菜（1/0） | 招牌、招牌菜 |

> 说明：菜品成本不放在本表。菜品成本随采购价格波动，统一记录在 `fact_order_item.cost_amount`，避免用当前成本去算历史毛利。

### 5.4 `dim_member` 会员维度

| 字段 | 类型 | 角色 | 说明 | 别名 |
| --- | --- | --- | --- | --- |
| member_id | VARCHAR(20) | primary_key | 会员唯一标识 | 会员ID、用户ID |
| member_level | VARCHAR(20) | dimension | 普通 / 白银 / 黄金 / 铂金 | 会员等级、等级 |
| gender | VARCHAR(10) | dimension | 性别 | 性别 |
| register_date | DATE | dimension | 注册日期 | 注册时间、入会日期 |

### 5.5 `dim_date` 日期维度

| 字段 | 类型 | 角色 | 说明 | 别名 |
| --- | --- | --- | --- | --- |
| date_id | INT | primary_key | 日期标识，格式 yyyyMMdd | 日期ID、日期 |
| year | INT | dimension | 年份 | 年、年份 |
| quarter | VARCHAR(2) | dimension | 季度 Q1~Q4 | 季度 |
| month | INT | dimension | 月份 | 月、月份 |
| week | INT | dimension | 一年中的第几周 | 周、周次 |
| day | INT | dimension | 日 | 日、天 |
| weekday | VARCHAR(10) | dimension | 周一~周日 | 星期、周几 |
| is_weekend | TINYINT | dimension | 是否周末（1/0） | 周末、是否周末 |
| is_holiday | TINYINT | dimension | 是否节假日（1/0，简化规则） | 节假日、假期 |

### 5.6 `fact_order` 订单事实表

| 字段 | 类型 | 角色 | 说明 | 别名 |
| --- | --- | --- | --- | --- |
| order_id | VARCHAR(30) | primary_key | 订单唯一标识 | 订单ID、单号 |
| store_id | VARCHAR(20) | foreign_key | 所属门店 | 门店ID |
| date_id | INT | foreign_key | 下单日期 | 日期、下单日期 |
| member_id | VARCHAR(20) | foreign_key | 下单会员，可为空（非会员订单） | 会员ID |
| channel | VARCHAR(20) | dimension | 堂食 / 外卖 / 自取 | 渠道、就餐方式 |
| order_status | VARCHAR(20) | dimension | 已完成 / 已取消 / 已退款 | 订单状态 |
| total_amount | DECIMAL(12,2) | measure | 订单成交金额 | 营业额、销售额、金额 |
| discount_amount | DECIMAL(12,2) | measure | 优惠金额 | 折扣、优惠 |
| guest_count | INT | measure | 就餐人数（外卖为 0） | 就餐人数、人数 |
| table_id | VARCHAR(20) | dimension | 桌号（外卖为空） | 桌号、台号 |

### 5.7 `fact_order_item` 订单明细事实表

| 字段 | 类型 | 角色 | 说明 | 别名 |
| --- | --- | --- | --- | --- |
| order_id | VARCHAR(30) | foreign_key | 所属订单 | 订单ID |
| dish_id | VARCHAR(20) | foreign_key | 菜品 | 菜品ID |
| quantity | INT | measure | 数量（份） | 销量、份数、数量 |
| amount | DECIMAL(12,2) | measure | 该行成交金额 | 金额、销售额 |
| cost_amount | DECIMAL(12,2) | measure | 该行菜品总成本（含数量） | 成本、菜品成本 |

### 5.8 `fact_store_traffic` 门店客流事实表

| 字段 | 类型 | 角色 | 说明 | 别名 |
| --- | --- | --- | --- | --- |
| store_id | VARCHAR(20) | foreign_key | 门店 | 门店ID |
| date_id | INT | foreign_key | 日期 | 日期 |
| traffic | INT | measure | 进店客流（人次） | 客流、进店人数、到店人数 |
| table_count | INT | measure | 开台数 | 开台数、桌数、台数 |

---

## 6. 指标字典（口径是项目的核心资产）

| 指标 | 口径 | 依赖字段 | 别名 |
| --- | --- | --- | --- |
| GMV | SUM(fact_order.total_amount)，仅 order_status = '已完成' | fact_order.total_amount、fact_order.order_status | 营业额、销售额、营收、收入 |
| 订单数 | COUNT(fact_order.order_id)，仅已完成 | fact_order.order_id | 单量、订单量、单数 |
| 客单价 | GMV ÷ 订单数 | fact_order.total_amount、fact_order.order_id | 平均订单金额、单均价 |
| 人均消费 | GMV ÷ SUM(guest_count) | fact_order.total_amount、fact_order.guest_count | 人均、客单人均 |
| 桌均消费 | GMV ÷ SUM(fact_store_traffic.table_count) | fact_order.total_amount、fact_store_traffic.table_count | 桌均、每桌消费 |
| 毛利率 | (GMV − SUM(fact_order_item.cost_amount)) ÷ GMV | fact_order.total_amount、fact_order_item.cost_amount | 毛利、利润率 |
| 菜品销量 | SUM(fact_order_item.quantity) | fact_order_item.quantity | 销量、卖出份数 |
| 客流转化率 | 堂食订单数 ÷ SUM(fact_store_traffic.traffic) | fact_order.order_id、fact_order.channel、fact_store_traffic.traffic | 转化率、下单率 |
| 复购率 | 统计期内下单 ≥ 2 次的会员数 ÷ 下单会员总数 | fact_order.member_id、fact_order.order_id | 回头率、复购 |
| 门店排名 | RANK() OVER (ORDER BY GMV DESC) | fact_order.total_amount、dim_store.store_name | 门店排行、TOP N |

**口径边界（必须在提示词中强调）**

1. GMV 一律只统计 `order_status = '已完成'`，已取消/已退款不计入；
2. 客流转化率的分子只统计 `channel = '堂食'` 的订单，因为外卖没有"进店"概念；
3. 毛利率的成本来自订单明细（历史成本），不使用菜品维表的价格；
4. 复购率的分母是"统计期内有下单记录的会员数"，非全体注册会员。

---

## 7. 取值召回清单（决定 ES 索引哪些字段值）

| 表.字段 | 是否同步 | 原因 |
| --- | --- | --- |
| dim_store.store_name | ✅ | 用户常直接说门店名 |
| dim_store.city / province / region | ✅ | 地域说法与库里存值易不一致 |
| dim_store.store_type / status | ✅ | 枚举值筛选 |
| dim_category.category_name / parent_category | ✅ | 用户说"小吃"，库里可能存"特色小吃" |
| dim_dish.dish_name | ✅ | 用户点名菜品 |
| dim_dish.status | ✅ | 在售/停售筛选 |
| dim_member.member_level / gender | ✅ | 会员分层分析 |
| dim_date.weekday | ✅ | "周六""周末"语义 |
| fact_order.channel / order_status | ✅ | 渠道与状态枚举 |
| 各类 id、金额、数量、日期 id | ❌ | 无检索价值，避免污染索引 |

---

## 8. 示例问题集（首批评测用例）

| # | 问题 | 主要表 | 主要指标 |
| --- | --- | --- | --- |
| 1 | 上个月各门店的营业额排名 | fact_order、dim_store | GMV、门店排名 |
| 2 | 对比今年 Q1 和 Q2 华东地区各门店销售额 | fact_order、dim_store、dim_date | GMV |
| 3 | 最近三个月堂食和外卖的客单价分别是多少 | fact_order | 客单价 |
| 4 | 哪些菜品毛利率低于 30% 但销量排名前 20 | fact_order_item、dim_dish | 毛利率、菜品销量 |
| 5 | 周末和工作日的客流转化率差异 | fact_order、fact_store_traffic、dim_date | 客流转化率 |
| 6 | 各会员等级对客单价的影响 | fact_order、dim_member | 客单价 |
| 7 | 6 月销售额下滑最明显的门店是哪家 | fact_order、dim_date、dim_store | GMV |
| 8 | 各品类的销量和毛利率对比 | fact_order_item、dim_dish、dim_category | 菜品销量、毛利率 |
| 9 | 华东地区各城市的桌均消费 | fact_order、fact_store_traffic、dim_store | 桌均消费 |
| 10 | 2024 年全年各月营业额趋势 | fact_order、dim_date | GMV |
| 11 | 招牌菜和非招牌菜的销量占比 | dim_dish、fact_order_item | 菜品销量 |
| 12 | 直营店和加盟店的毛利率差异 | dim_store、fact_order、fact_order_item | 毛利率 |
| 13 | 最近 30 天日均营业额最高的 3 家门店 | fact_order、dim_store、dim_date | GMV |
| 14 | 堂食订单的人均消费是多少 | fact_order | 人均消费 |
| 15 | 哪些门店的复购率高于 40% | fact_order、dim_member、dim_store | 复购率 |
| 16 | 上海市各门店 2025 年第一季度订单数 | fact_order、dim_store、dim_date | 订单数 |
| 17 | 外卖渠道销售额占比最高的品类 | fact_order、fact_order_item、dim_category | GMV |
| 18 | 周末和工作日的客单价对比 | fact_order、dim_date | 客单价 |
| 19 | 各门店的进店客流和转化率 | fact_store_traffic、fact_order、dim_store | 客流转化率 |
| 20 | 销量最高的 10 个菜品及其所属品类 | fact_order_item、dim_dish、dim_category | 菜品销量 |

---

## 9. 数据规模与造数策略

| 项 | 规模 |
| --- | --- |
| 门店 | 9 家（8 家在营 + 1 家停业），覆盖华东/华南/华北/西南 4 个大区 |
| 品类 | 8 个一级品类，17 个二级品类 |
| 菜品 | 48 道，其中招牌菜 6 道 |
| 会员 | 约 500 人，4 个等级 |
| 日期 | 2024-01-01 ~ 2025-06-30，共 547 天 |
| 订单 | 约 4~5 万单（8 个在营门店 × 547 天 × 约 10 单/天） |
| 订单明细 | 约 10~12 万行（每单平均 2.4 道菜） |
| 客流 | 8 × 547 ≈ 4376 行 |

**造数要求**

1. 使用固定随机种子，保证可重复生成同一份数据；
2. 具备真实规律：周末与节假日客流更高、午市/晚市订单更多、门店之间有量级差异、外卖占比约 30%；
3. 数据分布包含"异常点"（个别门店某月明显下滑），便于演示诊断类问题；
4. 生成脚本支持 `--dry-run`（只打印统计，不写库）与 `--emit-sql`（输出 SQL 文件）。

---

## 10. Agent 流程改造点

### 10.1 新增能力

```text
... → run_sql → generate_chart_spec → generate_insight → END
```

| 节点 | 输入 | 输出 | 说明 |
| --- | --- | --- | --- |
| generate_chart_spec | 用户问题 + 查询结果列信息 + 指标上下文 | chart_spec（JSON） | 决定图表类型、维度/指标字段、标题 |
| generate_insight | 用户问题 + 查询结果 + 指标口径 | insight（一句话结论） | 用中文总结关键发现 |

### 10.2 必须修改的既有代码

1. **`app/agent/state.py`**：新增 `result`（查询结果行）、`chart_spec`、`insight` 三个字段；
2. **`app/agent/nodes/run_sql.py`**：当前只通过 `writer` 发结果、不写回 state，必须改为 `return {"result": result}`；
3. **`app/agent/graph.py`**：注册两个新节点并接线；
4. **`frontend/src/types/agent.ts`**：新增 `chart`、`insight` 事件类型；
5. **`frontend/src/components/StepRail.tsx`**：补充两个新节点（后期改为后端动态输出拓扑）；
6. **前端新增图表组件**：建议 ECharts（支持柱状/折线/饼图）。

### 10.3 兼容与降级

- 图表或洞察生成失败不应导致整次查询失败，节点内部捕获异常并输出空结果；
- 结果行数过多（> 200）时图表只取前 N 行并截断提示。

---

## 11. 风险与未决问题

| 风险 | 应对 |
| --- | --- |
| 餐饮指标口径（如毛利率是否含优惠）容易被模型重解释 | 口径写进指标 description，并在 generate_sql 提示词中强调 |
| "上个月""本季度"等相对时间 | 复用 add_extra_context 注入当前日期、季度 |
| 外卖订单无客流，转化率分母为 0 | 提示词中限定堂食口径；SQL 结果为空时洞察节点给出说明 |
| 图表字段来自动态 SQL 别名，前端需要容错 | chart_spec 只依赖结果列名，不假设列顺序 |
| 数据集偏小导致结论不显著 | 造数脚本保留异常点，保证演示效果 |

---

## 12. 下一步（Step 2 清单）

- [ ] 修改 `docker/docker-compose.yaml`：容器名加前缀、端口错开、补 `MYSQL_DATABASE`
- [ ] 修改 `conf/app_config.yaml`：数据库名改为 `restaurant_meta` / `restaurant_dw`
- [ ] 修改 `docker/mysql/meta.sql`：库名改为 `restaurant_meta`
- [ ] 修改 Qdrant collection 名与 ES index 名（含 `ValueESRepository` 硬编码问题）
- [ ] 全局替换前端与 README 中的文案
- [ ] 跑通：启动服务 → 造数 → 构建知识库 → 提问 → 出表格
- [ ] 实现 `generate_chart_spec` / `generate_insight` 两个节点与前端图表
- [ ] 用第 8 节的 20 条问题做评测，记录召回命中率与 SQL 成功率
