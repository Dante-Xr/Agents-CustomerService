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


def test_chat_identity_fields_must_be_complete_and_nonblank() -> None:
    """部分身份标识或空白标识应拒绝，完整及旧版请求保持兼容。"""
    from itertools import combinations

    client = TestClient(app)
    base = {"tenant_id": "tenant-a", "message": "你好"}
    identity = {"customer_id": "buyer", "conversation_id": "conversation", "message_id": "msg"}
    for count in (1, 2):
        for names in combinations(identity, count):
            body = {**base, **{name: identity[name] for name in names}}
            assert client.post("/v1/chat", json=body, headers=AUTH_HEADERS).status_code == 422
    for name in identity:
        body = {**base, **identity, name: "  "}
        assert client.post("/v1/chat", json=body, headers=AUTH_HEADERS).status_code == 422
    assert client.post("/v1/chat", json=base, headers=AUTH_HEADERS).status_code == 200
    complete = client.post("/v1/chat", json={**base, **identity}, headers=AUTH_HEADERS)
    assert complete.status_code == 200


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


def test_sync_chat_model_error_returns_safe_fallback() -> None:
    """供应商异常不应导致请求崩溃，也不能将异常中的密钥暴露给买家。"""
    class FailingModel:
        def invoke(self, messages):
            raise RuntimeError("upstream failed api_key=secret-value")

    app = create_chat_router(CustomerAgent(llm=FailingModel()))
    app.state.service_token = AUTH_HEADERS["Authorization"].split(" ")[1]
    response = TestClient(app).post(
        "/v1/chat",
        json={"tenant_id": "tenant-a", "message": "品牌理念"},
        headers=AUTH_HEADERS,
    )
    assert response.status_code == 200
    assert response.json()["data"]["answer_mode"] == "fallback"
    assert "secret-value" not in response.text


def test_chat_redis_failure_returns_readable_fallback() -> None:
    """Redis 不可用时，买家应收到可阅读的提示。"""
    from src.customer_service.concurrency.degradation import DegradationPolicy
    from src.customer_service.concurrency.redis_client import RedisHealth, RedisHealthStatus

    app = create_chat_router(
        CustomerAgent(llm=TimeoutLLM()),
        degradation_policy=DegradationPolicy(),
        redis_health=RedisHealth(RedisHealthStatus.UNAVAILABLE, "unavailable"),
    )
    app.state.service_token = AUTH_HEADERS["Authorization"].split(" ")[1]
    response = TestClient(app).post(
        "/v1/chat",
        json={"tenant_id": "tenant-a", "message": "品牌理念"},
        headers=AUTH_HEADERS,
    )
    assert response.status_code == 200
    assert response.json()["data"]["answer"] == "系统暂时繁忙，请稍后重试或联系人工客服。"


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


def test_model_and_trace_redact_nested_sensitive_fields() -> None:
    """模型输入与追踪数据都应遮罩列表内凭据和个人信息。"""
    from src.customer_service.llm.base import FakeChatModel

    model = FakeChatModel()
    trace_sink = InMemoryLLMTraceSink()
    agent = CustomerAgent(llm=model, llm_trace_sink=trace_sink)
    context = {
        "items": [
            {"apiKey": "key-inside-list", "nested": {"Authorization": "Bearer confidential"}},
            "联系 alice@example.com 或 13812345678",
        ],
        "order_id": "order-123",
    }
    agent.chat(tenant_id="tenant-a", message="品牌理念，邮箱 alice@example.com", context=context)
    payload = model.calls[0]
    trace = trace_sink.events[0]
    for result in (str(payload), str(trace)):
        assert "key-inside-list" not in result
        assert "Bearer confidential" not in result
        assert "alice@example.com" not in result
        assert "13812345678" not in result
    assert payload["context"]["order_id"] == "order-123"
    assert context["items"][0]["apiKey"] == "key-inside-list"


