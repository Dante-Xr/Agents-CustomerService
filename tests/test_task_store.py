"""
开发日期：2026-05-30
版本号：v0.2.0
关联任务：阶段 17 - 增加任务模型和任务状态存储
功能变化：
1. 新增任务状态枚举测试。
2. 新增任务按 tenant 隔离查询测试。
3. 新增任务结果 TTL 过期测试。
4. 新增查询不存在任务返回 None 的安全行为测试。
"""

import pytest

from src.customer_service.concurrency.task_store import InMemoryTaskStore
from src.customer_service.concurrency.tasks import ChatTask, TaskResult, TaskStatus


def test_task_store_saves_and_reads_task_by_tenant() -> None:
    """任务状态仓库应按 tenant 保存和读取任务。"""
    store = InMemoryTaskStore()
    task = ChatTask.create(
        tenant_id="tenant-a",
        message="需要人工智能回复",
        context={"locale": "zh-CN"},
    )

    store.save_task(task)
    loaded = store.get_task(tenant_id="tenant-a", task_id=task.id)

    assert loaded == task
    assert loaded.status == TaskStatus.QUEUED


def test_task_store_prevents_cross_tenant_reads() -> None:
    """不同 tenant 不能读取彼此任务。"""
    store = InMemoryTaskStore()
    task = ChatTask.create(tenant_id="tenant-a", message="hello", context={})

    store.save_task(task)

    assert store.get_task(tenant_id="tenant-b", task_id=task.id) is None


def test_task_store_saves_result_and_marks_succeeded() -> None:
    """任务完成后应写入结果并更新状态。"""
    store = InMemoryTaskStore()
    task = ChatTask.create(tenant_id="tenant-a", message="hello", context={})
    store.save_task(task)

    result = TaskResult(answer="回复内容", llm_used=True, answer_mode="llm")
    store.save_result(tenant_id="tenant-a", task_id=task.id, result=result, ttl_seconds=3600)

    loaded = store.get_task(tenant_id="tenant-a", task_id=task.id)
    assert loaded is not None
    assert loaded.status == TaskStatus.SUCCEEDED
    assert store.get_result(tenant_id="tenant-a", task_id=task.id) == result


def test_task_store_expires_result_by_ttl() -> None:
    """结果超过 TTL 后应不可读取，但任务本身仍可查询。"""
    now = 1000.0
    store = InMemoryTaskStore(clock=lambda: now)
    task = ChatTask.create(tenant_id="tenant-a", message="hello", context={})
    store.save_task(task)
    store.save_result(
        tenant_id="tenant-a",
        task_id=task.id,
        result=TaskResult(answer="回复内容", llm_used=False, answer_mode="rule"),
        ttl_seconds=10,
    )

    store.clock = lambda: 1011.0

    assert store.get_result(tenant_id="tenant-a", task_id=task.id) is None
    assert store.get_task(tenant_id="tenant-a", task_id=task.id) is not None


def test_task_store_returns_none_for_missing_task() -> None:
    """查询不存在的任务时应返回 None，不抛出内部异常。"""
    store = InMemoryTaskStore()

    assert store.get_task(tenant_id="tenant-a", task_id="missing") is None


def test_cancelled_task_cannot_be_revived_by_late_worker_result() -> None:
    """取消后的迟到结果不得覆盖状态或暴露给调用方。"""
    store = InMemoryTaskStore()
    task = ChatTask.create(tenant_id="tenant-a", message="hello", context={})
    store.save_task(task)
    store.update_task_status(tenant_id=task.tenant_id, task_id=task.id, status=TaskStatus.CANCELLED)
    store.update_task_status(tenant_id=task.tenant_id, task_id=task.id, status=TaskStatus.RUNNING)
    store.save_result(
        tenant_id=task.tenant_id,
        task_id=task.id,
        result=TaskResult(answer="late", llm_used=True, answer_mode="llm"),
        ttl_seconds=60,
    )
    assert store.get_task(tenant_id=task.tenant_id, task_id=task.id).status == TaskStatus.CANCELLED
    assert store.get_result(tenant_id=task.tenant_id, task_id=task.id) is None


@pytest.mark.parametrize("terminal", [TaskStatus.FAILED, TaskStatus.TIMEOUT, TaskStatus.REJECTED])
def test_other_terminal_states_cannot_be_revived(terminal: TaskStatus) -> None:
    """失败、超时或拒绝后，迟到状态和结果不得覆盖终态。"""
    store = InMemoryTaskStore()
    task = ChatTask.create(tenant_id="tenant-a", message="hello", context={})
    store.save_task(task)
    store.update_task_status(tenant_id=task.tenant_id, task_id=task.id, status=terminal)
    store.update_task_status(tenant_id=task.tenant_id, task_id=task.id, status=TaskStatus.RUNNING)
    result = store.save_result(
        tenant_id=task.tenant_id,
        task_id=task.id,
        result=TaskResult(answer="late", llm_used=True, answer_mode="llm"),
        ttl_seconds=60,
    )
    assert result is None
    assert store.get_task(tenant_id=task.tenant_id, task_id=task.id).status == terminal
    assert store.get_result(tenant_id=task.tenant_id, task_id=task.id) is None


def test_task_can_only_be_claimed_once_until_requeued() -> None:
    """重复队列项不能被两个消费者同时领取。"""
    store = InMemoryTaskStore()
    task = ChatTask.create(tenant_id="tenant-a", message="hello", context={})
    store.save_task(task)
    assert store.claim_task(tenant_id=task.tenant_id, task_id=task.id) is True
    assert store.claim_task(tenant_id=task.tenant_id, task_id=task.id) is False
