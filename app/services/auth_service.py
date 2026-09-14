"""
登录认证服务

负责“校验账号密码 → 签发访问令牌”这条业务主线，以及令牌校验时反查用户。
仓储只关心怎么查数据，令牌算法放在 core.security，服务层把它们编排起来。
"""

from app.core.errors import AuthError
from app.core.security import create_access_token, verify_password
from app.entities.user_info import UserInfo
from app.repositories.mysql.meta.meta_user_repository import MetaUserRepository


class AuthService:
    """封装登录认证所需的业务逻辑"""

    def __init__(self, user_repository: MetaUserRepository):
        self.user_repository = user_repository

    async def authenticate(self, username: str, password: str) -> tuple[UserInfo, str, int]:
        """校验用户名密码，成功时返回 (用户, 令牌, 有效秒数)"""

        user = await self.user_repository.get_by_username(username)
        # 用户不存在与密码错误返回同一句提示，避免暴露账号是否存在
        if user is None or not verify_password(password, user.password_hash):
            raise AuthError("用户名或密码不正确")
        if user.status != "active":
            raise AuthError("该账号已被停用，请联系管理员")

        token, expires_in = create_access_token(
            subject=user.username, claims={"uid": user.id, "role": user.role}
        )
        return user, token, expires_in

    async def get_user(self, username: str) -> UserInfo | None:
        """按用户名查询用户，供令牌校验时反查"""

        return await self.user_repository.get_by_username(username)
