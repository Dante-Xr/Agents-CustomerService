"""
开发日期：2026-06-02
版本号：v0.2.3
关联任务：v0.2.2 M7 - Worker 可靠消费 / v0.2.3 M8 - 运行期指标
功能变化：
1. TaskWorker 负责消费者逻辑，调度 LLM 任务执行。
2. 执行成功记录 succeeded 和 result。
3. 执行超时记录 timeout，执行失败记录 failed，错误信息不泄露敏感内容。
4. 通过 LLM limiter 限制并发，超出上限时重新排队。
5. v0.2.2 M7: 执行前重新读取任务状态，已取消任务跳过。
6. v0.2.2 M7: 顶层异常不导致任务静默丢失，支持重试和死信队列。
7. v0.2.3: 记录 failed、timeout、retry、rate_limited 和 dead_letter 指标。
8. v0.2.3: 限流、重试、死信路径确认 processing 项，避免 Redis 残留。
"""

from __future__ import annotations

from enum import StrEnum
from typing import Protocol

from src.customer_service.concurrency.limiters import InMemoryConcurrencyLimiter
from src.customer_service.concurrency.queue import InMemoryTaskQueue
from src.customer_service.concurrency.runtime_metrics import RuntimeMetrics
from src.customer_service.concurrency.task_store import InMemoryTaskStore
from src.customer_service.concurrency.tasks import ChatTask, TaskResult, TaskStatus
from src.customer_service.service.customer_agent import CustomerAgent


class WorkerRunResult(StrEnum):
    """worker 单次运行结果枚举。"""

    IDLE = "idle"
    PROCESSED = "processed"
    TIMEOUT = "timeout"
    FAILED = "failed"
    RATE_LIMITED = "rate_limited"
    CANCELLED = "cancelled"  # M7: 发现任务已被取消
    DEAD_LETTERED = "dead_lettered"  # M7: 超过最大重试次数


class TaskQueue(Protocol):
    """worker 需要的队列接口。"""

    def dequeue(self) -> ChatTask | None:
        """从队列取出任务。"""

    def requeue_front(self, task: ChatTask) -> None:
        """将任务放回队首。"""


class TaskWorker:
    """消费者 worker，负责执行队列中的 LLM 任务。

    v0.2.2 M7: 支持已取消任务跳过、重试和死信队列。

    学习说明：
    Redis 队列有两个列表：等待队列和 processing 队列。
    worker dequeue 后任务进入 processing；不管后续成功、限流、重试还是死信，
    都必须清理 processing 项，否则会出现“任务一直在处理中”的假象。
    """

    def __init__(
        self,
        *,
        queue: TaskQueue,
        store: InMemoryTaskStore,
        agent: CustomerAgent,
        result_ttl_seconds: int,
        limiter: InMemoryConcurrencyLimiter | None = None,
        metrics: RuntimeMetrics | None = None,
    ) -> None:
        self.queue = queue
        self.store = store
        self.agent = agent
        self.result_ttl_seconds = result_ttl_seconds
        self.limiter = limiter
        self.metrics = metrics

    def run_once(self) -> WorkerRunResult:
        """消费一个任务并执行，供外层 worker 循环调用。"""
        task = self.queue.dequeue()
        if task is None:
            return WorkerRunResult.IDLE

        # M7: 执行前重新读取任务状态，检查是否已被取消
        current_task = self.store.get_task(tenant_id=task.tenant_id, task_id=task.id)
        if current_task is not None and current_task.status == TaskStatus.CANCELLED:
            # 任务已被取消，确认并从 processing queue 移除
            if hasattr(self.queue, 'ack'):
                self.queue.ack(task)
            return WorkerRunResult.CANCELLED

        token_acquired = False
        if self.limiter is not None:
            decision = self.limiter.acquire_llm(tenant_id=task.tenant_id, token_id=task.id)
            if not decision.allowed:
                self._increment_metric("rate_limited_total")
                self.queue.requeue_front(task)
                self._ack_if_supported(task)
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
            return self._handle_failure(task, TaskStatus.TIMEOUT, "llm timeout", token_acquired)
        except Exception:
            return self._handle_failure(
                task, TaskStatus.FAILED, "worker execution failed", token_acquired
            )
        finally:
            if token_acquired and self.limiter is not None:
                self.limiter.release_llm(tenant_id=task.tenant_id, token_id=task.id)

        self.store.save_result(
            tenant_id=task.tenant_id,
            task_id=task.id,
            result=TaskResult(answer=str(answer), llm_used=True, answer_mode="llm"),
            ttl_seconds=self.result_ttl_seconds,
        )

        # M7: 确认任务完成
        self._ack_if_supported(task)

        return WorkerRunResult.PROCESSED

    def _handle_failure(
        self,
        task: ChatTask,
        status: TaskStatus,
        error: str,
        token_acquired: bool,
    ) -> WorkerRunResult:
        """M7: 处理任务失败，决定重试还是移入死信队列。"""
        self._increment_metric("timeout_total" if status == TaskStatus.TIMEOUT else "failed_total")
        self.store.update_task_status(
            tenant_id=task.tenant_id,
            task_id=task.id,
            status=status,
            error=error,
        )

        # 释放 LLM token
        if token_acquired and self.limiter is not None:
            self.limiter.release_llm(tenant_id=task.tenant_id, token_id=task.id)

        # M7: 根据重试次数决定重试或移入死信队列
        if hasattr(self.queue, 'retry_or_dead_letter'):
            result = self.queue.retry_or_dead_letter(task)
            if result == "dead_lettered":
                self._increment_metric("dead_letter_total")
                self._ack_if_supported(task)
                return WorkerRunResult.DEAD_LETTERED
            self._increment_metric("retry_total")
            self._ack_if_supported(task)

        # 降级：不支持重试的队列，直接返回失败
        return WorkerRunResult.FAILED if status == TaskStatus.FAILED else WorkerRunResult.TIMEOUT

    def _increment_metric(self, name: str) -> None:
        """递增运行期指标；未配置 metrics 时保持原行为。"""
        if self.metrics is not None:
            self.metrics.increment(name)

    def _ack_if_supported(self, task: ChatTask) -> None:
        """队列支持 ack 时清理 processing 项。

        学习说明：
        InMemoryTaskQueue 没有 processing queue，所以没有 ack 方法。
        RedisTaskQueue 有 ack 方法。用 hasattr 可以让同一套 worker 同时兼容
        内存测试队列和 Redis 生产队列。
        """
        if hasattr(self.queue, "ack"):
            self.queue.ack(task)


def build_in_memory_worker(
    *,
    queue: InMemoryTaskQueue,
    store: InMemoryTaskStore,
    agent: CustomerAgent | None = None,
    result_ttl_seconds: int = 3600,
    limiter: InMemoryConcurrencyLimiter | None = None,
) -> TaskWorker:
    """构建基于内存队列的 worker，用于测试场景。"""
    return TaskWorker(
        queue=queue,
        store=store,
        agent=agent or CustomerAgent(),
        result_ttl_seconds=result_ttl_seconds,
        limiter=limiter,
    )
