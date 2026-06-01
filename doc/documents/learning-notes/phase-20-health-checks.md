# 阶段 20：实时健康检查 /live 与 /ready（v0.2.2 M6）

## 背景

v0.2.1 只有一个 `/health` 端点，它将进程状态和依赖状态混在一起：

```python
@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "redis_status": redis_health.status.value,  # 可能是启动时快照
    }
```

问题：
- Docker/K8s 需要区分"进程还活着"和"服务可以接收请求"。
- Redis 的 `redis_status` 可能是启动时的快照，无法反映运行中断连。

## 核心概念

### Liveness vs Readiness

| 检查 | 端点 | 含义 | 失败动作 |
|------|------|------|---------|
| **Liveness** | `/live` | 进程还活着吗？ | 重启容器 |
| **Readiness** | `/ready` | 能接收请求吗？ | 从负载均衡中移除 |

```
例如：
- /live → 200  → 容器继续运行
- /ready → 503 → 负载均衡停止向此实例转发请求（但容器不重启）
```

### 为什么 /ready 返回 503 而非 200 + false？

HTTP 状态码是负载均衡器和容器编排系统判断服务健康的直接信号：

```python
# K8s readiness probe 配置
readinessProbe:
  httpGet:
    path: /ready
    port: 8001
  # 返回 2xx/3xx 视为健康，其他视为不健康
```

如果返回 200 但在 JSON 中标记 `"ready": false`，K8s 会认为服务健康，
不会将其从 Service 端点中移除，达不到目的。

### /health 的兼容性

保留 `/health` 作为向后兼容入口，但它现在是 `/live` + `/ready` 的组合：

```python
@app.get("/health")
def health_check():
    return {
        "status": "ok",           # 进程存活
        "redis_status": "...",    # 依赖状态
    }
```

## 相关文件

- `src/customer_service/main.py` — /live、/ready、/health 端点定义
- `src/customer_service/concurrency/redis_client.py` — RedisHealthStatus

## 测试验证

```powershell
# /live - 不依赖 Redis，始终返回 200
curl http://localhost:8001/live

# /ready - 实时检查 Redis
curl http://localhost:8001/ready
# 当 Redis 不可用时返回 503
```
