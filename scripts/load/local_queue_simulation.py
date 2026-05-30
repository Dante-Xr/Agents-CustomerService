"""
?????2026-05-31
????v0.2.0
??????? 25 - ?????????
?????
1. ?????????????
2. ????????????? worker ???
3. ????????? 100000 RPS ?????????????
"""

# ruff: noqa: E402

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.customer_service.concurrency.limiters import InMemoryConcurrencyLimiter
from src.customer_service.concurrency.queue import InMemoryTaskQueue, QueueStatus
from src.customer_service.concurrency.task_store import InMemoryTaskStore
from src.customer_service.concurrency.worker import TaskWorker, WorkerRunResult
from src.customer_service.service.customer_agent import CustomerAgent


class StaticLLM:
    """???? LLM????? token ???"""

    def invoke(self, messages):
        """???????????????????????"""
        return "ok"


def run_simulation(*, total_requests: int, queue_size: int, worker_runs: int) -> dict[str, int]:
    """????????????? 100000 RPS ???"""
    store = InMemoryTaskStore()
    queue = InMemoryTaskQueue(
        store=store,
        max_global_queue_size=queue_size,
        max_tenant_queue_size=queue_size,
    )
    limiter = InMemoryConcurrencyLimiter(
        max_global_llm_concurrency=100,
        max_tenant_llm_concurrency=10,
        token_ttl_seconds=30,
    )
    accepted = 0
    rejected = 0
    for index in range(total_requests):
        decision = queue.enqueue(
            tenant_id="tenant-a",
            message=f"message-{index}",
            context={},
            idempotency_key=f"tenant-a:message-{index}:zh-CN",
        )
        if decision.status == QueueStatus.ACCEPTED:
            accepted += 1
        else:
            rejected += 1

    worker = TaskWorker(
        queue=queue,
        store=store,
        agent=CustomerAgent(llm=StaticLLM()),
        result_ttl_seconds=3600,
        limiter=limiter,
    )
    processed = 0
    for _ in range(worker_runs):
        if worker.run_once() == WorkerRunResult.PROCESSED:
            processed += 1

    return {
        "accepted": accepted,
        "rejected": rejected,
        "processed": processed,
        "remaining_queue_length": queue.queue_length(),
    }


def main() -> None:
    """??????"""
    parser = argparse.ArgumentParser(
        description="CustomerService ????????????? 100000 RPS ???"
    )
    parser.add_argument("--total-requests", type=int, default=1000)
    parser.add_argument("--queue-size", type=int, default=100000)
    parser.add_argument("--worker-runs", type=int, default=100)
    args = parser.parse_args()
    result = run_simulation(
        total_requests=args.total_requests,
        queue_size=args.queue_size,
        worker_runs=args.worker_runs,
    )
    for key, value in result.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
