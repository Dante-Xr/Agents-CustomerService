"""
开发日期：2026-06-02
版本号：v0.2.2
关联任务：v0.2.2 M5 - Redis 原子性 / M7 - Worker 可靠消费
功能变化：
1. InMemoryTaskQueue 和 RedisTaskQueue 实现了统一的任务队列接口。
2. InMemoryTaskQueue 用于无 Redis 的本地测试。
3. v0.2.2 M5: RedisTaskQueue.enqueue 使用 Lua 脚本实现原子入队。
4. v0.2.2 M7: 增加 processing queue、ack、retry count、dead letter queue。
5. v0.2.4: 增加 processing queue 显式恢复接口，供 worker 崩溃后重排任务。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from enum import StrEnum
from threading import RLock
from typing import Any
from uuid import uuid4

from src.customer_service.concurrency.task_store import InMemoryTaskStore
from src.customer_service.concurrency.tasks import (
    TERMINAL_TASK_STATUSES,
    ChatTask,
    TaskStatus,
    task_payload_fingerprint,
)
from src.customer_service.security.credentials import contains_credentials


class QueueStatus(StrEnum):
    """队列状态枚举。"""

    ACCEPTED = "accepted"
    REJECTED = "rejected"
    CONFLICT = "conflict"


@dataclass(frozen=True)
class QueueDecision:
    """入队决策结果。"""

    status: QueueStatus
    task_id: str | None = None
    queue_position: int | None = None
    reason: str | None = None
    retry_after_seconds: int | None = None
    direct_reply: dict[str, Any] | None = None

    @classmethod
    def accepted(
        cls, *, task_id: str, queue_position: int, direct_reply: dict[str, Any] | None = None
    ) -> QueueDecision:
        """入队成功。"""
        return cls(
            status=QueueStatus.ACCEPTED,
            task_id=task_id,
            queue_position=queue_position,
            direct_reply=direct_reply,
        )

    @classmethod
    def rejected(cls, *, reason: str, retry_after_seconds: int) -> QueueDecision:
        """入队被拒绝。"""
        return cls(
            status=QueueStatus.REJECTED,
            reason=reason,
            retry_after_seconds=retry_after_seconds,
        )

    @classmethod
    def conflict(cls) -> QueueDecision:
        """相同幂等标识对应不同载荷，不泄露已有任务的信息。"""
        return cls(status=QueueStatus.CONFLICT, reason="idempotency payload conflict")


class InMemoryTaskQueue:
    """基于内存的任务队列实现，用于无 Redis 的测试场景。"""

    def __init__(
        self,
        *,
        store: InMemoryTaskStore,
        max_global_queue_size: int,
        max_tenant_queue_size: int,
        retry_after_seconds: int = 2,
    ) -> None:
        self.store = store
        self.max_global_queue_size = max_global_queue_size
        self.max_tenant_queue_size = max_tenant_queue_size
        self.retry_after_seconds = retry_after_seconds
        self._queue: list[tuple[str, str]] = []
        self._idempotency: dict[tuple[str, str], str] = {}
        self._lock = RLock()

    def enqueue(
        self,
        *,
        tenant_id: str,
        message: str,
        context: dict[str, Any],
        idempotency_key: str,
        locale: str | None = None,
    ) -> QueueDecision:
        """将聊天请求加入任务队列。"""
        _reject_credential_payload(message, context)
        # 统一锁保护幂等检查、容量判断和任务写入。
        with self._lock:
            return self._enqueue_locked(
                tenant_id=tenant_id,
                message=message,
                context=context,
                idempotency_key=idempotency_key,
                locale=locale,
            )

    def _enqueue_locked(
        self,
        *,
        tenant_id: str,
        message: str,
        context: dict[str, Any],
        idempotency_key: str,
        locale: str | None = None,
    ) -> QueueDecision:
        """在队列锁内检查去重及容量并写入任务。"""
        idempotency = (tenant_id, idempotency_key)
        existing_task_id = self._idempotency.get(idempotency)
        if existing_task_id is not None:
            existing = self.store.get_task(tenant_id=tenant_id, task_id=existing_task_id)
            if existing is None:
                return QueueDecision.rejected(
                    reason="idempotency task missing", retry_after_seconds=self.retry_after_seconds
                )
            if not _same_task_payload(existing, message=message, context=context, locale=locale):
                return QueueDecision.conflict()
            return QueueDecision.accepted(
                task_id=existing_task_id,
                queue_position=self._queue_position(existing_task_id),
                direct_reply=existing.direct_reply,
            )

        if len(self._queue) >= self.max_global_queue_size:
            return QueueDecision.rejected(
                reason="global queue is full",
                retry_after_seconds=self.retry_after_seconds,
            )

        if self._tenant_queue_size(tenant_id) >= self.max_tenant_queue_size:
            return QueueDecision.rejected(
                reason="tenant queue is full",
                retry_after_seconds=self.retry_after_seconds,
            )

        task = ChatTask.create(tenant_id=tenant_id, message=message, context=context, locale=locale)
        self.store.save_task(task)
        self._queue.append((tenant_id, task.id))
        self._idempotency[idempotency] = task.id
        return QueueDecision.accepted(task_id=task.id, queue_position=len(self._queue))

    def reserve_direct(
        self,
        *,
        tenant_id: str,
        message: str,
        context: dict[str, Any],
        idempotency_key: str,
        locale: str,
        direct_reply: dict[str, Any],
    ) -> QueueDecision:
        """原子登记规则直答，与入队请求共享同一幂等空间。"""
        _reject_credential_payload(message, context)
        with self._lock:
            existing_id = self._idempotency.get((tenant_id, idempotency_key))
            if existing_id is not None:
                return self._enqueue_locked(
                    tenant_id=tenant_id,
                    message=message,
                    context=context,
                    idempotency_key=idempotency_key,
                    locale=locale,
                )
            task = replace(
                ChatTask.create(
                    tenant_id=tenant_id, message=message, context=context, locale=locale
                ),
                status=TaskStatus.SUCCEEDED,
                direct_reply=direct_reply,
            )
            self.store.save_task(task)
            self._idempotency[(tenant_id, idempotency_key)] = task.id
            return QueueDecision.accepted(
                task_id=task.id, queue_position=0, direct_reply=direct_reply
            )

    def dequeue(self) -> ChatTask | None:
        """按 FIFO 顺序取回一个 queued 任务，队列空时返回 None。"""
        with self._lock:
            if not self._queue:
                return None
            tenant_id, task_id = self._queue.pop(0)
            return self.store.get_task(tenant_id=tenant_id, task_id=task_id)

    def requeue_front(self, task: ChatTask) -> None:
        """将任务放回队首，用于并发限制器拒绝后的重试。"""
        with self._lock:
            self._queue.insert(0, (task.tenant_id, task.id))

    def queue_length(self) -> int:
        """返回当前队列中等待执行的任务数。"""
        with self._lock:
            return len(self._queue)

    def _tenant_queue_size(self, tenant_id: str) -> int:
        return sum(1 for queued_tenant_id, _ in self._queue if queued_tenant_id == tenant_id)

    def _queue_position(self, task_id: str) -> int:
        for index, (_, queued_task_id) in enumerate(self._queue, start=1):
            if queued_task_id == task_id:
                return index
        return len(self._queue)


# ============================================================================
# v0.2.2 M5: Redis Lua 原子入队脚本
# ============================================================================

_ATOMIC_ENQUEUE_LUA = """
-- Redis 原子入队 Lua 脚本
-- KEYS: [1] queue_key, [2] tenant_queue_key, [3] idempotency_key, [4] task_key
-- ARGV: [1] queue_item_json, [2] task_id, [3] max_global, [4] max_tenant, [5] idempotency_ttl,
--       [6] task_json, [7] task_ttl
-- 返回: {"accepted", position} 或 {"rejected", reason}

