"""
用户业务实体

承载登录校验所需的用户信息，密码以哈希形式保存，明文只在登录请求中出现。
"""

from dataclasses import dataclass


@dataclass
class UserInfo:
    """系统用户"""

    id: int
    username: str
    password_hash: str
    display_name: str | None
    role: str
    status: str
