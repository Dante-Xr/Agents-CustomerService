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