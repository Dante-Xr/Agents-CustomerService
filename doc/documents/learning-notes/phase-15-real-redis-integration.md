# 阶段 15 学习记录：真实 Redis 集成测试

- 版本：v0.2.0
- 开发日期：2026-05-29
- 关联任务：阶段 15 - 真实 Redis 集成测试

## 本阶段目标

补上“真实 Redis server 可用时”的集成测试路径，避免所有 Redis 逻辑都只停留在 FakeRedis 或内存模拟。

## 本次完成内容

- 为真实 Redis 集成测试补充测试入口。
- 引入 `integration` marker。
- 支持 Redis 可用时运行更接近真实环境的验证。
- 支持 Redis 不可用时安全跳过。

## 涉及文件

- [tests/test_real_redis_integration.py](D:/coding/codex-project/Agents/CustomerService/tests/test_real_redis_integration.py)
- [src/customer_service/concurrency/redis_client.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/redis_client.py)
- [tests/](D:/coding/codex-project/Agents/CustomerService/tests)

## Python / Redis 知识点

### 1. `pytest.importorskip("redis")`

环境里没有安装 `redis` 包时，测试应该跳过，而不是硬失败。

### 2. fixture 的 `yield`

真实 Redis 集成测试通常需要创建临时 key、跑测试、最后清理 key。

### 3. UUID 命名空间

用 `uuid.uuid4().hex` 生成测试 namespace，可以避免不同测试之间 key 冲突。

## Redis 调试知识点

真实 Redis 集成测试通常覆盖：

- 队列 key
- 任务状态 key
- 结果 key
- 租户级并发令牌 key

这些 key 让我们更接近真实运行时的状态模型。

## 调试命令

```powershell
$env:CUSTOMER_SERVICE_REDIS_URL="redis://127.0.0.1:6379/0"
python -m pytest -q -m integration
python -m pytest -q tests/test_real_redis_integration.py
.\scripts\dev\check_redis.ps1
```

## 常见错误

### 1. Redis server 未启动

测试会 skip 或连接失败，这通常是环境问题。

### 2. Redis URL 指向错误

检查 `CUSTOMER_SERVICE_REDIS_URL`、端口、host 和数据库编号。

### 3. 测试 key 残留

如果没有做好 namespace 清理，下次测试可能会误读旧数据。

### 4. `redis` Python 包未安装

先运行 `pip install -e .[dev]`。

## 排查思路

先确认 Redis 服务、Python 包和 URL 配置都正常，再看测试 namespace 有没有清理干净。

## 验收结果

本阶段完成了真实 Redis 集成测试路径，为本机开发和并发排查提供了更接近真实运行的验证手段。
