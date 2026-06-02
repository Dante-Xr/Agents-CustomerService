# 阶段 18 学习记录：Redis 幂等键安全化

- 版本：v0.2.2
- 开发日期：2026-05-30
- 关联任务：v0.2.2 M4 - Redis 幂等键 hash 化

## 本阶段目标

把明文拼接的幂等键改成 hash 化键，避免用户消息中的 PII 直接暴露在 Redis key 中。

这一阶段解决的是“请求去重时如何不泄露隐私”。

## 本次完成内容

- 将幂等键从明文拼接改为 SHA-256 hash。
- 将 tenant、message、locale 规范化后再做 hash。
- 避免 Redis key 中出现邮箱、手机号、订单号等明文信息。

## 涉及文件

- [src/customer_service/security/idempotency.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/security/idempotency.py)
- [src/customer_service/api/chat.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/api/chat.py)
- [src/customer_service/concurrency/queue.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/queue.py)

## Python 知识点

### 1. 规范化输入后再 hash

先把请求数据转成稳定 JSON，再计算 SHA-256，确保同样内容总是得到同样结果。

### 2. `json.dumps(sort_keys=True)`

排序可以避免字典顺序差异导致 hash 不一致。

### 3. `ensure_ascii=True`

让 hash 输入稳定在 ASCII 表示，避免编码差异。

## 安全知识点

### 1. 为什么不能用明文 key

明文 key 会把邮箱、手机号、订单号等直接写进 Redis，存在隐私泄露风险。

### 2. SHA-256 和 HMAC-SHA-256

当前阶段先用 SHA-256，后续可以升级为 HMAC-SHA-256 增加防伪造能力。

## 调试命令

```python
from src.customer_service.security.idempotency import make_idempotency_key

key = make_idempotency_key(
    tenant_id="tenant-a",
    message="我的邮箱是 alice@example.com，手机号 13812345678",
    locale="zh-CN",
)
assert len(key) == 64
assert "alice" not in key
assert "13812345678" not in key
```

## 常见错误

### 1. 幂等键不稳定

检查输入是否先做了规范化，以及 `json.dumps` 是否启用了 `sort_keys=True`。

### 2. 幂等键里出现明文

检查是否仍然在拼接原始 message，而不是规范化后的 hash。

## 排查思路

先看输入是否稳定，再看输出是否固定，最后再确认 Redis 里是否只保存了 hash。

## 验收结果

本阶段完成了幂等键的隐私保护，减少了 Redis 中暴露 PII 的风险。
