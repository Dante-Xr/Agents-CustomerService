# 阶段 21：Worker 可靠消费设计（v0.2.2 M7）

## 背景

v0.2.0 的 worker 使用 `lpop` 从 Redis list 中取出任务直接执行：

```python
def dequeue(self):
    raw = self.redis.lpop(self.queue_key)  # 取出即删除
    ...
    return task
```

问题：
1. **任务丢失**：worker 取出任务后如果崩溃，任务已从队列中删除但未完成。
2. **无重试**：任务失败后没有重试机制，直接标记为 failed。
3. **无死信队列**：多次失败的任务无处存放，丢失故障现场。
4. **取消不生效**：worker 取出任务后不检查任务是否已被取消。

## 核心概念

### 可靠消费模式

```
┌─────────┐    ┌──────────────┐    ┌─────────┐    ┌──────────┐
│ Queue   │───→│ Processing   │───→│ Worker  │───→│ Result   │
│ (等待)  │    │ Queue (处理中)│    │ (执行)  │    │ (结果)   │
└─────────┘    └──────────────┘    └─────────┘    └──────────┘
                     │                                  │
                     │ (超时/失败)                       │
                     ▼                                  │
              ┌──────────────┐                          │
              │ Retry?       │                          │
              │ Y → requeue  │                          │
              │ N → Dead     │                          │
              │     Letter   │                          │
              └──────────────┘                          │
```

### Processing Queue

任务从等待队列（queue）取出后，不是直接删除，而是**移入** processing queue：

```python
def dequeue(self):
    raw = self.redis.lpop(self.queue_key)          # 从等待队列移除
    self.redis.rpush(self.processing_queue_key, ...)  # 加入处理中队列
    return task
```

### Ack（确认）

任务成功完成后，worker 调用 `ack()` 从 processing queue 中移除：

```python
def ack(self, task):
    item = json.dumps({"tenant_id": task.tenant_id, "task_id": task.id})
    self.redis.lrem(self.processing_queue_key, 1, item)
```

### Visibility Timeout

processing queue 中的每个任务都有一个可见性超时。如果 worker 在超时前未 ack，
则认为 worker 已崩溃，任务会被重新入队：

```python
# 伪代码：visibility timeout 恢复扫描
for item in processing_queue:
    if now - item.started_at > visibility_timeout:
        requeue(item)
```

### Retry Count

每个任务有一个重试计数器（存储在 Redis key `cs:retry:{tenant}:{task_id}`）：

```python
MAX_RETRIES = 3

def retry_or_dead_letter(self, task):
    retry_count = self._get_retry_count(task)
    if retry_count >= MAX_RETRIES:
        # 移入死信队列
        self.redis.rpush(self.dead_letter_key, item)
        return "dead_lettered"
    else:
        # 增加重试计数并重新入队
        self._increment_retry_count(task)
        self.requeue_front(task)
        return "retried"
```

### Dead Letter Queue (DLQ)

死信队列存放多次重试后仍然失败的任务，供人工排查：

```python
item = json.dumps({
    "tenant_id": task.tenant_id,
    "task_id": task.id,
    "message": task.message,
    "error": task.error,
    "retries": retry_count,
})
self.redis.rpush(self.dead_letter_key, item)
```

### 取消检查

worker 在执行前需要重新读取任务状态：

```python
def run_once(self):
    task = self.queue.dequeue()
    current = self.store.get_task(task.tenant_id, task.id)
    if current.status == TaskStatus.CANCELLED:
        self.queue.ack(task)
        return WorkerRunResult.CANCELLED
    ...
```

## 相关文件

- `src/customer_service/concurrency/queue.py` — processing queue / retry / DLQ
- `src/customer_service/concurrency/worker.py` — 取消检查 / 失败处理

## 测试验证

```powershell
# worker 取消跳过测试
python -m pytest tests/test_worker.py -k "cancel"

# 失败重试测试
python -m pytest tests/test_worker.py -k "retry"
```
