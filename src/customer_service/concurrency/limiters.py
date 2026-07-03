"""
开发日期：2026-06-02
版本号：v0.2.2
关联任务：v0.2.2 M5 - LLM 并发限制器
功能变化：
1. 新增 LLM 并发的获取和释放接口。
2. 支持全局和租户两个层级的 LLM 并发限制。
3. 通过 TTL 超时自动释放，release 操作保持幂等。
4. v0.2.4: Redis acquire 优先使用 Lua 脚本原子检查并写入令牌。
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class LimitDecision:
    """并发限制决策结果。"""

    allowed: bool
    reason: str | None = None


@dataclass(frozen=True)
class ConcurrencySnapshot:
    """并发度实时快照。"""

    global_llm_in_use: int
    tenant_llm_in_use: dict[str, int]


@dataclass(frozen=True)
class _Token:
    """LLM 并发令牌。"""

    tenant_id: str
    token_id: str
    expires_at: float


class InMemoryConcurrencyLimiter:
    """基于内存的并发限制器，无需 Redis 即可测试。"""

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
        """获取 LLM 并发令牌，超出上限时拒绝。"""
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
        """释放 LLM 并发令牌（幂等操作）。"""
        self._llm_tokens.pop((tenant_id, token_id), None)

    def snapshot(self) -> ConcurrencySnapshot:
        """返回当前并发度快照，含全局和各租户的令牌数。"""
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


class RedisConcurrencyLimiter:
    """Redis 支持的 LLM 并发限制器。"""

    _ATOMIC_ACQUIRE_LUA = """
local token_key = KEYS[1]
local global_key = KEYS[2]
local tenant_key = KEYS[3]

local tenant_id = ARGV[1]
local token_id = ARGV[2]
local max_global = tonumber(ARGV[3])
local max_tenant = tonumber(ARGV[4])
local ttl_seconds = tonumber(ARGV[5])

if redis.call('GET', token_key) then
    return {'accepted'}
end

local now = redis.call('TIME')
local now_ms = tonumber(now[1]) * 1000 + math.floor(tonumber(now[2]) / 1000)
redis.call('ZREMRANGEBYSCORE', global_key, '-inf', now_ms)
redis.call('ZREMRANGEBYSCORE', tenant_key, '-inf', now_ms)

if redis.call('ZCARD', global_key) >= max_global then
    return {'rejected', 'global llm concurrency limit reached'}
end
if redis.call('ZCARD', tenant_key) >= max_tenant then
    return {'rejected', 'tenant llm concurrency limit reached'}
end

local expires_at = now_ms + ttl_seconds * 1000
redis.call('SETEX', token_key, ttl_seconds, tenant_id)
redis.call('ZADD', global_key, expires_at, token_key)
redis.call('ZADD', tenant_key, expires_at, token_key)
return {'accepted'}
"""

    def __init__(
        self,
        *,
        redis,
        max_global_llm_concurrency: int,
        max_tenant_llm_concurrency: int,
        token_ttl_seconds: int,
    ) -> None:
        self.redis = redis
        self.max_global_llm_concurrency = max_global_llm_concurrency
        self.max_tenant_llm_concurrency = max_tenant_llm_concurrency
        self.token_ttl_seconds = token_ttl_seconds
        try:
            self._atomic_acquire = redis.register_script(self._ATOMIC_ACQUIRE_LUA)
        except AttributeError:
            self._atomic_acquire = None

    def acquire_llm(self, *, tenant_id: str, token_id: str) -> LimitDecision:
        """通过 Redis 获取 LLM 并发令牌。"""
        key = self._token_key(tenant_id=tenant_id, token_id=token_id)
        if self._atomic_acquire is not None:
            return self._acquire_llm_atomic(
                tenant_id=tenant_id,
                token_id=token_id,
                token_key=key,
            )

        # 降级路径用于不支持 register_script 的测试替身；真实 Redis 应走 Lua。
        if self.redis.get(key) is not None:
            return LimitDecision(allowed=True)

        snapshot = self.snapshot()
        if snapshot.global_llm_in_use >= self.max_global_llm_concurrency:
            return LimitDecision(
                allowed=False,
                reason="global llm concurrency limit reached",
            )
        if snapshot.tenant_llm_in_use.get(tenant_id, 0) >= self.max_tenant_llm_concurrency:
            return LimitDecision(
                allowed=False,
                reason="tenant llm concurrency limit reached",
            )

        self.redis.setex(key, self.token_ttl_seconds, tenant_id)
        return LimitDecision(allowed=True)

    def release_llm(self, *, tenant_id: str, token_id: str) -> None:
        """释放 Redis LLM 并发令牌。"""
        token_key = self._token_key(tenant_id=tenant_id, token_id=token_id)
        self.redis.delete(token_key)
        if hasattr(self.redis, "zrem"):
            self.redis.zrem(self._global_zset_key(), token_key)
            self.redis.zrem(self._tenant_zset_key(tenant_id), token_key)

    def snapshot(self) -> ConcurrencySnapshot:
        """扫描 Redis 获取并发度快照。"""
        tenant_counts: dict[str, int] = {}
        total = 0
        for key in self.redis.scan_iter(match="cs:semaphore:tenant:*"):
            key_text = key.decode("utf-8") if isinstance(key, bytes) else str(key)
            parts = key_text.split(":")
            if len(parts) != 6 or parts[4] != "llm":
                continue
            total += 1
            tenant_id = parts[3]
            tenant_counts[tenant_id] = tenant_counts.get(tenant_id, 0) + 1
        return ConcurrencySnapshot(
            global_llm_in_use=total,
            tenant_llm_in_use=tenant_counts,
        )

    @staticmethod
    def _token_key(*, tenant_id: str, token_id: str) -> str:
        return f"cs:semaphore:tenant:{tenant_id}:llm:{token_id}"

    def _acquire_llm_atomic(
        self,
        *,
        tenant_id: str,
        token_id: str,
        token_key: str,
    ) -> LimitDecision:
        result = self._atomic_acquire(
            keys=[token_key, self._global_zset_key(), self._tenant_zset_key(tenant_id)],
            args=[
                tenant_id,
                token_id,
                self.max_global_llm_concurrency,
                self.max_tenant_llm_concurrency,
                self.token_ttl_seconds,
            ],
        )
        status = _decode_redis_text(result[0])
        if status == "accepted":
            return LimitDecision(allowed=True)
        reason = _decode_redis_text(result[1]) if len(result) > 1 else "llm concurrency rejected"
        return LimitDecision(allowed=False, reason=reason)

    @staticmethod
    def _global_zset_key() -> str:
        return "cs:semaphore:global:llm"

    @staticmethod
    def _tenant_zset_key(tenant_id: str) -> str:
        return f"cs:semaphore:tenant:{tenant_id}:llm"


def _decode_redis_text(value: object) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8")
    return str(value)
