# 阶段 16 学习记录：API 认证基线

- 版本：v0.2.2
- 开发日期：2026-05-30
- 关联任务：v0.2.2 M2 - API 认证基线 / M3 - tenant 绑定

## 本阶段目标

为所有公开 API 建立统一的认证基线，避免 `/v1/chat`、`/v1/tasks/*`、`/v1/metrics/*` 在公开网络上裸奔。

这一阶段解决的是“谁可以调用 API”这个最基础的问题。

## 本次完成内容

- 为公开 API 接入统一认证 dependency。
- 支持 Bearer Token 认证。
- 支持 HMAC 签名认证。
- 将认证上下文注入到后续路由处理。
- 为后续 tenant 绑定打基础。

## 涉及文件

- [src/customer_service/security/context.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/security/context.py)
- [src/customer_service/security/auth.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/security/auth.py)
- [src/customer_service/api/chat.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/api/chat.py)
- [src/customer_service/api/tasks.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/api/tasks.py)
- [src/customer_service/api/metrics.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/api/metrics.py)
- [src/customer_service/main.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/main.py)

## Python 知识点

### 1. FastAPI Dependency 注入

`Depends()` 是 FastAPI 的核心依赖注入机制。

```python
async def require_auth(request: Request, authorization: str | None = Header(...)):
    ...

router = APIRouter(dependencies=[Depends(require_auth)])
```

这样可以把认证逻辑从业务路由里抽出来。

### 2. Bearer Token

Bearer Token 的格式通常是：

```text
Authorization: Bearer <token>
```

服务端只需比较请求头 token 和配置 token 是否一致。

### 3. HMAC 签名

HMAC 认证用请求体和时间戳计算签名，适合校验请求是否被篡改。

## 安全知识点

### 1. app.state 存储运行期配置

认证所需的 token 和 secret 绑定到 `app.state`，而不是全局变量。

这样做更适合测试，也避免导入时产生副作用。

### 2. 统一返回 401

认证失败时不暴露“token 为什么错了”的细节，统一返回 401 更安全。

## 调试命令

```powershell
curl -X POST http://localhost:8001/v1/chat -H "Content-Type: application/json" -d "{\"message\":\"hello\"}"
curl -X POST http://localhost:8001/v1/chat -H "Content-Type: application/json" -H "Authorization: Bearer local-dev-token" -d "{\"tenant_id\":\"t1\",\"message\":\"hello\",\"context\":{},\"locale\":\"zh-CN\"}"
```

## 常见错误

### 1. 请求一直 401

检查：

- `Authorization` 头是否存在。
- 是否使用 `Bearer ` 前缀。
- token 前后是否有空格。
- `.env` 中 token 是否和宿主站一致。

### 2. HMAC 一直失败

检查：

- secret 是否一致。
- body 是否是原始 bytes。
- timestamp 拼接格式是否一致。

## 排查思路

先确认是未认证、认证失败还是 tenant 不匹配。不要把所有 4xx 都当成“接口坏了”。

## 验收结果

本阶段完成了公开 API 的认证基线，为后续 tenant 绑定、多租户隔离和幂等控制提供了前提。
