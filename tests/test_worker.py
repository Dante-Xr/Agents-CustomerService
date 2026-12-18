"""
开发日期：2026-05-31
版本号：v0.2.0
关联任务：阶段 20 Worker 消费与可靠性
功能变化：
1. 验证 Worker 领取任务并记录结果。
2. 验证超时、失败、取消和重试。
3. 验证并发限制及观测组件异常不会破坏任务处理。
"""

from src.customer_service.concurrency.queue import InMemoryTaskQueue
from src.customer_service.concurrency.runtime_metrics import InMemoryRuntimeMetrics
from src.customer_service.concurrency.task_store import InMemoryTaskStore
from src.customer_service.concurrency.tasks import TaskStatus
from src.customer_service.concurrency.worker import TaskWorker, WorkerRunResult
from src.customer_service.service.customer_agent import CustomerAgent


class EchoLLM:
    """返回固定答案的测试模型。"""

    def invoke(self, messages):
        """返回固定答案。"""
        return "worker llm answer"


class TimeoutLLM:
    """模拟超时的测试模型。"""

    def invoke(self, messages):
        """抛出超时异常。"""
        raise TimeoutError("llm timeout")


class FailingLLM:
    """模拟供应商失败的测试模型。"""

    def invoke(self, messages):
        """抛出包含敏感内容的异常以验证脱敏。"""
        raise RuntimeError("provider failed with api_key=sk-secret")


class RetryTrackingQueue(InMemoryTaskQueue):
    """测试用队列：暴露 retry_or_dead_letter 以验证 worker 重试计数。"""

    def retry_or_dead_letter(self, task):
        """模拟失败后进入重试队列。"""
        self.requeue_front(task)
        return "retried"


def _build_queue_and_store() -> tuple[InMemoryTaskQueue, InMemoryTaskStore]:
    store = InMemoryTaskStore()
    queue = InMemoryTaskQueue(
        store=store,
        max_global_queue_size=10,
        max_tenant_queue_size=5,
    )
    return queue, store


def test_worker_claims_queued_task_and_writes_success_result() -> None:
    """Worker 领取排队任务并保存成功结果。"""
    queue, store = _build_queue_and_store()
    decision = queue.enqueue(
        tenant_id="tenant-a",
        message="brand story",
        context={},
        idempotency_key="tenant-a:brand story:zh-CN",
    )
    worker = TaskWorker(
        queue=queue,
        store=store,
        agent=CustomerAgent(llm=EchoLLM()),
        result_ttl_seconds=60,
    )

    run_result = worker.run_once()

    assert run_result == WorkerRunResult.PROCESSED
    task = store.get_task(tenant_id="tenant-a", task_id=decision.task_id)
    assert task is not None
    assert task.status == TaskStatus.SUCCEEDED
    result = store.get_result(tenant_id="tenant-a", task_id=decision.task_id)
    assert result is not None
    assert result.answer == "worker llm answer"
    assert result.llm_used is True
    assert result.answer_mode == "llm"


def test_worker_returns_idle_when_no_task_is_available() -> None:
    """队列为空时 Worker 返回 idle。"""
    queue, store = _build_queue_and_store()
    worker = TaskWorker(
        queue=queue,
        store=store,
        agent=CustomerAgent(llm=EchoLLM()),
        result_ttl_seconds=60,
    )

    assert worker.run_once() == WorkerRunResult.IDLE


def test_worker_discards_result_if_cancelled_during_model_call() -> None:
    """模型执行时取消，迟到结果不能变成成功。"""
    queue, store = _build_queue_and_store()
    decision = queue.enqueue(tenant_id="tenant-a", message="brand story", context={},
                             idempotency_key="cancel-during-call")

    class CancellingModel:
        def invoke(self, messages):
            store.update_task_status(tenant_id="tenant-a", task_id=decision.task_id,
                                     status=TaskStatus.CANCELLED)
            return "late"

    worker = TaskWorker(queue=queue, store=store, agent=CustomerAgent(llm=CancellingModel()),
                        result_ttl_seconds=60)
    assert worker.run_once() == WorkerRunResult.CANCELLED
    assert store.get_task(tenant_id="tenant-a", task_id=decision.task_id).status == TaskStatus.CANCELLED
    assert store.get_result(tenant_id="tenant-a", task_id=decision.task_id) is None


