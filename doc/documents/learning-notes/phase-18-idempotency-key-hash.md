# 阶段 18：Redis 幂等键安全化（v0.2.2 M4）

## 背景

v0.2.0 中的幂等键（idempotency key）是明文拼接的：

```python
idempotency_key = f"{tenant_id}:{message}:{locale}"
# 例如: "tenant-a:我的邮箱是alice@example.com:zh-CN"
```

这存在严重的安全隐患：
- 用户消息中的邮箱、手机号、订单号等 PII 直接暴露在 Redis key 中。
- Redis key 可能被运维人员、日志系统、监控工具看到。
- 明文 key 可能违反 GDPR/数据隐私法规。

## 核心概念

### 什么是幂等键？

幂等键用于保证同一请求多次提交不会创建重复任务：

```
第一次请求 → 计算 key → 存入 Redis → 创建任务 → 返回 task_id
重复请求   → 计算 key → Redis 中已存在 → 直接返回原有 task_id
```

### SHA-256 Hash 化

```
原始输入: { "t": "tenant-a", "m": "我的邮箱是alice@example.com", "l": "zh-CN" }
           ↓ json.dumps(sort_keys=True)
规范 JSON: '{"l":"zh-CN","m":"我的邮箱...","t":"tenant-a"}'
           ↓ hashlib.sha256().hexdigest()
Hash 输出: "a3f8c2d1...64位hex字符串..."
```

### 为什么用 SHA-256 而不是 MD5？

| 算法 | 输出长度 | 安全性 | 推荐度 |
|------|---------|--------|--------|
| MD5 | 32 字符 | 已被攻破 | 不推荐 |
| SHA-1 | 40 字符 | 已被攻破 | 不推荐 |
| SHA-256 | 64 字符 | 安全 | 推荐 |
| HMAC-SHA-256 | 64 字符 | 安全 + 防伪造 | 最推荐（需密钥）|

### SHA-256 vs HMAC-SHA-256

```python
# SHA-256：不需要密钥，适合数据完整性校验
hashlib.sha256(data).hexdigest()

# HMAC-SHA-256：需要密钥，适合防伪造场景
import hmac
hmac.new(secret, data, hashlib.sha256).hexdigest()
```

v0.2.2 先用 SHA-256，后续可升级为 HMAC-SHA-256 以增加防伪造能力。

## Python 知识点

### sorted key 确保一致性

```python
# 不同顺序的 dict 在 Python 3.7+ 中保持插入顺序
# 但 json.dumps 默认按插入顺序输出
# sort_keys=True 确保相同内容总是产生相同 JSON 字符串

json.dumps({"b": 2, "a": 1}, sort_keys=True)
# 输出: '{"a":1,"b":2}'  ← 始终一致
```

### ensure_ascii 的作用

```python
# ensure_ascii=True（默认）：非 ASCII 字符转义为 \uXXXX
json.dumps({"m": "你好"}, ensure_ascii=True)
# 输出: '{"m":"\\u4f60\\u597d"}'

# ensure_ascii=False：保留原始 Unicode 字符  
json.dumps({"m": "你好"}, ensure_ascii=False)
# 输出: '{"m":"你好"}'
```

使用 `ensure_ascii=True` 确保 hash 输入是纯 ASCII，避免编码差异。

## 相关文件

- `src/customer_service/security/idempotency.py` — 幂等键生成模块
- `src/customer_service/api/chat.py` — 使用新幂等键的 Chat API
- `src/customer_service/concurrency/queue.py` — Redis key 使用新格式

## 测试验证

```python
from src.customer_service.security.idempotency import make_idempotency_key

key = make_idempotency_key(
    tenant_id="tenant-a",
    message="我的邮箱是 alice@example.com，手机号 13812345678",
    locale="zh-CN",
)
assert len(key) == 64                # SHA-256 hex digest 固定 64 字符
assert "alice" not in key            # 不含邮箱
assert "13812345678" not in key      # 不含手机号
```
