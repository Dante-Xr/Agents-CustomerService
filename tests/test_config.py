"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 2 - 配置系统
功能变化：
1. 新增配置文件读取测试。
2. 新增必要服务 token 校验测试。
3. 验证 LLM、knowledge、template、security 配置字段可读取。
"""

from pathlib import Path

import pytest

from src.customer_service.core.config import load_config
from src.customer_service.core.errors import ConfigError


CONFIG_TEXT = """
service:
  name: customer-service-agent
  version: v0.1.0
  host: 127.0.0.1
  port: 8001
llm:
  provider: deepseek
  model: deepseek-chat
  base_url: https://api.deepseek.com
  timeout_seconds: 30
  max_retries: 3
knowledge:
  local_enabled: true
  host_enabled: true
  host_search_url: https://example.com/api/ai/knowledge/search
templates:
  default_locale: zh-CN
  exact_reply_enabled: true
security:
  bearer_token_env: CUSTOMER_SERVICE_API_TOKEN
  hmac_secret_env: CUSTOMER_SERVICE_HMAC_SECRET
  allowlist_fields:
    - tenant_id
    - order_id
    - order_status
  denylist_fields:
    - password
    - api_key
"""


def write_config(tmp_path: Path) -> Path:
    """写入测试配置文件，并返回文件路径。"""
    config_file = tmp_path / "config.yaml"
    config_file.write_text(CONFIG_TEXT, encoding="utf-8")
    return config_file


def test_load_config_reads_llm_knowledge_template_and_security(tmp_path: Path) -> None:
    """配置系统应该能读取模型、知识库、模板和安全字段。"""
    config = load_config(
        config_file=write_config(tmp_path),
        environ={
            "CUSTOMER_SERVICE_API_TOKEN": "service-token",
            "CUSTOMER_SERVICE_HMAC_SECRET": "hmac-secret",
        },
    )

    assert config.llm.provider == "deepseek"
    assert config.llm.model == "deepseek-chat"
    assert str(config.llm.base_url) == "https://api.deepseek.com/"
    assert config.llm.timeout_seconds == 30
    assert config.llm.max_retries == 3
    assert config.knowledge.host_enabled is True
    assert config.templates.default_locale == "zh-CN"
    assert "order_id" in config.security.allowlist_fields
    assert "api_key" in config.security.denylist_fields


def test_load_config_fails_when_required_service_tokens_are_missing(tmp_path: Path) -> None:
    """缺少服务间认证 token 时，配置加载应该失败。"""
    with pytest.raises(ConfigError, match="CUSTOMER_SERVICE_API_TOKEN"):
        load_config(config_file=write_config(tmp_path), environ={})