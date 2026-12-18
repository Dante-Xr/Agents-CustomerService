"""队列及任务存储不可用时的安全 HTTP 响应。"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import ParamSpec, TypeVar

from fastapi import HTTPException

LOGGER = logging.getLogger("customer_service.api.availability")
P = ParamSpec("P")
T = TypeVar("T")


def require_storage(operation: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
    """存储结果不确定时返回 503；避免把可能已入队的任务当作最终失败交付。"""
    try:
        return operation(*args, **kwargs)
    except Exception as exc:
        # 异常文本可能包含连接地址或凭据，只记录异常类型，不记录请求数据。
        LOGGER.error("Storage operation failed: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="task service unavailable") from None
