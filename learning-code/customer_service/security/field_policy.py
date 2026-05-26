"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 4 - 安全与脱敏
功能变化：
1. 新增字段策略学习镜像。
2. 解释 allowlist / denylist 如何保护模板变量。

学习说明：
模板化回复可以引用宿主站字段，但必须限制字段范围。
allowlist 表示允许模板使用的字段；denylist 表示绝对禁止使用的字段。
当字段同时出现在两边时，denylist 优先。
"""

from __future__ import annotations


class FieldPolicyError(ValueError):
    """
    模板字段违反 allowlist / denylist 策略时抛出的异常。

    学习说明：
    这里继承 ValueError，因为错误来自输入字段集合不符合规则。
    """


def validate_template_fields(
    used_fields: set[str],
    allowlist_fields: set[str],
    denylist_fields: set[str],
) -> None:
    """
    校验模板引用字段是否符合安全策略。

    参数：
        used_fields: 模板实际引用的字段集合。
        allowlist_fields: 允许模板使用的字段集合。
        denylist_fields: 禁止模板使用的字段集合。

    异常：
        FieldPolicyError：引用 denylist 字段，或引用 allowlist 之外的字段。

    调试建议：
        先检查报错字段是否真的需要出现在客服回复中。
        如果需要，应该从宿主站传入安全加工后的字段，而不是直接开放敏感字段。
    """
    denied = used_fields & denylist_fields
    if denied:
        fields = ", ".join(sorted(denied))
        raise FieldPolicyError(f"template uses denylist fields: {fields}")

    outside_allowlist = used_fields - allowlist_fields
    if outside_allowlist:
        fields = ", ".join(sorted(outside_allowlist))
        raise FieldPolicyError(f"template uses fields outside allowlist: {fields}")