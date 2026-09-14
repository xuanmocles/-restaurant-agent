"""
登录用户表迁移脚本

用于给“已经存在的数据卷”补齐 user_info 表并写入默认管理员账号。
脚本是幂等的：表已存在不会重建，账号已存在不会覆盖密码。

用法：
    uv run python -m app.scripts.ensure_auth_schema

全新环境不需要执行本脚本，docker/mysql/meta.sql 会在初始化时自动建表。
"""

import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.conf.app_config import app_config
from app.core.security import hash_password

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user_info
(
    user_id       BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '用户编号',
    username      VARCHAR(64) NOT NULL UNIQUE COMMENT '登录名',
    password_hash VARCHAR(255) NOT NULL COMMENT '密码哈希(pbkdf2_sha256)',
    display_name  VARCHAR(64) COMMENT '显示名称',
    role          VARCHAR(32) DEFAULT 'analyst' COMMENT '角色',
    status        VARCHAR(16) DEFAULT 'active' COMMENT '状态(active/disabled)',
    created_at    DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间'
) COMMENT '登录用户表'
"""

# 已存在该用户名时不覆盖，避免把用户改过的密码重置回默认值
INSERT_USER_SQL = """
INSERT INTO user_info (username, password_hash, display_name, role, status)
VALUES (:username, :password_hash, :display_name, :role, 'active')
ON DUPLICATE KEY UPDATE username = username
"""

DEFAULT_USERNAME = "admin"
DEFAULT_PASSWORD = "admin123"


def build_url() -> str:
    config = app_config.db_meta
    return (
        f"mysql+asyncmy://{config.user}:{config.password}"
        f"@{config.host}:{config.port}/{config.database}?charset=utf8mb4"
    )


async def main():
    engine = create_async_engine(build_url(), pool_pre_ping=True)
    try:
        async with engine.begin() as conn:
            await conn.execute(text(CREATE_TABLE_SQL))
            print("user_info 表已就绪")
            await conn.execute(
                text(INSERT_USER_SQL),
                {
                    "username": DEFAULT_USERNAME,
                    "password_hash": hash_password(DEFAULT_PASSWORD),
                    "display_name": "管理员",
                    "role": "admin",
                },
            )
            print(f"默认账号已就绪：{DEFAULT_USERNAME} / {DEFAULT_PASSWORD}")
            rows = (
                await conn.execute(
                    text("SELECT user_id, username, role, status FROM user_info")
                )
            ).mappings().fetchall()
            for row in rows:
                print(f"  - {row['username']} ({row['role']}, {row['status']})")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
