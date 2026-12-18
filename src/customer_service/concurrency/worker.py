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

import logging
from enum import StrEnum
from threading import Event, Thread
from typing import Protocol
from uuid import uuid4

from src.customer_service.concurrency.limiters import InMemoryConcurrencyLimiter
from src.customer_service.concurrency.queue import InMemoryTaskQueue
from src.customer_service.concurrency.runtime_metrics import RuntimeMetrics
from src.customer_service.concurrency.task_store import InMemoryTaskStore
from src.customer_service.concurrency.tasks import ChatTask, TaskResult, TaskStatus
from src.customer_service.service.customer_agent import CustomerAgent

LOGGER = logging.getLogger("customer_service.worker")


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

        stop_renewal = Event()
        renewal = None
        if task.delivery_token is not None and hasattr(self.queue, "renew_lease"):
            # 模型调用可能阻塞主线程，独立线程定期续约。
            def renew() -> None:
                renewal_failed = False
                while not stop_renewal.wait(max(0.1, self.queue.lease_seconds / 3)):
                    try:
                        if not self.queue.renew_lease(task):
                            # 令牌不再匹配或租约已过期，不能重新取得所有权。
                            return
                    except Exception:
                        # 临时断连不应永久停止续约；日志不包含异常内容或任务数据。
                        if not renewal_failed:
                            LOGGER.warning("Task lease renewal failed; will retry")
                        renewal_failed = True
                        continue
                    if renewal_failed:
                        LOGGER.info("Task lease renewal recovered")
                        renewal_failed = False

            renewal = Thread(target=renew, daemon=True)
            renewal.start()
        try:
            return self._run_task(task)
        finally:
            stop_renewal.set()
            if renewal is not None:
                renewal.join(timeout=1)

    def _run_task(self, task: ChatTask) -> WorkerRunResult:
        """执行已领取的任务，外层负责租约续期。"""

        # M7: 执行前重新读取任务状态，检查是否已被取消
        current_task = self.store.get_task(tenant_id=task.tenant_id, task_id=task.id)
        if current_task is not None and current_task.status == TaskStatus.CANCELLED:
            # 任务已被取消，确认并从 processing queue 移除
            if hasattr(self.queue, "ack"):
                self.queue.ack(task)
            return WorkerRunResult.CANCELLED

        token_acquired = False
        # 每次消费使用独立令牌，重复队列项不可释放其他 Worker 的令牌。
        token_id = f"{task.id}-{uuid4().hex}"
        if self.limiter is not None:
            decision = self.limiter.acquire_llm(tenant_id=task.tenant_id, token_id=token_id)
            if not decision.allowed:
                self._increment_metric("rate_limited_total")
                # 限流时再次核验，已被其他 Worker 领取或取消的重复项不重排。
                current = self.store.get_task(tenant_id=task.tenant_id, task_id=task.id)
                if current is not None and current.status == TaskStatus.QUEUED:
                    self.queue.requeue_front(task)
                self._ack_if_supported(task)
                return WorkerRunResult.RATE_LIMITED
            token_acquired = True

        started = (
            self.queue.claim_task(task)
            if task.delivery_token is not None
            else self.store.claim_task(tenant_id=task.tenant_id, task_id=task.id)
        )

        if not started:
            if token_acquired and self.limiter is not None:
                self._release_limiter(task.tenant_id, token_id)
            self._ack_if_supported(task)
            current = self.store.get_task(tenant_id=task.tenant_id, task_id=task.id)
            if current is None or current.status == TaskStatus.CANCELLED:
                return WorkerRunResult.CANCELLED
            return WorkerRunResult.IDLE

        try:
            # 与同步请求共用规则、模板、知识及模型编排。
            answer = self.agent.chat(
                tenant_id=task.tenant_id,
                # 旧任务没有独立语言字段，继续按旧约定读取。
                locale=task.locale or task.context.get("locale", "zh-CN"),
                message=task.message,
                context=task.context,
                propagate_timeout=True,
                propagate_errors=True,
            )
        except TimeoutError:
            return self._handle_failure(task, TaskStatus.TIMEOUT, "llm timeout", token_acquired)
        except Exception:
            return self._handle_failure(
                task, TaskStatus.FAILED, "worker execution failed", token_acquired
            )
        finally:
            if token_acquired and self.limiter is not None:
                self._release_limiter(task.tenant_id, token_id)

        result = TaskResult(
            answer=answer.answer,
            llm_used=answer.llm_used,
            answer_mode=answer.answer_mode.value,
            intent=answer.intent,
            knowledge_sources=tuple(answer.knowledge_sources),
            missing_fields=tuple(sorted(answer.missing_fields)),
        )
        if task.delivery_token is not None:
            saved = self.queue.save_result(task, result, self.result_ttl_seconds)
        else:
            saved = self.store.save_result(
                tenant_id=task.tenant_id,
                task_id=task.id,
                result=result,
                ttl_seconds=self.result_ttl_seconds,
            )

        # M7: 确认任务完成
        self._ack_if_supported(task)

        if not saved:
            return WorkerRunResult.CANCELLED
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
        if task.delivery_token is not None:
            outcome = self.queue.fail_task(task, status, error)
            if outcome == "retried":
                self._increment_metric("retry_total")
            elif outcome == "dead_lettered":
                self._increment_metric("dead_letter_total")
                return WorkerRunResult.DEAD_LETTERED
            elif outcome in {"cancelled", "lost"}:
                return WorkerRunResult.CANCELLED
            return (
                WorkerRunResult.FAILED if status == TaskStatus.FAILED else WorkerRunResult.TIMEOUT
            )
        will_retry = hasattr(self.queue, "retry_or_dead_letter")
        updated = self.store.update_task_status(
            tenant_id=task.tenant_id,
            task_id=task.id,
            # 先恢复可取消状态，再将任务放回队列。
            status=TaskStatus.QUEUED if will_retry else status,
            error=None if will_retry else error,
        )

        expected_status = TaskStatus.QUEUED if will_retry else status
        if updated is None or updated.status != expected_status:
            self._ack_if_supported(task)
            return WorkerRunResult.CANCELLED

        # M7: 根据重试次数决定重试或移入死信队列
        if will_retry:
            result = self.queue.retry_or_dead_letter(task)
            if result == "dead_lettered":
                self.store.update_task_status(
                    tenant_id=task.tenant_id,
                    task_id=task.id,
                    status=status,
                    error=error,
                )
                self._increment_metric("dead_letter_total")
                self._ack_if_supported(task)
                return WorkerRunResult.DEAD_LETTERED
            self._increment_metric("retry_total")
            self._ack_if_supported(task)

        # 降级：不支持重试的队列，直接返回失败
        return WorkerRunResult.FAILED if status == TaskStatus.FAILED else WorkerRunResult.TIMEOUT

    def _increment_metric(self, name: str) -> None:
        """尽力递增指标，指标故障不能阻断任务状态和重试处理。"""
        if self.metrics is not None:
            try:
                self.metrics.increment(name)
            except Exception as exc:
                LOGGER.warning("Worker metric update failed: %s", type(exc).__name__)

    def _release_limiter(self, tenant_id: str, token_id: str) -> None:
        """令牌释放失败时继续保存处理结果，残留令牌依赖 TTL 清理。"""
        try:
            self.limiter.release_llm(tenant_id=tenant_id, token_id=token_id)
        except Exception as exc:
            LOGGER.warning("Worker limiter release failed: %s", type(exc).__name__)

    def _ack_if_supported(self, task: ChatTask) -> None:
        """队列支持 ack 时清理 processing 项。"""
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
