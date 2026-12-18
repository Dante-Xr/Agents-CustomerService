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

from src.customer_service.concurrency.tasks import (
    TERMINAL_TASK_STATUSES,
    ChatTask,
    TaskResult,
    TaskStatus,
)

# 同一脚本内读取状态并更新，避免 API 取消和 Worker 写入交错。
_UPDATE_STATUS = """
local raw = redis.call('GET', KEYS[1])
if not raw then return nil end
local task = cjson.decode(raw)
if task.status ~= 'cancelled' and task.status ~= 'succeeded' and task.status ~= 'failed'
   and task.status ~= 'timeout' and task.status ~= 'rejected' then
  task.status = ARGV[1]
  task.error = cjson.decode(ARGV[2])
  redis.call('SET', KEYS[1], cjson.encode(task), 'KEEPTTL')
end
return cjson.encode(task)
"""

_SAVE_RESULT = """
if ARGV[3] == '' and redis.call('EXISTS', KEYS[3]) == 1 then return 0 end
if ARGV[3] ~= '' and redis.call('GET', KEYS[3]) ~= ARGV[3] then return 0 end
local raw = redis.call('GET', KEYS[1])
if not raw then return 0 end
local task = cjson.decode(raw)
if task.status == 'cancelled' or task.status == 'succeeded' or task.status == 'failed'
   or task.status == 'timeout' or task.status == 'rejected' then return 0 end
redis.call('SETEX', KEYS[2], ARGV[1], ARGV[2])
task.status = 'succeeded'
redis.call('SET', KEYS[1], cjson.encode(task), 'KEEPTTL')
return 1
"""

_CLAIM_TASK = """
if ARGV[1] == '' and redis.call('EXISTS', KEYS[2]) == 1 then return 0 end
if ARGV[1] ~= '' and redis.call('GET', KEYS[2]) ~= ARGV[1] then return 0 end
local raw = redis.call('GET', KEYS[1])
if not raw then return 0 end
local task = cjson.decode(raw)
if task.status ~= 'queued' then return 0 end
task.status = 'running'
redis.call('SET', KEYS[1], cjson.encode(task), 'KEEPTTL')
return 1
"""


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
        if hasattr(self.redis, "eval"):
            raw = self.redis.eval(
                _UPDATE_STATUS,
                1,
                self._task_key(tenant_id=tenant_id, task_id=task_id),
                status.value,
                json.dumps(error),
            )
            if raw is None:
                return None
            payload = _decode_json(raw)
            return ChatTask(
                id=payload["id"],
                tenant_id=payload["tenant_id"],
                message=payload["message"],
                context=_task_context(payload),
                locale=payload.get("locale"),
                payload_fingerprint=payload.get("payload_fingerprint"),
                direct_reply=_task_direct_reply(payload),
                status=TaskStatus(payload["status"]),
                error=payload.get("error"),
            )
        task = self.get_task(tenant_id=tenant_id, task_id=task_id)
        if task is None:
            return None
        if task.status in TERMINAL_TASK_STATUSES:
            return task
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
            context=_task_context(payload),
            locale=payload.get("locale"),
            payload_fingerprint=payload.get("payload_fingerprint"),
            direct_reply=_task_direct_reply(payload),
            status=TaskStatus(payload["status"]),
            error=payload.get("error"),
        )

    def claim_task(self, *, tenant_id: str, task_id: str, lease_token: str | None = None) -> bool:
        """原子领取 queued 任务，避免多个 Worker 同时执行。"""
        key = self._task_key(tenant_id=tenant_id, task_id=task_id)
        if hasattr(self.redis, "eval"):
            return bool(
                self.redis.eval(
                    _CLAIM_TASK, 2, key, f"cs:lease:{tenant_id}:{task_id}", lease_token or ""
                )
            )
        # 仅供没有 Lua 的本地测试替身使用。
        task = self.get_task(tenant_id=tenant_id, task_id=task_id)
        if task is None or task.status != TaskStatus.QUEUED:
            return False
        self.update_task_status(tenant_id=tenant_id, task_id=task_id, status=TaskStatus.RUNNING)
        return True

    def save_result(
        self,
        *,
        tenant_id: str,
        task_id: str,
        result: TaskResult,
        ttl_seconds: int,
        lease_token: str | None = None,
    ) -> TaskResult | None:
        """保存结果并在完成后标记任务为 succeeded。"""
        if hasattr(self.redis, "eval"):
            saved = self.redis.eval(
                _SAVE_RESULT,
                3,
                self._task_key(tenant_id=tenant_id, task_id=task_id),
                self._result_key(tenant_id=tenant_id, task_id=task_id),
                f"cs:lease:{tenant_id}:{task_id}",
                ttl_seconds,
                json.dumps(result.__dict__, ensure_ascii=False),
                lease_token or "",
            )
            return result if saved else None
        task = self.get_task(tenant_id=tenant_id, task_id=task_id)
        if task is None or task.status in TERMINAL_TASK_STATUSES:
            return None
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
            intent=payload.get("intent"),
            knowledge_sources=tuple(payload.get("knowledge_sources", ())),
            missing_fields=tuple(payload.get("missing_fields", ())),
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
        # Lua 的 cjson 会把空数组转成空对象；字符串副本保留原始 JSON 语义。
        "context_json": json.dumps(task.context, ensure_ascii=False),
        "locale": task.locale,
        "payload_fingerprint": task.payload_fingerprint,
        "direct_reply_json": json.dumps(task.direct_reply, ensure_ascii=False),
        "status": task.status.value,
        "error": task.error,
    }


def _task_context(payload: dict) -> dict:
    """优先读取未被 Lua 重编码的上下文，兼容没有副本的旧任务。"""
    if "context_json" in payload:
        return dict(json.loads(payload["context_json"]))
    return dict(payload.get("context", {}))


def _task_direct_reply(payload: dict) -> dict | None:
    """读取直答快照；旧任务和普通排队任务没有该字段。"""
    raw = payload.get("direct_reply_json")
    return json.loads(raw) if raw is not None else None


def _decode_json(raw: object) -> dict:
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    return json.loads(str(raw))
