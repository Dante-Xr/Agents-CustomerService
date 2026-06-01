# 阶段 16：API 认证基线详解（v0.2.2 M2）

## 背景

v0.1.0 到 v0.2.1 期间，CustomerService 的公开 API（`/v1/chat`、`/v1/tasks/*`、`/v1/metrics/*`）
没有统一的认证机制。任何能访问服务的请求都可以直接调用这些接口，
这在生产环境中是不可接受的。

v0.2.2 的目标之一是为所有公开 API 建立统一的认证基线。

## 核心概念

### FastAPI Dependency 注入

FastAPI 的 `Depends()` 是最核心的依赖注入机制：

```python
from fastapi import Depends

async def get_current_user(token: str = Header(...)):
    # 验证 token 并返回用户信息
    return {"username": "alice"}

@app.get("/me")
async def me(user = Depends(get_current_user)):
    # user 会自动被注入
    return user
```

在 CustomerService 中，我们使用同样的模式：

```python
async def require_auth(request: Request, authorization: str | None = Header(...)):
    # 验证请求并返回 SecurityContext
    ...

router = APIRouter(dependencies=[Depends(require_auth)])
```

### Bearer Token 认证

Bearer Token 是最简单的 HTTP 认证方式：

```
Authorization: Bearer <token>
```

服务端只需比较请求头中的 token 与配置的 token 是否一致。
使用 `hmac.compare_digest()` 进行常量时间比较，防止时序攻击。

### HMAC 签名认证

HMAC（Hash-based Message Authentication Code）是一种带密钥的哈希算法：

1. 客户端将请求体和时间戳拼接后用密钥计算 HMAC。
2. 服务端用相同密钥计算 HMAC，比较两者是否一致。
3. 时间戳可用于防重放攻击。

## 架构决策

### 为什么用 app.state 而非全局变量？

```python
# 不推荐：全局变量
SERVICE_TOKEN = "hardcoded"

# 推荐：app.state
app.state.service_token = config.service_token
```

原因：
- app.state 与 FastAPI 应用生命周期绑定。
- 测试时可以创建不同的 app 实例，各自拥有独立的 state。
- 避免模块导入时的副作用。

### 为什么认证失败不泄露细节？

```
# 错误做法（泄露信息）
raise HTTPException(401, detail="token is wrong, expected X but got Y")

# 正确做法（统一返回）
raise HTTPException(401, detail="Unauthorized")
```

攻击者可能通过不同的错误消息推断系统行为，统一返回 401 是最安全的做法。

## 相关文件

- `src/customer_service/security/context.py` — SecurityContext + require_auth 实现
- `src/customer_service/security/auth.py` — Bearer Token / HMAC 底层校验
- `src/customer_service/api/chat.py` — 接入认证的 Chat API
- `src/customer_service/api/tasks.py` — 接入认证的 Tasks API
- `src/customer_service/api/metrics.py` — 接入认证的 Metrics API
- `src/customer_service/main.py` — app.state 配置注入

## 测试验证

```powershell
# 测试未认证请求返回 401
curl -X POST http://localhost:8001/v1/chat -H "Content-Type: application/json" -d '{"message":"hello"}'

# 测试携带有效 token
curl -X POST http://localhost:8001/v1/chat \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer local-dev-token" \
  -d '{"tenant_id":"t1","message":"hello","context":{},"locale":"zh-CN"}'
```
