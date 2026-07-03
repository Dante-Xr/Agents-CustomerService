# Phase 34：队列 Port 与 RQ 适配预留

版本：v0.2.4  
日期：2026-06-12  
关联任务：v0.2.4 M9 - RQ 适配可行性预留

## 本阶段目标

本阶段不替换现有 Redis queue，也不引入 RQ 依赖。

目标是先抽象出队列 port，让后续如果要接 RQ、Celery 或其他任务队列时，有清晰的 adapter 边界。

## 本次完成内容

- 新增 [ports.py](../../../src/customer_service/concurrency/ports.py)。
- 定义 `TaskQueuePort` 协议。
- 新增 `RQTaskQueueAdapterPlaceholder`，明确 RQ 在 v0.2.4 中不可运行。
- 新增测试确认 `InMemoryTaskQueue` 满足 `TaskQueuePort`。
- 同步 `learning-code/` 学习镜像。

## 为什么不立即替换为 RQ

当前项目已有：

- Redis 原子入队。
- processing queue。
- ack。
- retry / DLQ。
- task store。
- tenant queue 限制。
- LLM 并发 limiter。

直接迁移到 RQ 会带来较大行为变化，尤其是任务状态、幂等、租户级背压和现有 worker 语义。

因此 v0.2.4 只做接口预留：

```text
API / worker -> TaskQueuePort -> 当前 RedisTaskQueue
                           -> 未来 RQTaskQueueAdapter
```

## TaskQueuePort 方法

```python
def enqueue(...) -> QueueDecision
def dequeue() -> ChatTask | None
def requeue_front(task: ChatTask) -> None
def queue_length() -> int
```

这些方法是当前 API 和 worker 真实需要的最小队列能力。

## Python 知识点

本阶段使用 `Protocol` 和 `runtime_checkable`：

```python
@runtime_checkable
class TaskQueuePort(Protocol):
    ...
```

`Protocol` 用于静态结构约束，`runtime_checkable` 允许在测试中写：

```python
assert isinstance(queue, TaskQueuePort)
```

只要对象拥有协议要求的方法，就可以通过检查。

## RQ 占位符

`RQTaskQueueAdapterPlaceholder` 的所有方法都抛：

```python
NotImplementedError("RQ adapter is not implemented in v0.2.4")
```

这样可以防止误配置后静默运行。

## 后续真正接 RQ 时需要补的内容

- RQ queue 初始化。
- Job id 与 `ChatTask.id` 的映射。
- 幂等键处理。
- tenant queue 限制。
- 状态同步到 `TaskStore`。
- retry / DLQ 对齐。
- worker 启动方式。
- Redis 连接复用与健康检查。

## 调试命令

```powershell
python -m pytest -q tests/test_queue_ports.py
```

全量验证：

```powershell
python -m pytest -q
python -m ruff check src tests
git diff --check
```
