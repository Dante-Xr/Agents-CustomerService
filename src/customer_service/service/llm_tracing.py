"""
开发日期：2026-06-12
版本号：v0.2.4
关联任务：v0.2.4 M6 - Langfuse 可选 LLM tracing
功能变化：
1. 新增 LLMTraceEvent，用于描述脱敏后的 LLM 调用元数据。
2. 新增 LLMTraceSink 协议，作为未来 Langfuse adapter 的稳定边界。
3. 新增 InMemoryLLMTraceSink，供测试和本机调试使用。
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
    """脱敏后的 LLM 调用追踪事件。"""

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
    """LLM 追踪事件写入接口。"""

    def record(self, event: LLMTraceEvent) -> None:
        """写入一个脱敏后的 LLM 追踪事件。"""


class InMemoryLLMTraceSink:
    """内存 LLM trace sink，供测试和本机调试使用。"""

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
    """构建脱敏后的 LLM trace 事件。"""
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
