# 阶段 17：SecurityContext 与多租户认证边界（v0.2.2 M3）

## 背景

v0.2.0/v0.2.1 中，`tenant_id` 完全由请求体或 query 参数提供。
这意味着任何通过认证的客户端可以随意伪造 `tenant_id` 来访问其他租户的数据。

v0.2.2 M3 的目标是将 tenant 与认证身份绑定，消除跨租户访问风险。

## 核心概念

### SecurityContext 数据模型

```python
@dataclass(frozen=True)
class SecurityContext:
    tenant_id: str       # 从认证凭据中解析出的租户标识
    subject: str         # 认证主体（如 service-account）
    roles: list[str]     # 角色列表（如 ["admin", "service"]）
    auth_scheme: str     # 认证方式（bearer_token / hmac / none）
```

为什么用 `@dataclass(frozen=True)`？
- 不可变性：认证上下文一旦创建就不应被修改。
- 类型安全：每个字段有明确的类型注解。
- 简洁性：无需手写 `__init__` 和 `__repr__`。

### Tenant 绑定校验

```python
# 在路由处理函数中
if ctx.tenant_id and ctx.tenant_id != request.tenant_id:
    raise HTTPException(status_code=403, detail="tenant mismatch")
```

这个校验确保：
1. 请求体中声明的 tenant 必须与认证信息中的 tenant 一致。
2. 如果认证信息中无 tenant（如本地开发），则跳过校验（向后兼容）。

### 什么是 403 而非 401？

- **401 Unauthorized**：你还没有证明你是谁（未认证）。
- **403 Forbidden**：你已经证明了你是谁，但你没有权限访问这个资源（认证了但无权）。

tenant 不匹配属于"你有 token 但试图访问不属于你的数据"，因此用 403。

## 扩展设计

`roles` 字段为后续 RBAC（基于角色的访问控制）预留：

```python
# 未来可能的使用方式
if "admin" in ctx.roles:
    # 管理员可以查看所有租户的数据
    pass
elif "service" in ctx.roles:
    # 服务账号只能访问自己的租户
    pass
```

## 相关文件

- `src/customer_service/security/context.py` — SecurityContext 定义
- `src/customer_service/api/chat.py` — Chat API 中的 tenant 校验
- `src/customer_service/api/tasks.py` — Tasks API 中的 tenant 校验

## 测试验证

```python
# v0.2.2: tenant 不一致返回 403
response = client.get(
    f"/v1/tasks/{task_id}",
    params={"tenant_id": "tenant-b"},  # 与认证 tenant 不一致
    headers={"Authorization": "Bearer token-for-tenant-a"},
)
assert response.status_code == 403
```
