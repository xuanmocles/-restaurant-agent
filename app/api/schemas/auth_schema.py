"""
登录接口请求与响应结构

请求体只包含用户名密码，响应体只返回令牌与安全的用户信息，绝不返回密码哈希。
"""

from pydantic import BaseModel, Field


class LoginSchema(BaseModel):
    """`/api/auth/login` 请求体"""

    username: str = Field(min_length=1, max_length=64, description="登录名")
    password: str = Field(min_length=1, max_length=128, description="密码")


class UserSchema(BaseModel):
    """对外暴露的用户信息"""

    username: str
    display_name: str | None = None
    role: str


class TokenSchema(BaseModel):
    """登录成功后的令牌响应"""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserSchema
