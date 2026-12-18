"""P0：验证并发重试不会创建重复任务。"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import sleep

from src.customer_service.concurrency.queue import InMemoryTaskQueue
from src.customer_service.concurrency.task_store import InMemoryTaskStore


def test_concurrent_duplicate_enqueue_creates_one_task() -> None:
    """两个请求同时抵达时，只保留一个同消息任务。"""

    class SlowStore(InMemoryTaskStore):
        def save_task(self, task):
            sleep(0.05)
            return super().save_task(task)

    queue = InMemoryTaskQueue(store=SlowStore(), max_global_queue_size=10, max_tenant_queue_size=10)
    gate = Barrier(2)

    def submit():
        gate.wait()
        return queue.enqueue(tenant_id="t", message="m", context={}, idempotency_key="same")

    with ThreadPoolExecutor(max_workers=2) as executor:
        first, second = list(executor.map(lambda _: submit(), range(2)))
    assert first.task_id == second.task_id
    assert queue.queue_length() == 1
