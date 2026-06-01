# 阶段 15：真实 Redis 集成测试学习记录

## 本阶段目标

本阶段补齐真实 Redis server 可用时的集成测试。之前 Redis-backed 逻辑主要通过 FakeRedis 验证语义，本阶段新增 `integration` marker，让测试可以在本机 Redis、Docker Redis 或远程测试 Redis 可用时执行。

## Python 知识点

- `pytest.importorskip("redis")` 可以在依赖缺失时跳过测试，而不是让测试失败。
- fixture 可以用 `yield` 包裹资源生命周期，在 `finally` 中做清理。
- 使用 `uuid.uuid4().hex` 生成测试 namespace，可以避免不同测试运行之间的 Redis key 冲突。
- `dataclass(frozen=True)` 适合表达只读测试上下文，减少测试中误改状态。

## Redis 调试知识点

真实 Redis 集成测试覆盖三类 key：

- `cs:queue:{namespace}`：队列 list。
- `cs:task:{tenant_id}:{task_id}` 与 `cs:result:{tenant_id}:{task_id}`：任务和结果。
- `cs:semaphore:tenant:{tenant_id}:llm:{token_id}`：LLM 并发令牌。

测试结束时使用 `scan_iter(match=f"*{namespace}*")` 找到本次测试创建的 key 并删除。生产代码中不建议频繁使用全量扫描；这里仅用于测试清理。

## 调试命令

```powershell
$env:CUSTOMER_SERVICE_REDIS_URL="redis://127.0.0.1:6379/0"
python -m pytest -q -m integration
python -m pytest -q tests/test_real_redis_integration.py
```

如果 Redis 没启动，测试会显示 skipped。先运行：

```powershell
.\scripts\dev\check_redis.ps1
```

## 常见错误

- Redis server 未启动：测试被 skip，提示连接失败。
- Redis URL 指向错误库：检查 `CUSTOMER_SERVICE_REDIS_URL`。
- 测试 key 残留：可使用 `redis-cli keys "*integration-*"` 检查，再谨慎删除。
- limiter snapshot 不为 0：通常是测试前存在同 namespace 的残留 key；正常情况下 UUID namespace 会避免这个问题。

## 与 Docker 的关系

本阶段不要求 Docker。Redis 可以来自本机安装、Memurai、Docker Redis 或其他测试 Redis 实例。Docker Compose 仍属于可选部署验收。
