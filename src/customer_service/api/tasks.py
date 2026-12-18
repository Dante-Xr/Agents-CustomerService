"""
开发日期：2026-06-02
版本号：v0.2.2
关联任务：v0.2.2 M2 - API 认证基线 / M3 - tenant 绑定
功能变化：
1. 新增 GET /v1/tasks/{task_id} 查询任务状态。
2. 新增 POST /v1/tasks/{task_id}/cancel 取消任务。
3. 通过 request body 的 tenant_id 约束租户访问。
4. v0.2.2: 接入认证 dependency (require_auth)，tenant 由认证上下文校验。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from src.customer_service.api.availability import require_storage
from src.customer_service.concurrency.task_store import InMemoryTaskStore
from src.customer_service.concurrency.tasks import TaskResult, TaskStatus
from src.customer_service.security.context import SecurityContext, require_auth


class TaskView(BaseModel):
    """对外暴露的任务视图。"""

    task_id: str
    tenant_id: str
    status: str
    error: str | None = None
    result: TaskResult | None = None


class TaskResponse(BaseModel):
    """任务 API 标准响应。"""

    success: bool = True
    data: TaskView


def build_tasks_router(*, store: InMemoryTaskStore) -> APIRouter:
    """构建任务查询 API router，接入认证 dependency 和 tenant 校验。"""
    router = APIRouter(
        prefix="/v1",
        tags=["tasks"],
        dependencies=[Depends(require_auth)],  # v0.2.2: 公开 API 默认需要认证
    )

    @router.get("/tasks/{task_id}", response_model=TaskResponse)
    async def get_task(
        task_id: str,
        tenant_id: str,
        ctx: SecurityContext = Depends(require_auth),  # noqa: B008
    ) -> TaskResponse:
        """根据 task_id 查询任务，通过 tenant 约束租户访问。"""
        # v0.2.2 M3: tenant 绑定校验
        if ctx.tenant_id and ctx.tenant_id != tenant_id:
            raise HTTPException(status_code=403, detail="tenant mismatch")

        task = require_storage(store.get_task, tenant_id=tenant_id, task_id=task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="task not found")
        return TaskResponse(
            data=TaskView(
                task_id=task.id,
                tenant_id=task.tenant_id,
                status=task.status.value,
                error=task.error,
                # 读取状态之后任务可能完成；当前快照未成功时不能提前交付新结果。
                result=(
                    require_storage(store.get_result, tenant_id=tenant_id, task_id=task_id)
                    if task.status == TaskStatus.SUCCEEDED
                    else None
                ),
            )
        )

    @router.post("/tasks/{task_id}/cancel", response_model=TaskResponse)
    async def cancel_task(
        task_id: str,
        tenant_id: str,
        ctx: SecurityContext = Depends(require_auth),  # noqa: B008
    ) -> TaskResponse:
        """取消正在排队或执行中的任务。"""
        # v0.2.2 M3: tenant 绑定校验
        if ctx.tenant_id and ctx.tenant_id != tenant_id:
            raise HTTPException(status_code=403, detail="tenant mismatch")

        task = require_storage(store.get_task, tenant_id=tenant_id, task_id=task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="task not found")
        if task.status in {TaskStatus.QUEUED, TaskStatus.RUNNING}:
            task = require_storage(
                store.update_task_status,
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
                result=(
                    require_storage(store.get_result, tenant_id=tenant_id, task_id=task_id)
                    if task.status == TaskStatus.SUCCEEDED
                    else None
                ),
            )
        )

    return router
