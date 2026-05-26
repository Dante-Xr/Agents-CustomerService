"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 4 - 安全与脱敏
功能变化：
1. 新增字段策略错误 FieldPolicyError。
2. 新增模板字段 allowlist / denylist 校验。
3. 防止模板引用密码、API key、支付卡等禁止字段。
"""

from __future__ import annotations


class FieldPolicyError(ValueError):
    """模板字段违反 allowlist / denylist 策略时抛出的异常。"""


def validate_template_fields(
    used_fields: set[str],
    allowlist_fields: set[str],
    denylist_fields: set[str],
) -> None:
    """校验模板引用字段是否符合安全策略。"""
    denied = used_fields & denylist_fields
    if denied:
        fields = ", ".join(sorted(denied))
        raise FieldPolicyError(f"template uses denylist fields: {fields}")

    outside_allowlist = used_fields - allowlist_fields
    if outside_allowlist:
        fields = ", ".join(sorted(outside_allowlist))
        raise FieldPolicyError(f"template uses fields outside allowlist: {fields}")