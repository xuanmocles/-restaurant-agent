"""
认证与令牌工具

提供两类能力，全部基于 Python 标准库实现，不引入额外依赖：

1. 密码哈希与校验：PBKDF2-HMAC-SHA256，随机盐值，哈希串自带算法与迭代次数，
   便于以后平滑升级参数；
2. JWT（HS256）签发与校验：header.payload.signature 三段式结构，
   使用 HMAC-SHA256 签名，校验签名与过期时间。

如果后续环境可以安装第三方库，可以在不改动调用方的前提下把这里替换为
PyJWT + bcrypt/argon2，函数签名保持不变即可。
"""

import base64
import hashlib
import hmac
import json
import secrets
import time

from app.conf.app_config import app_config
from app.core.errors import TokenError

# PBKDF2 迭代次数，兼顾安全性与登录耗时
PBKDF2_ITERATIONS = 120_000
_HASH_ALGORITHM = "pbkdf2_sha256"


# ---------------------------------------------------------------------------
# 密码哈希
# ---------------------------------------------------------------------------


def hash_password(password: str) -> str:
    """把明文密码转换成带盐哈希串，格式：算法$迭代次数$盐$哈希值"""

    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS
    ).hex()
    return f"{_HASH_ALGORITHM}${PBKDF2_ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    """校验明文密码与数据库中的哈希串是否匹配"""

    try:
        algorithm, iterations, salt, digest = stored_hash.split("$")
        if algorithm != _HASH_ALGORITHM:
            return False
        candidate = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iterations)
        ).hex()
    except (ValueError, AttributeError):
        return False
    # 使用恒定时间比较，避免通过响应时间推测密码
    return hmac.compare_digest(candidate, digest)


# ---------------------------------------------------------------------------
# JWT 签发与校验
# ---------------------------------------------------------------------------


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def _sign(signing_input: bytes) -> bytes:
    return hmac.new(
        app_config.auth.jwt_secret.encode("utf-8"), signing_input, hashlib.sha256
    ).digest()


def create_access_token(subject: str, claims: dict | None = None) -> tuple[str, int]:
    """为用户签发访问令牌，返回 (token, 有效秒数)"""

    expires_in = app_config.auth.access_token_expire_minutes * 60
    now = int(time.time())
    payload = {
        "sub": subject,
        "iat": now,
        "exp": now + expires_in,
        **(claims or {}),
    }
    header_segment = _b64url_encode(
        json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8")
    )
    payload_segment = _b64url_encode(
        json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    )
    signing_input = f"{header_segment}.{payload_segment}".encode("ascii")
    signature_segment = _b64url_encode(_sign(signing_input))
    return f"{header_segment}.{payload_segment}.{signature_segment}", expires_in


def decode_access_token(token: str) -> dict:
    """校验令牌签名与有效期，成功时返回 payload，失败时抛出 TokenError"""

    parts = token.split(".")
    if len(parts) != 3:
        raise TokenError("令牌格式不正确")

    header_segment, payload_segment, signature_segment = parts
    signing_input = f"{header_segment}.{payload_segment}".encode("ascii")
    try:
        if not hmac.compare_digest(_b64url_decode(signature_segment), _sign(signing_input)):
            raise TokenError("令牌签名校验失败")
        header = json.loads(_b64url_decode(header_segment))
        payload = json.loads(_b64url_decode(payload_segment))
    except TokenError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise TokenError("令牌内容无法解析") from exc

    if header.get("alg") != "HS256":
        raise TokenError("不支持的签名算法")
    if int(payload.get("exp", 0)) < int(time.time()):
        raise TokenError("令牌已过期，请重新登录")
    if not payload.get("sub"):
        raise TokenError("令牌缺少用户信息")
    return payload
