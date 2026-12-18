"""
开发日期：2026-05-30
版本号：v0.2.0
关联任务：阶段 17 - 增加任务模型和任务状态存储
功能变化：
1. 新增 TaskStatus 状态枚举。
2. 新增 ChatTask，用于描述排队客服任务。
3. 新增 TaskResult，用于保存 worker 执行结果。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import StrEnum
from typing import Any
from uuid import uuid4


class TaskStatus(StrEnum):
    """客服异步任务状态。"""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


# 终态一旦写入，不允许迟到的结果或失败回调重新激活任务。
TERMINAL_TASK_STATUSES = frozenset(
    {
        TaskStatus.SUCCEEDED,
        TaskStatus.FAILED,
        TaskStatus.TIMEOUT,
        TaskStatus.CANCELLED,
        TaskStatus.REJECTED,
    }
)


@dataclass(frozen=True)
class TaskResult:
    """客服任务执行结果。"""

    answer: str
    llm_used: bool
    answer_mode: str
    # 与同步 ChatAnswer 对齐；旧结果没有这些字段时使用安全默认值。
    intent: str | None = None
    knowledge_sources: tuple[str, ...] = ()
    missing_fields: tuple[str, ...] = ()


@dataclass(frozen=True)
class ChatTask:
    """进入 Redis 队列或内存仓库的客服任务。"""

    id: str
    tenant_id: str
    message: str
    context: dict[str, Any]
    status: TaskStatus = TaskStatus.QUEUED
    error: str | None = None
    # None 表示旧格式任务，Worker 将沿用旧版 context.locale 约定。
    locale: str | None = None
    # 创建时计算的载荷摘要，避免 Redis Lua 转换 JSON 后影响重试比较。
    payload_fingerprint: str | None = None
    # 规则直答的稳定快照；排队任务为 None。
    direct_reply: dict[str, Any] | None = None
    # 仅运行期持有的 Redis 领取凭证，不写入持久任务或模型输入。
    delivery_token: str | None = None
    processing_receipt: str | None = None

    @classmethod
    def create(
        cls, *, tenant_id: str, message: str, context: dict[str, Any], locale: str | None = None
    ) -> ChatTask:
        """创建 queued 状态的新任务。"""
        return cls(
            id=f"task_{uuid4().hex}",
            tenant_id=tenant_id,
            message=message,
            context=dict(context),
            locale=locale,
            payload_fingerprint=task_payload_fingerprint(message, context, locale),
        )

    def with_status(self, status: TaskStatus, *, error: str | None = None) -> ChatTask:
        """返回更新状态后的任务副本。"""
        return ChatTask(
            id=self.id,
            tenant_id=self.tenant_id,
            message=self.message,
            context=dict(self.context),
            status=status,
            error=error,
            locale=self.locale,
            payload_fingerprint=self.payload_fingerprint,
            direct_reply=self.direct_reply,
        )


def task_payload_fingerprint(message: str, context: dict[str, Any], locale: str | None) -> str:
    """对原始消息、上下文和语言生成稳定摘要，不将原文写入幂等键。"""
    payload = json.dumps([message, context, locale], sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
