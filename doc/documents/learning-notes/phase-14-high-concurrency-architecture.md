# 阶段 14 学习记录：高并发架构总览

- 版本：v0.2.0
- 开发日期：2026-05-29
- 关联任务：阶段 14 - 高并发任务负载安全结构

## 本阶段目标

重新定义系统的并发口径，并为后续实现搭出正确的架构边界。

这一阶段的目标是：

- 支持 100000+ 同时连接或排队中的会话。
- 不承诺 100000 个 LLM 任务同时执行。
- 把慢任务从 API 请求线程中剥离出去。
- 给 Redis 队列、worker、限流、背压和降级留出明确职责。

## 本次完成内容

- 明确 100000+ 并发的真实口径是“连接并发”和“排队会话并发”。
- 说明 API 层只负责快速判断、受理和拒绝。
- 说明 worker 层负责慢任务执行。
- 引入 Redis + queue + worker 的架构视角。
- 说明背压、限流、熔断和降级的区别。

## 涉及文件

- [src/customer_service/concurrency/queue.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/queue.py)
- [src/customer_service/concurrency/worker.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/worker.py)
- [src/customer_service/concurrency/limiters.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/limiters.py)
- [src/customer_service/concurrency/degradation.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/degradation.py)
- [src/customer_service/main.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/main.py)

## Python / FastAPI 知识点

### 1. `async` 不是魔法

`async def` 只对非阻塞 I/O 有效。如果在路由里直接调用同步慢函数，事件循环一样会被卡住。

### 2. API 层和 worker 层要分离

API 层只做：

- 认证
- 参数校验
- 规则直答
- 快速入队
- 快速拒绝

worker 层负责：

- 获取并发令牌
- 执行 Agent
- 调用 LLM
- 写回结果

## Redis / 并发知识点

Redis 在这里承担：

- 任务队列
- 任务状态存储
- 结果缓存
- 限流计数
- 并发令牌

典型 key 包括：

```text
cs:queue:{priority}
cs:task:{task_id}
cs:rate:{tenant_id}
cs:semaphore:global
cs:semaphore:llm
cs:result:{task_id}
```

## 调试命令

```powershell
python -m pytest -q
python -m ruff check src tests
python -m uvicorn src.customer_service.main:app --port 8001
.\scripts\dev\check_redis.ps1
python -m pytest -q -m integration
python scripts/local_queue_simulation.py --connections 15 --workers 25
```

调试时要区分 `RATE_LIMITED`、`QUEUE_FULL` 和 worker 未运行三类情况。`100000 RPS` 不是本阶段目标，本阶段讨论的是 100000+ 连接或排队会话能力，而不是 100000 个 LLM 请求同时执行。

## 常见错误

### 1. Redis 未启动

表现：

- 队列无法入队。
- `/ready` 可能返回不可用。
- 高并发路径进入降级。

### 2. 队列满

表现：

- 入队被拒绝。
- 返回 `rejected` 或 `fallback`。

### 3. worker 未运行

表现：

- 任务长期停留在 `queued`。

### 4. async 路由里仍然塞了同步慢调用

表现：

- 并发稍高时延迟迅速上升。
- API 响应被慢任务拖住。

## 排查思路

先确认是连接并发问题、队列问题，还是 worker 消费问题，再看是否把慢任务放错了层。

## 验收结果

本阶段完成了高并发架构总览，为后续 Redis 队列、worker、幂等和限流实现提供了正确的结构边界。