def test_chat_rejects_credentials_before_queue_or_rule(caplog) -> None:
    """凭据不能进入直答登记、排队、响应或日志。"""
    from src.customer_service.concurrency.queue import InMemoryTaskQueue
    from src.customer_service.concurrency.task_store import InMemoryTaskStore

    queue = InMemoryTaskQueue(store=InMemoryTaskStore(), max_global_queue_size=10,
                              max_tenant_queue_size=10)
    app = create_chat_router(CustomerAgent(llm=TimeoutLLM()), task_queue=queue)
    app.state.service_token = AUTH_HEADERS["Authorization"].split(" ")[1]
    client = TestClient(app)
    common = {"tenant_id": "tenant-a", "customer_id": "buyer", "conversation_id": "conv",
              "message_id": "msg", "message": "谢谢"}
    for body in (
        {**common, "context": {"items": [{"accessToken": "private-value"}]}},
        {**common, "message": "品牌理念 Bearer abcdefghijklmnop"},
    ):
        response = client.post("/v1/chat", json=body, headers=AUTH_HEADERS)
        assert response.status_code == 400
        assert "private-value" not in response.text
        assert "abcdefghijklmnop" not in response.text
    assert "private-value" not in caplog.text
    assert "abcdefghijklmnop" not in caplog.text
    assert queue.queue_length() == 0
    assert len(queue.store._tasks) == 0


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


def test_queued_requests_without_message_identity_do_not_share_task() -> None:
    """缺少可信消息标识时，相同文本不得跨请求复用任务。"""
    from src.customer_service.concurrency.queue import InMemoryTaskQueue
    from src.customer_service.concurrency.task_store import InMemoryTaskStore

    queue = InMemoryTaskQueue(store=InMemoryTaskStore(), max_global_queue_size=10,
                              max_tenant_queue_size=10)
    app = create_chat_router(CustomerAgent(llm=TimeoutLLM()), task_queue=queue)
    app.state.service_token = AUTH_HEADERS["Authorization"].split(" ")[1]
    client = TestClient(app)
    body = {"tenant_id": "tenant-a", "message": "品牌理念", "context": {}}
    first = client.post("/v1/chat", json=body, headers=AUTH_HEADERS).json()
    second = client.post("/v1/chat", json=body, headers=AUTH_HEADERS).json()
    assert first["data"]["task_id"] != second["data"]["task_id"]


def test_queued_message_identity_scopes_retries_to_conversation_and_customer() -> None:
    """同一消息可重试，其他顾客或会话不得复用该任务。"""
    from src.customer_service.concurrency.queue import InMemoryTaskQueue
    from src.customer_service.concurrency.task_store import InMemoryTaskStore

    queue = InMemoryTaskQueue(store=InMemoryTaskStore(), max_global_queue_size=10,
                              max_tenant_queue_size=10)
    app = create_chat_router(CustomerAgent(llm=TimeoutLLM()), task_queue=queue)
    app.state.service_token = AUTH_HEADERS["Authorization"].split(" ")[1]
    client = TestClient(app)
    body = {"tenant_id": "tenant-a", "message": "品牌理念", "customer_id": "buyer-a",
            "conversation_id": "conv-a", "message_id": "msg-a"}
    def submit(payload):
        return client.post("/v1/chat", json=payload, headers=AUTH_HEADERS).json()["data"]["task_id"]
    first = submit(body)
    assert submit(body) == first
    assert submit({**body, "customer_id": "buyer-b"}) != first
    assert submit({**body, "conversation_id": "conv-b"}) != first
    assert submit({**body, "message_id": "msg-b"}) != first