def test_worker_uses_same_knowledge_pipeline_as_synchronous_chat() -> None:
    """异步执行应先使用知识库，不能直接绕过编排调用模型。"""
    from src.customer_service.knowledge.models import KnowledgeEntry

    entry = KnowledgeEntry(tenant_id="tenant-a", title="brand", content="知识答案")

    class Knowledge:
        def search(self, **kwargs):
            return [entry]

    queue, store = _build_queue_and_store()
    decision = queue.enqueue(tenant_id="tenant-a", message="brand story", context={},
                             idempotency_key="knowledge-pipeline")
    agent = CustomerAgent(llm=FailingLLM(), knowledge_service=Knowledge())
    worker = TaskWorker(queue=queue, store=store, agent=agent, result_ttl_seconds=60)
    assert worker.run_once() == WorkerRunResult.PROCESSED
    result = store.get_result(tenant_id="tenant-a", task_id=decision.task_id)
    assert result.answer == "知识答案"
    assert result.answer_mode == "knowledge"
    assert result.llm_used is False
    assert result.intent == "llm_required"
    assert result.knowledge_sources == (entry.id,)
    assert result.missing_fields == ()


def test_worker_preserves_template_missing_fields() -> None:
    """模板需要澄清字段时，异步结果应保留字段列表。"""
    from src.customer_service.templates.models import RenderedTemplate

    class Template:
        def render_exact_reply(self, **kwargs):
            return RenderedTemplate(answer="请提供订单号", missing_fields={"order_id"})

    queue, store = _build_queue_and_store()
    decision = queue.enqueue(tenant_id="tenant-a", message="brand story", context={},
                             idempotency_key="template-fields")
    worker = TaskWorker(queue=queue, store=store,
                        agent=CustomerAgent(llm=FailingLLM(), template_service=Template()),
                        result_ttl_seconds=60)
    assert worker.run_once() == WorkerRunResult.PROCESSED
    result = store.get_result(tenant_id="tenant-a", task_id=decision.task_id)
    assert result.intent == "llm_required"
    assert result.answer_mode == "template"
    assert result.missing_fields == ("order_id",)


def test_worker_reads_legacy_locale_from_context() -> None:
    """升级前未包含独立语言字段的任务仍按旧约定执行。"""
    from src.customer_service.llm.base import FakeChatModel

    queue, store = _build_queue_and_store()
    queue.enqueue(tenant_id="tenant-a", message="brand story", context={"locale": "en-US"},
                  idempotency_key="legacy-locale")
    model = FakeChatModel()
    worker = TaskWorker(queue=queue, store=store, agent=CustomerAgent(llm=model),
                        result_ttl_seconds=60)
    assert worker.run_once() == WorkerRunResult.PROCESSED
    assert model.calls[0]["locale"] == "en-US"


def test_worker_redacts_nested_sensitive_values_before_model_call() -> None:
    """Worker 调用模型时应执行与同步入口相同的嵌套脱敏。"""
    from src.customer_service.llm.base import FakeChatModel

    queue, store = _build_queue_and_store()
    queue.enqueue(tenant_id="tenant-a", message="brand story user@example.com",
                  context={"items": [{"contact": "13812345678"}]},
                  idempotency_key="sensitive-input")
    model = FakeChatModel()
    worker = TaskWorker(queue=queue, store=store, agent=CustomerAgent(llm=model),
                        result_ttl_seconds=60)
    assert worker.run_once() == WorkerRunResult.PROCESSED
    assert "user@example.com" not in str(model.calls)
    assert "13812345678" not in str(model.calls)


