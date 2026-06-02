# 阶段 20 学习记录：实时健康检查

- 版本：v0.2.2
- 开发日期：2026-06-02
- 关联任务：v0.2.2 M6 - `/live` 与 `/ready`

## 本阶段目标

把健康检查拆成 live 和 ready 两类，让编排系统能准确判断“进程是否活着”和“依赖是否可用”。

这一阶段解决的是“服务明明在跑，为什么不能接流量”。

## 本次完成内容

- 新增 `/live`。
- 新增 `/ready`。
- 保留 `/health` 作为兼容入口。
- 在 `/ready` 中实时检查 Redis 状态。

## 涉及文件

- [src/customer_service/main.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/main.py)
- [src/customer_service/concurrency/redis_client.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/redis_client.py)

## Python / FastAPI 知识点

### 1. Liveness 和 Readiness

- `/live`：进程还活着吗？
- `/ready`：现在能接请求吗？

这两个问题不是一回事。

### 2. `503` 的意义

`/ready` 在依赖不可用时应该返回 503，而不是 `200 + false`，因为编排系统依赖 HTTP 状态码做判断。

### 3. `/health` 的兼容性

保留 `/health` 作为兼容入口，但它不应替代 `/ready`。

## 调试命令

```powershell
curl http://localhost:8001/live
curl http://localhost:8001/ready
```

## 常见错误

### 1. Redis 断了但服务还被认为健康

说明 readiness 检查没有实时查询依赖状态。

### 2. `/ready` 返回 200 但实际上不可用

说明应该让状态码承担“可用/不可用”的判断，而不是只靠 JSON 字段。

## 排查思路

先确认是进程本身挂了，还是 Redis 等依赖失效，再看是不是健康检查端点设计错了。

## 验收结果

本阶段完成了 live/readiness 分离，让外部编排系统可以更准确地管理实例流量。
