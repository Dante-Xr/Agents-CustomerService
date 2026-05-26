# 阶段 4 学习记录：安全与脱敏

版本：v0.1.0  
开发日期：2026-05-26  
关联任务：阶段 4 - 安全与脱敏

## 本阶段目标

本阶段实现智能客服服务的基础安全边界：服务间认证、HMAC 请求签名、敏感文本脱敏、模板字段 allowlist / denylist 校验。

完成内容：

- 新增 `src/customer_service/security/auth.py`。
- 新增 `src/customer_service/security/redaction.py`。
- 新增 `src/customer_service/security/field_policy.py`。
- 新增 `tests/test_security.py`。
- 同步新增 `learning-code/customer_service/security/` 学习镜像。

## Python 知识点

### 1. `hmac.compare_digest`

普通字符串比较可能暴露细微时间差。安全 token 和签名比较应该使用：

```python
hmac.compare_digest(a, b)
```

它会降低时序攻击风险。

### 2. bytes 与 str

HMAC 计算使用 bytes：

```python
payload = timestamp.encode("utf-8") + b"." + body
```

HTTP 原始请求体通常是 bytes，时间戳和 secret 是字符串，需要编码后参与计算。

### 3. 正则脱敏

`redaction.py` 使用 `re.compile(...)` 预编译正则，避免每次调用都重新编译。

当前支持：

- 邮箱：`[EMAIL]`
- 手机号：`[PHONE]`
- 地址：`[ADDRESS]`
- 支付流水：`[PAYMENT_ID]`
- API key：`[API_KEY]`

## 安全知识点

### 1. Bearer Token

Bearer token 用于确认请求来自可信宿主服务。

示例请求头：

```text
Authorization: Bearer service-token
```

如果请求头缺失、scheme 不是 Bearer、token 不一致，都应该拒绝。

### 2. HMAC 签名

HMAC 用于验证请求体没有被篡改。

签名内容：

```text
timestamp + "." + body
```

如果 body 被修改，服务端重新计算出的签名会不同。

### 3. 字段 allowlist / denylist

模板化回复允许引用宿主站字段，但必须控制范围。

- allowlist：允许模板引用的字段。
- denylist：绝对禁止模板引用的字段。
- denylist 优先级高于 allowlist。

例如 `api_key`、`password`、`payment_card` 不应进入模板系统。

## 与 SoloSales 接入的关系

SoloSales 接入时，宿主站应负责：

- 校验登录态。
- 判断用户是否能访问订单。
- 只把 allowlist 中的安全字段转发给 Python 服务。
- 请求 Python 服务时附带 Bearer token 和 HMAC 签名。

Python 服务负责：

- 校验服务间认证。
- 二次脱敏日志和 prompt 输入。
- 拒绝模板引用 denylist 字段。

## 调试命令

### 运行安全测试

```bash
python -m pytest -q tests/test_security.py
```

### 生成 HMAC 签名

```bash
python -c "from src.customer_service.security.auth import create_hmac_signature; print(create_hmac_signature(b'{}', '1710000000', 'secret'))"
```

### 测试脱敏

```bash
python -c "from src.customer_service.security.redaction import redact_sensitive_text; print(redact_sensitive_text('alice@example.com 13812345678'))"
```

## 常见错误与排查

### 1. Bearer token 一直失败

检查：

- 请求头是否为 `Authorization`。
- 值是否以 `Bearer ` 开头。
- token 前后是否有多余空格。
- 服务端 `.env` 中 token 是否和宿主站配置一致。

### 2. HMAC 签名不一致

检查：

- 客户端和服务端使用的 secret 是否一致。
- body 是否是原始请求体 bytes，而不是重新格式化后的 JSON。
- timestamp 拼接格式是否一致。
- 签名算法是否都是 SHA256。

### 3. 脱敏漏掉字段

先写最小复现测试，再扩展正则。不要直接把复杂正则写进生产逻辑而不加测试。

## 日志样例

认证失败：

```text
WARN auth failed reason="invalid bearer token"
```

签名失败：

```text
WARN hmac failed reason="signature mismatch"
```

脱敏后日志：

```text
INFO customer message="邮箱 [EMAIL]，手机号 [PHONE]"
```