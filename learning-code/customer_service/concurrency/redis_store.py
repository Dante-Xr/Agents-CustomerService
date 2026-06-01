"""
开发日期：2026-06-02
版本号：v0.2.2
关联任务：v0.2.2 M7 - Redis-backed TaskStore
功能变化：
1. 新增 RedisTaskStore 用于存储任务数据和结果到 Redis key。
2. 通过 tenant 实现租户级别的任务隔离。
3. 支持 TTL 设置，由 API/worker 两端共享访问。
"""

from __future__ import annotations

import json
from typing import Protocol

from src.customer_service.concurrency.tasks import ChatTask, TaskResult, TaskStatus


class RedisKeyValueLike(Protocol):
    """RedisTaskStore 所需的 Redis 最小接口。"""

    def setex(self, name: str, time: int, value: str) -> object:
        """设置带 TTL 的键值。"""

    def get(self, name: str) -> object:
        """读取键值。"""


class RedisTaskStore:
    """Redis 支持的任务存储，供 API 和 worker 两端共享。

    使用 Redis 作为持久化存储，支持 TTL 自动过期。
    """

    def __init__(self, *, redis: RedisKeyValueLike, task_ttl_seconds: int) -> None:
        self.redis = redis
        self.task_ttl_seconds = task_ttl_seconds

    def save_task(self, task: ChatTask) -> ChatTask:
        """保存任务到 Redis。"""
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
        """更新 Redis 中的任务状态，任务不存在时返回 None。"""
        task = self.get_task(tenant_id=tenant_id, task_id=task_id)
        if task is None:
            return None
        updated = task.with_status(status, error=error)
        return self.save_task(updated)

    def get_task(self, *, tenant_id: str, task_id: str) -> ChatTask | None:
        """按 tenant_id 和 task_id 查询任务。"""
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
        """保存结果并在完成后标记任务为 succeeded。"""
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
        """按 tenant_id 和 task_id 查询结果。"""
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
