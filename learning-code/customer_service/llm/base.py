"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 3 - 多模型工厂
功能变化：
1. 新增 LLMProviderError 学习镜像。
2. 新增 ProviderSpec 学习镜像。
3. 新增 FakeChatModel 学习镜像。

学习说明：
base.py 放“基础类型”，例如异常、数据结构、测试模型。
这些类型不绑定具体供应商，因此可以被 factory.py 和测试共同复用。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class LLMProviderError(RuntimeError):
    """
    模型供应商配置、依赖或初始化失败时抛出的异常。

    学习说明：
    自定义异常比直接抛 ModuleNotFoundError 更清晰。
    业务层看到 LLMProviderError，就知道问题在模型配置或依赖，而不是普通业务数据错误。
    """


@dataclass(frozen=True)
class ProviderSpec:
    """
    描述一个 provider 对应的 LangChain 集成方式。

    参数：
        provider: 对外暴露的供应商名称，例如 deepseek。
        package: 需要导入的 Python 包，例如 langchain_openai。
        class_name: 包中需要使用的 LangChain ChatModel 类名。
        openai_compatible: 是否走 OpenAI 兼容协议。
        default_base_url: OpenAI 兼容供应商的默认 API 地址。

    学习说明：
    dataclass 可以减少样板代码，自动生成 __init__、__repr__ 等方法。
    frozen=True 表示对象创建后不可修改，适合存放 provider 映射这种静态配置。
    """

    provider: str
    package: str
    class_name: str
    openai_compatible: bool = False
    default_base_url: str | None = None


class FakeChatModel:
    """
    用于测试的轻量聊天模型，不访问网络，也不需要 API key。

    学习说明：
    测试智能客服流程时，不应该每次都调用真实大模型。
    fake 模型可以让测试稳定、快速、低成本，也能避免泄露真实 API key。
    """

    def __init__(self, model: str = "fake-chat-model", response: str | None = None) -> None:
        """
        初始化 fake 模型。

        参数：
            model: 模型名，只用于生成测试回复和调试展示。
            response: 可选固定回复；不传时使用默认中文测试回复。
        """
        self.model = model
        self.response = response or f"这是 {model} 的测试回复。"
        self.calls: list[Any] = []

    def invoke(self, messages: Any) -> str:
        """
        记录调用输入并返回固定测试回复。

        参数：
            messages: 调用方传入的消息，可以是字符串、列表或 LangChain 消息对象。

        返回：
            str：固定测试回复。

        调试建议：
            查看 self.calls 可以确认业务代码是否真的调用了模型，以及传入了什么内容。
        """
        self.calls.append(messages)
        return self.response