local queue_len = redis.call('LLEN', KEYS[1])
local tenant_queue_len = redis.call('LLEN', KEYS[2])
local idempotency_exists = redis.call('EXISTS', KEYS[3])

-- 1. 检查幂等键
if idempotency_exists == 1 then
    local existing_task_id = redis.call('GET', KEYS[3])
    return {'accepted', existing_task_id, queue_len}
end

-- 2. 检查全局队列上限
local max_global = tonumber(ARGV[3])
if queue_len >= max_global then
    return {'rejected', 'global queue is full'}
end

-- 3. 检查租户队列上限
local max_tenant = tonumber(ARGV[4])
if tenant_queue_len >= max_tenant then
    return {'rejected', 'tenant queue is full'}
end

-- 4. 原子写入：队列项 + 租户队列 + 幂等键
redis.call('RPUSH', KEYS[1], ARGV[1])
redis.call('RPUSH', KEYS[2], ARGV[2])
redis.call('SETEX', KEYS[3], ARGV[5], ARGV[2])
redis.call('SETEX', KEYS[4], ARGV[7], ARGV[6])

return {'accepted', ARGV[2], queue_len + 1}
"""

# 规则回复和排队任务共用映射，保证两条路径竞争时只有一个获胜。
_ATOMIC_DIRECT_LUA = """
local existing = redis.call('GET', KEYS[1])
if existing then return existing end
redis.call('SETEX', KEYS[1], ARGV[3], ARGV[1])
redis.call('SETEX', KEYS[2], ARGV[4], ARGV[2])
return ARGV[1]
"""

# 待处理项迁移、租约创建和 processing 回执在同一个 Redis 事务中完成。
_LEASE_DEQUEUE_LUA = """
local raw = redis.call('LPOP', KEYS[1])
if not raw then return nil end
local item = cjson.decode(raw)
local lease = 'cs:lease:' .. item.tenant_id .. ':' .. item.task_id
if redis.call('EXISTS', lease) == 1 then
  redis.call('LREM', 'cs:queue:tenant:' .. item.tenant_id, 1, item.task_id)
  return {'duplicate'}
