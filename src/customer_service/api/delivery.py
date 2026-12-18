"""可信宿主在持久交付后确认消息；本接口不替代顾客授权。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.customer_service.api.availability import require_storage
from src.customer_service.concurrency.tasks import TaskStatus
from src.customer_service.security.context import SecurityContext, require_auth
from src.customer_service.security.idempotency import make_idempotency_key


class DeliveryAcknowledgement(BaseModel):
    """宿主已核验并持久化的消息身份及可选队列任务。"""

    tenant_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    customer_id: str = Field(min_length=1, max_length=128, pattern=r"\S")
    conversation_id: str = Field(min_length=1, max_length=128, pattern=r"\S")
    message_id: str = Field(min_length=1, max_length=128, pattern=r"\S")
    task_id: str | None = Field(default=None, min_length=1, max_length=128, pattern=r"\S")


def build_delivery_router(*, registry, task_store=None) -> APIRouter:
    """提供幂等的交付确认；任务状态及消息归属必须一致。"""
    router = APIRouter(prefix="/v1/delivery", tags=["delivery"])

    @router.post("/ack")
    def acknowledge(
        body: DeliveryAcknowledgement,
        ctx: SecurityContext = Depends(require_auth),  # noqa: B008
    ) -> dict:
        if ctx.tenant_id and ctx.tenant_id != body.tenant_id:
            raise HTTPException(status_code=403, detail="tenant mismatch")
        key = make_idempotency_key(
            tenant_id=body.tenant_id, message="", locale="",
            extra_fields={"customer_id": body.customer_id,
                          "conversation_id": body.conversation_id,
                          "message_id": body.message_id},
        )

        def verify_task(task_id: str) -> bool:
            if task_store is None:
                raise RuntimeError("task storage is unavailable")
            task = task_store.get_task(tenant_id=body.tenant_id, task_id=task_id)
            if task is None or task.status != TaskStatus.SUCCEEDED:
                return False
            return task_store.get_result(tenant_id=body.tenant_id, task_id=task_id) is not None

        status = require_storage(
            registry.acknowledge_delivery, key=key, task_id=body.task_id, verify_task=verify_task
        )
        if status == "not_found":
            raise HTTPException(status_code=404, detail="message not found")
        if status in {"conflict", "not_ready"}:
            raise HTTPException(status_code=409, detail="delivery cannot be acknowledged")
        if status == "expired":
            raise HTTPException(status_code=410, detail="delivery confirmation expired")
        return {"success": True, "data": {"status": status}}

    return router
