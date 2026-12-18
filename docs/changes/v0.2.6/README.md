---
version: v0.2.6
status: draft
github_milestone: pending
github_tracking_issue: pending
---

# v0.2.6：LiteLLM Embedded

## 目标

在 v0.2.5 Provider 边界之上增加 LiteLLM 内嵌 provider，支持多模型选择、受控 fallback 与向后兼容。

## 依赖与门禁

依赖 v0.2.5 的稳定 provider contract。必须以真实 Issue 拆分变更，并验证模型路由、fallback、密钥保护、成本与超时行为；未经实现不得写入当前规格。

来源：`doc/specs/v0.2.6-litellm-embedded/`、`doc/plans/CustomerService-v0.2.6-litellm-embedded-plan.md`。
