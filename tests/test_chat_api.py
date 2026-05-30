"""
开发日期：2026-05-27
版本号：v0.1.0
关联任务：阶段 9 - Chat API
功能变化：
1. 新增 POST /v1/chat 标准响应测试。
2. 新增规则命中时不调用 LLM 测试。
3. 新增上下文为空时不编造订单或退款结果测试。
4. 新增 LLM 超时时 fallback 测试。
"""

from fastapi.testclient import TestClient

from src.customer_service.api.chat import create_chat_router
from src.customer_service.main import app
from src.customer_service.schemas.chat import AnswerMode
from src.customer_service.service.customer_agent import CustomerAgent


class TimeoutLLM:
    """测试用超时 LLM。"""

    def invoke(self, messages):
        """模拟 LLM 超时。"""
        raise TimeoutError("llm timeout")


class EchoLLM:
    """测试用回声 LLM。"""

    def invoke(self, messages):
        """返回固定 LLM 回复。"""
        return "这是 LLM 生成的回复。"


def test_chat_api_returns_standard_structure() -> None:
    """POST /v1/chat 应该返回标准响应结构。"""
    client = TestClient(app)

    response = client.post(
        "/v1/chat",
        json={"tenant_id": "tenant-a", "message": "你好", "context": {}, "locale": "zh-CN"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["data"]["answer"]
    assert payload["data"]["answer_mode"] == AnswerMode.RULE.value
    assert payload["data"]["llm_used"] is False
    assert payload["data"]["intent"] == "greeting"


def test_rule_reply_does_not_call_llm() -> None:
    """规则命中时应该直接返回，不调用 LLM。"""
    agent = CustomerAgent(llm=TimeoutLLM())

    result = agent.chat(tenant_id="tenant-a", message="谢谢", context={}, locale="zh-CN")

    assert result.answer_mode == AnswerMode.RULE
    assert result.llm_used is False
    assert "不用谢" in result.answer


def test_empty_context_does_not_fabricate_order_or_refund_result() -> None:
    """上下文为空时不应该编造订单或退款结果。"""
    agent = CustomerAgent(llm=EchoLLM())

    result = agent.chat(
        tenant_id="tenant-a",
        message="我的订单退款了吗",
        context={},
        locale="zh-CN",
    )

    assert result.answer_mode == AnswerMode.RULE
    assert result.llm_used is False
    assert "订单号" in result.answer
    assert "已退款" not in result.answer
    assert "已发货" not in result.answer


def test_llm_timeout_returns_fallback() -> None:
    """LLM 超时时应该返回 fallback，不抛出内部异常。"""
    agent = CustomerAgent(llm=TimeoutLLM())

    result = agent.chat(
        tenant_id="tenant-a",
        message="我想了解你们品牌理念",
        context={},
        locale="zh-CN",
    )

    assert result.answer_mode == AnswerMode.FALLBACK
    assert result.llm_used is True
    assert "暂时无法生成完整回复" in result.answer


def test_custom_chat_router_can_use_injected_agent() -> None:
    """Chat router 应该支持注入 agent，便于测试和后续依赖替换。"""
    client = TestClient(create_chat_router(CustomerAgent(llm=EchoLLM())))

    response = client.post(
        "/v1/chat",
        json={"tenant_id": "tenant-a", "message": "品牌理念", "context": {}, "locale": "zh-CN"},
    )

    assert response.status_code == 200
    assert response.json()["data"]["answer_mode"] == AnswerMode.LLM.value
    assert response.json()["data"]["llm_used"] is True


def test_chat_api_queues_llm_required_request_when_queue_is_injected() -> None:
    """???????? LLM ??????????? task_id?"""
    from src.customer_service.concurrency.queue import InMemoryTaskQueue
    from src.customer_service.concurrency.task_store import InMemoryTaskStore

    queue = InMemoryTaskQueue(
        store=InMemoryTaskStore(),
        max_global_queue_size=10,
        max_tenant_queue_size=5,
    )
    client = TestClient(create_chat_router(CustomerAgent(llm=TimeoutLLM()), task_queue=queue))

    response = client.post(
        "/v1/chat",
        json={"tenant_id": "tenant-a", "message": "????", "context": {}, "locale": "zh-CN"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["data"]["answer_mode"] == "queued"
    assert payload["data"]["llm_used"] is False
    assert payload["data"]["task_id"].startswith("task_")
    assert payload["data"]["queue_position"] == 1
