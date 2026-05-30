"""
?????2026-05-31
????v0.2.1
?????Redis ???? - Redis-backed TaskStore
?????
1. ?? RedisTaskStore???????????? Redis key?
2. ?? tenant ?????????????
3. ???? TTL ??? TTL????? API/worker ????????
"""

from __future__ import annotations

import json
from typing import Protocol

from src.customer_service.concurrency.tasks import ChatTask, TaskResult, TaskStatus


class RedisKeyValueLike(Protocol):
    """RedisTaskStore ????? Redis ?????"""

    def setex(self, name: str, time: int, value: str) -> object:
        """??? TTL ??????"""

    def get(self, name: str) -> object:
        """???????"""


class RedisTaskStore:
    """Redis ????????? API ? worker ??????"""

    def __init__(self, *, redis: RedisKeyValueLike, task_ttl_seconds: int) -> None:
        self.redis = redis
        self.task_ttl_seconds = task_ttl_seconds

    def save_task(self, task: ChatTask) -> ChatTask:
        """????? Redis?"""
        self.redis.setex(
            self._task_key(tenant_id=task.tenant_id, task_id=task.id),
            self.task_ttl_seconds,
            json.dumps(_task_to_dict(task), ensure_ascii=False),
        )
        return task

    def update_task_status(
        self,
        *,
        tenant_id: str,
        task_id: str,
        status: TaskStatus,
        error: str | None = None,
    ) -> ChatTask | None:
        """?? Redis ??????????????? None?"""
        task = self.get_task(tenant_id=tenant_id, task_id=task_id)
        if task is None:
            return None
        updated = task.with_status(status, error=error)
        return self.save_task(updated)

    def get_task(self, *, tenant_id: str, task_id: str) -> ChatTask | None:
        """? tenant_id ? task_id ?????"""
        raw = self.redis.get(self._task_key(tenant_id=tenant_id, task_id=task_id))
        if raw is None:
            return None
        payload = _decode_json(raw)
        return ChatTask(
            id=payload["id"],
            tenant_id=payload["tenant_id"],
            message=payload["message"],
            context=dict(payload.get("context", {})),
            status=TaskStatus(payload["status"]),
            error=payload.get("error"),
        )

    def save_result(
        self,
        *,
        tenant_id: str,
        task_id: str,
        result: TaskResult,
        ttl_seconds: int,
    ) -> TaskResult:
        """??????????????? succeeded?"""
        self.redis.setex(
            self._result_key(tenant_id=tenant_id, task_id=task_id),
            ttl_seconds,
            json.dumps(result.__dict__, ensure_ascii=False),
        )
        self.update_task_status(
            tenant_id=tenant_id,
            task_id=task_id,
            status=TaskStatus.SUCCEEDED,
        )
        return result

    def get_result(self, *, tenant_id: str, task_id: str) -> TaskResult | None:
        """? tenant_id ? task_id ???????"""
        raw = self.redis.get(self._result_key(tenant_id=tenant_id, task_id=task_id))
        if raw is None:
            return None
        payload = _decode_json(raw)
        return TaskResult(
            answer=payload["answer"],
            llm_used=bool(payload["llm_used"]),
            answer_mode=payload["answer_mode"],
        )

    @staticmethod
    def _task_key(*, tenant_id: str, task_id: str) -> str:
        return f"cs:task:{tenant_id}:{task_id}"

    @staticmethod
    def _result_key(*, tenant_id: str, task_id: str) -> str:
        return f"cs:result:{tenant_id}:{task_id}"


def _task_to_dict(task: ChatTask) -> dict:
    return {
        "id": task.id,
        "tenant_id": task.tenant_id,
        "message": task.message,
        "context": dict(task.context),
        "status": task.status.value,
        "error": task.error,
    }


def _decode_json(raw: object) -> dict:
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    return json.loads(str(raw))
