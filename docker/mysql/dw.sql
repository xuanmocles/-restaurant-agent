-- ============================================================================
-- restaurant-agent 教学数仓 DDL
--
-- 说明：
--   1. 本文件只负责“建库 + 建表”，不包含业务数据；
--   2. 维度与事实数据由 app/scripts/generate_dw_data.py 生成并写入；
--   3. 表名、字段名以 docs/domain-design.md 为准，二者必须保持一致。
-- ============================================================================

SET NAMES utf8mb4;

CREATE DATABASE IF NOT EXISTS restaurant_dw
    DEFAULT CHARACTER SET utf8mb4
    COLLATE utf8mb4_general_ci;

GRANT ALL PRIVILEGES ON restaurant_dw.* TO 'didilili'@'%';

USE restaurant_dw;

-- ---------------------------------------------------------------------------
-- 维度表
-- ---------------------------------------------------------------------------

DROP TABLE IF EXISTS fact_order_item;
DROP TABLE IF EXISTS fact_order;
DROP TABLE IF EXISTS fact_store_traffic;
DROP TABLE IF EXISTS dim_dish;
DROP TABLE IF EXISTS dim_category;
DROP TABLE IF EXISTS dim_member;
DROP TABLE IF EXISTS dim_store;
DROP TABLE IF EXISTS dim_date;

CREATE TABLE dim_store
(
    store_id   VARCHAR(20) PRIMARY KEY COMMENT '门店编号',
    store_name VARCHAR(100) COMMENT '门店名称',
    city       VARCHAR(50) COMMENT '所在城市',
    province   VARCHAR(50) COMMENT '所在省份',
    region     VARCHAR(20) COMMENT '所属大区',
    store_type VARCHAR(20) COMMENT '门店类型(直营/加盟)',
    open_date  DATE COMMENT '开业日期',
    status     VARCHAR(20) COMMENT '门店状态(营业/停业/装修)'
) COMMENT '门店维度表';

CREATE TABLE dim_category
(
    category_id     VARCHAR(20) PRIMARY KEY COMMENT '品类编号',
    category_name   VARCHAR(50) COMMENT '品类名称',
    parent_category VARCHAR(50) COMMENT '上级品类'
) COMMENT '菜品品类维度表';

CREATE TABLE dim_dish
(
    dish_id      VARCHAR(20) PRIMARY KEY COMMENT '菜品编号',
    dish_name    VARCHAR(100) COMMENT '菜品名称',
    category_id  VARCHAR(20) COMMENT '所属品类编号',
    price        DECIMAL(10, 2) COMMENT '菜单标价',
    status       VARCHAR(20) COMMENT '菜品状态(在售/停售)',
    is_signature TINYINT COMMENT '是否招牌菜(1/0)'
) COMMENT '菜品维度表';

CREATE TABLE dim_member
(
    member_id     VARCHAR(20) PRIMARY KEY COMMENT '会员编号',
    member_level  VARCHAR(20) COMMENT '会员等级(普通/白银/黄金/铂金)',
    gender        VARCHAR(10) COMMENT '性别',
    register_date DATE COMMENT '注册日期'
) COMMENT '会员维度表';

CREATE TABLE dim_date
(
    date_id    INT PRIMARY KEY COMMENT '日期编号，格式 yyyyMMdd',
    year       INT COMMENT '年份',
    quarter    VARCHAR(2) COMMENT '季度(Q1~Q4)',
    month      INT COMMENT '月份',
    week       INT COMMENT '一年中的第几周',
    day        INT COMMENT '日',
    weekday    VARCHAR(10) COMMENT '星期(周一~周日)',
    is_weekend TINYINT COMMENT '是否周末(1/0)',
    is_holiday TINYINT COMMENT '是否节假日(1/0，简化规则)'
) COMMENT '日期维度表';

-- ---------------------------------------------------------------------------
-- 事实表
-- ---------------------------------------------------------------------------

CREATE TABLE fact_order
(
    order_id        VARCHAR(30) PRIMARY KEY COMMENT '订单编号',
    store_id        VARCHAR(20) COMMENT '门店编号',
    date_id         INT COMMENT '下单日期编号',
    member_id       VARCHAR(20) NULL COMMENT '会员编号，非会员订单为空',
    channel         VARCHAR(20) COMMENT '渠道(堂食/外卖/自取)',
    order_status    VARCHAR(20) COMMENT '订单状态(已完成/已取消/已退款)',
    total_amount    DECIMAL(12, 2) COMMENT '订单成交金额',
    discount_amount DECIMAL(12, 2) COMMENT '优惠金额',
    guest_count     INT COMMENT '就餐人数，外卖为0',
    table_id        VARCHAR(20) NULL COMMENT '桌号，外卖为空',
    INDEX idx_order_date (date_id),
    INDEX idx_order_store (store_id)
) COMMENT '订单事实表（订单头）';

CREATE TABLE fact_order_item
(
    order_id    VARCHAR(30) COMMENT '订单编号',
    dish_id     VARCHAR(20) COMMENT '菜品编号',
    quantity    INT COMMENT '数量（份）',
    amount      DECIMAL(12, 2) COMMENT '该行成交金额',
    cost_amount DECIMAL(12, 2) COMMENT '该行菜品总成本（含数量）',
    PRIMARY KEY (order_id, dish_id),
    INDEX idx_item_dish (dish_id)
) COMMENT '订单明细事实表';

CREATE TABLE fact_store_traffic
(
    store_id    VARCHAR(20) COMMENT '门店编号',
    date_id     INT COMMENT '日期编号',
    traffic     INT COMMENT '进店客流（人次）',
    table_count INT COMMENT '开台数',
    PRIMARY KEY (store_id, date_id),
    INDEX idx_traffic_date (date_id)
) COMMENT '门店客流事实表';
