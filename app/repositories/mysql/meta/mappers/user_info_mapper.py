"""UserInfo 映射器：负责用户业务实体与 ORM 模型之间的转换"""

from app.entities.user_info import UserInfo
from app.models.user_info import UserInfoMySQL


class UserInfoMapper:
    """负责 `UserInfo` 与 `UserInfoMySQL` 之间的双向转换"""

    @staticmethod
    def to_entity(model: UserInfoMySQL) -> UserInfo:
        return UserInfo(
            id=model.id,
            username=model.username,
            password_hash=model.password_hash,
            display_name=model.display_name,
            role=model.role or "analyst",
            status=model.status or "active",
        )

    @staticmethod
    def to_model(entity: UserInfo) -> UserInfoMySQL:
        return UserInfoMySQL(
            id=entity.id,
            username=entity.username,
            password_hash=entity.password_hash,
            display_name=entity.display_name,
            role=entity.role,
            status=entity.status,
        )
