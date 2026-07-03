# 阶段 27：HMAC 防重放与 tenant 绑定增强

## 基本信息

- 版本：v0.2.4
- 开发日期：2026-06-12
- 关联任务：[v0.2.4 Framework Hardening 任务清单](../../specs/customer-service-agent/v0.2.4-framework-hardening-tasks.md)

## 本阶段目标

本阶段推进 v0.2.4 Milestone 2：HMAC 防重放与 tenant 绑定增强。

目标是让公开 API 不再只校验“签名是否正确”，还要校验“请求是否足够新”和“同一个签名是否已经用过”。同时，认证上下文开始读取 `X-Tenant-Id`，让路由能够拒绝认证 tenant 和请求体 tenant 不一致的请求。

## 本次完成内容

- `verify_hmac_signature()` 支持可选 `max_age_seconds` 时间窗。
- `require_auth()` 默认对 HMAC 请求启用 300 秒时间窗。
- `require_auth()` 增加进程内 HMAC replay cache，同一 `timestamp:signature` 在时间窗内只能使用一次。
- `require_auth()` 支持从 `X-Tenant-Id` 读取 tenant，并写入 `SecurityContext.tenant_id`。
- `/v1/chat` 复用已有 tenant mismatch 逻辑，在认证 tenant 与请求体 tenant 不一致时返回 403。
- 同步 `learning-code/` 中的认证函数和安全上下文。

## 涉及文件

- [运行版 HMAC 认证函数](../../../src/customer_service/security/auth.py)
- [运行版安全上下文](../../../src/customer_service/security/context.py)
- [学习镜像 HMAC 认证函数](../../../learning-code/customer_service/security/auth.py)
- [学习镜像安全上下文](../../../learning-code/customer_service/security/context.py)
- [安全测试](../../../tests/test_security.py)

## HMAC 时间窗知识点

只校验 HMAC 签名可以证明请求体没有被篡改，但不能证明请求是新的。

如果攻击者拿到一次合法请求，即使不知道 secret，也可能重复发送这次请求。时间窗的作用是拒绝过旧请求：

```text
abs(now - x_timestamp) <= max_age_seconds
```

当前默认窗口是 300 秒。

## HMAC 防重放知识点

时间窗只能限制旧请求，但时间窗内的重复请求仍然可能被重放。

v0.2.4 增加了进程内 replay cache：

```text
replay_key = "{timestamp}:{signature}"
```

同一个 replay key 第一次出现时接受，第二次出现时拒绝。

注意：当前实现适合本机开发和单进程服务。未来多实例部署时，应将 replay cache 放到 Redis，并使用短 TTL。

## tenant 绑定知识点

请求体里的 `tenant_id` 是业务数据，不能单独作为认证依据。

v0.2.4 支持从 `X-Tenant-Id` 读取认证上下文 tenant：

```text
X-Tenant-Id: tenant-a
```

路由处理时再比较：

```text
SecurityContext.tenant_id == ChatRequest.tenant_id
```

如果二者不一致，请求返回 403。

## TDD 红绿过程

本阶段先写失败测试：

- 旧时间戳 HMAC 即使签名正确也应被拒绝。
- 同一个有效 HMAC 签名重复使用，第二次应被拒绝。
- `X-Tenant-Id` 与请求体 tenant 不一致时应返回 403。

确认红灯后，再实现最小代码让测试通过。

## 调试命令

```powershell
python -m pytest -q tests/test_security.py::test_verify_hmac_signature_rejects_timestamp_outside_window
python -m pytest -q tests/test_security.py::TestAPIAuthentication::test_chat_api_rejects_stale_hmac_timestamp
python -m pytest -q tests/test_security.py::TestAPIAuthentication::test_chat_api_rejects_replayed_hmac_signature
python -m pytest -q tests/test_security.py::TestAPIAuthentication::test_chat_api_rejects_bearer_tenant_mismatch
```

## 常见错误

- 只校验签名，不校验时间窗：旧请求可以长期重放。
- 只校验时间窗，不做 nonce / signature 去重：窗口内仍可重复提交。
- tenant 只来自请求体：调用方可以伪造访问其他 tenant 的业务数据。
- replay cache 只放进进程内存：多实例部署时不能跨实例防重放，生产应升级为 Redis。

## 后续学习方向

- 将 HMAC replay cache 从进程内迁移到 Redis 短 TTL。
- 为 service token / HMAC secret 增加 per-tenant 配置。
- 将 method、path、body hash 纳入签名语义。
- 为请求级限流接入 `slowapi`。
