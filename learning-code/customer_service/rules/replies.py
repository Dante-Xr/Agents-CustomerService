"""
开发日期：2026-05-27
版本号：v0.1.0
关联任务：阶段 8 - 低 token 规则引擎
功能变化：
1. 新增固定回复学习镜像。
2. 新增订单、物流、商品规则回复生成函数学习镜像。

学习说明：
replies.py 只负责生成回复文本，不判断应该用哪条规则。
判断逻辑放在 router.py，这样职责更清晰，也更容易测试。
"""

from __future__ import annotations

from collections.abc import Mapping


def greeting_reply() -> str:
    """返回问候回复。"""
    return "您好，我是智能客服，请问有什么可以帮您？"


def thanks_reply() -> str:
    """返回感谢回复。"""
    return "不用谢，很高兴为您服务。"


def goodbye_reply() -> str:
    """返回结束语回复。"""
    return "感谢您的咨询，祝您购物愉快。"


def missing_order_id_reply() -> str:
    """返回缺少订单号追问。"""
    return "请提供订单号后我帮您查询。"


def login_required_reply() -> str:
    """返回未登录查订单提示。"""
    return "为了保护您的订单信息，请先登录后再查询订单。"


def order_status_reply(context: Mapping[str, object]) -> str:
    """
    返回订单状态回复。

    调试建议：
        调用前必须确认 context 中有 order_id 和 order_status，否则会 KeyError。
        这个前置判断由 RuleRouter 负责。
    """
    return f"您的订单 {context['order_id']} 当前状态是：{context['order_status']}。"


def shipping_status_reply(context: Mapping[str, object]) -> str:
    """返回物流状态回复。"""
    return (
        f"您的订单 {context['order_id']} 物流状态是：{context['shipping_status']}，"
        f"物流单号：{context['tracking_number']}。"
    )


def product_info_reply(context: Mapping[str, object]) -> str:
    """返回商品信息回复。"""
    return (
        f"{context['product_name']} 当前价格是 {context['product_price']}，"
        f"库存状态：{context['stock_status']}。"
    )