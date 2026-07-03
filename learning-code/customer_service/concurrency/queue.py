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
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from src.customer_service.concurrency.task_store import InMemoryTaskStore
from src.customer_service.concurrency.tasks import ChatTask, TaskStatus


class QueueStatus(StrEnum):
    """队列状态枚举。"""

    ACCEPTED = "accepted"
    REJECTED = "rejected"


@dataclass(frozen=True)
class QueueDecision:
    """入队决策结果。"""

    status: QueueStatus
    task_id: str | None = None
    queue_position: int | None = None
    reason: str | None = None
    retry_after_seconds: int | None = None

    @classmethod
    def accepted(cls, *, task_id: str, queue_position: int) -> QueueDecision:
        """入队成功。"""
        return cls(
            status=QueueStatus.ACCEPTED,
            task_id=task_id,
            queue_position=queue_position,
        )

    @classmethod
    def rejected(cls, *, reason: str, retry_after_seconds: int) -> QueueDecision:
        """入队被拒绝。"""
        return cls(
            status=QueueStatus.REJECTED,
            reason=reason,
            retry_after_seconds=retry_after_seconds,
        )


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

    def enqueue(
        self,
        *,
        tenant_id: str,
        message: str,
        context: dict[str, Any],
        idempotency_key: str,
    ) -> QueueDecision:
        """将聊天请求加入任务队列。"""
        idempotency = (tenant_id, idempotency_key)
        existing_task_id = self._idempotency.get(idempotency)
        if existing_task_id is not None:
            return QueueDecision.accepted(
                task_id=existing_task_id,
                queue_position=self._queue_position(existing_task_id),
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

        task = ChatTask.create(tenant_id=tenant_id, message=message, context=context)
        self.store.save_task(task)
        self._queue.append((tenant_id, task.id))
        self._idempotency[idempotency] = task.id
        return QueueDecision.accepted(task_id=task.id, queue_position=len(self._queue))

    def dequeue(self) -> ChatTask | None:
        """按 FIFO 顺序取回一个 queued 任务，队列空时返回 None。"""
        if not self._queue:
            return None
        tenant_id, task_id = self._queue.pop(0)
        return self.store.get_task(tenant_id=tenant_id, task_id=task_id)

    def requeue_front(self, task: ChatTask) -> None:
        """将任务放回队首，用于并发限制器拒绝后的重试。"""
        self._queue.insert(0, (task.tenant_id, task.id))

    def queue_length(self) -> int:
        """返回当前队列中等待执行的任务数。"""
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
-- KEYS: [1] queue_key, [2] tenant_queue_key, [3] idempotency_key
-- ARGV: [1] queue_item_json, [2] task_id, [3] max_global, [4] max_tenant, [5] idempotency_ttl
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

return {'accepted', ARGV[2], queue_len + 1}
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
    ) -> None:
        self.redis = redis
        self.store = store
        self.max_global_queue_size = max_global_queue_size
        self.max_tenant_queue_size = max_tenant_queue_size
        self.retry_after_seconds = retry_after_seconds
        self.queue_key = queue_key
        self.processing_queue_key = processing_queue_key  # M7: 正在处理队列
        self.dead_letter_key = dead_letter_key  # M7: 死信队列

        # M5: 加载 Lua 脚本到 Redis
        try:
            self._atomic_enqueue = redis.register_script(_ATOMIC_ENQUEUE_LUA)
        except AttributeError:
            # 如果 Redis 客户端不支持 register_script（如 fakeredis），
            # 退化为非原子实现，在文档中记录一致性边界
            self._atomic_enqueue = None

    def enqueue(
        self,
        *,
        tenant_id: str,
        message: str,
        context: dict[str, Any],
        idempotency_key: str,
    ) -> QueueDecision:
        """使用 Lua 脚本原子入队。若 Lua 不可用，退化为事务模式。"""
        idempotency_redis_key = self._idempotency_key(tenant_id, idempotency_key)
        tenant_queue = self._tenant_queue_key(tenant_id)

        # 创建任务对象
        task = ChatTask.create(tenant_id=tenant_id, message=message, context=context)
        self.store.save_task(task)
        queue_item = self._queue_item(task)

        if self._atomic_enqueue is not None:
            # M5: 使用 Lua 脚本原子入队
            result = self._atomic_enqueue(
                keys=[self.queue_key, tenant_queue, idempotency_redis_key],
                args=[queue_item, task.id, self.max_global_queue_size,
                      self.max_tenant_queue_size, 3600],
            )
            status = result[0]
            if status == "accepted":
                task_id = _decode_redis_text(result[1])
                position = int(result[2]) if len(result) > 2 else 0
                return QueueDecision.accepted(task_id=task_id, queue_position=position)
            else:
                reason = result[1] if len(result) > 1 else "rejected"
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
            return QueueDecision.accepted(
                task_id=task_id,
                queue_position=max(self.queue_length(), 1),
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

        self.redis.rpush(self.queue_key, queue_item)
        self.redis.rpush(tenant_queue, task.id)
        self.redis.setex(idempotency_redis_key, 3600, task.id)
        return QueueDecision.accepted(task_id=task.id, queue_position=self.queue_length())

    def dequeue(self) -> ChatTask | None:
        """M7: 从队列取出任务，移入 processing queue（可靠消费）。"""
        raw = self.redis.lpop(self.queue_key)
        if raw is None:
            return None
        payload = json.loads(_decode_redis_text(raw))
        tenant_id = payload["tenant_id"]
        task_id = payload["task_id"]

        # 学习说明：processing item 必须是稳定结构，ack 才能精确删除。
        self.redis.rpush(self.processing_queue_key, self._processing_item(tenant_id, task_id))
        self.redis.lrem(self._tenant_queue_key(tenant_id), 1, task_id)
        return self.store.get_task(tenant_id=tenant_id, task_id=task_id)

    def ack(self, task: ChatTask) -> None:
        """M7: 确认任务已成功处理，从 processing queue 移除。"""
        item = self._processing_item(task.tenant_id, task.id)
        self.redis.lrem(self.processing_queue_key, 1, item)

    def recover_processing_tasks(self) -> int:
        """将 processing queue 中未完成的任务恢复回等待队列。

        学习说明：
        worker 从等待队列取出任务后，会先放入 processing queue。
        如果 worker 在执行 LLM 期间崩溃，ack 不会执行，任务就会留在 processing。
        这个方法用于显式恢复：扫描 processing，把非终态任务重新放回等待队列，
        同时清理 processing 项。

        注意：
        v0.2.4 当前实现是显式恢复入口，不是自动超时 reaper。
        未来如果有多个 worker 同时运行，应继续增加 started_at 和超时判断，
        避免把正在正常执行的任务错误重排。
        """
        recovered = 0
        for raw_item in list(self.redis.lrange(self.processing_queue_key, 0, -1)):
            item = _decode_redis_text(raw_item)
            payload = json.loads(item)
            tenant_id = payload["tenant_id"]
            task_id = payload["task_id"]
            task = self.store.get_task(tenant_id=tenant_id, task_id=task_id)
            if task is not None and task.status not in _TERMINAL_TASK_STATUSES:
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
        self.redis.lpush(self.queue_key, self._queue_item(task))
        self.redis.lpush(self._tenant_queue_key(task.tenant_id), task.id)

    def retry_or_dead_letter(self, task: ChatTask) -> str:
        """M7: 根据重试次数决定重新入队或移入死信队列。

        返回: "retried" 或 "dead_lettered"
        """
        retry_count = self._get_retry_count(task)
        if retry_count >= self.MAX_RETRIES:
            # 移入死信队列
            item = json.dumps({
                "tenant_id": task.tenant_id,
                "task_id": task.id,
                "message": task.message,
                "error": task.error,
                "retries": retry_count,
            })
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
        """构造 processing queue 中的稳定 item。

        学习说明：
        之前 dequeue 写入的 JSON 带 started_at，而 ack 删除时不带 started_at，
        两个字符串不一致，Redis LREM 无法删除。把构造逻辑集中到这个函数后，
        dequeue 和 ack 会使用同一个格式。
        """
        return json.dumps({"tenant_id": tenant_id, "task_id": task_id})

    @staticmethod
    def _idempotency_key(tenant_id: str, idempotency_key: str) -> str:
        # v0.2.2: 使用安全化的幂等键格式，不包含原始 message
        from src.customer_service.security.idempotency import make_redis_idempotency_redis_key
        return make_redis_idempotency_redis_key(tenant_id, idempotency_key)

    @staticmethod
    def _queue_item(task: ChatTask) -> str:
        return json.dumps(
            {"tenant_id": task.tenant_id, "task_id": task.id},
            ensure_ascii=False,
        )


def _decode_redis_text(raw: object) -> str:
    if isinstance(raw, bytes):
        return raw.decode("utf-8")
    return str(raw)


_TERMINAL_TASK_STATUSES = {
    TaskStatus.SUCCEEDED,
    TaskStatus.FAILED,
    TaskStatus.TIMEOUT,
    TaskStatus.CANCELLED,
    TaskStatus.REJECTED,
}
