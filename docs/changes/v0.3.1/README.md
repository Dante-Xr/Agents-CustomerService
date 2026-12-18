---
version: v0.3.1
status: draft
github_milestone: pending
github_tracking_issue: pending
---

# v0.3.1 SoloSales 客服 MCP 客户端

## 版本目标

在隔离预览环境完成从站内对话、MCP 调用到已核验事实回复的闭环。`v0.3.1` 为暂用规划号，按两端发布顺序重新核对。它与既有 Provider、Proxy 和语义检索规划并行，不将这些未发布能力视为默认依赖。

## 范围

- 正式 Python MCP SDK 客户端、安全调用、六个工具编排、中英文自动回复、聊天原文保留与清理。
- [变更规格](pending-solosales-mcp-client/spec.md)及[实施任务](pending-solosales-mcp-client/tasks.md)。

## 排除项

S2 的人工审核、转人工和员工工作台另列下一阶段，生产发布沿用独立发布流程。

## 候选功能与依赖

依赖 SoloSales 的共享工具契约、站内鉴权和隔离预览地址，以及 CustomerService 独立数据库与运行环境。

## 版本级验收

同一组 `E2E-01` 至 `E2E-10` 双端共同验收。验收矩阵由 SoloSales 版本任务维护。

## 发布门禁

建立真实 Issue 关联，保存 pytest、Ruff 和独立预览报告。正式发布前凭实施证据回写 current spec，并核对 manifest、包版本与 tag。
