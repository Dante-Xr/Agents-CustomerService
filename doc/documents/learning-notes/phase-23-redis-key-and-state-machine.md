# 阶段 23 学习记录：Redis Key 与状态机

- 版本：v0.2.2
- 开发日期：2026-06-02
- 关联任务：文档整改 - Redis key / 状态机桥接文档

## 本文档要解决什么问题

学习 Redis 队列相关内容时，最容易混乱的不是语法，而是“到底有哪些 key、每个 key 负责什么、任务状态如何变化”。

这篇文档专门把 Redis key 和任务状态机串起来，帮助你从实现角度理解：

- 队列放在哪里
- 任务状态存在哪里
- 幂等如何做
- 限流和并发令牌如何表示
- worker 为什么要有 processing queue、retry 和 dead letter queue

## 本次完成内容

- 把 Redis 在项目里的职责分成队列、状态、结果、幂等、限流和并发令牌几个部分。
- 把任务状态机从 `queued`、`running`、`succeeded`、`failed`、`timeout`、`cancelled`、`rejected` 串成完整路径。
- 解释了 processing queue、retry 和 dead letter queue 的工程意义。

## 涉及文件

- [src/customer_service/concurrency/queue.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/queue.py)
- [src/customer_service/concurrency/redis_store.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/redis_store.py)
- [src/customer_service/concurrency/limiters.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/limiters.py)
- [src/customer_service/security/idempotency.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/security/idempotency.py)
- [src/customer_service/concurrency/worker.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/worker.py)

## Redis 在项目里的职责

在 CustomerService 里，Redis 不是简单缓存，而是并发协调中枢。它承担这些角色：

- 任务队列
- 任务状态存储
- 任务结果存储
- 幂等键
- 租户级限流
- 全局并发令牌
- processing queue
- dead letter queue

相关代码在：

- [src/customer_service/concurrency/queue.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/queue.py)
- [src/customer_service/concurrency/redis_store.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/redis_store.py)
- [src/customer_service/concurrency/limiters.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/limiters.py)
- [src/customer_service/security/idempotency.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/security/idempotency.py)
- [src/customer_service/concurrency/worker.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/worker.py)

## 主要 key

当前文档和代码里常见的 key 语义可以这样理解：

| Key | 作用 |
| --- | --- |
| `cs:queue:{priority}` | 主队列，存放待处理任务 |
| `cs:task:{task_id}` | 任务状态 |
| `cs:rate:{tenant_id}` | 租户级限流计数 |
| `cs:semaphore:global` | 全局并发令牌 |
| `cs:semaphore:llm` | LLM 并发令牌 |
| `cs:idempotency:{tenant_id}:{request_hash}` | 幂等控制 |
| `cs:result:{task_id}` | 任务结果 |
| `cs:queue:processing` | 正在处理中的任务 |
| `cs:queue:dead` | 超过重试次数后的死信任务 |

注意：

- 这些 key 的前缀语义比具体格式更重要
- 真正落地时还要看当前版本是内存实现、FakeRedis 还是 Redis 实现

## 任务状态机

当前阶段文档中出现过的任务状态，应该合起来理解成一个状态机，而不是彼此孤立的字符串。

常见状态包括：

- `queued`
- `running`
- `succeeded`
- `failed`
- `timeout`
- `cancelled`
- `rejected`

如果把它们放到一条主路径里，可以这样理解：

```text
created -> queued -> running -> succeeded
                      -> failed -> retry -> queued
                      -> timeout
                      -> cancelled
queued -> rejected
```

## 各状态含义

### `queued`

任务已经被系统受理，正在等待 worker 处理。

### `running`

worker 已经拿到任务，正在执行中。

### `succeeded`

任务成功完成，结果已经写回 Redis 或存储层。

### `failed`

任务执行失败，但可能还会继续重试。

### `timeout`

任务执行时间过长，被系统判定为超时。

### `cancelled`

任务在执行前或执行中被取消。

### `rejected`

任务连队列都没有进入，通常是因为队列满、限流、系统降级或 Redis 不可用。

## 幂等为什么要单独放 key

幂等的目标是：同一个 tenant 的同一请求，不要重复创建多个任务。

如果没有幂等，用户重试一次就可能创建一个新任务，造成：

- 重复扣费
- 重复发起 LLM 请求
- 重复占用并发令牌
- 结果混乱

所以幂等 key 的职责是“先判断是不是已经处理过同类请求”。

相关代码在：

- [src/customer_service/security/idempotency.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/security/idempotency.py)

## 为什么要有 processing queue

只用一个主队列不够，因为 worker 从主队列取出任务后，任务的状态还没有完成。

如果 worker 在处理中崩溃，而任务已经从主队列被弹出，就会出现任务丢失风险。

因此需要：

- 主队列：等待处理
- processing queue：正在处理
- dead letter queue：多次失败后转入死信

这就是可靠消费的基本结构。

## retry 是如何帮助状态机的

retry 的作用不是“无限重试”，而是让短暂失败有恢复机会。

典型思路是：

1. worker 获取任务
2. 执行失败
3. 判断重试次数
4. 没超过阈值则放回队列
5. 超过阈值则进入 dead letter queue

这能把“偶发失败”与“持续失败”区分开。

## 限流和并发令牌

Redis 还用来保存两个层面的控制信息：

- 全局并发令牌
- 租户级并发令牌

这样可以避免某一个租户把整个系统吃满。

这部分相关代码在：

- [src/customer_service/concurrency/limiters.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/limiters.py)

## 调试命令

```powershell
python -m pytest -q tests/test_redis_backed_concurrency.py
python -m pytest -q -m integration
.\scripts\dev\check_redis.ps1
```

如果你要手工看 Redis key，可以先用：

```powershell
redis-cli ping
redis-cli keys "cs:*"
```

## 常见错误

## 1. 任务状态写了，但结果没写

通常说明 worker 的执行链路有中断，或者写结果和写状态不是同一个完整流程。

## 2. 队列长度不对

通常说明：

- 主队列和 processing queue 没区分开
- 任务出队后没有被确认
- 或测试环境 key 没清理干净

## 3. 幂等失效

通常说明：

- request hash 规则不稳定
- tenant 没有包含在幂等 key 里
- 或 Redis key 没有正确设置 TTL

## 4. worker 一直消费不到任务

通常说明：

- 主队列 key 配错
- worker 订阅的队列名和 API 写入的队列名不一致
- Redis 本身不可用

## 本文档和前后阶段的关系

建议把这篇文档和下面几篇一起读：

1. [phase-22-request-lifecycle.md](D:/coding/codex-project/Agents/CustomerService/doc/documents/learning-notes/phase-22-request-lifecycle.md)
2. [phase-21-worker-reliable-consumption.md](D:/coding/codex-project/Agents/CustomerService/doc/documents/learning-notes/phase-21-worker-reliable-consumption.md)
3. [phase-18-idempotency-key-hash.md](D:/coding/codex-project/Agents/CustomerService/doc/documents/learning-notes/phase-18-idempotency-key-hash.md)
4. [phase-19-redis-atomicity.md](D:/coding/codex-project/Agents/CustomerService/doc/documents/learning-notes/phase-19-redis-atomicity.md)

## 验收结果

本篇文档已完成，可与请求生命周期和测试地图一起作为 Redis 主线的学习入口。
