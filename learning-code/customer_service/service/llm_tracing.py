"""
开发日期：2026-06-12
版本号：v0.2.4
关联任务：v0.2.4 M6 - Langfuse 可选 LLM tracing
功能变化：
1. 新增 LLM tracing 学习镜像。
2. 解释 trace event、trace sink 和脱敏边界。
3. 为未来 Langfuse adapter 预留接口。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from src.customer_service.security.redaction import redact_sensitive_text

_SENSITIVE_CONTEXT_KEYS = {
    "password",
    "passwd",
    "secret",
    "token",
    "access_token",
    "refresh_token",
    "api_key",
    "phone",
    "email",
    "payment_card",
}


@dataclass(frozen=True)
class LLMTraceEvent:
    """
    脱敏后的 LLM 调用追踪事件。

    学习说明：
    trace event 是“可以写入观测平台的数据包”。它不保存原始 message/context，
    只保存脱敏后的 preview 和必要元数据，例如 provider、model、answer_mode、intent、
    latency_ms。

    未来接入 Langfuse 时，应把这个 event 转换成 Langfuse 的 trace/generation，
    而不是把用户原始输入直接发给第三方平台。
    """

    tenant_id: str
    provider: str
    model: str
    answer_mode: str
    intent: str
    latency_ms: float
    message_preview: str
    context_preview: dict[str, Any]
    token_count: int | None = None
    cost: float | None = None


class LLMTraceSink(Protocol):
    """
    LLM 追踪事件写入接口。

    学习说明：
    Protocol 描述“只要对象有 record(event) 方法，就可以当作 LLMTraceSink 使用”。
    这是一种轻量依赖倒置：CustomerAgent 不需要知道具体 sink 是内存、日志还是 Langfuse。
    """

    def record(self, event: LLMTraceEvent) -> None:
        """写入一个脱敏后的 LLM 追踪事件。"""


class InMemoryLLMTraceSink:
    """
    内存 LLM trace sink，供测试和本机调试使用。

    学习说明：
    这个类不会访问网络，只把事件放进 self.events。测试可以直接断言 events 中
    没有邮箱、手机号、密码、token 等敏感原文。
    """

    def __init__(self) -> None:
        self.events: list[LLMTraceEvent] = []

    def record(self, event: LLMTraceEvent) -> None:
        self.events.append(event)


def build_llm_trace_event(
    *,
    tenant_id: str,
    llm: Any,
    message: str,
    context: Mapping[str, Any],
    answer_mode: str,
    intent: str,
    latency_ms: float,
) -> LLMTraceEvent:
    """
    构建脱敏后的 LLM trace 事件。

    参数：
        tenant_id: 当前租户。
        llm: 被调用的模型对象。
        message: 用户原始消息，进入 event 前会脱敏。
        context: 宿主站上下文，进入 event 前会按 key 和文本规则脱敏。
        answer_mode: llm 或 fallback。
        intent: 规则识别出的意图。
        latency_ms: LLM 调用耗时。
    """
    return LLMTraceEvent(
        tenant_id=tenant_id,
        provider=str(getattr(llm, "provider", "unknown")),
        model=str(getattr(llm, "model", "unknown")),
        answer_mode=answer_mode,
        intent=intent,
        latency_ms=latency_ms,
        message_preview=redact_sensitive_text(message),
        context_preview=_redact_context(context),
    )


def _redact_context(context: Mapping[str, Any]) -> dict[str, Any]:
    """
    对 context 做递归脱敏。

    学习说明：
    context 往往来自宿主站，可能包含订单、用户、支付、地址等字段。
    本函数使用两层保护：
    - 字段名命中敏感 key 时直接替换成 [REDACTED]；
    - 普通字符串继续走 redact_sensitive_text，遮罩邮箱、手机号、支付流水等。
    """
    redacted: dict[str, Any] = {}
    for key, value in context.items():
        normalized_key = str(key).lower()
        if normalized_key in _SENSITIVE_CONTEXT_KEYS:
            redacted[str(key)] = "[REDACTED]"
        elif isinstance(value, str):
            redacted[str(key)] = redact_sensitive_text(value)
        elif isinstance(value, Mapping):
            redacted[str(key)] = _redact_context(value)
        else:
            redacted[str(key)] = value
    return redacted