end
local receipt = cjson.encode({tenant_id=item.tenant_id, task_id=item.task_id, token=ARGV[1]})
redis.call('SET', lease, ARGV[1], 'EX', ARGV[2])
redis.call('RPUSH', KEYS[2], receipt)
redis.call('LREM', 'cs:queue:tenant:' .. item.tenant_id, 1, item.task_id)
return {raw, receipt}
"""

_LEASE_ACK_LUA = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] then return 0 end
redis.call('LREM', KEYS[2], 1, ARGV[2])
redis.call('DEL', KEYS[1])
return 1
"""

_LEASE_RENEW_LUA = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] then return 0 end
return redis.call('EXPIRE', KEYS[1], ARGV[2])
"""

_LEASE_RECOVER_LUA = """
if redis.call('EXISTS', KEYS[1]) == 1 then return 0 end
if redis.call('LREM', KEYS[2], 1, ARGV[1]) == 0 then return 0 end
local raw = redis.call('GET', KEYS[3])
if not raw then return 0 end
local task = cjson.decode(raw)
if task.status == 'cancelled' or task.status == 'succeeded' or task.status == 'failed'
   or task.status == 'timeout' or task.status == 'rejected' then return 0 end
task.status = 'queued'
redis.call('SET', KEYS[3], cjson.encode(task), 'KEEPTTL')
redis.call('LPUSH', KEYS[4], ARGV[2])
redis.call('LPUSH', KEYS[5], task.id)
return 1
"""

_LEASE_REQUEUE_LUA = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] then return 0 end
local raw = redis.call('GET', KEYS[3])
if not raw then return 0 end
local task = cjson.decode(raw)
if task.status ~= 'queued' then return 0 end
redis.call('LPUSH', KEYS[4], ARGV[3])
redis.call('LPUSH', KEYS[5], task.id)
redis.call('LREM', KEYS[2], 1, ARGV[2])
redis.call('DEL', KEYS[1])
return 1
"""

_LEASE_FAILURE_LUA = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] then return 'lost' end
local raw = redis.call('GET', KEYS[3])
if not raw then return 'lost' end
local task = cjson.decode(raw)
if task.status == 'cancelled' or task.status == 'succeeded' or task.status == 'failed'
   or task.status == 'timeout' or task.status == 'rejected' then
  redis.call('LREM', KEYS[2], 1, ARGV[2])
  redis.call('DEL', KEYS[1])
  return task.status
