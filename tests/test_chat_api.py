"""
开发日期：2026-06-02
版本号：v0.2.2
关联任务：v0.2.2 综合测试适配
功能变化：
1. POST /v1/chat 标准响应测试。
2. 规则命中时不调用 LLM 测试。
3. 上下文为空时不编造订单或退款结果测试。
4. LLM 超时时 fallback 测试。
5. v0.2.2: 适配认证基线，测试携带 Bearer Token。
"""

import logging

from fastapi.testclient import TestClient

from src.customer_service.api.chat import create_chat_router
from src.customer_service.knowledge.models import KnowledgeEntry
from src.customer_service.main import app
from src.customer_service.schemas.chat import AnswerMode
from src.customer_service.service.customer_agent import CustomerAgent
from src.customer_service.service.llm_tracing import InMemoryLLMTraceSink
from src.customer_service.templates.models import RenderedTemplate

# v0.2.2: 本地开发默认 token
AUTH_HEADERS = {"Authorization": "Bearer local-dev-token"}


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


class TrackingLLM(EchoLLM):
    """可统计调用次数的测试 LLM。"""

    def __init__(self) -> None:
        self.calls = 0

    def invoke(self, messages):
        self.calls += 1
        return super().invoke(messages)


class StaticTemplateService:
    """测试用模板服务。"""

    def __init__(self, rendered: RenderedTemplate) -> None:
        self.rendered = rendered

    def render_exact_reply(self, **kwargs) -> RenderedTemplate:
        return self.rendered


class StaticKnowledgeService:
    """测试用知识库服务。"""

    def __init__(self, entries: list[KnowledgeEntry]) -> None:
        self.entries = entries

    def search(self, **kwargs) -> list[KnowledgeEntry]:
        return self.entries


