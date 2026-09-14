"""
认证相关异常

集中定义认证流程中的业务异常，让 Service 层用统一方式表达失败原因，
API 层再把它们转换成对应的 HTTP 状态码。
"""


class AuthError(Exception):
    """用户名密码错误、账号停用等认证失败"""


class TokenError(Exception):
    """令牌缺失、格式错误、签名不匹配或已过期"""