def test_retried_task_is_queued_and_can_be_cancelled() -> None:
    """失败后重新入队的任务必须保持可取消。"""
    store = InMemoryTaskStore()
    queue = RetryTrackingQueue(store=store, max_global_queue_size=10, max_tenant_queue_size=5)
    decision = queue.enqueue(tenant_id="tenant-a", message="brand", context={},
                             idempotency_key="retry-cancel")
    worker = TaskWorker(queue=queue, store=store, agent=CustomerAgent(llm=FailingLLM()),
                        result_ttl_seconds=60)
    assert worker.run_once() == WorkerRunResult.FAILED
    task = store.get_task(tenant_id="tenant-a", task_id=decision.task_id)
    assert task.status == TaskStatus.QUEUED


def test_failed_metrics_do_not_prevent_retry(caplog) -> None:
    """指标存储故障不能阻止失败任务重新排队，也不应记录异常敏感内容。"""
    class BrokenMetrics:
        def increment(self, name):
            raise ConnectionError("sensitive-metrics-url")

    store = InMemoryTaskStore()
    queue = RetryTrackingQueue(store=store, max_global_queue_size=10, max_tenant_queue_size=5)
    decision = queue.enqueue(tenant_id="tenant-a", message="brand", context={},
                             idempotency_key="metrics-failed")
    worker = TaskWorker(queue=queue, store=store, agent=CustomerAgent(llm=FailingLLM()),
                        result_ttl_seconds=60, metrics=BrokenMetrics())
    assert worker.run_once() == WorkerRunResult.FAILED
    assert store.get_task(tenant_id="tenant-a", task_id=decision.task_id).status == TaskStatus.QUEUED
    assert queue.queue_length() == 1
    assert "sensitive-metrics-url" not in caplog.text


def test_limiter_release_failure_does_not_discard_successful_result(caplog) -> None:
    """并发令牌释放异常不能丢弃已生成的回答；残留令牌按 TTL 释放。"""
    from src.customer_service.concurrency.limiters import InMemoryConcurrencyLimiter

    class BrokenReleaseLimiter(InMemoryConcurrencyLimiter):
        def release_llm(self, **kwargs):
            raise ConnectionError("sensitive-limiter-url")

    queue, store = _build_queue_and_store()
    decision = queue.enqueue(tenant_id="tenant-a", message="brand", context={},
                             idempotency_key="release-failed")
    limiter = BrokenReleaseLimiter(max_global_llm_concurrency=2, max_tenant_llm_concurrency=2,
                                   token_ttl_seconds=60)
    worker = TaskWorker(queue=queue, store=store, agent=CustomerAgent(llm=EchoLLM()),
                        result_ttl_seconds=60, limiter=limiter)
    assert worker.run_once() == WorkerRunResult.PROCESSED
    assert store.get_result(tenant_id="tenant-a", task_id=decision.task_id).answer == "worker llm answer"
    assert limiter.snapshot().global_llm_in_use == 1
    assert "sensitive-limiter-url" not in caplog.text


def test_duplicate_worker_cannot_release_active_workers_limiter_token() -> None:
    """重复队列项被拒绝领取时，不能释放另一个消费者的并发令牌。"""
    from src.customer_service.concurrency.limiters import InMemoryConcurrencyLimiter

    queue, store = _build_queue_and_store()
    decision = queue.enqueue(tenant_id="tenant-a", message="brand", context={},
                             idempotency_key="duplicate-token")
    task = store.get_task(tenant_id="tenant-a", task_id=decision.task_id)
    assert store.claim_task(tenant_id=task.tenant_id, task_id=task.id)
    limiter = InMemoryConcurrencyLimiter(max_global_llm_concurrency=2,
                                         max_tenant_llm_concurrency=2,
                                         token_ttl_seconds=60)
    assert limiter.acquire_llm(tenant_id=task.tenant_id, token_id=task.id).allowed
    worker = TaskWorker(queue=queue, store=store, agent=CustomerAgent(llm=EchoLLM()),
                        result_ttl_seconds=60, limiter=limiter)
    worker.run_once()
    assert limiter.snapshot().global_llm_in_use == 1


