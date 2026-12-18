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


def test_provider_adapter_supplies_chat_messages_and_extracts_answer(monkeypatch) -> None:
    """真实供应商应收到聊天消息，而不是不受支持的顶层字典。"""
    from types import SimpleNamespace

    class Model:
        def __init__(self, **kwargs):
            pass

        def invoke(self, messages):
            assert isinstance(messages, list)
            assert messages[0][0] == "human"
            assert '"message": "hello"' in messages[0][1]
            return SimpleNamespace(content="实际回复")

    monkeypatch.setattr("src.customer_service.llm.factory._import_model_class", lambda _: Model)
    model = create_chat_model(LLMConfig(provider="openai", model="test"), api_key="test")
    assert model.invoke({"message": "hello", "context": {}}) == "实际回复"


def test_openai_sdk_timeout_is_classified_for_worker() -> None:
    """OpenAI SDK 超时需转换为 Worker 能识别的超时，而非普通失败。"""
    import httpx
    from openai import APITimeoutError

    from src.customer_service.concurrency.queue import InMemoryTaskQueue
    from src.customer_service.concurrency.task_store import InMemoryTaskStore
    from src.customer_service.concurrency.tasks import TaskStatus
    from src.customer_service.concurrency.worker import TaskWorker, WorkerRunResult
    from src.customer_service.llm.base import LangChainChatAdapter
    from src.customer_service.service.customer_agent import CustomerAgent

    class TimeoutModel:
        def invoke(self, messages):
            raise APITimeoutError(request=httpx.Request("POST", "https://example.invalid"))

    store = InMemoryTaskStore()
    queue = InMemoryTaskQueue(store=store, max_global_queue_size=10, max_tenant_queue_size=10)
    decision = queue.enqueue(
        tenant_id="tenant-a", message="brand", context={}, idempotency_key="sdk-timeout"
    )
    model = LangChainChatAdapter(TimeoutModel(), provider="openai", model_name="test")
    worker = TaskWorker(
        queue=queue, store=store, agent=CustomerAgent(llm=model), result_ttl_seconds=60
    )
    assert worker.run_once() == WorkerRunResult.TIMEOUT
    task = store.get_task(tenant_id="tenant-a", task_id=decision.task_id)
    assert task.status == TaskStatus.TIMEOUT
    assert store.get_result(tenant_id="tenant-a", task_id=decision.task_id) is None
