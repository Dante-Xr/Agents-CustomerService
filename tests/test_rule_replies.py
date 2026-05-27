"""
开发日期：2026-05-27
版本号：v0.1.0
关联任务：阶段 8 - 低 token 规则引擎
功能变化：
1. 新增问候、感谢、结束语不调用 LLM 的规则测试。
2. 新增缺少订单号、未登录查订单不调用 LLM 的规则测试。
3. 新增商品、订单、物流字段齐全时直接规则回复测试。
4. 新增模糊问题进入 LLM 流程测试。
"""

from src.customer_service.rules.intents import RuleIntent
from src.customer_service.rules.router import RuleRouter


def test_greeting_thanks_and_goodbye_do_not_call_llm() -> None:
    """问候、感谢、结束语应该直接规则回复。"""
    router = RuleRouter()

    greeting = router.route(message="你好", context={})
    thanks = router.route(message="谢谢", context={})
    goodbye = router.route(message="再见", context={})

    assert greeting.intent == RuleIntent.GREETING
    assert thanks.intent == RuleIntent.THANKS
    assert goodbye.intent == RuleIntent.GOODBYE
    assert greeting.llm_used is False
    assert thanks.llm_used is False
    assert goodbye.llm_used is False


def test_missing_order_id_does_not_call_llm() -> None:
    """查订单但缺少订单号时应该直接追问订单号。"""
    router = RuleRouter()

    result = router.route(message="帮我查一下订单", context={"is_logged_in": True})

    assert result.intent == RuleIntent.MISSING_ORDER_ID
    assert result.llm_used is False
    assert "订单号" in result.answer


def test_guest_order_query_does_not_call_llm() -> None:
    """未登录用户查订单时应该提示先登录，不调用 LLM。"""
    router = RuleRouter()

    result = router.route(
        message="我的订单到哪了",
        context={"is_logged_in": False, "order_id": "A1001"},
    )

    assert result.intent == RuleIntent.LOGIN_REQUIRED
    assert result.llm_used is False
    assert "登录" in result.answer


def test_order_status_with_complete_fields_does_not_call_llm() -> None:
    """订单字段齐全时应该直接规则回复。"""
    router = RuleRouter()

    result = router.route(
        message="我的订单状态",
        context={
            "is_logged_in": True,
            "order_id": "A1001",
            "order_status": "已发货",
        },
    )

    assert result.intent == RuleIntent.ORDER_STATUS
    assert result.llm_used is False
    assert result.answer == "您的订单 A1001 当前状态是：已发货。"


def test_shipping_status_with_complete_fields_does_not_call_llm() -> None:
    """物流字段齐全时应该直接规则回复。"""
    router = RuleRouter()

    result = router.route(
        message="物流到哪了",
        context={
            "is_logged_in": True,
            "order_id": "A1001",
            "shipping_status": "运输中",
            "tracking_number": "SF123456",
        },
    )

    assert result.intent == RuleIntent.SHIPPING_STATUS
    assert result.llm_used is False
    assert "SF123456" in result.answer
    assert "运输中" in result.answer


def test_product_info_with_complete_fields_does_not_call_llm() -> None:
    """商品字段齐全时应该直接规则回复。"""
    router = RuleRouter()

    result = router.route(
        message="这个商品多少钱",
        context={"product_name": "便携咖啡杯", "product_price": "99 元", "stock_status": "有货"},
    )

    assert result.intent == RuleIntent.PRODUCT_INFO
    assert result.llm_used is False
    assert result.answer == "便携咖啡杯 当前价格是 99 元，库存状态：有货。"


def test_ambiguous_question_enters_llm_flow() -> None:
    """模糊问题应该进入 LLM 流程。"""
    router = RuleRouter()

    result = router.route(message="我想了解一下你们品牌的理念", context={})

    assert result.intent == RuleIntent.LLM_REQUIRED
    assert result.llm_used is True
    assert result.answer == ""