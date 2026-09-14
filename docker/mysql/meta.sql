SET NAMES utf8mb4;
CREATE DATABASE IF NOT EXISTS restaurant_meta DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
GRANT ALL PRIVILEGES ON restaurant_meta.* TO 'didilili'@'%';

-- asyncmy 在非 TLS 连接下对 caching_sha2_password 兼容性不佳，
-- 统一把业务账号切换为 mysql_native_password，保证宿主机侧脚本能正常连接。
CREATE USER IF NOT EXISTS 'didilili'@'%' IDENTIFIED WITH mysql_native_password BY 'dili123';
ALTER USER 'didilili'@'%' IDENTIFIED WITH mysql_native_password BY 'dili123';
FLUSH PRIVILEGES;

USE restaurant_meta;

DROP TABLE IF EXISTS table_info;
CREATE TABLE table_info
(
    id          VARCHAR(64) PRIMARY KEY COMMENT '表编号',
    name        VARCHAR(128) COMMENT '表名称',
    role        VARCHAR(32) COMMENT '表类型(fact/dim)',
    description TEXT COMMENT '表描述'
);



DROP TABLE IF EXISTS column_info;
CREATE TABLE column_info
(
    id          VARCHAR(64) PRIMARY KEY COMMENT '列编号',
    name        VARCHAR(128) COMMENT '列名称',
    type        VARCHAR(64) COMMENT '数据类型',
    role        VARCHAR(32) COMMENT '列类型(primary_key,foreign_key,measure,dimension)',
    examples    JSON COMMENT '数据示例',
    description TEXT COMMENT '列描述',
    alias       JSON COMMENT '列别名',
    table_id    VARCHAR(64) COMMENT '所属表编号'
);

DROP TABLE IF EXISTS metric_info;
CREATE TABLE metric_info
(
    id               VARCHAR(64) PRIMARY KEY COMMENT '指标编码',
    name             VARCHAR(128) COMMENT '指标名称',
    description      TEXT COMMENT '指标描述',
    relevant_columns JSON COMMENT '关联的列',
    alias            JSON COMMENT '指标别名'
);


DROP TABLE IF EXISTS column_metric;
CREATE TABLE column_metric
(
    column_id VARCHAR(64) COMMENT '列编号',
    metric_id VARCHAR(64) COMMENT '指标编号',
    PRIMARY KEY (column_id, metric_id)
);

-- ---------------------------------------------------------------------------
-- 登录用户表
-- ---------------------------------------------------------------------------

DROP TABLE IF EXISTS user_info;
CREATE TABLE user_info
(
    user_id       BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '用户编号',
    username      VARCHAR(64) NOT NULL UNIQUE COMMENT '登录名',
    password_hash VARCHAR(255) NOT NULL COMMENT '密码哈希(pbkdf2_sha256)',
    display_name  VARCHAR(64) COMMENT '显示名称',
    role          VARCHAR(32) DEFAULT 'analyst' COMMENT '角色',
    status        VARCHAR(16) DEFAULT 'active' COMMENT '状态(active/disabled)',
    created_at    DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间'
) COMMENT '登录用户表';

-- 默认管理员账号：admin / admin123
-- 仅用于本地学习，部署到真实环境后请立即修改密码并更换 JWT_SECRET
INSERT INTO user_info (username, password_hash, display_name, role, status)
VALUES ('admin',
        'pbkdf2_sha256$120000$e3522e8d17f4780f3a93c02b057da78d$ac673c2aacb6ee324edaba29ac06c1fd46e8c6405def4d6cdd5004ae58d10d88',
        '管理员',
        'admin',
        'active');
