# 阶段 17 学习记录：SecurityContext 与多租户边界

- 版本：v0.2.2
- 开发日期：2026-05-30
- 关联任务：v0.2.2 M3 - tenant 绑定

## 本阶段目标

将 tenant 与认证身份绑定，避免任何通过认证的客户端随意伪造 `tenant_id` 访问其他租户的数据。

这一阶段解决的是“你是谁、你能访问哪个 tenant”这个问题。

## 本次完成内容

- 新增 `SecurityContext` 数据模型。
- 在路由中加入 tenant 与认证身份的一致性校验。
- 将 tenant mismatch 明确返回为 403。
- 为后续 RBAC 预留 `roles` 字段。

## 涉及文件

- [src/customer_service/security/context.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/security/context.py)
- [src/customer_service/api/chat.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/api/chat.py)
- [src/customer_service/api/tasks.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/api/tasks.py)

## Python 知识点

### 1. `@dataclass(frozen=True)`

```python
@dataclass(frozen=True)
class SecurityContext:
    tenant_id: str
    subject: str
    roles: list[str]
    auth_scheme: str
```

认证上下文一旦创建就不应被随意修改，所以使用 `frozen=True`。

### 2. 403 和 401 的区别

- 401：你还没有证明你是谁。
- 403：你证明了你是谁，但你没有权限访问这个资源。

tenant 不匹配属于 403。

## 多租户知识点

### 1. tenant 绑定校验

```python
if ctx.tenant_id and ctx.tenant_id != request.tenant_id:
    raise HTTPException(status_code=403, detail="tenant mismatch")
```

这意味着：

- 请求体里的 tenant 不能随便伪造。
- 认证上下文里的 tenant 才是安全边界。

### 2. RBAC 预留

`roles` 字段保留给后续基于角色的访问控制，例如：

- `admin`
- `service`

## 调试命令

```python
# v0.2.2: tenant 不一致返回 403
response = client.get(
    f"/v1/tasks/{task_id}",
    params={"tenant_id": "tenant-b"},
    headers={"Authorization": "Bearer token-for-tenant-a"},
)
assert response.status_code == 403
```

## 常见错误

### 1. 以为 tenant 可以从请求体直接信任

不行。请求体只是用户输入，不是认证边界。

### 2. 把 403 当成 401

如果已经认证成功，但 tenant 不一致，就应该返回 403。

## 排查思路

遇到 tenant mismatch，先看认证上下文里的 tenant 是什么，再看请求体里的 tenant，最后看两边是不是应该一致。

## 验收结果

本阶段把 tenant 和认证身份绑定起来，补上了多租户隔离的基础边界。
