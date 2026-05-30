"""
?????2026-05-31
????v0.2.0
??????? 20 - ?? worker ??????? 25 - ?????????
?????
1. ?? TaskWorker???????????? LLM?
2. ?????? succeeded ? result?
3. ?????? timeout??????? failed ?????????
4. ???? LLM ?? limiter??????????????????
"""

from __future__ import annotations

from enum import StrEnum
from typing import Protocol

from src.customer_service.concurrency.limiters import InMemoryConcurrencyLimiter
from src.customer_service.concurrency.queue import InMemoryTaskQueue
from src.customer_service.concurrency.task_store import InMemoryTaskStore
from src.customer_service.concurrency.tasks import ChatTask, TaskResult, TaskStatus
from src.customer_service.service.customer_agent import CustomerAgent


class WorkerRunResult(StrEnum):
    """worker ???????"""

    IDLE = "idle"
    PROCESSED = "processed"
    TIMEOUT = "timeout"
    FAILED = "failed"
    RATE_LIMITED = "rate_limited"


class TaskQueue(Protocol):
    """worker ????????"""

    def dequeue(self) -> ChatTask | None:
        """??????????"""

    def requeue_front(self, task: ChatTask) -> None:
        """????????"""


class TaskWorker:
    """??? worker??????????????"""

    def __init__(
        self,
        *,
        queue: TaskQueue,
        store: InMemoryTaskStore,
        agent: CustomerAgent,
        result_ttl_seconds: int,
        limiter: InMemoryConcurrencyLimiter | None = None,
    ) -> None:
        self.queue = queue
        self.store = store
        self.agent = agent
        self.result_ttl_seconds = result_ttl_seconds
        self.limiter = limiter

    def run_once(self) -> WorkerRunResult:
        """????????????????????????? worker?"""
        task = self.queue.dequeue()
        if task is None:
            return WorkerRunResult.IDLE

        token_acquired = False
        if self.limiter is not None:
            decision = self.limiter.acquire_llm(tenant_id=task.tenant_id, token_id=task.id)
            if not decision.allowed:
                self.queue.requeue_front(task)
                return WorkerRunResult.RATE_LIMITED
            token_acquired = True

        self.store.update_task_status(
            tenant_id=task.tenant_id,
            task_id=task.id,
            status=TaskStatus.RUNNING,
        )

        try:
            answer = self.agent.llm.invoke(
                {
                    "tenant_id": task.tenant_id,
                    "locale": task.context.get("locale", "zh-CN"),
                    "message": task.message,
                    "context": dict(task.context),
                }
            )
        except TimeoutError:
            self.store.update_task_status(
                tenant_id=task.tenant_id,
                task_id=task.id,
                status=TaskStatus.TIMEOUT,
                error="llm timeout",
            )
            return WorkerRunResult.TIMEOUT
        except Exception:
            self.store.update_task_status(
                tenant_id=task.tenant_id,
                task_id=task.id,
                status=TaskStatus.FAILED,
                error="worker execution failed",
            )
            return WorkerRunResult.FAILED
        finally:
            if token_acquired and self.limiter is not None:
                self.limiter.release_llm(tenant_id=task.tenant_id, token_id=task.id)

        self.store.save_result(
            tenant_id=task.tenant_id,
            task_id=task.id,
            result=TaskResult(answer=str(answer), llm_used=True, answer_mode="llm"),
            ttl_seconds=self.result_ttl_seconds,
        )
        return WorkerRunResult.PROCESSED


def build_in_memory_worker(
    *,
    queue: InMemoryTaskQueue,
    store: InMemoryTaskStore,
    agent: CustomerAgent | None = None,
    result_ttl_seconds: int = 3600,
    limiter: InMemoryConcurrencyLimiter | None = None,
) -> TaskWorker:
    """?????? worker???????????"""
    return TaskWorker(
        queue=queue,
        store=store,
        agent=agent or CustomerAgent(),
        result_ttl_seconds=result_ttl_seconds,
        limiter=limiter,
    )
# 学习说明：v0.2.0 高并发结构
# 这个学习镜像文件用于理解运行版代码，不作为生产部署来源。
# async 表示 API 入口尽快返回；Redis 用于队列、状态、限流和结果共享。
# 队列用于削峰和背压；worker 用于执行 LLM 慢任务；限流用于保护全局和租户级并发。
# 调试建议：先跑对应 pytest，再看任务状态、队列长度、Redis 健康状态和 limiter snapshot。
