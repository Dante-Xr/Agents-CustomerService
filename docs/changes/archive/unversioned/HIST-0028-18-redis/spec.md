---
id: HIST-0028
version: unversioned
status: historical
archive_reason: historical_import
verification: unverified
---

# 阶段 18 学习记录：Redis 幂等键安全化

## 迁移结论

这是自动生成的历史归档草案。它只保存旧资料线索，不声明当前行为。必须由人工根据代码、schema、测试、commit 和 tag 重建当前规格。

## 原始范围线索

- 阶段 18 学习记录：Redis 幂等键安全化
- 本阶段目标
- 本次完成内容
- 涉及文件
- Python 知识点
- 1. 规范化输入后再 hash
- 2. `json.dumps(sort_keys=True)`
- 3. `ensure_ascii=True`
- 安全知识点
- 1. 为什么不能用明文 key
- 2. SHA-256 和 HMAC-SHA-256
- 调试命令

## 原始来源

- `doc/documents/learning-notes/phase-18-idempotency-key-hash.md`

## 采纳与验证

- 验证状态：`unverified`。
- checkbox 统计：已勾选 0，未勾选 0。
- 旧 checkbox 不构成功能完成证据；需要补充当前代码和测试证据。
