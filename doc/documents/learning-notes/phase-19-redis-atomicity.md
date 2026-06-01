# 阶段 19：Redis 队列原子性设计（v0.2.2 M5）

## 背景

v0.2.0 的 Redis 入队操作是先读后写的非原子模式：

```python
def enqueue(self, ...):
    # Step 1: 读取幂等键（非原子）
    existing = self.redis.get(idempotency_key)
    # Step 2: 读取队列长度（非原子）
    length = self.redis.llen(queue_key)
    # Step 3: 检查上限（非原子）
    if length >= max_size:
        return rejected
    # Step 4: 保存任务（非原子）
    self.store.save_task(task)
    # Step 5: 写入队列（非原子）
    self.redis.rpush(queue_key, item)
    # Step 6: 写入幂等键（非原子）
    self.redis.setex(idempotency_key, ttl, task_id)
```

当多个 API 实例或 worker 并发执行时，步骤之间存在竞态窗口：
- 两个请求可能在 Step 2 同时读到了"队列未满"，都通过了 Step 3。
- 结果：队列长度突破上限。

## 核心概念

### Redis Lua 脚本原子性

Redis 执行 Lua 脚本时，整个脚本作为一个原子操作运行：
- 脚本执行期间，其他 Redis 命令不会被插入执行。
- 脚本中的所有读写操作要么全部成功，要么全部失败。

```lua
-- 原子入队脚本伪代码
local queue_len = redis.call('LLEN', KEYS[1])
local idempotency_exists = redis.call('EXISTS', KEYS[3])

if idempotency_exists == 1 then
    return {accepted, existing_task_id}
end

if queue_len >= max_global then
    return {rejected, 'global queue is full'}
end

redis.call('RPUSH', KEYS[1], ARGV[1])
redis.call('SETEX', KEYS[3], ttl, ARGV[2])
return {accepted, task_id, queue_len + 1}
```

### 为什么需要 Lua 而非 MULTI/EXEC？

| 特性 | Lua Script | MULTI/EXEC |
|------|-----------|------------|
| 原子性 | 完全原子 | 原子，但不能在事务中读取 |
| 条件逻辑 | 支持 if/else | 不支持（需先读后写）|
| 复杂度 | 适合复杂逻辑 | 适合简单批量操作 |

入队操作需要在**读取后做条件判断再写入**，这需要 Lua 脚本。

### 降级策略

当 Redis 客户端不支持 `register_script()`（如测试用的 fakeredis）时，
自动降级为非原子实现。这在文档中明确记录，并要求在生产环境使用支持 Lua 的 Redis。

## Python 知识点

### register_script

```python
# Redis-py 的脚本注册
script = redis.register_script("""
    return redis.call('PING')
""")
result = script()  # 返回 PONG
```

`register_script()` 会将 Lua 脚本的 SHA 发给 Redis，后续调用时只传 SHA 而不传完整脚本，减少网络开销。

## 相关文件

- `src/customer_service/concurrency/queue.py` — RedisTaskQueue + Lua 脚本
- `src/customer_service/concurrency/limiters.py` — LLM 并发限制器

## 测试验证

```powershell
# 并发入队不突破上限的测试
python -m pytest tests/test_redis_backed_concurrency.py -k "concurrent"
```