def test_running_duplicate_is_not_requeued_when_limiter_is_full() -> None:
    """重复项已由其他消费者执行时，不因限流重新入队。"""
    from src.customer_service.concurrency.limiters import InMemoryConcurrencyLimiter

    queue, store = _build_queue_and_store()
    decision = queue.enqueue(tenant_id="tenant-a", message="brand", context={},
                             idempotency_key="running-duplicate")
    assert store.claim_task(tenant_id="tenant-a", task_id=decision.task_id)
    limiter = InMemoryConcurrencyLimiter(max_global_llm_concurrency=0,
                                         max_tenant_llm_concurrency=1,
                                         token_ttl_seconds=60)
    worker = TaskWorker(queue=queue, store=store, agent=CustomerAgent(llm=EchoLLM()),
                        result_ttl_seconds=60, limiter=limiter)
    worker.run_once()
    assert queue.queue_length() == 0


def test_worker_marks_timeout_without_result() -> None:
    """模型超时时记录 timeout，不保存结果。"""
    queue, store = _build_queue_and_store()
    decision = queue.enqueue(
        tenant_id="tenant-a",
        message="brand story",
        context={},
        idempotency_key="tenant-a:brand story:zh-CN",
    )
    worker = TaskWorker(
        queue=queue,
        store=store,
        agent=CustomerAgent(llm=TimeoutLLM()),
        result_ttl_seconds=60,
    )

    assert worker.run_once() == WorkerRunResult.TIMEOUT
    task = store.get_task(tenant_id="tenant-a", task_id=decision.task_id)
    assert task is not None
    assert task.status == TaskStatus.TIMEOUT
    assert task.error == "llm timeout"
    assert store.get_result(tenant_id="tenant-a", task_id=decision.task_id) is None


def test_worker_marks_failed_without_sensitive_error_detail() -> None:
    """模型失败时记录安全错误，不泄露敏感内容。"""
    queue, store = _build_queue_and_store()
    decision = queue.enqueue(
        tenant_id="tenant-a",
        message="brand story",
        context={},
        idempotency_key="tenant-a:brand story:zh-CN",
    )
    worker = TaskWorker(
        queue=queue,
        store=store,
        agent=CustomerAgent(llm=FailingLLM()),
        result_ttl_seconds=60,
    )

    assert worker.run_once() == WorkerRunResult.FAILED
    task = store.get_task(tenant_id="tenant-a", task_id=decision.task_id)
    assert task is not None
    assert task.status == TaskStatus.FAILED
    assert task.error == "worker execution failed"
    assert "sk-secret" not in task.error
    assert "provider failed" not in task.error


def test_worker_runtime_metrics_count_timeout_failed_and_retry() -> None:
    """worker 应记录 timeout、failed 和 retry 指标，供 metrics API 暴露。"""
    queue, store = _build_queue_and_store()
    timeout_decision = queue.enqueue(
        tenant_id="tenant-a",
        message="brand story",
        context={},
        idempotency_key="tenant-a:timeout:zh-CN",
    )
    metrics = InMemoryRuntimeMetrics()
    timeout_worker = TaskWorker(
        queue=queue,
        store=store,
        agent=CustomerAgent(llm=TimeoutLLM()),
        result_ttl_seconds=60,
        metrics=metrics,
    )

    assert timeout_worker.run_once() == WorkerRunResult.TIMEOUT
    assert store.get_task(tenant_id="tenant-a", task_id=timeout_decision.task_id) is not None

    retry_store = InMemoryTaskStore()
    retry_queue = RetryTrackingQueue(
        store=retry_store,
        max_global_queue_size=10,
        max_tenant_queue_size=5,
    )
    retry_queue.enqueue(
        tenant_id="tenant-a",
        message="brand story",
        context={},
        idempotency_key="tenant-a:failed:zh-CN",
    )
    failed_worker = TaskWorker(
        queue=retry_queue,
        store=retry_store,
        agent=CustomerAgent(llm=FailingLLM()),
        result_ttl_seconds=60,
        metrics=metrics,
    )

    assert failed_worker.run_once() == WorkerRunResult.FAILED
    snapshot = metrics.snapshot()
    assert snapshot["timeout_total"] == 1
    assert snapshot["failed_total"] == 1
    assert snapshot["retry_total"] == 1