def test_queued_message_identity_rejects_changed_payload() -> None:
    """相同标识只允许重试相同的正文、语言及上下文。"""
    from src.customer_service.concurrency.queue import InMemoryTaskQueue
    from src.customer_service.concurrency.task_store import InMemoryTaskStore

    queue = InMemoryTaskQueue(
        store=InMemoryTaskStore(), max_global_queue_size=10, max_tenant_queue_size=10
    )
    app = create_chat_router(CustomerAgent(llm=TimeoutLLM()), task_queue=queue)
    app.state.service_token = AUTH_HEADERS["Authorization"].split(" ")[1]
    client = TestClient(app)
    body = {
        "tenant_id": "tenant-a", "message": "品牌理念", "customer_id": "buyer-a",
        "conversation_id": "conv-a", "message_id": "msg-a", "locale": "zh-CN",
        "context": {"order_id": "order-1", "nested": {"a": 1, "b": 2}},
    }
    first = client.post("/v1/chat", json=body, headers=AUTH_HEADERS)
    assert first.status_code == 200
    equivalent = {**body, "context": {"nested": {"b": 2, "a": 1}, "order_id": "order-1"}}
    assert client.post("/v1/chat", json=equivalent, headers=AUTH_HEADERS).json()["data"][
        "task_id"
    ] == first.json()["data"]["task_id"]
    for changed in (
        {**body, "message": "品牌故事"},
        {**body, "locale": "en-US"},
        {**body, "context": {"order_id": "order-2"}},
    ):
        response = client.post("/v1/chat", json=changed, headers=AUTH_HEADERS)
        assert response.status_code == 409
        assert "order-1" not in response.text
    assert queue.queue_length() == 1


def test_rule_reply_and_queued_path_share_message_identity() -> None:
    """规则直答与排队请求必须共享同一消息标识并拒绝不同载荷。"""
    from src.customer_service.concurrency.queue import InMemoryTaskQueue
    from src.customer_service.concurrency.task_store import InMemoryTaskStore

    queue = InMemoryTaskQueue(
        store=InMemoryTaskStore(), max_global_queue_size=10, max_tenant_queue_size=10
    )
    app = create_chat_router(CustomerAgent(llm=TimeoutLLM()), task_queue=queue)
    app.state.service_token = AUTH_HEADERS["Authorization"].split(" ")[1]
    client = TestClient(app)
    body = {"tenant_id": "tenant-a", "customer_id": "buyer", "conversation_id": "conv",
            "message_id": "msg", "message": "谢谢"}
    first = client.post("/v1/chat", json=body, headers=AUTH_HEADERS)
    assert first.json()["data"]["answer_mode"] == "rule"
    assert client.post("/v1/chat", json=body, headers=AUTH_HEADERS).json() == first.json()
    assert client.post("/v1/chat", json={**body, "message": "品牌理念"},
                       headers=AUTH_HEADERS).status_code == 409
    assert queue.queue_length() == 0

    queued = {**body, "message_id": "queued", "message": "品牌理念"}
    assert client.post("/v1/chat", json=queued, headers=AUTH_HEADERS).json()["data"][
        "answer_mode"
    ] == "queued"
    assert client.post("/v1/chat", json={**queued, "message": "谢谢"},
                       headers=AUTH_HEADERS).status_code == 409
    assert queue.queue_length() == 1


def test_queue_lost_response_returns_503_and_retry_reuses_task(caplog) -> None:
    """入队后连接异常时不得伪造最终答复；同消息重试应复用原任务。"""
    from src.customer_service.concurrency.queue import InMemoryTaskQueue
    from src.customer_service.concurrency.task_store import InMemoryTaskStore

    class LostResponseQueue(InMemoryTaskQueue):
        fail_once = True

        def enqueue(self, **kwargs):
            decision = super().enqueue(**kwargs)
            if self.fail_once:
                self.fail_once = False
                raise ConnectionError("redis://user:secret@example.invalid")
            return decision

    queue = LostResponseQueue(
        store=InMemoryTaskStore(), max_global_queue_size=10, max_tenant_queue_size=10
    )
    app = create_chat_router(CustomerAgent(llm=TimeoutLLM()), task_queue=queue)
    app.state.service_token = AUTH_HEADERS["Authorization"].split(" ")[1]
    client = TestClient(app)
    body = {"tenant_id": "tenant-a", "customer_id": "buyer", "conversation_id": "conv",
            "message_id": "msg", "message": "品牌理念"}
    first = client.post("/v1/chat", json=body, headers=AUTH_HEADERS)
    assert first.status_code == 503
    assert "secret" not in first.text
    assert "secret" not in caplog.text
    retry = client.post("/v1/chat", json=body, headers=AUTH_HEADERS)
    assert retry.status_code == 200
    assert retry.json()["data"]["answer_mode"] == "queued"
    assert queue.queue_length() == 1


