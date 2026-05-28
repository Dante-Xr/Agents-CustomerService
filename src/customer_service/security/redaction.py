"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 4 - 安全与脱敏
功能变化：
1. 新增邮箱、手机号、地址、支付流水和 API key 文本脱敏。
2. 为日志、模板和 LLM prompt 输入提供统一脱敏入口。
"""

from __future__ import annotations

import re

_REDACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[EMAIL]"),
    (re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"), "[PHONE]"),
    (re.compile(r"(?:pay|pi|ch|txn)_[A-Za-z0-9_\-]{10,}"), "[PAYMENT_ID]"),
    (
        re.compile(r"(?:sk|pk|api|key)[-_](?:live|test)?[-_A-Za-z0-9]{10,}", re.IGNORECASE),
        "[API_KEY]",
    ),
    (
        re.compile(
            r"[\u4e00-\u9fa5]{2,}"
            r"(?:\u7701|\u5e02|\u533a|\u53bf|\u9547|\u8857\u9053|\u8def|\u56ed)"
            r"[\u4e00-\u9fa5A-Za-z0-9\u53f7\u680b\u5355\u5143\u5ba4\-]{2,}"
        ),
        "[ADDRESS]",
    ),
)


def redact_sensitive_text(text: str) -> str:
    """遮罩文本中的常见敏感信息。"""
    redacted = text
    for pattern, placeholder in _REDACTION_PATTERNS:
        redacted = pattern.sub(placeholder, redacted)
    return redacted
