# CustomerService v0.2.0 高并发检查清单

> 检查日期：2026-05-31
> 当前结论：核心功能已完成；非 Docker 本机启动方案和真实 Redis integration 测试框架已完成；剩余为 Docker daemon、Docker Compose 联动和真实 Redis server 实机执行验收。

## 已通过

- [x] Dockerfile 入口统一为 `src.customer_service.main:app`。
- [x] README 启动命令统一为 `python -m uvicorn src.customer_service.main:app`。
- [x] config.yaml.example 包含 redis 和 concurrency 配置。
- [x] .env.example 包含 CUSTOMER_SERVICE_REDIS_URL。
- [x] RedisClient 健康检查可用。
- [x] RedisTaskStore 已实现。
- [x] RedisTaskQueue 已实现。
- [x] RedisConcurrencyLimiter 已实现。
- [x] 主应用已挂载 chat/tasks/metrics。
- [x] 主应用已按 redis_queue 注入 queue/store/limiter。
- [x] worker 入口已实现持续循环函数和 Redis-backed 装配。
- [x] DegradationPolicy 已接入 Redis 不可用的 Chat API 路径。
- [x] 任务状态覆盖 queued、running、succeeded、failed、timeout、cancelled、rejected。
- [x] 队列支持幂等入队、队列满拒绝和 retry_after_seconds。
- [x] limiter 支持全局/租户 LLM 并发和 TTL。
- [x] TaskWorker 支持成功、失败、超时和令牌不足回队列。
- [x] Compose 包含 Redis、API、worker，API 和 worker 使用同一 Redis URL。
- [x] 学习镜像和阶段学习文档已更新。

## 未执行

- [ ] Docker daemon 可用时 build/run 验收尚未完成。
- [ ] 真实 Redis server 集成测试框架已完成，但真实 server 实机执行尚未完成。
- [ ] Docker Compose redis/api/worker 联动测试尚未执行。

## v0.2.1 非 Docker 本机启动检查

- [x] 本机 Redis 检查脚本已补齐：`scripts/dev/check_redis.ps1`。
- [x] 本机 API 启动脚本已补齐：`scripts/dev/start_api.ps1`。
- [x] 本机 worker 启动脚本已补齐：`scripts/dev/start_worker.ps1`。
- [x] 本机 API + worker 启动脚本已补齐：`scripts/dev/start_local_dev.ps1`。
- [x] 本机冒烟测试脚本已补齐：`scripts/dev/smoke_chat.ps1`。
- [x] README 已说明“非 Docker 本机启动”优先用于学习和开发。
- [x] 新增文档已明确 Docker 是可选部署方式，不是本机开发必需条件。

剩余检查口径：真实 Redis 集成测试仍需要 Redis server 可用；Docker daemon build/run 与 Docker Compose 联动测试仅在 Docker daemon 可用时执行，不再阻塞本机开发。

## v0.2.1 真实 Redis 集成测试检查

- [x] 已增加真实 Redis 集成测试文件。
- [x] 已登记 `integration` pytest marker。
- [x] Redis 不可用时测试自动 skip。
- [x] Redis 可用时测试真实队列入队、幂等复用、出队、任务结果保存、tenant 隔离和 LLM 并发令牌释放。
- [x] 测试使用独立 namespace，并在结束后清理 Redis key。
- [x] 已补充阶段学习文档。
