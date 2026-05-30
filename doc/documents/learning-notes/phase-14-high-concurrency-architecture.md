# 阶段 14 学习记录：高并发任务负载安全架构

版本：v0.2.0
开发日期：2026-05-29
关联任务：阶段 14 - 高并发任务负载安全结构

## 本阶段学习目标

本阶段学习如何把同步的智能客服 API 设计成可承载高并发连接和大量排队任务的服务结构。重点不是让 100000 个 LLM 同时执行，而是让 100000+ 用户连接或会话进入可控的队列、限流和降级体系。

## Python async / await 基础

`async def` 定义异步函数，`await` 用于等待异步 I/O。FastAPI 支持 async 路由，但 async 路由内部不能直接调用长时间阻塞的同步函数，否则事件循环仍会被卡住。

错误示例：

```python
@router.post("/chat")
async def chat(request: ChatRequest):
    result = slow_sync_llm_call(request.message)
    return result
```

正确方向：

```python
@router.post("/chat")
async def chat(request: ChatRequest):
    task = await queue.enqueue(request)
    return {"task_id": task.id, "answer_mode": "queued"}
```

## FastAPI async 路由与同步阻塞风险

FastAPI 可以同时处理大量连接，但前提是请求处理过程主要是非阻塞 I/O。如果在请求线程里直接等待 LLM、宿主站接口或慢查询，高并发会迅速耗尽连接池、线程池或事件循环能力。v0.2.0 的设计是：API 层只做快速判断和入队，慢任务交给 worker。

## Redis 队列基础

Redis 可以用于保存任务队列、状态、限流计数和短期结果。v0.2.0 先使用 Redis 作为高并发安全结构的核心组件，后续再扩展到云原生消息队列或分布式调度。

```text
cs:queue:{priority}
cs:task:{task_id}
cs:rate:{tenant_id}
cs:semaphore:global
cs:semaphore:llm
cs:result:{task_id}
```

## worker 模式说明

worker 是独立进程，不直接接收用户 HTTP 请求。它从 Redis 队列中领取任务，获取并发令牌，然后执行 Agent、LLM、知识库检索等慢操作。

worker 的价值：API 服务不会被慢任务拖垮；LLM 并发可以被集中控制；失败、超时和取消可以写入任务状态；后续可以水平扩展多个 worker。

## 背压、限流、熔断、降级的区别

- 背压：系统压力过大时主动拒绝或延迟接收新任务，避免雪崩。
- 限流：限制某个租户或全局单位时间内的请求量。
- 熔断：外部依赖持续失败时短时间停止调用。
- 降级：放弃高成本能力，返回低成本或安全 fallback。

## 为什么 100000+ 并发不等于 100000 个 LLM 同时执行

LLM 调用成本高、延迟长、供应商也有限流。如果让 100000 个请求同时调用 LLM，会导致成本失控、超时、供应商拒绝、服务线程耗尽和用户体验下降。合理设计是：大量用户连接可以同时存在，但真正执行 LLM 的任务数量必须受令牌限制。

## 调试命令

```bash
python -m pytest -q
python -m ruff check src tests
python -m uvicorn src.customer_service.main:app --port 8001
redis-cli ping
docker compose -f docker-compose.example.yml up
```

## 常见错误

### Redis 未启动

表现：任务无法入队，健康检查显示 Redis unavailable。处理：启动 Redis，检查 `CUSTOMER_SERVICE_REDIS_URL` 是否正确。

### 队列满

表现：接口返回 rejected 或 429。处理：检查全局队列、租户队列、worker 数量和 LLM 并发配置。

### worker 未运行

表现：任务一直停留在 queued。处理：启动 `python -m src.customer_service.worker`，检查 worker 日志。

### Docker daemon 未运行

表现：`docker build` 报 `npipe:////./pipe/docker_engine`。处理：启动 Docker Desktop，确认 `docker version` 同时显示 Client 和 Server。

### async 代码中误用同步阻塞 client

表现：并发稍高时响应时间快速上升。处理：将同步 HTTP client 改为 async client，或把阻塞逻辑放入 worker。

## v0.3.0 学习方向

v0.3.0 可继续学习 API Gateway、K8s、HPA、Prometheus、Grafana、分布式日志、链路追踪和生产级压测。v0.2.0 的目标是先把单服务内部的负载安全结构搭好。

## ?? 14 ????

?????????????Dockerfile ????? `app.main:app` ???????? `src.customer_service.main:app`?README ??????????? `python -m uvicorn src.customer_service.main:app --port 8001`?

