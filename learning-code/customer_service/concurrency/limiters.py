"""
?????2026-05-31
????v0.2.0
??????? 21 - ??????????????
?????
1. ?? LLM ????????????
2. ???? LLM ?????? LLM ??????
3. ?? TTL ??????? release ???????????
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class LimitDecision:
    """?????????"""

    allowed: bool
    reason: str | None = None


@dataclass(frozen=True)
class ConcurrencySnapshot:
    """???????????"""

    global_llm_in_use: int
    tenant_llm_in_use: dict[str, int]


@dataclass(frozen=True)
class _Token:
    """???????"""

    tenant_id: str
    token_id: str
    expires_at: float


class InMemoryConcurrencyLimiter:
    """?????????? Redis ?????????????"""

    def __init__(
        self,
        *,
        max_global_llm_concurrency: int,
        max_tenant_llm_concurrency: int,
        token_ttl_seconds: int,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.max_global_llm_concurrency = max_global_llm_concurrency
        self.max_tenant_llm_concurrency = max_tenant_llm_concurrency
        self.token_ttl_seconds = token_ttl_seconds
        self.clock = clock or time.time
        self._llm_tokens: dict[tuple[str, str], _Token] = {}

    def acquire_llm(self, *, tenant_id: str, token_id: str) -> LimitDecision:
        """???? LLM ??????????????????"""
        self._prune_expired_tokens()
        key = (tenant_id, token_id)
        if key in self._llm_tokens:
            return LimitDecision(allowed=True)

        if len(self._llm_tokens) >= self.max_global_llm_concurrency:
            return LimitDecision(
                allowed=False,
                reason="global llm concurrency limit reached",
            )

        if self._tenant_token_count(tenant_id) >= self.max_tenant_llm_concurrency:
            return LimitDecision(
                allowed=False,
                reason="tenant llm concurrency limit reached",
            )

        self._llm_tokens[key] = _Token(
            tenant_id=tenant_id,
            token_id=token_id,
            expires_at=self.clock() + self.token_ttl_seconds,
        )
        return LimitDecision(allowed=True)

    def release_llm(self, *, tenant_id: str, token_id: str) -> None:
        """?? LLM ????????????????"""
        self._llm_tokens.pop((tenant_id, token_id), None)

    def snapshot(self) -> ConcurrencySnapshot:
        """??????????????????????"""
        self._prune_expired_tokens()
        tenant_counts: dict[str, int] = {}
        for token in self._llm_tokens.values():
            tenant_counts[token.tenant_id] = tenant_counts.get(token.tenant_id, 0) + 1
        return ConcurrencySnapshot(
            global_llm_in_use=len(self._llm_tokens),
            tenant_llm_in_use=tenant_counts,
        )

    def _tenant_token_count(self, tenant_id: str) -> int:
        return sum(1 for token in self._llm_tokens.values() if token.tenant_id == tenant_id)

    def _prune_expired_tokens(self) -> None:
        now = self.clock()
        expired_keys = [key for key, token in self._llm_tokens.items() if token.expires_at <= now]
        for key in expired_keys:
            self._llm_tokens.pop(key, None)
# 学习说明：v0.2.0 高并发结构
# 这个学习镜像文件用于理解运行版代码，不作为生产部署来源。
# async 表示 API 入口尽快返回；Redis 用于队列、状态、限流和结果共享。
# 队列用于削峰和背压；worker 用于执行 LLM 慢任务；限流用于保护全局和租户级并发。
# 调试建议：先跑对应 pytest，再看任务状态、队列长度、Redis 健康状态和 limiter snapshot。
