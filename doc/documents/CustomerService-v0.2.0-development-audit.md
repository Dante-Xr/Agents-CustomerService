# CustomerService v0.2.0 开发审计报告

版本：v0.2.0
审计日期：2026-05-31
项目根目录：`D:\coding\codex-project\Agents\CustomerService`

## 结论

当前 v0.2.0 的核心功能开发已完成：高并发基础结构、Redis-backed queue/store/limiter、主应用装配、worker 长循环入口和降级策略生产路径均已落地并有自动化测试覆盖。

剩余不是代码功能缺口，而是运行环境验收缺口：Docker daemon build/run、真实 Redis server 集成测试实机执行、Docker Compose 级联动测试尚未执行。真实 Redis integration 测试框架已补齐，当前环境缺少 `redis` Python 包且 Redis server 未运行，所以该测试在普通回归中会 skip。

## 已完成能力

- RedisTaskStore：任务状态和结果写入 Redis key，并保持 tenant 隔离。
- RedisTaskQueue：使用 Redis list 保存队列，支持入队、出队、回队、幂等和容量拒绝。
- RedisConcurrencyLimiter：使用 Redis token key 表达全局/租户 LLM 并发占用。
- create_app：redis_queue 模式下创建并共享 Redis queue/store/limiter，挂载 chat/tasks/metrics。
- worker：build_worker 装配 Redis-backed worker，run_worker_loop 持续消费并在 idle 时 sleep。
- degradation：Redis 不可用时规则直答可用，LLM_REQUIRED 返回 fallback，不退回同步 LLM。

## 未执行验收

| 项目 | 当前状态 | 后续动作 |
| --- | --- | --- |
| Docker build/run | 未执行 | Docker daemon 可用后运行 docker build 和 docker compose smoke test |
| 真实 Redis 集成测试 | 测试框架已完成，实机执行未完成 | 安装项目依赖并启动 Redis 后运行 `python -m pytest -q -m integration` |
| Compose 联动 | 未执行 | 验证 redis/api/worker 三服务共同启动和任务流转 |

## 最新验证命令

```text
python -m pytest -q tests/test_app_factory.py tests/test_worker_entry.py tests/test_redis_backed_concurrency.py
结果：通过

python -m ruff check src/customer_service/api/chat.py src/customer_service/main.py src/customer_service/worker.py src/customer_service/concurrency tests/test_app_factory.py tests/test_worker_entry.py tests/test_redis_backed_concurrency.py
结果：通过
```

## v0.2.1 非 Docker 本机启动审计补充

本轮补齐了非 Docker 本机启动方案，结论如下：

- Docker 是可选部署方式，不再作为本机学习和开发的硬性前置条件。
- 本机开发推荐使用 Python + 本机 Redis：API 入口为 `python -m uvicorn src.customer_service.main:app --host 127.0.0.1 --port 8001 --reload`，worker 入口为 `python -m src.customer_service.worker`。
- 已新增 `scripts/dev/check_redis.ps1`、`scripts/dev/start_api.ps1`、`scripts/dev/start_worker.ps1`、`scripts/dev/start_local_dev.ps1`、`scripts/dev/smoke_chat.ps1`。
- 已新增 `doc/documents/CustomerService-v0.2.1-local-dev-without-docker.md`，用于解释启动顺序、常见错误和 Docker 边界。
- 真实 Redis 集成测试仍需要 Redis server 可用；Docker Compose 联动测试只在 Docker daemon 可用时执行。

因此，当前剩余 Docker daemon 验收调整为“可选部署验收”，不再阻塞后续本机功能开发。

## v0.2.1 真实 Redis 集成测试审计补充

已新增真实 Redis 集成测试框架：

- `tests/test_real_redis_integration.py` 使用 `integration` marker。
- 默认读取 `CUSTOMER_SERVICE_REDIS_URL`，未设置时使用 `redis://127.0.0.1:6379/0`。
- Redis server 不可用时跳过，不影响普通单元测试。
- Redis server 可用时验证 queue、store、limiter 在真实 Redis 上的关键往返行为。

当前口径：真实 Redis 集成测试“代码已完成，环境可用时可执行”。Docker Compose 联动仍属于 Docker daemon 可用后的可选部署验收。
