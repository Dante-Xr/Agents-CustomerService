"""
开发日期：2026-06-12
版本号：v0.2.4
关联任务：v0.2.4 M10 - LangGraph 未来演进接口预留
功能变化：
1. 新增 LangGraph 未来演进接口学习镜像。
2. 解释 AgentStep、AgentContext、AgentStepResult 的迁移意义。
3. 预留工具调用、人工审批和状态恢复语义。
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class AgentStep(StrEnum):
    """
    客服 Agent 的稳定步骤名称。

    学习说明：
    当前项目仍是问答型客服，不直接引入 LangGraph。
    但把步骤名称固定下来后，未来可以把每个 step 映射为 LangGraph node：
    - rule -> 规则节点
    - template -> 模板节点
    - knowledge -> 检索节点
    - llm -> 生成节点
    - fallback -> 兜底节点
    """

    RULE = "rule"
    TEMPLATE = "template"
    KNOWLEDGE = "knowledge"
    LLM = "llm"
    FALLBACK = "fallback"
    TOOL = "tool"
    HUMAN_APPROVAL = "human_approval"
    STATE_RECOVERY = "state_recovery"


class AgentContext(BaseModel):
    """
    Agent 执行上下文，未来可作为 graph state 的基础结构。

    学习说明：
    LangGraph 的核心是带状态的图执行。这个 context 先定义最小状态：
    租户、消息、语言、上下文、trace_id 和 task_id。
    """

    tenant_id: str
    message: str
    locale: str = "zh-CN"
    context: dict[str, Any] = Field(default_factory=dict)
    trace_id: str | None = None
    task_id: str | None = None


class AgentStepResult(BaseModel):
    """
    单个 Agent step 的执行结果。

    学习说明：
    step result 用于描述一个节点执行后的输出、下一步和元数据。
    后续 graph 化时可以把 next_step 转成边选择逻辑。
    """

    step: AgentStep
    output: dict[str, Any] = Field(default_factory=dict)
    next_step: AgentStep | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ToolInvocation(BaseModel):
    """
    未来售前/售后流程自动化中的工具调用边界。

    学习说明：
    工具调用可以是订单查询、库存查询、优惠券发放、CRM 写入等。
    requires_approval 用来标记是否需要人工审批。
    """

    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    requires_approval: bool = False
    timeout_seconds: int | None = None


class HumanApprovalRequest(BaseModel):
    """
    未来 human-in-the-loop 审批节点语义。

    学习说明：
    退款、改价、发券等高风险动作通常不能完全自动执行，需要暂停流程等待人工批准。
    """

    approval_id: str
    reason: str
    requested_action: str
    payload: dict[str, Any] = Field(default_factory=dict)


class StateRecoveryPoint(BaseModel):
    """
    未来流程暂停/恢复时使用的状态恢复点。

    学习说明：
    复杂售后流程可能跨越多分钟甚至多天。恢复点可以保存当前 step 和必要 state，
    让 worker 重启或人工审批完成后继续执行。
    """

    checkpoint_id: str
    step: AgentStep
    state: dict[str, Any] = Field(default_factory=dict)
