"""
开发日期：2026-06-10
版本号：v0.2.3
关联任务：v0.2.3 M1/M2/M2.5/M3 - 管理配置页与配置 API
功能变化：
1. 新增 Admin UI 接入模式测试。
2. 新增 Admin 配置 API 认证、脱敏读取和安全保存测试。
3. 新增 /admin 内置页面启用/禁用测试。
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi.testclient import TestClient

from src.customer_service.core.config import RateLimitConfig, load_config
from src.customer_service.main import create_app

ADMIN_HEADERS = {"Authorization": "Bearer admin-token"}
SERVICE_HEADERS = {"Authorization": "Bearer service-token"}


def _write_config(tmp_path: Path, mode: str = "standalone_admin") -> Path:
    config_file = tmp_path / "config.yaml"
    config_file.write_text(
        f"""
service:
  name: customer-service-agent
  version: v0.2.3
  host: 127.0.0.1
  port: 8001
llm:
  provider: fake
  model: fake-chat-model
  base_url: null
  api_key_env: CUSTOMER_SERVICE_LLM_API_KEY
  timeout_seconds: 20
  max_retries: 2
knowledge:
  local_enabled: true
  host_enabled: false
  host_search_url: null
templates:
  default_locale: zh-CN
  exact_reply_enabled: true
security:
  bearer_token_env: CUSTOMER_SERVICE_API_TOKEN
  hmac_secret_env: CUSTOMER_SERVICE_HMAC_SECRET
  allowlist_fields:
    - tenant_id
    - locale
  denylist_fields:
    - password
    - api_key
admin_ui:
  mode: {mode}
  enabled: true
  allow_host_override: true
  admin_token_env: CUSTOMER_SERVICE_ADMIN_TOKEN
redis:
  url_env: CUSTOMER_SERVICE_REDIS_URL
  socket_timeout_seconds: 2
  health_check_interval_seconds: 30
concurrency:
  mode: disabled
  max_global_queue_size: 100000
  max_tenant_queue_size: 5000
  max_global_llm_concurrency: 100
  max_tenant_llm_concurrency: 10
  task_ttl_seconds: 3600
  result_ttl_seconds: 3600
  enqueue_timeout_ms: 100
  dequeue_block_seconds: 2
rate_limit:
  enabled: false
  max_requests: 60
  window_seconds: 60
  protected_path_prefixes:
    - /v1/chat
    - /v1/admin/
    - /v1/tasks/
observability:
  prometheus_enabled: false
  trace_enabled: false
  langfuse_enabled: false
  langfuse_public_key_env: LANGFUSE_PUBLIC_KEY
  langfuse_secret_key_env: LANGFUSE_SECRET_KEY
