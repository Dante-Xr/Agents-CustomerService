"""
?????2026-05-31
????v0.2.0
??????? 22 - ??????????????
?????
1. ?? GET /v1/tasks/{task_id} ??????????
2. ?? POST /v1/tasks/{task_id}/cancel ????????
3. ??????? tenant_id ???????????
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from src.customer_service.concurrency.task_store import InMemoryTaskStore
from src.customer_service.concurrency.tasks import TaskResult, TaskStatus


class TaskView(BaseModel):
    """?????????"""

    task_id: str
    tenant_id: str
    status: str
    error: str | None = None
    result: TaskResult | None = None


class TaskResponse(BaseModel):
    """?? API ?????"""

    success: bool = True
    data: TaskView


def build_tasks_router(*, store: InMemoryTaskStore) -> APIRouter:
    """????????? API router?"""
    router = APIRouter(prefix="/v1", tags=["tasks"])

    @router.get("/tasks/{task_id}", response_model=TaskResponse)
    async def get_task(task_id: str, tenant_id: str) -> TaskResponse:
        """??????????tenant ???????????"""
        task = store.get_task(tenant_id=tenant_id, task_id=task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="task not found")
        return TaskResponse(
            data=TaskView(
                task_id=task.id,
                tenant_id=task.tenant_id,
                status=task.status.value,
                error=task.error,
                result=store.get_result(tenant_id=tenant_id, task_id=task_id),
            )
        )

    @router.post("/tasks/{task_id}/cancel", response_model=TaskResponse)
    async def cancel_task(task_id: str, tenant_id: str) -> TaskResponse:
        """???????????????????"""
        task = store.get_task(tenant_id=tenant_id, task_id=task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="task not found")
        if task.status in {TaskStatus.QUEUED, TaskStatus.RUNNING}:
            task = store.update_task_status(
                tenant_id=tenant_id,
                task_id=task_id,
                status=TaskStatus.CANCELLED,
            )
        if task is None:
            raise HTTPException(status_code=404, detail="task not found")
        return TaskResponse(
            data=TaskView(
                task_id=task.id,
                tenant_id=task.tenant_id,
                status=task.status.value,
                error=task.error,
                result=store.get_result(tenant_id=tenant_id, task_id=task_id),
            )
        )

    return router
