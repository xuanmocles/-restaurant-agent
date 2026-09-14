"""
用户数据仓储

只负责按登录名读取用户，认证逻辑由 AuthService 承担。
复用与元数据仓储相同的请求级 Session。
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.entities.user_info import UserInfo
from app.models.user_info import UserInfoMySQL
from app.repositories.mysql.meta.mappers.user_info_mapper import UserInfoMapper


class MetaUserRepository:
    """负责用户表的读取"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_username(self, username: str) -> UserInfo | None:
        """按登录名查询用户，不存在时返回 None"""

        statement = select(UserInfoMySQL).where(UserInfoMySQL.username == username)
        result = await self.session.execute(statement)
        model = result.scalar_one_or_none()
        return UserInfoMapper.to_entity(model) if model else None
