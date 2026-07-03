# 阶段 26：v0.2.4 Redis LLM 原子限流与 processing 恢复

## 基本信息

- 版本：v0.2.4
- 开发日期：2026-06-12
- 关联任务：[v0.2.4 Framework Hardening 任务清单](../../specs/customer-service-agent/v0.2.4-framework-hardening-tasks.md)

## 本阶段目标

本阶段从 v0.2.4 的 Milestone 1 开始，先修复 Redis LLM 并发限制器的原子性问题，并补上 processing queue 的显式恢复入口。

旧实现会先扫描 Redis 中已有令牌数量，再写入新令牌。这个流程在单 worker 下容易理解，但在多 worker 并发执行时存在竞态窗口：多个 worker 可能同时看到容量未满，然后同时写入令牌，导致实际并发超过配置上限。

## 本次完成内容

- 为 `RedisConcurrencyLimiter.acquire_llm()` 增加 TDD 回归测试，要求 Redis acquire 必须走原子脚本路径。
- 新增 Redis Lua 脚本，在 Redis 服务端一次性完成过期令牌清理、全局容量检查、租户容量检查和令牌写入。
- 保留不支持 `register_script` 的降级路径，方便现有 FakeRedis 单元测试继续运行。
- 修复 `snapshot()` 对内部 zset key 的误统计问题，只统计完整 token key。
- 新增 `RedisTaskQueue.recover_processing_tasks()`，用于 worker 崩溃后把 processing 中的未完成任务恢复回等待队列。
- 恢复 `RUNNING` 状态任务时，将任务状态重新标记为 `QUEUED`。
- 同步 `learning-code/` 中的学习镜像，并补充 Lua 原子性的中文解释。

## 涉及文件

- [运行版限流器](../../../src/customer_service/concurrency/limiters.py)
- [学习镜像限流器](../../../learning-code/customer_service/concurrency/limiters.py)
- [Redis 并发测试](../../../tests/test_redis_backed_concurrency.py)
- [v0.2.4 规格说明](../../specs/customer-service-agent/v0.2.4-framework-hardening-spec.md)
- [v0.2.4 任务清单](../../specs/customer-service-agent/v0.2.4-framework-hardening-tasks.md)
- [v0.2.4 检查清单](../../specs/customer-service-agent/v0.2.4-framework-hardening-checklist.md)

## Python 知识点

### 为什么要先写测试

本阶段遵循 TDD：

1. 先写一个失败测试，要求 `RedisConcurrencyLimiter` 使用 Redis 原子脚本。
2. 运行测试，确认它因为旧实现调用 `snapshot()` 而失败。
3. 再实现最小代码，让测试通过。
4. 发现新的边界问题后，再补一个失败测试，然后修复。

这个流程的价值是：测试先证明问题存在，再由代码修复问题。否则很容易写出“看起来更好”的代码，但没有证据证明它覆盖了真实风险。

### 为什么 FakeRedis 仍然保留降级路径

现有测试中有轻量 FakeRedis，它不一定完整模拟真实 Redis 客户端。为了让单元测试仍然可以验证基本行为，运行版保留了不支持 `register_script` 时的降级路径。

但真实 Redis 客户端支持 `register_script`，因此生产路径应优先走 Lua 脚本。

## Redis 知识点

### Lua 脚本为什么能解决竞态

Redis 执行单个 Lua 脚本时具备原子性。脚本执行期间，其他客户端不会插入执行同一 Redis 实例上的命令。

因此，把下面这些步骤放进一个 Lua 脚本，可以避免并发 worker 同时穿透限制：

1. 清理过期令牌。
2. 检查全局并发数量。
3. 检查租户并发数量。
4. 写入 token key。
5. 写入全局和租户 zset。

### 为什么还保留 token key

token key 继续使用 `SETEX` 写入，原因是它天然支持 TTL。即使 worker 异常退出，没有调用 release，Redis 也会在 TTL 到期后自动移除令牌。

zset 用于 Lua 脚本内部快速统计当前令牌数量。脚本每次执行时会按过期时间清理 zset，避免旧成员影响容量判断。

### snapshot 为什么要跳过 zset key

新增的租户 zset key 形如：

```text
cs:semaphore:tenant:{tenant_id}:llm
```

真实 token key 形如：

```text
cs:semaphore:tenant:{tenant_id}:llm:{token_id}
```

如果 `snapshot()` 只按前缀扫描，就可能把 zset key 当成一个真实令牌。v0.2.4 修复后，`snapshot()` 只统计完整 token key。

## 调试命令

本阶段使用过的关键命令：

```powershell
python -m pytest -q tests/test_redis_backed_concurrency.py::test_redis_concurrency_limiter_uses_atomic_script_for_acquire
python -m pytest -q tests/test_redis_backed_concurrency.py::test_redis_concurrency_snapshot_ignores_atomic_zset_keys
python -m pytest -q tests/test_redis_backed_concurrency.py::test_redis_task_queue_recovers_processing_item_after_worker_crash
python -m pytest -q tests/test_redis_backed_concurrency.py::test_redis_task_queue_marks_running_processing_task_as_queued_when_recovered
python -m pytest -q tests/test_limiters.py tests/test_redis_backed_concurrency.py
```

## processing queue 恢复知识点

### processing queue 的作用

worker 从等待队列取出任务后，会把任务写入 processing queue。这样做的目的是避免任务从等待队列删除后，worker 崩溃导致任务完全丢失。

正常流程是：

```text
等待队列 -> processing queue -> worker 执行 -> ack 清理 processing
```

如果 worker 在执行期间崩溃，ack 不会执行，任务会留在 processing queue。v0.2.4 新增的 `recover_processing_tasks()` 就是为这个场景准备的显式恢复入口。

### 为什么恢复后要把 RUNNING 改回 QUEUED

worker 可能已经把任务状态标记为 `running`，然后在 LLM 调用期间崩溃。如果恢复时只把任务重新放回等待队列，但状态仍然是 `running`，任务查询接口会看到错误状态。

因此恢复逻辑会把非终态任务重新标记为 `queued`，再放回等待队列。

### 显式恢复和自动 reaper 的区别

当前实现是显式恢复接口，适合 worker 启动或运维脚本主动调用。它不是完整自动 reaper。

未来如果要在多个 worker 同时运行时自动恢复，还需要给 processing item 增加 `started_at` 或等价时间戳，并只恢复超过超时时间的任务。否则可能错误重排正在正常执行的任务。

## 常见错误

- 测试没先失败：说明测试可能没有覆盖到缺失能力，需要重新设计测试。
- Lua 脚本返回 bytes：Python 侧需要统一转成字符串再判断。
- zset key 被 snapshot 误统计：需要区分内部统计 key 和真实 token key。
- release 只删 token key：如果 Redis 支持 `zrem`，也应清理 zset 成员，减少无效成员堆积。
- processing 恢复误伤正常任务：没有超时判断时，不应在正常 worker 运行中频繁调用恢复接口。

## 后续学习方向

本阶段只解决 LLM 并发令牌的原子 acquire。v0.2.4 后续还需要继续学习：

- HMAC 时间窗与防重放。
- 请求级限流和 LLM 并发限流的区别。
- Prometheus、OpenTelemetry 和 Langfuse 各自解决的问题。