def test_chat_api_returns_standard_structure() -> None:
    """POST /v1/chat 应该返回标准响应结构，v0.2.2 需要 Bearer Token。"""
    client = TestClient(app)

    response = client.post(
        "/v1/chat",
        json={"tenant_id": "tenant-a", "message": "你好", "context": {}, "locale": "zh-CN"},
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["data"]["answer"]
    assert payload["data"]["answer_mode"] == AnswerMode.RULE.value
    assert payload["data"]["llm_used"] is False
    assert payload["data"]["intent"] == "greeting"


def test_chat_api_writes_sanitized_audit_log(caplog) -> None:
    """Chat API 应记录脱敏审计日志，不写入用户消息或 token。"""
    caplog.set_level(logging.INFO, logger="customer_service.chat.audit")
    client = TestClient(app)

    response = client.post(
        "/v1/chat",
        json={
            "tenant_id": "tenant-a",
            "message": "我的手机号是 13800138000",
            "context": {},
            "locale": "zh-CN",
        },
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200
    messages = "\n".join(record.getMessage() for record in caplog.records)
    assert "action=chat.request" in messages
    assert "result=success" in messages
    assert "answer_mode=llm" in messages
    assert "intent=llm_required" in messages
    assert "tenant_id=tenant-a" in messages
    assert "13800138000" not in messages
    assert "local-dev-token" not in messages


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


def test_llm_tracing_records_metadata_without_raw_sensitive_payload() -> None:
    """v0.2.4: LLM tracing 只记录脱敏元数据，不保存原始 message/context。"""
    trace_sink = InMemoryLLMTraceSink()
    agent = CustomerAgent(llm=EchoLLM(), llm_trace_sink=trace_sink)

    result = agent.chat(
        tenant_id="tenant-a",
        message="品牌理念，我的邮箱是 user@example.com",
        context={"password": "secret", "phone": "13800138000"},
        locale="zh-CN",
    )

    assert result.answer_mode == AnswerMode.LLM
    assert len(trace_sink.events) == 1
    event = trace_sink.events[0]
    assert event.provider == "unknown"
    assert event.model == "unknown"
    assert event.answer_mode == AnswerMode.LLM.value
    assert event.intent == "llm_required"
    assert event.latency_ms >= 0
    assert event.message_preview == "品牌理念，我的邮箱是 [EMAIL]"
    assert "user@example.com" not in event.message_preview
    assert "13800138000" not in str(event.context_preview)
    assert "secret" not in str(event.context_preview)


def test_agent_pipeline_uses_template_before_knowledge_and_llm() -> None:
    """v0.2.4: 主链路应按 rule -> template 顺序短路，不调用知识库和 LLM。"""
    llm = TrackingLLM()
    agent = CustomerAgent(
        llm=llm,
        template_service=StaticTemplateService(
            RenderedTemplate(answer="模板回复", template_id="tpl-1", llm_used=False)
        ),
        knowledge_service=StaticKnowledgeService(
            [
                KnowledgeEntry(
                    tenant_id="tenant-a",
                    title="品牌理念",
                    content="知识库回复",
                    tags=["brand"],
                ).publish()
            ]
        ),
    )

    result = agent.chat(
        tenant_id="tenant-a",
        message="品牌理念",
        context={},
        locale="zh-CN",
    )

    assert result.answer_mode == AnswerMode.TEMPLATE
    assert result.answer == "模板回复"
    assert llm.calls == 0
    assert agent.last_pipeline_steps == ["rule", "template"]


def test_agent_pipeline_uses_knowledge_before_llm_when_template_misses() -> None:
    """v0.2.4: 模板未命中时应查询知识库，命中后不调用 LLM。"""
    llm = TrackingLLM()
    entry = KnowledgeEntry(
        tenant_id="tenant-a",
        title="品牌理念",
        content="我们坚持长期主义。",
        tags=["brand"],
    ).publish()
    agent = CustomerAgent(
        llm=llm,
        template_service=StaticTemplateService(RenderedTemplate(answer="", llm_used=False)),
        knowledge_service=StaticKnowledgeService([entry]),
    )

    result = agent.chat(
        tenant_id="tenant-a",
        message="品牌理念",
        context={},
        locale="zh-CN",
    )

    assert result.answer_mode == AnswerMode.KNOWLEDGE
    assert result.llm_used is False
    assert "我们坚持长期主义。" in result.answer
    assert result.knowledge_sources == [entry.id]
    assert llm.calls == 0
    assert agent.last_pipeline_steps == ["rule", "template", "knowledge"]


def test_custom_chat_router_can_use_injected_agent() -> None:
    """Chat router 应该支持注入 agent，便于测试和后续依赖替换。v0.2.2: 需要 Bearer Token。"""
    router_app = create_chat_router(CustomerAgent(llm=EchoLLM()))
    router_app.state.service_token = AUTH_HEADERS["Authorization"].split(" ")[1]
    client = TestClient(router_app)

    response = client.post(
        "/v1/chat",
        json={"tenant_id": "tenant-a", "message": "品牌理念", "context": {}, "locale": "zh-CN"},
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200
    assert response.json()["data"]["answer_mode"] == AnswerMode.LLM.value
    assert response.json()["data"]["llm_used"] is True


def test_chat_api_queues_llm_required_request_when_queue_is_injected() -> None:
    """注入队列后需要 LLM 的请求应返回 queued 状态和 task_id。v0.2.2: 需要 Bearer Token。"""
    from src.customer_service.concurrency.queue import InMemoryTaskQueue
    from src.customer_service.concurrency.task_store import InMemoryTaskStore

    queue = InMemoryTaskQueue(
        store=InMemoryTaskStore(),
        max_global_queue_size=10,
        max_tenant_queue_size=5,
    )
    router_app = create_chat_router(CustomerAgent(llm=TimeoutLLM()), task_queue=queue)
    router_app.state.service_token = AUTH_HEADERS["Authorization"].split(" ")[1]
    client = TestClient(router_app)

    response = client.post(
        "/v1/chat",
        json={"tenant_id": "tenant-a", "message": "品牌理念", "context": {}, "locale": "zh-CN"},
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["data"]["answer_mode"] == "queued"
    assert payload["data"]["llm_used"] is False
    assert payload["data"]["task_id"].startswith("task_")
    assert payload["data"]["queue_position"] == 1
