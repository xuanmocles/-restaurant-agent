"""
`user_info` ORM 模型

对应元数据库中的用户表，保存登录名、密码哈希、显示名与角色。
role 字段当前仅用于展示与后续扩展，尚未参与数据权限过滤。
"""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class UserInfoMySQL(Base):
    """用户表对应的 ORM 模型"""

    __tablename__ = "user_info"

    id: Mapped[int] = mapped_column(
        "user_id", BigInteger, primary_key=True, autoincrement=True, comment="用户编号"
    )
    username: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, comment="登录名"
    )
    password_hash: Mapped[str] = mapped_column(
        String(255), nullable=False, comment="密码哈希"
    )
    display_name: Mapped[str | None] = mapped_column(String(64), comment="显示名称")
    role: Mapped[str | None] = mapped_column(String(32), comment="角色")
    status: Mapped[str | None] = mapped_column(String(16), comment="状态(active/disabled)")
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime, server_default=func.now(), comment="创建时间"
    )
