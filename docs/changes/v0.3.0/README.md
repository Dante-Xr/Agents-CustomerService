---
version: v0.3.0
status: draft
github_milestone: pending
github_tracking_issue: pending
---

# v0.3.0：语义路由与增强

## 目标

规划语义路由、混合检索、向量存储、灰度与 A/B 验证，在不破坏现有规则优先和租户隔离约束的前提下提升回答质量。

## 依赖与门禁

依赖 v0.2.8 的性能和成本基线。必须先建立真实 Issue，定义准确率、延迟、隔离与回退指标；当前仅有 retrieval adapter 预留，未实现语义路由、混合检索或 sqlite-vec。

来源：`doc/specs/v0.3.0-semantic-routing-and-enhancement/`、`doc/plans/CustomerService-v0.3.0-semantic-routing-and-enhancement-plan.md`。
