"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 3 - 多模型工厂
功能变化：
1. 新增 LLMProviderError。
2. 新增 ProviderSpec provider 映射描述对象。
3. 新增 FakeChatModel，供测试和离线开发使用。
"""

from __future__ import annotations

import importlib
import json
from dataclasses import dataclass
from typing import Any


class LLMProviderError(RuntimeError):
    """模型供应商配置、依赖或初始化失败时抛出的异常。"""


@dataclass(frozen=True)
class ProviderSpec:
    """描述一个 provider 对应的 LangChain 集成方式。"""

    provider: str
    package: str
    class_name: str
    openai_compatible: bool = False
    default_base_url: str | None = None


class FakeChatModel:
    """用于测试的轻量聊天模型，不访问网络，也不需要 API key。"""

    def __init__(self, model: str = "fake-chat-model", response: str | None = None) -> None:
        self.model = model
        self.response = response or f"这是 {model} 的测试回复。"
        self.calls: list[Any] = []

    def invoke(self, messages: Any) -> str:
        """记录调用输入并返回固定测试回复。"""
        self.calls.append(messages)
        return self.response


class LangChainChatAdapter:
    """将客服结构化输入转换为 LangChain 聊天消息并提取文本。"""

    def __init__(self, model: Any, *, provider: str, model_name: str) -> None:
        self._model = model
        self.provider = provider
        self.model = model_name

    def invoke(self, payload: dict[str, Any]) -> str:
        """把业务数据编码进消息，避免向聊天模型传递顶层字典。"""
        try:
            response = self._model.invoke([("human", json.dumps(payload, ensure_ascii=False))])
        except Exception as exc:
            # 供应商 SDK 的超时未必继承内置 TimeoutError，统一给 Worker 分类。
            if _is_provider_timeout(exc):
                raise TimeoutError("model request timed out") from None
            raise
        content = response.content
        if not isinstance(content, str):
            raise LLMProviderError("model response is not text")
        return content


def _is_provider_timeout(exc: Exception) -> bool:
    """识别已知 SDK 的超时异常；可选供应商未安装时不影响其他模型。"""
    if isinstance(exc, TimeoutError):
        return True
    for module_name, class_name in (
        ("openai", "APITimeoutError"),
        ("httpx", "TimeoutException"),
        ("google.api_core.exceptions", "DeadlineExceeded"),
    ):
        try:
            module = importlib.import_module(module_name)
        except ImportError:
            continue
        exception_type = getattr(module, class_name, None)
        if isinstance(exception_type, type) and isinstance(exc, exception_type):
            return True
    return False
