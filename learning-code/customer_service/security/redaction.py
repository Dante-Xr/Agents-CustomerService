"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 4 - 安全与脱敏
功能变化：
1. 新增敏感文本脱敏学习镜像。
2. 解释邮箱、手机号、地址、支付流水、API key 的正则遮罩策略。

学习说明：
脱敏不是权限系统的替代品，但它能降低日志、prompt、错误响应里的数据泄露风险。
本阶段先用正则处理常见文本；后续可以根据结构化字段做更精确的脱敏。
"""

from __future__ import annotations

import re

_REDACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[EMAIL]"),
    (re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"), "[PHONE]"),
    (re.compile(r"(?:pay|pi|ch|txn)_[A-Za-z0-9_\-]{10,}"), "[PAYMENT_ID]"),
    (re.compile(r"(?:sk|pk|api|key)[-_](?:live|test)?[-_A-Za-z0-9]{10,}", re.IGNORECASE), "[API_KEY]"),
    (re.compile(r"[\u4e00-\u9fa5]{2,}(?:省|市|区|县|镇|街道|路|园)[\u4e00-\u9fa5A-Za-z0-9号栋单元室\-]{2,}"), "[ADDRESS]"),
)


def redact_sensitive_text(text: str) -> str:
    """
    遮罩文本中的常见敏感信息。

    参数：
        text: 需要写入日志、prompt 或返回前处理的原始文本。

    返回：
        str：敏感信息被占位符替换后的文本。

    调试建议：
        如果某类信息没有被遮罩，先添加最小复现文本，再补充对应正则测试。
    """
    redacted = text
    for pattern, placeholder in _REDACTION_PATTERNS:
        redacted = pattern.sub(placeholder, redacted)
    return redacted