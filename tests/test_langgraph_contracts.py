"""
开发日期：2026-06-12
版本号：v0.2.4
关联任务：v0.2.4 M10 - LangGraph 未来演进接口预留
功能变化：
1. 测试 Agent step 边界。
2. 测试 tool invocation、人工审批和状态恢复语义。
3. 确认本阶段不引入 LangGraph 运行时依赖。
"""

from pathlib import Path

from src.customer_service.service.graph_contracts import (
    AgentContext,
    AgentStep,
    AgentStepResult,
    HumanApprovalRequest,
    StateRecoveryPoint,
    ToolInvocation,
)


def test_agent_steps_are_stable_for_future_langgraph_nodes() -> None:
    """v0.2.4: 问答 pipeline step 应可映射为未来 LangGraph node。"""
    assert [step.value for step in AgentStep] == [
        "rule",
        "template",
        "knowledge",
        "llm",
        "fallback",
        "tool",
        "human_approval",
        "state_recovery",
    ]


def test_agent_context_and_step_result_are_serializable_boundaries() -> None:
    """v0.2.4: AgentContext 和 AgentStepResult 应可序列化，便于后续状态恢复。"""
    context = AgentContext(
        tenant_id="tenant-a",
        message="申请退款",
        locale="zh-CN",
        context={"order_id": "order-1"},
        trace_id="trace-1",
    )
    result = AgentStepResult(
        step=AgentStep.KNOWLEDGE,
        output={"answer": "退款政策"},
        next_step=AgentStep.LLM,
        metadata={"source": "local"},
    )

    assert context.model_dump()["tenant_id"] == "tenant-a"
    assert result.model_dump(mode="json")["step"] == "knowledge"
    assert result.model_dump(mode="json")["next_step"] == "llm"


def test_tool_human_approval_and_recovery_contracts_are_explicit() -> None:
    """v0.2.4: 未来流程自动化需要工具调用、人工审批和恢复点边界。"""
    tool = ToolInvocation(
        name="order.lookup",
        arguments={"order_id": "order-1"},
        requires_approval=False,
    )
    approval = HumanApprovalRequest(
        approval_id="approval-1",
        reason="退款金额超过自动审批阈值",
        requested_action="refund.approve",
    )
    recovery = StateRecoveryPoint(
        checkpoint_id="checkpoint-1",
        step=AgentStep.HUMAN_APPROVAL,
        state={"approval_id": approval.approval_id},
    )

    assert tool.name == "order.lookup"
    assert approval.requested_action == "refund.approve"
    assert recovery.step == AgentStep.HUMAN_APPROVAL
    assert recovery.state["approval_id"] == "approval-1"


def test_langgraph_runtime_is_not_added_in_v024() -> None:
    """v0.2.4: 本阶段只预留迁移边界，不引入 langgraph 运行时依赖。"""
    pyproject = Path("pyproject.toml").read_text(encoding="utf-8")

    assert "langgraph" not in pyproject.lower()
