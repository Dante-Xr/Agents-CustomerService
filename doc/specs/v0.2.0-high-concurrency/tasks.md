# CustomerService v0.2.0 高并发任务计划与完成状态

> 状态口径：当前已完成高并发基础结构、Redis-backed queue/store/limiter、主应用装配、worker 长循环、降级策略生产路径接入、非 Docker 本机启动方案和真实 Redis integration 测试框架。尚未完成的是 Docker daemon 实机 build/run、Docker Compose 联动验收，以及 Redis server 可用环境下的 integration 实机执行。

## 已完成

- [x] 阶段 14：Dockerfile 与 README 入口统一为 `src.customer_service.main:app`。
- [x] 阶段 15：并发配置模型，包含 Redis URL、队列容量、LLM 并发和 TTL。
- [x] 阶段 16：RedisClient 健康检查封装，连接异常不会导致服务崩溃。
- [x] 阶段 17：任务模型、任务状态机、InMemoryTaskStore 和 RedisTaskStore。
- [x] 阶段 18：InMemoryTaskQueue 和 RedisTaskQueue，支持容量、租户容量、幂等和背压拒绝。
- [x] 阶段 19：Chat API 支持 async 路由；redis_queue 模式可返回 queued/task_id。
- [x] 阶段 20：TaskWorker.run_once 支持成功、timeout、failed、敏感错误屏蔽和 Redis-backed 组件。
- [x] 阶段 21：InMemoryConcurrencyLimiter 和 RedisConcurrencyLimiter 支持全局/租户 LLM 令牌。
- [x] 阶段 22：任务查询、任务取消、并发指标 router 已实现，并可由主应用挂载。
- [x] 阶段 23：DegradationPolicy 已接入 redis_queue 模式下 Redis 不可用的 Chat API 生产路径。
- [x] 阶段 24：docker-compose.example.yml 已包含 redis、api、worker 三类服务。
- [x] 阶段 25：本地并发与队列验收测试、local_queue_simulation.py 已完成。
- [x] 阶段 26：v0.2.0 学习镜像和阶段学习文档已同步。
- [x] Redis-backed TaskStore 已实现并覆盖 tenant 隔离、TTL 写入和结果读取测试。
- [x] Redis-backed Queue 已实现并覆盖入队、出队、幂等和容量拒绝测试。
- [x] Redis-backed Limiter 已实现并覆盖全局/租户令牌测试。
- [x] 主应用 create_app 已按 redis_queue 配置挂载 chat/tasks/metrics。
- [x] worker 入口已实现 build_worker 和 run_worker_loop。

## 未完成或未执行

- [ ] Docker daemon build/run：当前只完成静态检查，未完成容器实机验收。
- [ ] 真实 Redis 集成测试实机执行：integration 测试框架已完成；当前环境未安装 `redis` Python 包且 Redis server 未运行，尚未完成真实 server 执行。
- [ ] Docker Compose 集成测试：尚未在真实 Docker daemon 下验证 redis/api/worker 联动。

## 下一阶段建议

下一阶段建议做 v0.2.1 集成验收：启动真实 Redis 或 Docker Compose，增加带 marker 的 Redis integration tests，并在 Docker daemon 可用时执行 build/run smoke test。

## v0.2.1 非 Docker 本机启动补充

- [x] 已补齐 `scripts/dev/check_redis.ps1`，用于检查 `redis-cli` 和本机 Redis `ping`。
- [x] 已补齐 `scripts/dev/start_api.ps1`，本机 API 入口统一为 `src.customer_service.main:app`。
- [x] 已补齐 `scripts/dev/start_worker.ps1`，本机 worker 入口统一为 `python -m src.customer_service.worker`。
- [x] 已补齐 `scripts/dev/start_local_dev.ps1`，Redis 可用后分别启动 API 和 worker。
- [x] 已补齐 `scripts/dev/smoke_chat.ps1`，覆盖 `/health`、`/v1/chat` 和 `/v1/metrics/concurrency`。
- [x] 已新增 [CustomerService-v0.2.1-local-dev-without-docker.md](../../documents/CustomerService-v0.2.1-local-dev-without-docker.md)。

结论：Docker 不再是本机开发必需项。非 Docker 本机启动方案完成后，剩余 Docker daemon 验收属于可选部署验收；真实 Redis 集成测试仍需要 Redis server 可用；Docker Compose 联动测试只在 Docker daemon 可用时执行。

## v0.2.1 真实 Redis 集成测试补充

- [x] 已新增 `tests/test_real_redis_integration.py`。
- [x] 已在 `pyproject.toml` 中登记 `integration` pytest marker。
- [x] 集成测试使用 `CUSTOMER_SERVICE_REDIS_URL`，默认连接 `redis://127.0.0.1:6379/0`。
- [x] Redis server 不可用时自动 skip，不阻塞本机普通测试。
- [x] Redis server 可用时覆盖 RedisTaskQueue、RedisTaskStore、RedisConcurrencyLimiter 的真实往返行为。
- [x] 已新增学习记录 [phase-15-real-redis-integration.md](../../documents/learning-notes/phase-15-real-redis-integration.md)。

结论：真实 Redis 集成测试框架已完成。当前环境 Redis server 未运行时测试会跳过；启动 Redis 后可运行 `python -m pytest -q -m integration` 执行真实验收。
