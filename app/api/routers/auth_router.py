"""
认证接口路由

提供两个接口：
- POST /api/auth/login：用户名密码换令牌
- GET  /api/auth/me：用令牌换取当前用户信息
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies import get_auth_service, get_current_user
from app.api.schemas.auth_schema import LoginSchema, TokenSchema, UserSchema
from app.core.errors import AuthError
from app.core.log import logger
from app.entities.user_info import UserInfo
from app.services.auth_service import AuthService

auth_router = APIRouter(prefix="/api/auth", tags=["auth"])


def _to_user_schema(user: UserInfo) -> UserSchema:
    return UserSchema(
        username=user.username, display_name=user.display_name, role=user.role
    )


@auth_router.post("/login", response_model=TokenSchema)
async def login_handler(
    payload: LoginSchema,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
):
    """校验用户名密码并签发访问令牌"""

    try:
        user, token, expires_in = await auth_service.authenticate(
            payload.username, payload.password
        )
    except AuthError as exc:
        logger.warning(f"登录失败：{payload.username} - {exc}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)
        ) from exc

    logger.info(f"登录成功：{user.username}（{user.role}）")
    return TokenSchema(
        access_token=token, expires_in=expires_in, user=_to_user_schema(user)
    )


@auth_router.get("/me", response_model=UserSchema)
async def me_handler(
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """返回当前登录用户信息，用于前端刷新页面后恢复登录态"""

    return _to_user_schema(current_user)