def test_direct_reply_storage_failure_is_not_delivered() -> None:
    """直答登记失败时不返回看似成功的回复，避免重试时重复交付。"""
    from src.customer_service.concurrency.queue import InMemoryTaskQueue
    from src.customer_service.concurrency.task_store import InMemoryTaskStore

    class FailingQueue(InMemoryTaskQueue):
        def reserve_direct(self, **kwargs):
            raise ConnectionError("sensitive-redis-address")

    queue = FailingQueue(store=InMemoryTaskStore(), max_global_queue_size=10,
                         max_tenant_queue_size=10)
    app = create_chat_router(CustomerAgent(llm=TimeoutLLM()), task_queue=queue)
    app.state.service_token = AUTH_HEADERS["Authorization"].split(" ")[1]
    response = TestClient(app).post(
        "/v1/chat", headers=AUTH_HEADERS,
        json={"tenant_id": "tenant-a", "customer_id": "buyer", "conversation_id": "conv",
              "message_id": "msg", "message": "谢谢"},
    )
    assert response.status_code == 503
    assert "sensitive-redis-address" not in response.text


def test_metrics_failure_does_not_break_queue_rejection(caplog) -> None:
    """排队已满且指标不可用时，仍返回可用的降级结果。"""
    from src.customer_service.concurrency.queue import InMemoryTaskQueue
    from src.customer_service.concurrency.task_store import InMemoryTaskStore

    class BrokenMetrics:
        def increment(self, name):
            raise ConnectionError("sensitive-metrics-url")

    queue = InMemoryTaskQueue(store=InMemoryTaskStore(), max_global_queue_size=1,
                              max_tenant_queue_size=1)
    queue.enqueue(tenant_id="tenant-a", message="first", context={}, idempotency_key="first")
    app = create_chat_router(CustomerAgent(llm=TimeoutLLM()), task_queue=queue,
                             metrics=BrokenMetrics())
    app.state.service_token = AUTH_HEADERS["Authorization"].split(" ")[1]
    response = TestClient(app).post("/v1/chat", headers=AUTH_HEADERS,
                                   json={"tenant_id": "tenant-a", "message": "品牌理念"})
    assert response.status_code == 200
    assert response.json()["data"]["answer_mode"] == "fallback"
    assert "sensitive-metrics-url" not in caplog.text


def test_sync_and_queued_chat_preserve_same_context_and_locale() -> None:
    """相同请求经同步及 Worker 处理时，模型应看到相同语言和业务上下文。"""
    from src.customer_service.concurrency.queue import InMemoryTaskQueue
    from src.customer_service.concurrency.task_store import InMemoryTaskStore
    from src.customer_service.concurrency.worker import TaskWorker, WorkerRunResult
    from src.customer_service.llm.base import FakeChatModel

    store = InMemoryTaskStore()
    queue = InMemoryTaskQueue(store=store, max_global_queue_size=10, max_tenant_queue_size=10)
    sync_model = FakeChatModel()
    worker_model = FakeChatModel()
    sync_app = create_chat_router(CustomerAgent(llm=sync_model))
    queued_app = create_chat_router(CustomerAgent(llm=worker_model), task_queue=queue)
    for test_app in (sync_app, queued_app):
        test_app.state.service_token = AUTH_HEADERS["Authorization"].split(" ")[1]
    body = {
        "tenant_id": "tenant-a",
        "message": "品牌理念",
        "locale": "en-US",
        "context": {"locale": "business-value", "product": "shoe"},
    }
    sync_response = TestClient(sync_app).post("/v1/chat", json=body, headers=AUTH_HEADERS)
    queued_response = TestClient(queued_app).post("/v1/chat", json=body, headers=AUTH_HEADERS)
    assert sync_response.status_code == 200
    assert queued_response.json()["data"]["answer_mode"] == "queued"
    worker = TaskWorker(queue=queue, store=store, agent=CustomerAgent(llm=worker_model),
                        result_ttl_seconds=60)
    assert worker.run_once() == WorkerRunResult.PROCESSED
    assert worker_model.calls == sync_model.calls
    assert worker_model.calls[0]["locale"] == "en-US"
    assert worker_model.calls[0]["context"]["locale"] == "business-value"
