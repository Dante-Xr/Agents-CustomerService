# Phase 35：LangGraph 未来演进接口

版本：v0.2.4  
日期：2026-06-12  
关联任务：v0.2.4 M10 - LangGraph 未来演进接口预留

## 本阶段目标

本阶段不引入 LangGraph 运行时，也不把 `CustomerAgent` 改写成 graph。

目标是先定义未来迁移边界：Agent step、上下文状态、step result、工具调用、人工审批和状态恢复点。

## 本次完成内容

- 新增 [graph_contracts.py](../../../src/customer_service/service/graph_contracts.py)。
- 定义 `AgentStep`。
- 定义 `AgentContext`。
- 定义 `AgentStepResult`。
- 定义 `ToolInvocation`。
- 定义 `HumanApprovalRequest`。
- 定义 `StateRecoveryPoint`。
- 新增测试确认 `pyproject.toml` 没有引入 `langgraph`。
- 同步 `learning-code/` 学习镜像。

## 为什么现在不引入 LangGraph

当前 CustomerService 主体仍是问答型客服：

```text
rule -> template -> knowledge -> llm -> fallback
```

这个链路可以用普通 Python 函数和清晰 step 边界表达。此时强行引入 LangGraph 会增加理解成本和运行复杂度。

当业务升级为售前 / 售后流程自动化时，LangGraph 才更有价值。

## 何时引入 LangGraph

建议出现以下场景后再引入：

- 售前：商品推荐、库存确认、优惠策略判断、线索收集、转销售。
- 售后：退款申请、订单修改、物流异常处理、工单流转、人工审批。
- 多工具链：订单查询、CRM/ERP 接口、优惠券发放、人工回填。
- 状态恢复：流程暂停、人工审批、worker 重启后继续执行。

## 当前预留结构

`AgentStep` 固定了未来 graph node 的候选名称：

```text
rule
template
knowledge
llm
fallback
tool
human_approval
state_recovery
```

`AgentContext` 可以作为未来 graph state 的基础结构。

`AgentStepResult` 可以表达一个节点的输出和下一步。

`ToolInvocation` 表达工具调用边界。

`HumanApprovalRequest` 表达人工审批节点。

`StateRecoveryPoint` 表达暂停和恢复点。

## 调试命令

```powershell
python -m pytest -q tests/test_langgraph_contracts.py
```

## 常见误区

1. 看到 `graph_contracts.py` 就以为已经 LangGraph 化。
   - 不是。本阶段只是接口预留。

2. 把问答型客服强行拆成复杂图。
   - 当前链路还不需要，直接 pipeline 更清晰。

3. 工具调用直接放进 LLM prompt。
   - 未来售后工具调用应有明确边界、审批和审计。
