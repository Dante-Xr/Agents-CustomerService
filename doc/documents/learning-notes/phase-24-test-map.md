# 阶段 24 学习记录：测试地图

- 版本：v0.2.2
- 开发日期：2026-06-02
- 关联任务：文档整改 - 测试地图桥接文档

## 本文档要解决什么问题

项目的测试文件已经不少，但如果不知道“每个测试在保护什么”，就很容易只把 `pytest` 当成一个总开关。

这篇文档的作用是把测试地图补出来，帮助你理解：

- 哪些测试在保护配置
- 哪些测试在保护 API
- 哪些测试在保护 worker
- 哪些测试在保护 Redis
- 哪些测试依赖外部环境

## 本次完成内容

- 把测试按照单元、接口、集成、验收四层拆开。
- 明确哪些测试保护 API，哪些保护 worker，哪些依赖外部 Redis。
- 说明了“环境不满足时可以 skip，但不能假装通过”的原则。

## 涉及文件

- [tests/](D:/coding/codex-project/Agents/CustomerService/tests)
- [src/customer_service/api/chat.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/api/chat.py)
- [src/customer_service/api/tasks.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/api/tasks.py)
- [src/customer_service/api/metrics.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/api/metrics.py)
- [src/customer_service/concurrency/worker.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/worker.py)

## 测试层级

现在项目里的测试大致可以分成四层：

1. 单元测试
2. 接口测试
3. 集成测试
4. 验收或回归测试

不要把它们混成一类。每一类测试关注的问题不同。

## 1. 单元测试

单元测试关注单个模块或单个函数。

典型保护对象：

- 配置读取
- 规则引擎
- 模板渲染
- 安全字段策略
- 幂等键生成
- 队列状态转换

这类测试通常不需要真的启动 FastAPI，也不需要真的连 Redis。

## 2. 接口测试

接口测试主要验证 HTTP API 的行为。

相关入口通常是：

- [src/customer_service/api/chat.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/api/chat.py)
- [src/customer_service/api/tasks.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/api/tasks.py)
- [src/customer_service/api/metrics.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/api/metrics.py)

接口测试通常要验证：

- 请求参数校验
- 响应结构
- 认证依赖
- tenant 校验
- queued / fallback / rule 的返回差异

## 3. 集成测试

集成测试关注多个模块协同工作时的结果。

例如：

- API + queue + task store
- API + Redis
- worker + Redis + task store
- auth + tenant + request body

集成测试比单元测试更接近真实运行，但仍然要可重复、可清理。

## 4. 验收测试

验收测试关注“系统是否达到当前阶段的目标”。

例如：

- `pytest -q` 是否能整体通过
- `ruff check` 是否通过
- `uvicorn` 是否能启动
- `/ready` 是否能正确反映 Redis 状态
- worker 是否能持续消费

这类测试通常更接近发布前的检查清单。

## 当前项目里的典型测试关注点

### 配置相关

看配置系统是否能正确读取：

- `config.yaml`
- `.env`
- 默认值

### Chat API 相关

看：

- 规则命中是否直接返回
- 需要慢处理时是否进入队列
- 认证失败时是否拒绝
- tenant 不一致时是否拒绝

### Worker 相关

看：

- 任务能否从队列被取出
- 处理后是否正确写回状态
- 失败后是否重试
- 超过重试是否进入死信队列

### Redis 相关

看：

- 真实 Redis 可用时 key 是否正确
- TTL 是否合理
- 幂等键是否有效
- 原子入队是否生效

## 哪些测试依赖外部环境

不是所有测试都应该默认要求 Redis 或 Docker。

通常依赖外部环境的是：

- `integration` 标记测试
- 真实 Redis 集成测试
- Docker Compose 联动测试

这类测试的一个原则是：**环境不满足时可以 skip，但不能假装通过。**

## 调试命令

```powershell
python -m pytest -q
python -m pytest -q -m integration
python -m pytest -q tests/test_chat_api.py
python -m pytest -q tests/test_worker_entry.py
python -m pytest -q tests/test_redis_backed_concurrency.py
python -m ruff check src tests
```

如果要看某个测试为什么失败，建议按这个顺序排查：

1. 先看错误发生在单元层还是集成层
2. 再看是配置问题还是代码问题
3. 最后看是不是外部环境没满足

## 常见错误

## 1. 把集成测试当单元测试跑

如果测试依赖 Redis，却在 Redis 没起时硬跑，就只会得到一堆不必要的失败。

## 2. 只看测试数量，不看覆盖对象

测试数量多不代表测试质量高。你要知道每个测试到底保护什么。

## 3. 环境变量没准备好

很多本机测试失败不是代码坏了，而是：

- `CUSTOMER_SERVICE_REDIS_URL` 没配
- `.env` 没复制
- `config.yaml` 还在示例状态

## 4. 只测 happy path

客服系统特别需要测失败路径：

- 认证失败
- tenant 不一致
- 队列满
- Redis 不可用
- worker 未运行

## 本文档和前后阶段的关系

建议这样串起来读：

1. [phase-22-request-lifecycle.md](D:/coding/codex-project/Agents/CustomerService/doc/documents/learning-notes/phase-22-request-lifecycle.md)
2. [phase-23-redis-key-and-state-machine.md](D:/coding/codex-project/Agents/CustomerService/doc/documents/learning-notes/phase-23-redis-key-and-state-machine.md)
3. [phase-21-worker-reliable-consumption.md](D:/coding/codex-project/Agents/CustomerService/doc/documents/learning-notes/phase-21-worker-reliable-consumption.md)
4. [phase-20-health-checks.md](D:/coding/codex-project/Agents/CustomerService/doc/documents/learning-notes/phase-20-health-checks.md)

## 验收结果

本篇文档已完成，可用来判断项目测试应如何分层阅读和执行。
