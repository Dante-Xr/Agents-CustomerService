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


@dataclass(frozen=True)
class TaskResult:
    """客服任务执行结果。"""

    answer: str
    llm_used: bool
    answer_mode: str


@dataclass(frozen=True)
class ChatTask:
    """进入 Redis 队列或内存仓库的客服任务。"""

    id: str
    tenant_id: str
    message: str
    context: dict[str, Any]
    status: TaskStatus = TaskStatus.QUEUED
    error: str | None = None

    @classmethod
    def create(cls, *, tenant_id: str, message: str, context: dict[str, Any]) -> ChatTask:
        """创建 queued 状态的新任务。"""
        return cls(
            id=f"task_{uuid4().hex}",
            tenant_id=tenant_id,
            message=message,
            context=dict(context),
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
        )