end
local retries = tonumber(redis.call('GET', KEYS[6]) or '0')
if retries >= tonumber(ARGV[4]) then
  task.status = ARGV[5]
  task.error = ARGV[6]
  redis.call('RPUSH', KEYS[7], ARGV[7])
else
  task.status = 'queued'
  task.error = cjson.null
  redis.call('SETEX', KEYS[6], 3600, retries + 1)
  redis.call('LPUSH', KEYS[4], ARGV[3])
  redis.call('LPUSH', KEYS[5], task.id)
end
redis.call('SET', KEYS[3], cjson.encode(task), 'KEEPTTL')
redis.call('LREM', KEYS[2], 1, ARGV[2])
redis.call('DEL', KEYS[1])
if retries >= tonumber(ARGV[4]) then return 'dead_lettered' end
return 'retried'
"""


class RedisTaskQueue:
    """Redis 支持的任务队列，供 API/worker 两端共享。

    v0.2.2 M5: enqueue 使用 Lua 脚本实现原子操作。
    v0.2.2 M7: 增加 processing queue、retry count、dead letter queue。
    """

    # M7: 最大重试次数
    MAX_RETRIES = 3

    def __init__(
        self,
        *,
        redis,
        store,
        max_global_queue_size: int,
        max_tenant_queue_size: int,
        retry_after_seconds: int = 2,
        queue_key: str = "cs:queue:default",
        processing_queue_key: str = "cs:queue:processing",
        dead_letter_key: str = "cs:queue:dead",
        lease_seconds: int = 30,
    ) -> None:
        self.redis = redis
        self.store = store
        self.max_global_queue_size = max_global_queue_size
        self.max_tenant_queue_size = max_tenant_queue_size
        self.retry_after_seconds = retry_after_seconds
        self.queue_key = queue_key
        self.processing_queue_key = processing_queue_key  # M7: 正在处理队列
        self.dead_letter_key = dead_letter_key  # M7: 死信队列
        self.lease_seconds = lease_seconds

        # M5: 加载 Lua 脚本到 Redis
        try:
            self._atomic_enqueue = redis.register_script(_ATOMIC_ENQUEUE_LUA)
            self._atomic_direct = redis.register_script(_ATOMIC_DIRECT_LUA)
        except AttributeError:
            # 如果 Redis 客户端不支持 register_script（如 fakeredis），
            # 退化为非原子实现，在文档中记录一致性边界
            self._atomic_enqueue = None
            self._atomic_direct = None

    def lookup_existing(
        self,
        *,
        tenant_id: str,
        idempotency_key: str,
        message: str,
        context: dict[str, Any],
        locale: str | None = None,
        candidate_task_id: str | None = None,
    ) -> QueueDecision | None:
        """只读对账：仅在映射及匹配的任务仍存在时返回原任务。"""
        raw = self.redis.get(self._idempotency_key(tenant_id, idempotency_key))
        if raw is None and candidate_task_id is None:
            return None
        task_id = _decode_redis_text(raw) if raw is not None else candidate_task_id
        if candidate_task_id is not None and task_id != candidate_task_id:
            raise RuntimeError("idempotency mapping does not match recorded task")
        task = self.store.get_task(tenant_id=tenant_id, task_id=task_id)
        if task is None:
            return None
        if not _same_task_payload(task, message=message, context=context, locale=locale):
            raise RuntimeError("idempotency task payload mismatch")
        return QueueDecision.accepted(
            task_id=task_id, queue_position=self.queue_length(), direct_reply=task.direct_reply
        )

    def enqueue(
        self,
        *,
        tenant_id: str,
        message: str,
        context: dict[str, Any],
        idempotency_key: str,
        locale: str | None = None,
        candidate_task_id: str | None = None,
    ) -> QueueDecision:
        """使用 Lua 脚本原子入队。若 Lua 不可用，退化为事务模式。"""
        _reject_credential_payload(message, context)
        idempotency_redis_key = self._idempotency_key(tenant_id, idempotency_key)
        tenant_queue = self._tenant_queue_key(tenant_id)

        # 任务数据与队列引用必须在同一个 Lua 事务中写入，避免消费者先取到
        # 引用而读取不到任务，或者拒绝/幂等复用时留下孤儿任务。
        task = ChatTask.create(tenant_id=tenant_id, message=message, context=context, locale=locale)
        if candidate_task_id is not None:
            task = replace(task, id=candidate_task_id)
        queue_item = self._queue_item(task)

        if self._atomic_enqueue is not None:
            # M5: 使用 Lua 脚本原子入队
            result = self._atomic_enqueue(
                keys=[
                    self.queue_key,
                    tenant_queue,
                    idempotency_redis_key,
                    self._task_key(task),
                ],
                args=[
                    queue_item,
                    task.id,
                    self.max_global_queue_size,
                    self.max_tenant_queue_size,
                    min(3600, self.store.task_ttl_seconds),
                    self._task_json(task),
                    self.store.task_ttl_seconds,
                ],
            )
            status = _decode_redis_text(result[0])
            if status == "accepted":
                task_id = _decode_redis_text(result[1])
                position = int(result[2]) if len(result) > 2 else 0
                if task_id != task.id:
                    existing = self.store.get_task(tenant_id=tenant_id, task_id=task_id)
                    if existing is None:
                        return QueueDecision.rejected(
                            reason="idempotency task missing",
                            retry_after_seconds=self.retry_after_seconds,
                        )
                    if not _same_task_payload(
                        existing, message=message, context=context, locale=locale
                    ):
                        return QueueDecision.conflict()
                    return QueueDecision.accepted(
                        task_id=task_id, queue_position=position, direct_reply=existing.direct_reply
                    )
                return QueueDecision.accepted(task_id=task_id, queue_position=position)
            else:
                reason = _decode_redis_text(result[1]) if len(result) > 1 else "rejected"
                return QueueDecision.rejected(
                    reason=str(reason),
                    retry_after_seconds=self.retry_after_seconds,
                )
        else:
            # 降级：非原子实现（记录在文档中）
            return self._enqueue_non_atomic(
                task=task,
                queue_item=queue_item,
                tenant_id=tenant_id,
                tenant_queue=tenant_queue,
                idempotency_redis_key=idempotency_redis_key,
            )

    def _enqueue_non_atomic(
        self,
        *,
        task: ChatTask,
        queue_item: str,
        tenant_id: str,
        tenant_queue: str,
        idempotency_redis_key: str,
    ) -> QueueDecision:
        """非原子入队 — 当 Redis 客户端不支持 Lua 时的降级方案。

        注意：此实现存在先读后写的竞态窗口。
        """
        existing_task_id = self.redis.get(idempotency_redis_key)
        if existing_task_id is not None:
            task_id = _decode_redis_text(existing_task_id)
            existing = self.store.get_task(tenant_id=tenant_id, task_id=task_id)
            if existing is None:
                return QueueDecision.rejected(
                    reason="idempotency task missing", retry_after_seconds=self.retry_after_seconds
                )
            if not _same_task_payload(
                existing, message=task.message, context=task.context, locale=task.locale
            ):
                return QueueDecision.conflict()
            return QueueDecision.accepted(
                task_id=task_id,
                queue_position=max(self.queue_length(), 1),
                direct_reply=existing.direct_reply,
            )

        if self.queue_length() >= self.max_global_queue_size:
            return QueueDecision.rejected(
                reason="global queue is full",
                retry_after_seconds=self.retry_after_seconds,
            )

        if self._tenant_queue_length(tenant_id) >= self.max_tenant_queue_size:
            return QueueDecision.rejected(
                reason="tenant queue is full",
                retry_after_seconds=self.retry_after_seconds,
            )

        self.store.save_task(task)
        self.redis.rpush(self.queue_key, queue_item)
        self.redis.rpush(tenant_queue, task.id)
        # 去重映射不能比任务保存得更久，否则重试会拿到失效任务号。
        self.redis.setex(idempotency_redis_key, min(3600, self.store.task_ttl_seconds), task.id)
        return QueueDecision.accepted(task_id=task.id, queue_position=self.queue_length())

    def reserve_direct(
        self,
        *,
        tenant_id: str,
        message: str,
        context: dict[str, Any],
        idempotency_key: str,
        locale: str,
        direct_reply: dict[str, Any],
        candidate_task_id: str | None = None,
    ) -> QueueDecision:
        """通过共享幂等映射登记直答，不创建等待队列项。"""
        _reject_credential_payload(message, context)
        task = replace(
            ChatTask.create(tenant_id=tenant_id, message=message, context=context, locale=locale),
            status=TaskStatus.SUCCEEDED,
            direct_reply=direct_reply,
        )
        if candidate_task_id is not None:
            task = replace(task, id=candidate_task_id)
        key = self._idempotency_key(tenant_id, idempotency_key)
        if self._atomic_direct is not None:
            task_id = _decode_redis_text(
                self._atomic_direct(
                    keys=[key, self._task_key(task)],
                    args=[
                        task.id,
                        self._task_json(task),
                        min(3600, self.store.task_ttl_seconds),
                        self.store.task_ttl_seconds,
                    ],
                )
            )
        else:
            # 非原子路径仅供本地测试替身使用。
            existing_id = self.redis.get(key)
            if existing_id is None:
                self.store.save_task(task)
                self.redis.setex(key, min(3600, self.store.task_ttl_seconds), task.id)
                task_id = task.id
            else:
                task_id = _decode_redis_text(existing_id)
        if task_id == task.id:
            return QueueDecision.accepted(
                task_id=task.id, queue_position=0, direct_reply=direct_reply
            )
        existing = self.store.get_task(tenant_id=tenant_id, task_id=task_id)
        if existing is None:
            return QueueDecision.rejected(
                reason="idempotency task missing", retry_after_seconds=self.retry_after_seconds
            )
        if not _same_task_payload(existing, message=message, context=context, locale=locale):
            return QueueDecision.conflict()
        return QueueDecision.accepted(
            task_id=task_id, queue_position=self.queue_length(), direct_reply=existing.direct_reply
        )

    def dequeue(self) -> ChatTask | None:
        """M7: 从队列取出任务，移入 processing queue（可靠消费）。"""
        if hasattr(self.redis, "eval"):
            token = uuid4().hex
            result = self.redis.eval(
                _LEASE_DEQUEUE_LUA,
                2,
                self.queue_key,
                self.processing_queue_key,
                token,
                self.lease_seconds,
            )
            if not result or _decode_redis_text(result[0]) == "duplicate":
                return None
            payload = json.loads(_decode_redis_text(result[0]))
            receipt = _decode_redis_text(result[1])
            task = self.store.get_task(tenant_id=payload["tenant_id"], task_id=payload["task_id"])
            if task is None:
                self.redis.eval(
                    _LEASE_ACK_LUA,
                    2,
                    f"cs:lease:{payload['tenant_id']}:{payload['task_id']}",
                    self.processing_queue_key,
                    token,
                    receipt,
                )
                return None
            return replace(task, delivery_token=token, processing_receipt=receipt)
        # Redis 6.2+ 使用 LMOVE 原子地把待处理任务转入 processing，避免
        # LPOP 与 RPUSH 之间的崩溃窗口。测试替身不支持时保留兼容降级路径。
        move = getattr(self.redis, "lmove", None)
        raw = (
            move(self.queue_key, self.processing_queue_key, "LEFT", "RIGHT")
            if move is not None
            else self.redis.lpop(self.queue_key)
        )
        if raw is None:
            return None
        payload = json.loads(_decode_redis_text(raw))
        tenant_id = payload["tenant_id"]
        task_id = payload["task_id"]

        if move is None:
            # 仅供旧 Redis/FakeRedis 兼容；生产 Redis 必须具备 LMOVE。
            self.redis.rpush(self.processing_queue_key, self._processing_item(tenant_id, task_id))
        self.redis.lrem(self._tenant_queue_key(tenant_id), 1, task_id)
        return self.store.get_task(tenant_id=tenant_id, task_id=task_id)

    def ack(self, task: ChatTask) -> None:
        """M7: 确认任务已成功处理，从 processing queue 移除。"""
        if task.delivery_token is not None:
            self.redis.eval(
                _LEASE_ACK_LUA,
                2,
                self.lease_key(task),
                self.processing_queue_key,
                task.delivery_token,
                task.processing_receipt,
            )
            return
        item = self._processing_item(task.tenant_id, task.id)
        self.redis.lrem(self.processing_queue_key, 1, item)

    def recover_processing_tasks(self) -> int:
        """将 processing queue 中未完成的任务恢复回等待队列。

        这个方法用于 worker 崩溃后的显式恢复流程；正常处理中不应频繁调用。
        """
        recovered = 0
        for raw_item in list(self.redis.lrange(self.processing_queue_key, 0, -1)):
            item = _decode_redis_text(raw_item)
            payload = json.loads(item)
            tenant_id = payload["tenant_id"]
            task_id = payload["task_id"]
            if hasattr(self.redis, "eval"):
                queue_item = json.dumps(
                    {"tenant_id": tenant_id, "task_id": task_id}, ensure_ascii=False
                )
                recovered += int(
                    self.redis.eval(
                        _LEASE_RECOVER_LUA,
                        5,
                        f"cs:lease:{tenant_id}:{task_id}",
                        self.processing_queue_key,
                        f"cs:task:{tenant_id}:{task_id}",
                        self.queue_key,
                        self._tenant_queue_key(tenant_id),
                        item,
                        queue_item,
                    )
                )
                continue
            task = self.store.get_task(tenant_id=tenant_id, task_id=task_id)
            if task is not None and task.status not in TERMINAL_TASK_STATUSES:
                if task.status != TaskStatus.QUEUED:
                    self.store.update_task_status(
                        tenant_id=tenant_id,
                        task_id=task_id,
                        status=TaskStatus.QUEUED,
                    )
                    task = task.with_status(TaskStatus.QUEUED)
                self.requeue_front(task)
                recovered += 1
            self.redis.lrem(self.processing_queue_key, 1, item)
        return recovered

    def requeue_front(self, task: ChatTask) -> None:
        """将任务放回队首（重试）。"""
        if task.delivery_token is not None:
            self.redis.eval(
                _LEASE_REQUEUE_LUA,
                5,
                self.lease_key(task),
                self.processing_queue_key,
                self._task_key(task),
                self.queue_key,
                self._tenant_queue_key(task.tenant_id),
                task.delivery_token,
                task.processing_receipt,
                self._queue_item(task),
            )
            return
        self.redis.lpush(self.queue_key, self._queue_item(task))
        self.redis.lpush(self._tenant_queue_key(task.tenant_id), task.id)

    def retry_or_dead_letter(self, task: ChatTask) -> str:
        """M7: 根据重试次数决定重新入队或移入死信队列。

        返回: "retried" 或 "dead_lettered"
        """
        retry_count = self._get_retry_count(task)
        if retry_count >= self.MAX_RETRIES:
            # 移入死信队列
            item = json.dumps(
                {
                    "tenant_id": task.tenant_id,
                    "task_id": task.id,
                    "message": task.message,
                    "error": task.error,
                    "retries": retry_count,
                }
            )
            self.redis.rpush(self.dead_letter_key, item)
            return "dead_lettered"

        # 增加重试计数并重新入队
        self._increment_retry_count(task)
        self.requeue_front(task)
        return "retried"

    def queue_length(self) -> int:
        """返回当前 Redis 等待队列长度。"""
        return int(self.redis.llen(self.queue_key))

    def _tenant_queue_length(self, tenant_id: str) -> int:
        return int(self.redis.llen(self._tenant_queue_key(tenant_id)))

    @staticmethod
    def lease_key(task: ChatTask) -> str:
        """定位本次领取所保护的任务租约。"""
        return f"cs:lease:{task.tenant_id}:{task.id}"

    def renew_lease(self, task: ChatTask) -> bool:
        """仅当前领取者可续期；失联后禁止旧消费者复活租约。"""
        return bool(
            self.redis.eval(
                _LEASE_RENEW_LUA, 1, self.lease_key(task), task.delivery_token, self.lease_seconds
            )
        )

    def claim_task(self, task: ChatTask) -> bool:
        """以领取令牌原子标记任务执行中。"""
        return self.store.claim_task(
            tenant_id=task.tenant_id, task_id=task.id, lease_token=task.delivery_token
        )

    def save_result(self, task: ChatTask, result, ttl_seconds: int) -> bool:
        """仅当前有效租约可以提交结果。"""
        return (
            self.store.save_result(
                tenant_id=task.tenant_id,
                task_id=task.id,
                result=result,
                ttl_seconds=ttl_seconds,
                lease_token=task.delivery_token,
            )
            is not None
        )

    def fail_task(self, task: ChatTask, status: TaskStatus, error: str) -> str:
        """原子校验租约并决定重试或死信，旧消费者不能重排任务。"""
        dead_item = json.dumps(
            {"tenant_id": task.tenant_id, "task_id": task.id, "error": error}, ensure_ascii=False
        )
        result = self.redis.eval(
            _LEASE_FAILURE_LUA,
            7,
            self.lease_key(task),
            self.processing_queue_key,
            self._task_key(task),
            self.queue_key,
            self._tenant_queue_key(task.tenant_id),
            f"cs:retry:{task.tenant_id}:{task.id}",
            self.dead_letter_key,
            task.delivery_token,
            task.processing_receipt,
            self._queue_item(task),
            self.MAX_RETRIES,
            status.value,
            error,
            dead_item,
        )
        return _decode_redis_text(result)

    def _get_retry_count(self, task: ChatTask) -> int:
        """M7: 获取任务的重试次数。"""
        raw = self.redis.get(f"cs:retry:{task.tenant_id}:{task.id}")
        if raw is None:
            return 0
        return int(_decode_redis_text(raw))

    def _increment_retry_count(self, task: ChatTask) -> None:
        """M7: 增加任务重试计数。"""
        key = f"cs:retry:{task.tenant_id}:{task.id}"
        current = self._get_retry_count(task)
        self.redis.setex(key, 3600, str(current + 1))

    @staticmethod
    def _tenant_queue_key(tenant_id: str) -> str:
        return f"cs:queue:tenant:{tenant_id}"

    @staticmethod
    def _processing_item(tenant_id: str, task_id: str) -> str:
        return json.dumps({"tenant_id": tenant_id, "task_id": task_id})

    @staticmethod
    def _idempotency_key(tenant_id: str, idempotency_key: str) -> str:
        # v0.2.2: 使用安全化的幂等键格式，不包含原始 message
        from src.customer_service.security.idempotency import make_redis_idempotency_redis_key

        return make_redis_idempotency_redis_key(tenant_id, idempotency_key)

    @staticmethod
    def _task_key(task: ChatTask) -> str:
        return f"cs:task:{task.tenant_id}:{task.id}"

    @staticmethod
    def _task_json(task: ChatTask) -> str:
        return json.dumps(
            {
                "id": task.id,
                "tenant_id": task.tenant_id,
                "message": task.message,
                "context": dict(task.context),
                # 任务状态由 Lua 更新，保留字符串副本以避免空数组类型丢失。
                "context_json": json.dumps(task.context, ensure_ascii=False),
                "locale": task.locale,
                "payload_fingerprint": task.payload_fingerprint,
                "direct_reply_json": json.dumps(task.direct_reply, ensure_ascii=False),
                "status": task.status.value,
                "error": task.error,
            },
            ensure_ascii=False,
        )

    @staticmethod
    def _queue_item(task: ChatTask) -> str:
        return json.dumps(
            {"tenant_id": task.tenant_id, "task_id": task.id},
            ensure_ascii=False,
        )


def _reject_credential_payload(message: str, context: dict[str, Any]) -> None:
    """队列入口再次校验，防止内部调用绕过 Chat API。"""
    if contains_credentials(message) or contains_credentials(context):
        raise ValueError("credential data is not allowed in chat")


def _same_task_payload(
    task: ChatTask, *, message: str, context: dict[str, Any], locale: str | None
) -> bool:
    """比较重试的完整载荷；不同键顺序不视为内容变化。"""
    if task.payload_fingerprint is not None:
        return task.payload_fingerprint == task_payload_fingerprint(message, context, locale)
    if task.message != message or task.locale != locale:
        return False
    return json.dumps(task.context, sort_keys=True, ensure_ascii=True) == json.dumps(
        context, sort_keys=True, ensure_ascii=True
    )


def _decode_redis_text(raw: object) -> str:
    if isinstance(raw, bytes):
        return raw.decode("utf-8")
    return str(raw)
