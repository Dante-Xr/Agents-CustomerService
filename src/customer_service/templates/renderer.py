"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 7 - 回复模板系统
功能变化：
1. 新增 {{ field }} 模板变量提取。
2. 新增模板变量渲染函数。
3. 为模板发布字段校验和回复渲染提供底层工具。
"""

from __future__ import annotations

import re
from collections.abc import Mapping

_VARIABLE_PATTERN = re.compile(r"{{\s*([A-Za-z_][A-Za-z0-9_]*)\s*}}")


def extract_template_fields(template: str) -> set[str]:
    """提取模板中使用的变量字段。"""
    return set(_VARIABLE_PATTERN.findall(template))


def render_template(template: str, context: Mapping[str, object]) -> str:
    """使用 context 替换模板中的 {{ field }} 变量。"""

    def replace(match: re.Match[str]) -> str:
        field_name = match.group(1)
        value = context.get(field_name, "")
        return str(value)

    return _VARIABLE_PATTERN.sub(replace, template)