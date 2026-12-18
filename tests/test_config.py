"""
开发日期：2026-05-30
版本号：v0.2.0
关联任务：阶段 15 - 增加并发配置模型
功能变化：
1. 增加 Redis 配置读取测试。
2. 增加 concurrency 队列、租户、LLM 并发和 TTL 配置读取测试。
3. 保留服务 token 缺失时启动失败测试。
"""

from pathlib import Path

import pytest

from src.customer_service.core.config import load_config
from src.customer_service.core.errors import ConfigError


@pytest.fixture(autouse=True)
def isolated_project_directory(tmp_path, monkeypatch):
    """避免开发者真实 .env 污染配置测试。"""
    monkeypatch.chdir(tmp_path)

CONFIG_TEXT = """
service:
  name: customer-service-agent
  version: v0.2.0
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
redis:
  url_env: CUSTOMER_SERVICE_REDIS_URL
  socket_timeout_seconds: 2
  health_check_interval_seconds: 30
concurrency:
  mode: redis_queue
  max_global_queue_size: 100000
  max_tenant_queue_size: 5000
  max_global_llm_concurrency: 100
  max_tenant_llm_concurrency: 10
  task_ttl_seconds: 3600
  result_ttl_seconds: 3600
  enqueue_timeout_ms: 100
  dequeue_block_seconds: 2
"""


def write_config(tmp_path: Path) -> Path:
    """写入测试配置文件，并返回文件路径。"""
    config_file = tmp_path / "config.yaml"
    config_file.write_text(CONFIG_TEXT, encoding="utf-8")
    return config_file


def test_load_config_reads_llm_knowledge_template_and_security(tmp_path: Path) -> None:
    """配置系统应能读取模型、知识库、模板和安全字段。"""
    config = load_config(
        config_file=write_config(tmp_path),
        environ={
            "CUSTOMER_SERVICE_API_TOKEN": "service-token",
            "CUSTOMER_SERVICE_HMAC_SECRET": "hmac-secret",
            "CUSTOMER_SERVICE_REDIS_URL": "redis://127.0.0.1:6379/0",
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


def test_project_env_model_key_is_private_and_used_by_runtime(tmp_path, monkeypatch) -> None:
    """项目密钥传给共同模型工厂，环境覆盖有效且不进入配置导出。"""
    from src.customer_service.runtime import build_customer_agent
    env = tmp_path / '.env'
    env.write_text('CUSTOMER_SERVICE_API_TOKEN=test\nCUSTOMER_SERVICE_HMAC_SECRET=test\n'
                   'CUSTOMER_SERVICE_LLM_API_KEY=local-test-key\n', encoding='utf-8')
    config = load_config(config_file=write_config(tmp_path), env_file=env, environ={})
    seen = {}
    def factory(llm, **kwargs):
        seen.update(kwargs)
        return object()
    monkeypatch.setattr('src.customer_service.runtime.create_chat_model', factory)
    build_customer_agent(config=config)
    assert seen['api_key'] == 'local-test-key'
    assert 'local-test-key' not in repr(config)
    assert 'llm_api_key' not in config.model_dump()
    override = load_config(config_file=write_config(tmp_path), env_file=env,
                           environ={'CUSTOMER_SERVICE_LLM_API_KEY': 'deployment-key'})
    assert override.llm_api_key.get_secret_value() == 'deployment-key'


def test_postgres_content_requires_private_database_url(tmp_path: Path) -> None:
    """启用 PostgreSQL 时必须配置连接串，且连接串不会导出到配置。"""
    config_file = write_config(tmp_path)
    with config_file.open("a", encoding="utf-8") as stream:
        stream.write("\ncontent_storage:\n  backend: postgres\n")
    credentials = {"CUSTOMER_SERVICE_API_TOKEN": "test", "CUSTOMER_SERVICE_HMAC_SECRET": "test"}
    with pytest.raises(ConfigError):
        load_config(config_file=config_file, environ=credentials)
    url = "postgresql://user:private-password@localhost/content"
    config = load_config(
        config_file=config_file, environ={**credentials, "CUSTOMER_SERVICE_DATABASE_URL": url}
    )
    assert config.content_database_url.get_secret_value() == url
    assert "private-password" not in repr(config)
    assert "content_database_url" not in config.model_dump()


def test_load_config_reads_redis_and_concurrency_settings(tmp_path: Path) -> None:
    """配置系统应能读取 Redis 和高并发安全阈值。"""
    config = load_config(
        config_file=write_config(tmp_path),
        environ={
            "CUSTOMER_SERVICE_API_TOKEN": "service-token",
            "CUSTOMER_SERVICE_HMAC_SECRET": "hmac-secret",
            "CUSTOMER_SERVICE_REDIS_URL": "redis://127.0.0.1:6379/0",
        },
    )

    assert config.redis.url_env == "CUSTOMER_SERVICE_REDIS_URL"
    assert config.redis.url == "redis://127.0.0.1:6379/0"
    assert config.redis.socket_timeout_seconds == 2
    assert config.redis.health_check_interval_seconds == 30
    assert config.concurrency.mode == "redis_queue"
    assert config.concurrency.max_global_queue_size == 100000
    assert config.concurrency.max_tenant_queue_size == 5000
    assert config.concurrency.max_global_llm_concurrency == 100
    assert config.concurrency.max_tenant_llm_concurrency == 10
    assert config.concurrency.task_ttl_seconds == 3600
    assert config.concurrency.result_ttl_seconds == 3600
    assert config.concurrency.enqueue_timeout_ms == 100
    assert config.concurrency.dequeue_block_seconds == 2


def test_load_config_uses_safe_defaults_when_redis_url_is_missing(tmp_path: Path) -> None:
    """缺少 Redis URL 时配置仍可加载，并进入 disabled 模式。"""
    config = load_config(
        config_file=write_config(tmp_path),
        environ={
            "CUSTOMER_SERVICE_API_TOKEN": "service-token",
            "CUSTOMER_SERVICE_HMAC_SECRET": "hmac-secret",
        },
    )

    assert config.redis.url is None
    assert config.concurrency.mode == "disabled"


def test_load_config_fails_when_required_service_tokens_are_missing(tmp_path: Path) -> None:
    """缺少服务间认证 token 时，配置加载应该失败。"""
    with pytest.raises(ConfigError, match="CUSTOMER_SERVICE_API_TOKEN"):
        load_config(config_file=write_config(tmp_path), environ={})