???? TDD???? `tests/test_docker_packaging.py` ???????????????????? Dockerfile ? README???????
## 阶段 26 实施记录：v0.2.0 高并发结构落地

本记录补充阶段 15 到阶段 25 的开发过程，目标是把 v0.2.0 文档中的高并发设计落实为可测试的 Python 代码结构。这里的重点不是把单机服务直接提升到生产 100000 RPS，而是先建立可排队、可限流、可降级、可观测、可替换 Redis 的安全结构。

### 阶段 15：并发配置模型
新增 RedisConfig 和 ConcurrencyConfig。学习重点是 Python dataclass 适合承载配置对象，CUSTOMER_SERVICE_REDIS_URL 通过环境变量注入，避免把 Redis 地址写死在代码里。

### 阶段 16：Redis 健康检查
新增 RedisClient.health()，把 available、unavailable、disabled 三类状态统一起来。连接失败不能直接向上抛出到底层 API，而应返回可控状态。

### 阶段 17：任务模型和任务状态存储
新增 ChatTask、TaskStatus、TaskResult 和 InMemoryTaskStore。状态机比散落的字符串更可靠，任务必须按 tenant 隔离查询。

### 阶段 18：队列服务和背压策略
新增 InMemoryTaskQueue，支持全局队列容量、租户队列容量、幂等入队和 FIFO 出队。背压是在系统压力达到阈值时主动拒绝或延迟接收。

### 阶段 19：Chat API async 入口
POST /v1/chat 改为 async 路由，并支持注入任务队列。规则命中时直接返回，LLM_REQUIRED 时进入队列并返回 queued、task_id 和 queue_position。

### 阶段 20：worker 消费入口
新增 TaskWorker.run_once() 和 python -m src.customer_service.worker 入口。worker 负责从队列领取任务、执行 LLM、写入 succeeded、timeout 或 failed。

### 阶段 21：租户级限流和全局并发令牌
新增 InMemoryConcurrencyLimiter，支持全局 LLM 并发、单租户 LLM 并发和 TTL 自动清理。100000+ 排队会话不等于 100000 个 LLM 同时运行。

### 阶段 22：任务查询、取消和指标接口
新增 GET /v1/tasks/{task_id}、POST /v1/tasks/{task_id}/cancel 和 GET /v1/metrics/concurrency。查询接口必须带 tenant 隔离。

### 阶段 23：Redis 不可用降级策略
新增 DegradationPolicy。Redis 不可用时，规则直答仍允许返回；需要 LLM 的慢任务返回 fallback/rejected。

### 阶段 24：Docker Compose 示例
docker-compose.example.yml 增加 Redis、API、worker 三类服务，API 和 worker 共用 CUSTOMER_SERVICE_REDIS_URL=redis://redis:6379/0。

### 阶段 25：并发和队列测试
新增 tests/test_concurrency_acceptance.py 和 scripts/load/local_queue_simulation.py。该脚本用于本地模拟大量入队、队列满拒绝和 worker 消费，不是生产 100000 RPS 压测。

## 阶段 15-25 调试命令

```bash
python -m pytest -q tests/test_config.py
python -m pytest -q tests/test_redis_client.py tests/test_task_store.py tests/test_queue_backpressure.py
python -m pytest -q tests/test_chat_api.py tests/test_worker.py
python -m pytest -q tests/test_limiters.py tests/test_task_api.py tests/test_degradation.py
python -m pytest -q tests/test_concurrency_acceptance.py
python scripts/load/local_queue_simulation.py --total-requests 1000 --queue-size 100 --worker-runs 20
python -m ruff check src tests scripts
docker compose -f docker-compose.example.yml up --build
```

## 阶段 15-25 常见错误

- Redis 未启动：RedisHealthStatus.UNAVAILABLE，需要检查 Redis 服务和 CUSTOMER_SERVICE_REDIS_URL。
- 队列满：入队返回 QueueStatus.REJECTED，需要检查全局队列和租户队列阈值。
- worker 未运行：任务长期停留在 queued，需要启动 python -m src.customer_service.worker 或后续 Redis worker。
- LLM 令牌耗尽：worker 返回 RATE_LIMITED，任务放回 queued，说明并发阈值正在保护系统。
- Docker daemon 未运行：只能通过静态测试检查 Dockerfile 和 Compose，不能声称 build/run 通过。
- async 路由里误用同步慢调用：请求延迟会被慢 LLM 放大，应把慢任务交给 worker。