""".strip()
        + "\n",
        encoding="utf-8",
    )
    return config_file


def _load_test_config(config_file: Path, config_write_root: Path | None = None):
    return load_config(
        config_file=config_file,
        environ={
            "CUSTOMER_SERVICE_API_TOKEN": "service-token",
            "CUSTOMER_SERVICE_HMAC_SECRET": "hmac-secret",
            "CUSTOMER_SERVICE_ADMIN_TOKEN": "admin-token",
            "CUSTOMER_SERVICE_CONFIG_WRITE_ROOT": str(config_write_root or config_file.parent),
        },
    )


def test_standalone_admin_mode_exposes_admin_page_and_config_api(tmp_path: Path) -> None:
    """standalone_admin 模式应启用内置页面和配置 API。"""
    config = _load_test_config(_write_config(tmp_path, "standalone_admin"))
    client = TestClient(create_app(config=config))

    page_response = client.get("/admin", headers=ADMIN_HEADERS)
    config_response = client.get("/v1/admin/config", headers=ADMIN_HEADERS)

    assert page_response.status_code == 200
    assert "CustomerService" in page_response.text
    assert config_response.status_code == 200
    assert config_response.json()["admin_ui"]["mode"] == "standalone_admin"


def test_admin_script_supports_config_save_and_queued_task_polling(tmp_path: Path) -> None:
    """内置管理页脚本应支持保存基础配置，并轮询 queued 任务结果。"""
    config = _load_test_config(_write_config(tmp_path, "standalone_admin"))
    client = TestClient(create_app(config=config))

    response = client.get("/admin/static/admin.js", headers=ADMIN_HEADERS)

    assert response.status_code == 200
    script = response.text
    assert 'method: "PUT"' in script
    assert 'document.querySelector("#save-config")' in script
    assert 'document.querySelector("#config-editor")' in script
    assert 'pollTask' in script
    assert '"/v1/tasks/"' in script
    assert "setTimeout" in script


def test_admin_page_contains_grouped_config_and_chat_test_inputs(tmp_path: Path) -> None:
    """管理页应按配置分组，并提供 tenant、locale、message、context 测试输入。"""
    config = _load_test_config(_write_config(tmp_path, "standalone_admin"))
    client = TestClient(create_app(config=config))

    response = client.get("/admin")

    assert response.status_code == 200
    html = response.text
    config_group_titles = [
        "服务配置",
        "LLM 配置",
        "知识库配置",
        "模板配置",
        "安全字段",
        "Redis 配置",
        "并发配置",
    ]
    for title in config_group_titles:
        assert title in html
    for element_id in [
        "tenant-id",
        "chat-locale",
        "chat-message",
        "chat-context",
        "stop-polling",
    ]:
        assert f'id="{element_id}"' in html


def test_admin_page_returns_security_headers(tmp_path: Path) -> None:
    """内置管理页应返回基础安全响应头。"""
    config = _load_test_config(_write_config(tmp_path, "standalone_admin"))
    client = TestClient(create_app(config=config))

    response = client.get("/admin")

    assert response.status_code == 200
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert "base-uri 'none'" in response.headers["content-security-policy"]
    assert "form-action 'none'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"


def test_admin_script_validates_context_json_and_can_stop_polling(tmp_path: Path) -> None:
    """测试台脚本应校验 context JSON，并支持停止 queued 轮询。"""
    config = _load_test_config(_write_config(tmp_path, "standalone_admin"))
    client = TestClient(create_app(config=config))

    script = client.get("/admin/static/admin.js").text

    assert 'document.querySelector("#chat-context")' in script
    assert 'document.querySelector("#tenant-id")' in script
    assert 'document.querySelector("#chat-locale")' in script
    assert "JSON.parse(contextInput.value" in script
    assert 'document.querySelector("#stop-polling")' in script
    assert "clearTimeout" in script
    assert "context JSON 格式错误" in script


def test_admin_script_confirms_save_and_renders_field_errors_safely(tmp_path: Path) -> None:
    """配置保存前应确认，字段级错误应纯文本展示，且不使用 localStorage/innerHTML。"""
    config = _load_test_config(_write_config(tmp_path, "standalone_admin"))
    client = TestClient(create_app(config=config))

    script = client.get("/admin/static/admin.js").text

    assert "confirm(" in script
    assert "formatFieldErrors" in script
    assert "detail.map" in script
    assert "textContent" in script
    assert "localStorage" not in script
    assert "innerHTML" not in script


def test_admin_page_shell_loads_without_token_but_config_api_stays_protected(
    tmp_path: Path,
) -> None:
    """浏览器应能打开管理页壳，敏感配置 API 仍必须要求 Admin token。"""
    config = _load_test_config(_write_config(tmp_path, "standalone_admin"))
    client = TestClient(create_app(config=config))

    page_response = client.get("/admin")
    script_response = client.get("/admin/static/admin.js")
    config_response = client.get("/v1/admin/config")

    assert page_response.status_code == 200
    assert script_response.status_code == 200
    assert config_response.status_code == 401


def test_headless_admin_api_mode_disables_page_but_keeps_config_api(tmp_path: Path) -> None:
    """headless_admin_api 模式应关闭 /admin，但保留受保护配置 API。"""
    config = _load_test_config(_write_config(tmp_path, "headless_admin_api"))
    client = TestClient(create_app(config=config))

    assert client.get("/admin", headers=ADMIN_HEADERS).status_code == 404
    assert client.get("/v1/admin/config", headers=ADMIN_HEADERS).status_code == 200


def test_host_managed_mode_makes_config_api_read_only(tmp_path: Path) -> None:
    """host_managed 模式应禁用内置页面，并禁止本项目写宿主站配置。"""
    config = _load_test_config(_write_config(tmp_path, "host_managed"))
    client = TestClient(create_app(config=config))

    read_response = client.get("/v1/admin/config", headers=ADMIN_HEADERS)
    write_response = client.put(
        "/v1/admin/config",
        json={"config": {"service": {"name": "changed"}}},
        headers=ADMIN_HEADERS,
    )

    assert client.get("/admin", headers=ADMIN_HEADERS).status_code == 404
    assert read_response.status_code == 200
    assert write_response.status_code == 403


def test_disabled_mode_disables_admin_page_and_config_api(tmp_path: Path) -> None:
    """disabled 模式应完全关闭管理页面和配置 API。"""
    config = _load_test_config(_write_config(tmp_path, "disabled"))
    client = TestClient(create_app(config=config))

    assert client.get("/admin", headers=ADMIN_HEADERS).status_code == 404
    assert client.get("/v1/admin/config", headers=ADMIN_HEADERS).status_code == 404


def test_admin_config_api_requires_admin_token(tmp_path: Path) -> None:
    """配置 API 必须使用 Admin token，普通 service token 不应获得管理权限。"""
    config = _load_test_config(_write_config(tmp_path, "standalone_admin"))
    client = TestClient(create_app(config=config))

    assert client.get("/v1/admin/config").status_code == 401
    assert client.get("/v1/admin/config", headers=SERVICE_HEADERS).status_code == 403


def test_admin_config_api_can_be_rate_limited(tmp_path: Path) -> None:
    """v0.2.4: 请求级限流启用后，应保护 /v1/admin/*。"""
    config = _load_test_config(_write_config(tmp_path, "standalone_admin")).model_copy(
        update={
            "rate_limit": RateLimitConfig(
                enabled=True,
                max_requests=1,
                window_seconds=60,
                protected_path_prefixes=["/v1/admin/"],
            )
        }
    )
    client = TestClient(create_app(config=config))

    assert client.get("/v1/admin/config", headers=ADMIN_HEADERS).status_code == 200
    limited = client.get("/v1/admin/config", headers=ADMIN_HEADERS)

    assert limited.status_code == 429
    assert limited.json()["detail"] == "Too many requests"


def test_admin_config_api_redacts_secret_values(tmp_path: Path) -> None:
    """配置读取 API 只能返回 secret 状态，不能返回真实 secret 值。"""
    config = _load_test_config(_write_config(tmp_path, "standalone_admin"))
    client = TestClient(create_app(config=config))

    payload = client.get("/v1/admin/config", headers=ADMIN_HEADERS).json()
    raw_text = str(payload)

    assert payload["secrets"]["admin_token"]["configured"] is True
    assert payload["secrets"]["service_token"]["env"] == "CUSTOMER_SERVICE_API_TOKEN"
    assert "admin-token" not in raw_text
    assert "service-token" not in raw_text
    assert "hmac-secret" not in raw_text


def test_admin_config_api_exposes_v024_rate_limit_and_observability_sections(
    tmp_path: Path,
) -> None:
    """v0.2.4: 管理配置 API 应暴露限流和可观测性配置 section。"""
    config = _load_test_config(_write_config(tmp_path, "standalone_admin"))
    client = TestClient(create_app(config=config))

    payload = client.get("/v1/admin/config", headers=ADMIN_HEADERS).json()

    assert payload["config"]["rate_limit"]["enabled"] is False
    assert payload["config"]["rate_limit"]["protected_path_prefixes"] == [
        "/v1/chat",
        "/v1/admin/",
        "/v1/tasks/",
    ]
    assert payload["config"]["observability"]["prometheus_enabled"] is False
    assert payload["config"]["observability"]["trace_enabled"] is False
    assert payload["config"]["observability"]["langfuse_enabled"] is False


def test_admin_config_api_writes_sanitized_audit_logs(tmp_path: Path, caplog) -> None:
    """Admin 配置 API 应写审计日志，但不能记录 token 或 secret 明文。"""
    config_file = _write_config(tmp_path, "standalone_admin")
    config = _load_test_config(config_file)
    client = TestClient(create_app(config=config))
    caplog.set_level(logging.INFO, logger="customer_service.admin.audit")

    audit_headers = {
        **ADMIN_HEADERS,
        "X-Request-Id": "req-admin-1",
        "X-Tenant-Id": "tenant-admin",
    }
    client.get("/v1/admin/config", headers=audit_headers)
    client.put(
        "/v1/admin/config",
        headers=audit_headers,
        json={
            "config": {
                **config.model_dump(
                    mode="json",
                    exclude={"service_token", "hmac_secret", "admin_token", "config_file"},
                ),
                "service": {
                    "name": "customer-service-agent",
                    "version": "v0.2.3",
                    "host": "127.0.0.1",
                    "port": 8011,
                },
            }
        },
    )

    messages = "\n".join(record.getMessage() for record in caplog.records)
    assert "action=admin_config.read" in messages
    assert "action=admin_config.update" in messages
    assert "result=success" in messages
    assert "mode=standalone_admin" in messages
    assert "request_id=req-admin-1" in messages
    assert "tenant_id=tenant-admin" in messages
    assert "task_id=-" in messages
    assert "config_sha256=" in messages
    assert "admin-token" not in messages
    assert "service-token" not in messages
    assert "hmac-secret" not in messages


def test_admin_config_api_saves_config_with_backup_and_without_secrets(tmp_path: Path) -> None:
    """配置保存应写入 config.yaml、生成备份，并拒绝 secret 明文落盘。"""
    config_file = _write_config(tmp_path, "standalone_admin")
    config = _load_test_config(config_file)
    client = TestClient(create_app(config=config))

    response = client.put(
        "/v1/admin/config",
        headers=ADMIN_HEADERS,
        json={
            "config": {
                "service": {
                    "name": "customer-service-agent",
                    "version": "v0.2.3",
                    "host": "127.0.0.1",
                    "port": 8010,
                },
                "llm": {
                    "provider": "fake",
                    "model": "fake-chat-model",
                    "base_url": None,
                    "api_key_env": "CUSTOMER_SERVICE_LLM_API_KEY",
                    "timeout_seconds": 15,
                    "max_retries": 1,
                },
                "knowledge": {
                    "local_enabled": True,
                    "host_enabled": False,
                    "host_search_url": None,
                },
                "templates": {
                    "default_locale": "zh-CN",
                    "exact_reply_enabled": True,
                },
                "security": {
                    "bearer_token_env": "CUSTOMER_SERVICE_API_TOKEN",
                    "hmac_secret_env": "CUSTOMER_SERVICE_HMAC_SECRET",
                    "allowlist_fields": ["tenant_id", "locale"],
                    "denylist_fields": ["password", "api_key"],
                },
                "admin_ui": {
                    "mode": "headless_admin_api",
                    "enabled": True,
                    "allow_host_override": True,
                    "admin_token_env": "CUSTOMER_SERVICE_ADMIN_TOKEN",
                },
                "redis": {
                    "url_env": "CUSTOMER_SERVICE_REDIS_URL",
                    "socket_timeout_seconds": 2,
                    "health_check_interval_seconds": 30,
                },
                "concurrency": {
                    "mode": "disabled",
                    "max_global_queue_size": 100000,
                    "max_tenant_queue_size": 5000,
                    "max_global_llm_concurrency": 100,
                    "max_tenant_llm_concurrency": 10,
                    "task_ttl_seconds": 3600,
                    "result_ttl_seconds": 3600,
                    "enqueue_timeout_ms": 100,
                    "dequeue_block_seconds": 2,
                },
            }
        },
    )

    assert response.status_code == 200
    assert response.json()["requires_restart"] is True
    assert response.json()["admin_ui"]["mode"] == "headless_admin_api"
    assert (tmp_path / "config.yaml.bak").exists()
    saved_text = config_file.read_text(encoding="utf-8")
    assert "port: 8010" in saved_text
    assert "headless_admin_api" in saved_text
    assert "admin-token" not in saved_text
    assert "service-token" not in saved_text
    reloaded = _load_test_config(config_file)
    assert reloaded.service.port == 8010
    assert reloaded.admin_ui.mode == "headless_admin_api"


def test_admin_config_api_rejects_secret_plaintext_fields(tmp_path: Path) -> None:
    """前端提交真实 secret 字段时，配置保存接口必须拒绝。"""
    config_file = _write_config(tmp_path, "standalone_admin")
    original_text = config_file.read_text(encoding="utf-8")
    config = _load_test_config(config_file)
    client = TestClient(create_app(config=config))

    response = client.put(
        "/v1/admin/config",
        headers=ADMIN_HEADERS,
        json={"config": {"service_token": "leaked-token"}},
    )

    assert response.status_code == 400
    assert "secret" in response.json()["detail"].lower()
    assert config_file.read_text(encoding="utf-8") == original_text


def test_admin_config_api_rejects_save_when_config_lock_exists(tmp_path: Path) -> None:
    """v0.2.4: 配置保存应使用文件锁，已有锁时拒绝并保留原文件。"""
    config_file = _write_config(tmp_path, "standalone_admin")
    original_text = config_file.read_text(encoding="utf-8")
    (tmp_path / "config.yaml.lock").write_text("locked", encoding="utf-8")
    config = _load_test_config(config_file)
    client = TestClient(create_app(config=config))

    response = client.put(
        "/v1/admin/config",
        headers=ADMIN_HEADERS,
        json={"config": {"service": {"port": 8013}}},
    )

    assert response.status_code == 423
    assert "locked" in response.json()["detail"].lower()
    assert config_file.read_text(encoding="utf-8") == original_text


def test_admin_config_api_returns_structured_field_errors(tmp_path: Path) -> None:
    """非法配置应返回结构化字段错误，便于前端展示字段路径。"""
    config = _load_test_config(_write_config(tmp_path, "standalone_admin"))
    client = TestClient(create_app(config=config))

    response = client.put(
        "/v1/admin/config",
        headers=ADMIN_HEADERS,
        json={"config": {"service": {"port": 0}}},
    )

    assert response.status_code == 400
    detail = response.json()["detail"]
    assert isinstance(detail, list)
    assert any(item["loc"] == ["service", "port"] for item in detail)
    assert all("msg" in item for item in detail)


def test_admin_config_api_rejects_config_yaml_outside_project_root(tmp_path: Path) -> None:
    """管理 API 只允许写项目根目录下的 config.yaml。"""
    external_dir = tmp_path / "external"
    external_dir.mkdir()
    external_config = _write_config(external_dir, "standalone_admin")
    config = _load_test_config(external_config, config_write_root=tmp_path)
    client = TestClient(create_app(config=config))

    response = client.put(
        "/v1/admin/config",
        headers=ADMIN_HEADERS,
        json={"config": {"service": {"port": 8012}}},
    )

    assert response.status_code == 400
    assert "project root" in response.json()["detail"]


def test_admin_config_api_audits_invalid_save_without_secret_leak(tmp_path: Path, caplog) -> None:
    """配置保存失败也应写审计日志，且不能泄露 secret 明文。"""
    config = _load_test_config(_write_config(tmp_path, "standalone_admin"))
    client = TestClient(create_app(config=config))
    caplog.set_level(logging.INFO, logger="customer_service.admin.audit")

    response = client.put(
        "/v1/admin/config",
        headers=ADMIN_HEADERS,
        json={"config": {"admin_token": "admin-token"}},
    )

    assert response.status_code == 400
    messages = "\n".join(record.getMessage() for record in caplog.records)
    assert "action=admin_config.update" in messages
    assert "result=invalid" in messages
    assert "admin-token" not in messages
