# 文档治理规则

## 事实来源

当前代码、schema、测试和真实发布证据优先于计划、报告和历史 checkbox。

## 文档所有权

- 当前事实：`specs/current.md`
- 版本需求：`changes/vX.Y.Z/README.md`
- 具体增量：`changes/vX.Y.Z/<issue>/spec.md`
- 任务与验证：同一变更的 `tasks.md`
- 架构决策：`architecture/adr/ADR-####-*.md`
- 历史证据：`changes/archive/` 与 `legacy/`

## 编号与状态

使用 `REQ-####`、真实 Issue 编号、`HIST-####`、`ADR-####` 和变更内 `T-###`。不得伪造外部编号或完成证据。

## 发布门禁

发布前必须把已实施增量合并回 `specs/current.md`，更新 manifest，并运行项目文档校验。
