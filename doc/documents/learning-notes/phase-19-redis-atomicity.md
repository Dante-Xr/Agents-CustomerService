# 阶段 19 学习记录：Redis 队列原子性

- 版本：v0.2.2
- 开发日期：2026-06-02
- 关联任务：v0.2.2 M5 - Redis 原子入队

## 本阶段目标

把 Redis 入队从非原子读写改成原子脚本，避免高并发下的队列超限和幂等竞态。

这一阶段解决的是“多实例同时入队时怎么不把队列打穿”。

## 本次完成内容

- 使用 Redis Lua 脚本实现原子入队。
- 将幂等检查、队列长度检查和写入动作合成一个原子过程。
- 为测试环境保留非原子降级路径。

## 涉及文件

- [src/customer_service/concurrency/queue.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/queue.py)
- [src/customer_service/concurrency/limiters.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/limiters.py)

## Python / Redis 知识点

### 1. 先读后写会有竞态

非原子模式的问题是：

1. 读幂等键。
2. 读队列长度。
3. 判断是否允许入队。
4. 写任务。

这些步骤之间可能被别的请求插队。

### 2. Lua 脚本原子执行

Redis 执行 Lua 脚本时，整个脚本是原子操作。

这样可以把“读 + 判断 + 写”放在同一个不可打断的动作里。

### 3. `register_script`

`register_script()` 会把脚本注册到 Redis，后续只传 SHA，减少网络开销。

## 设计知识点

### 1. 为什么需要 Lua 而不是简单 MULTI/EXEC

入队流程需要先读再做条件判断，Lua 更适合这种带分支逻辑的原子操作。

### 2. 降级策略

如果测试客户端不支持 `register_script()`，可以退化为非原子实现，但生产环境要使用支持 Lua 的 Redis。

## 调试命令

```powershell
python -m pytest tests/test_redis_backed_concurrency.py -k "concurrent"
```

## 常见错误

### 1. 队列上限被突破

通常说明入队路径仍然不是原子操作，或者有多个 API 实例同时执行了非原子逻辑。

### 2. fakeredis 和真实 Redis 行为不一致

测试环境可能没有完整支持 `register_script()`，这时要明确记录降级边界。

## 排查思路

先确认脚本是否真的被注册并执行，再看是否有非原子路径回退，最后才看队列上限本身是否设置得太低。

## 验收结果

本阶段让 Redis 入队具备原子性，降低了高并发下的竞态风险。
