---
version: v0.2.5
status: draft
github_milestone: pending
github_tracking_issue: pending
---

# v0.2.5：LLM Provider 抽象

## 目标

以 `LLMProvider` 协议替换当前直接依赖的 LLM 调用边界，规划 Fake、Anthropic 直连和 provider factory，同时保持现有对话、队列和测试行为。

## 范围与排除项

- 范围：provider 协议、配置模型、依赖注入、Fake provider、直连 provider、回归测试。
- 排除：LiteLLM、Proxy、灰度、语义路由与向量检索；它们分别属于后续版本。

## 开发门禁

建立真实 Issue 后，在 `changes/v0.2.5/<issue>-llm-provider/` 创建 `spec.md` 和 `tasks.md`；完整回归测试、配置迁移说明与当前规格更新后才可发布。

来源：`doc/specs/v0.2.5-llm-provider-abstraction/`、`doc/plans/CustomerService-v0.2.5-llm-provider-abstraction-plan.md`。
