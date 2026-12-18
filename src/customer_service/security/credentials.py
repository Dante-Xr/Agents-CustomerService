"""拒绝将可识别的认证凭据放入聊天正文或持久队列。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

# 仅识别明确的凭据字段；授权引用等业务标识由后续授权协议单独约束。
_CREDENTIAL_FIELDS = frozenset(
    {
        "password",
        "passwd",
        "secret",
        "clientsecret",
        "hmacsecret",
        "apikey",
        "authorization",
        "token",
        "accesstoken",
        "refreshtoken",
        "idtoken",
        "sessiontoken",
        "servicetoken",
        "bearertoken",
        "authtoken",
        "credential",
        "credentials",
        "privatekey",
        "cookie",
        "setcookie",
        "dpop",
        "jwt",
    }
)
_CREDENTIAL_TEXT = re.compile(
    r"(?i)\bbearer\s+[a-z0-9._~+/-]{8,}={0,2}"
    r"|\b(?:sk|pk)[-_](?:live|test)?[-_a-z0-9]{10,}\b"
    r"|\beyJ[a-zA-Z0-9_-]{9,}\.[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}\b"
)


def contains_credentials(value: Any) -> bool:
    """检查常见凭据字段及可识别的令牌文本，支持嵌套对象和数组。"""
    if isinstance(value, Mapping):
        for key, item in value.items():
            normalized = "".join(char for char in str(key).lower() if char.isalnum())
            if normalized in _CREDENTIAL_FIELDS and item not in (None, ""):
                return True
            if contains_credentials(item):
                return True
        return False
    if isinstance(value, (list, tuple)):
        return any(contains_credentials(item) for item in value)
    return isinstance(value, str) and _CREDENTIAL_TEXT.search(value) is not None
