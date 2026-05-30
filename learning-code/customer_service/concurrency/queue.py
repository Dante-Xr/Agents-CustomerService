"""
?????2026-05-31
????v0.2.0
??????? 18 - ?????????????? 20 - ?? worker ????
?????
1. ?? QueueStatus ? QueueDecision??????????
2. ?? InMemoryTaskQueue????????????????????
3. ?? dequeue?? worker ?? queued ???
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from src.customer_service.concurrency.task_store import InMemoryTaskStore
from src.customer_service.concurrency.tasks import ChatTask


class QueueStatus(StrEnum):
    """???????"""

    ACCEPTED = "accepted"
    REJECTED = "rejected"


@dataclass(frozen=True)
class QueueDecision:
    """???????"""

    status: QueueStatus
    task_id: str | None = None
    queue_position: int | None = None
    reason: str | None = None
    retry_after_seconds: int | None = None

    @classmethod
    def accepted(cls, *, task_id: str, queue_position: int) -> QueueDecision:
        """?????????"""
        return cls(
            status=QueueStatus.ACCEPTED,
            task_id=task_id,
            queue_position=queue_position,
        )

    @classmethod
    def rejected(cls, *, reason: str, retry_after_seconds: int) -> QueueDecision:
        """?????????"""
        return cls(
            status=QueueStatus.REJECTED,
            reason=reason,
            retry_after_seconds=retry_after_seconds,
        )


class InMemoryTaskQueue:
    """???????????????????"""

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
        """????????????????????"""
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
        """? FIFO ?????? queued ?????????? None?"""
        if not self._queue:
            return None
        tenant_id, task_id = self._queue.pop(0)
        return self.store.get_task(tenant_id=tenant_id, task_id=task_id)

    def requeue_front(self, task: ChatTask) -> None:
        """????????? worker ??????????"""
        self._queue.insert(0, (task.tenant_id, task.id))

    def queue_length(self) -> int:
        """??????????????????"""
        return len(self._queue)

    def _tenant_queue_size(self, tenant_id: str) -> int:
        return sum(1 for queued_tenant_id, _ in self._queue if queued_tenant_id == tenant_id)

    def _queue_position(self, task_id: str) -> int:
        for index, (_, queued_task_id) in enumerate(self._queue, start=1):
            if queued_task_id == task_id:
                return index
        return len(self._queue)


class RedisTaskQueue:
    """Redis ?????????? API/worker ????????"""

    def __init__(
        self,
        *,
        redis,
        store,
        max_global_queue_size: int,
        max_tenant_queue_size: int,
        retry_after_seconds: int = 2,
        queue_key: str = "cs:queue:default",
    ) -> None:
        self.redis = redis
        self.store = store
        self.max_global_queue_size = max_global_queue_size
        self.max_tenant_queue_size = max_tenant_queue_size
        self.retry_after_seconds = retry_after_seconds
        self.queue_key = queue_key

    def enqueue(
        self,
        *,
        tenant_id: str,
        message: str,
        context: dict[str, Any],
        idempotency_key: str,
    ) -> QueueDecision:
        """??????? Redis ???????????????"""
        existing_task_id = self.redis.get(self._idempotency_key(tenant_id, idempotency_key))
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

        task = ChatTask.create(tenant_id=tenant_id, message=message, context=context)
        self.store.save_task(task)
        queue_item = self._queue_item(task)
        self.redis.rpush(self.queue_key, queue_item)
        self.redis.rpush(self._tenant_queue_key(tenant_id), task.id)
        self.redis.setex(self._idempotency_key(tenant_id, idempotency_key), 3600, task.id)
        return QueueDecision.accepted(task_id=task.id, queue_position=self.queue_length())

    def dequeue(self) -> ChatTask | None:
        """? Redis ?????????"""
        raw = self.redis.lpop(self.queue_key)
        if raw is None:
            return None
        payload = json.loads(_decode_redis_text(raw))
        tenant_id = payload["tenant_id"]
        task_id = payload["task_id"]
        self.redis.lrem(self._tenant_queue_key(tenant_id), 1, task_id)
        return self.store.get_task(tenant_id=tenant_id, task_id=task_id)

    def requeue_front(self, task: ChatTask) -> None:
        """????? Redis ???"""
        self.redis.lpush(self.queue_key, self._queue_item(task))
        self.redis.lpush(self._tenant_queue_key(task.tenant_id), task.id)

    def queue_length(self) -> int:
        """?? Redis ?????"""
        return int(self.redis.llen(self.queue_key))

    def _tenant_queue_length(self, tenant_id: str) -> int:
        return int(self.redis.llen(self._tenant_queue_key(tenant_id)))

    @staticmethod
    def _tenant_queue_key(tenant_id: str) -> str:
        return f"cs:queue:tenant:{tenant_id}"

    @staticmethod
    def _idempotency_key(tenant_id: str, idempotency_key: str) -> str:
        return f"cs:idempotency:{tenant_id}:{idempotency_key}"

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
