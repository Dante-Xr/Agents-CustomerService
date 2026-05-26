"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 3 - 多模型工厂
功能变化：
1. 新增 fake LLM 创建测试。
2. 新增 OpenAI、Gemini、DeepSeek、GLM、MiniMax provider 映射测试。
3. 验证测试不依赖真实 API key 和真实网络请求。
"""

import pytest

from src.customer_service.core.config import LLMConfig
from src.customer_service.llm.base import FakeChatModel, LLMProviderError
from src.customer_service.llm.factory import create_chat_model, get_provider_spec


@pytest.mark.parametrize(
    ("provider", "class_name", "openai_compatible"),
    [
        ("openai", "ChatOpenAI", False),
        ("gemini", "ChatGoogleGenerativeAI", False),
        ("deepseek", "ChatOpenAI", True),
        ("glm", "ChatOpenAI", True),
        ("minimax", "ChatOpenAI", True),
    ],
)
def test_provider_mapping_is_explicit(
    provider: str,
    class_name: str,
    openai_compatible: bool,
) -> None:
    """多模型工厂应该明确记录每个 provider 对应的 LangChain 类。"""
    spec = get_provider_spec(provider)

    assert spec.provider == provider
    assert spec.class_name == class_name
    assert spec.openai_compatible is openai_compatible


def test_fake_llm_does_not_require_real_api_key() -> None:
    """测试环境应该可以创建 fake LLM，不依赖真实 API key。"""
    model = create_chat_model(LLMConfig(provider="fake", model="fake-chat-model"))

    assert isinstance(model, FakeChatModel)
    assert model.invoke("你好") == "这是 fake-chat-model 的测试回复。"


def test_unknown_provider_fails_fast() -> None:
    """未知 provider 应该在工厂层明确失败，而不是进入模糊导入错误。"""
    with pytest.raises(LLMProviderError, match="unsupported"):
        create_chat_model(LLMConfig(provider="unknown", model="demo"))