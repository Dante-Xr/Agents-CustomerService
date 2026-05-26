"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 7 - 回复模板系统
功能变化：
1. 新增模板变量提取学习镜像。
2. 新增模板变量渲染学习镜像。
3. 解释正则如何识别 {{ field }} 占位符。
"""

from __future__ import annotations

import re
from collections.abc import Mapping

# 该正则识别类似 {{ order_id }} 的变量。
# 变量名必须以字母或下划线开头，后续可以包含字母、数字和下划线。
_VARIABLE_PATTERN = re.compile(r"{{\s*([A-Za-z_][A-Za-z0-9_]*)\s*}}")


def extract_template_fields(template: str) -> set[str]:
    """
    提取模板中使用的变量字段。

    参数：
        template: 模板文本。

    返回：
        set[str]：模板中出现过的字段名集合。

    调试建议：
        发布模板前可以打印这个结果，确认模板没有引用 denylist 字段。
    """
    return set(_VARIABLE_PATTERN.findall(template))


def render_template(template: str, context: Mapping[str, object]) -> str:
    """
    使用 context 替换模板中的 {{ field }} 变量。

    参数：
        template: 模板文本。
        context: 字段值映射。

    返回：
        str：渲染后的回复文本。
    """

    def replace(match: re.Match[str]) -> str:
        field_name = match.group(1)
        value = context.get(field_name, "")
        return str(value)

    return _VARIABLE_PATTERN.sub(replace, template)