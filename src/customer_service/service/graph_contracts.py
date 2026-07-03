"""
开发日期：2026-06-12
版本号：v0.2.4
关联任务：v0.2.4 M10 - LangGraph 未来演进接口预留
功能变化：
1. 新增 AgentStep，定义未来可映射为 graph node 的稳定 step 名称。
2. 新增 AgentContext 和 AgentStepResult，作为可序列化状态边界。
3. 新增 ToolInvocation、HumanApprovalRequest、StateRecoveryPoint 预留复杂流程语义。
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class AgentStep(StrEnum):
    """客服 Agent 的稳定步骤名称。"""

    RULE = "rule"
    TEMPLATE = "template"
    KNOWLEDGE = "knowledge"
    LLM = "llm"
    FALLBACK = "fallback"
    TOOL = "tool"
    HUMAN_APPROVAL = "human_approval"
    STATE_RECOVERY = "state_recovery"


class AgentContext(BaseModel):
    """Agent 执行上下文，未来可作为 graph state 的基础结构。"""

    tenant_id: str
    message: str
    locale: str = "zh-CN"
    context: dict[str, Any] = Field(default_factory=dict)
    trace_id: str | None = None
    task_id: str | None = None


class AgentStepResult(BaseModel):
    """单个 Agent step 的执行结果。"""

    step: AgentStep
    output: dict[str, Any] = Field(default_factory=dict)
    next_step: AgentStep | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ToolInvocation(BaseModel):
    """未来售前/售后流程自动化中的工具调用边界。"""

    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    requires_approval: bool = False
    timeout_seconds: int | None = None


class HumanApprovalRequest(BaseModel):
    """未来 human-in-the-loop 审批节点语义。"""

    approval_id: str
    reason: str
    requested_action: str
    payload: dict[str, Any] = Field(default_factory=dict)


class StateRecoveryPoint(BaseModel):
    """未来流程暂停/恢复时使用的状态恢复点。"""

    checkpoint_id: str
    step: AgentStep
    state: dict[str, Any] = Field(default_factory=dict)
