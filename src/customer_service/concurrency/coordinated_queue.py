"""协调 PostgreSQL 消息意图与 Redis 入队，供完整身份的请求使用。"""

from __future__ import annotations

from src.customer_service.concurrency.tasks import task_payload_fingerprint


class CoordinatedQueue:
    """先登记意图；未知结果须凭同一标识及存活证据恢复。"""

    def __init__(self, queue, registry) -> None:
        self.queue = queue
        self.registry = registry

    def enqueue(self, **kwargs):
        """协调普通排队请求。"""
        return self._call(self.queue.enqueue, kwargs)

    def reserve_direct(self, **kwargs):
        """协调规则直答登记，与排队请求共享同一意图。"""
        return self._call(self.queue.reserve_direct, kwargs)

    def _call(self, operation, kwargs):
        lookup = getattr(self.queue, "lookup_existing", None)

        def reconcile(candidate):
            return lookup(
                tenant_id=kwargs["tenant_id"], idempotency_key=kwargs["idempotency_key"],
                message=kwargs["message"], context=kwargs["context"], locale=kwargs.get("locale"),
                candidate_task_id=candidate,
            )

        return self.registry.execute_queue(
            key=kwargs["idempotency_key"],
            payload_hash=task_payload_fingerprint(
                kwargs["message"], kwargs["context"], kwargs.get("locale")
            ),
            generate=lambda candidate=None: operation(
                **kwargs, **({"candidate_task_id": candidate} if lookup is not None else {})
            ),
            reconcile=reconcile if lookup is not None else None,
            candidate_mode=lookup is not None,
        )
