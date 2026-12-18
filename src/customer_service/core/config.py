"""
开发日期：2026-06-10
版本号：v0.2.3
关联任务：阶段 15 - 增加并发配置模型 / v0.2.3 M2.5 - 宿主站管理界面接入模式
功能变化：
1. 新增 RedisConfig，用于读取 Redis URL 环境变量名和连接超时配置。
2. 新增 ConcurrencyConfig，用于读取队列、租户、LLM 并发和 TTL 阈值。
3. 缺少 Redis URL 时自动进入 disabled 模式，避免误以为队列可用。
4. 新增 AdminUIConfig，用于控制内置 /admin、管理 API 和宿主站接入模式。
5. v0.2.4: 新增 RateLimitConfig，用于请求级限流配置。
6. v0.2.4: 新增 ObservabilityConfig，用于控制 Prometheus 指标端点。
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, HttpUrl, SecretStr

from src.customer_service.core.errors import ConfigError

DEFAULT_CONFIG_FILE = "config.yaml"
DEFAULT_ENV_FILE = ".env"


class ServiceConfig(BaseModel):
    """服务自身运行配置。"""

    name: str = "customer-service-agent"
    version: str = "v0.1.0"
    host: str = "0.0.0.0"
    port: int = Field(default=8001, ge=1, le=65535)


class LLMConfig(BaseModel):
    """大模型供应商配置。"""

    provider: str = "fake"
    model: str = "fake-chat-model"
    base_url: HttpUrl | None = None
    api_key_env: str = "CUSTOMER_SERVICE_LLM_API_KEY"
    timeout_seconds: int = Field(default=20, ge=1)
    max_retries: int = Field(default=2, ge=0)


class KnowledgeConfig(BaseModel):
    """本地知识库和宿主站知识库配置。"""

    local_enabled: bool = True
    host_enabled: bool = False
    host_search_url: HttpUrl | None = None


class TemplateConfig(BaseModel):
    """模板化回复配置。"""

    default_locale: str = "zh-CN"
    exact_reply_enabled: bool = True


class SecurityConfig(BaseModel):
    """服务间认证和字段安全配置。"""

    bearer_token_env: str = "CUSTOMER_SERVICE_API_TOKEN"
    hmac_secret_env: str = "CUSTOMER_SERVICE_HMAC_SECRET"
    allowlist_fields: list[str] = Field(default_factory=list)
    denylist_fields: list[str] = Field(default_factory=list)
    tenant_token_envs: dict[str, str] = Field(default_factory=dict)
    require_tenant_token_mapping: bool = False
    hmac_require_nonce: bool = False


AdminUIMode = Literal["standalone_admin", "headless_admin_api", "host_managed", "disabled"]


class AdminUIConfig(BaseModel):
    """管理控制台和宿主站接入模式配置。"""

    mode: AdminUIMode = "disabled"
    enabled: bool = False
    allow_host_override: bool = True
    admin_token_env: str = "CUSTOMER_SERVICE_ADMIN_TOKEN"


class RedisConfig(BaseModel):
    """Redis 连接配置。"""

    url_env: str = "CUSTOMER_SERVICE_REDIS_URL"
    url: str | None = None
    socket_timeout_seconds: int = Field(default=2, ge=1)
    health_check_interval_seconds: int = Field(default=30, ge=1)


class ContentStorageConfig(BaseModel):
    """知识及模板存储方式；PostgreSQL 地址只从环境变量读取。"""

    backend: Literal["memory", "postgres"] = "memory"
    url_env: str = "CUSTOMER_SERVICE_DATABASE_URL"
    cleanup_interval_seconds: int = Field(default=60, ge=1)


class ConcurrencyConfig(BaseModel):
    """高并发队列和执行阈值配置。"""

    mode: str = "disabled"
    max_global_queue_size: int = Field(default=100000, ge=1)
    max_tenant_queue_size: int = Field(default=5000, ge=1)
    max_global_llm_concurrency: int = Field(default=100, ge=1)
    max_tenant_llm_concurrency: int = Field(default=10, ge=1)
    task_ttl_seconds: int = Field(default=3600, ge=1)
    result_ttl_seconds: int = Field(default=3600, ge=1)
    enqueue_timeout_ms: int = Field(default=100, ge=1)
    dequeue_block_seconds: int = Field(default=2, ge=1)


class RateLimitConfig(BaseModel):
    """请求级限流配置。"""

    enabled: bool = False
    max_requests: int = Field(default=60, ge=1)
    window_seconds: int = Field(default=60, ge=1)
    protected_path_prefixes: list[str] = Field(
        default_factory=lambda: ["/v1/chat", "/v1/admin/", "/v1/tasks/"]
    )


class ObservabilityConfig(BaseModel):
    """可观测性配置。"""

    prometheus_enabled: bool = False
    trace_enabled: bool = False
    langfuse_enabled: bool = False
    langfuse_public_key_env: str = "LANGFUSE_PUBLIC_KEY"
    langfuse_secret_key_env: str = "LANGFUSE_SECRET_KEY"


class AppConfig(BaseModel):
    """CustomerService Agent 总配置。"""

    service: ServiceConfig = Field(default_factory=ServiceConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    knowledge: KnowledgeConfig = Field(default_factory=KnowledgeConfig)
    templates: TemplateConfig = Field(default_factory=TemplateConfig)
    security: SecurityConfig = Field(default_factory=SecurityConfig)
    admin_ui: AdminUIConfig = Field(default_factory=AdminUIConfig)
    redis: RedisConfig = Field(default_factory=RedisConfig)
    content_storage: ContentStorageConfig = Field(default_factory=ContentStorageConfig)
    concurrency: ConcurrencyConfig = Field(default_factory=ConcurrencyConfig)
    rate_limit: RateLimitConfig = Field(default_factory=RateLimitConfig)
    observability: ObservabilityConfig = Field(default_factory=ObservabilityConfig)
    config_file: Path = Path(DEFAULT_CONFIG_FILE)
    config_write_root: Path = Path(".")
    service_token: str
    hmac_secret: str
    admin_token: str = ""
    # 来自合并后的 .env/进程环境；不参与配置导出、接口响应或 repr。
    llm_api_key: SecretStr | None = Field(default=None, exclude=True, repr=False)
    content_database_url: SecretStr | None = Field(default=None, exclude=True, repr=False)


def load_config(
    config_file: str | Path | None = None,
    env_file: str | Path | None = DEFAULT_ENV_FILE,
    environ: Mapping[str, str] | None = None,
) -> AppConfig:
    """读取配置文件、合并环境变量，并返回校验后的应用配置。"""
    env_values = _merged_environment(env_file=env_file, environ=environ)
    resolved_config_file = _resolve_config_file(config_file=config_file, env_values=env_values)
    raw_config = _read_config_file(resolved_config_file)
    security = SecurityConfig.model_validate(raw_config.get("security", {}))
    admin_ui = AdminUIConfig.model_validate(raw_config.get("admin_ui", {}))
    redis = _build_redis_config(raw_config=raw_config, env_values=env_values)
    concurrency = _build_concurrency_config(raw_config=raw_config, redis=redis)
    rate_limit = RateLimitConfig.model_validate(raw_config.get("rate_limit", {}))
    observability = ObservabilityConfig.model_validate(raw_config.get("observability", {}))
    service_token = _require_env_value(env_values, security.bearer_token_env)
    hmac_secret = _require_env_value(env_values, security.hmac_secret_env)
    admin_token = env_values.get(admin_ui.admin_token_env, "").strip()
    llm = LLMConfig.model_validate(raw_config.get("llm", {}))
    content_storage = ContentStorageConfig.model_validate(raw_config.get("content_storage", {}))
    content_database_url = env_values.get(content_storage.url_env, "").strip()
    if content_storage.backend == "postgres" and not content_database_url:
        raise ConfigError(f"缺少知识存储环境变量：{content_storage.url_env}")

    return AppConfig.model_validate(
        {
            **raw_config,
            "security": security.model_dump(),
            "admin_ui": admin_ui.model_dump(),
            "redis": redis.model_dump(),
            "concurrency": concurrency.model_dump(),
            "rate_limit": rate_limit.model_dump(),
            "observability": observability.model_dump(),
            "config_file": resolved_config_file,
            "config_write_root": _resolve_config_write_root(env_values),
            "service_token": service_token,
            "hmac_secret": hmac_secret,
            "admin_token": admin_token,
            "llm_api_key": env_values.get(llm.api_key_env) or None,
            "content_database_url": content_database_url or None,
        }
    )


def _build_redis_config(
    *,
    raw_config: Mapping[str, Any],
    env_values: Mapping[str, str],
) -> RedisConfig:
    redis = RedisConfig.model_validate(raw_config.get("redis", {}))
    redis_url = env_values.get(redis.url_env)
    return redis.model_copy(update={"url": redis_url.strip() if redis_url else None})


def _build_concurrency_config(
    *,
    raw_config: Mapping[str, Any],
    redis: RedisConfig,
) -> ConcurrencyConfig:
    concurrency = ConcurrencyConfig.model_validate(raw_config.get("concurrency", {}))
    if redis.url is None:
        return concurrency.model_copy(update={"mode": "disabled"})
    return concurrency


def _merged_environment(
    env_file: str | Path | None,
    environ: Mapping[str, str] | None,
) -> dict[str, str]:
    env_values = dict(os.environ if environ is None else environ)
    if env_file is None:
        return env_values

    env_path = Path(env_file)
    if not env_path.exists():
        return env_values

    for line in env_path.read_text(encoding="utf-8-sig").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        env_values.setdefault(key.strip(), value.strip().strip('"').strip("'"))
    return env_values


def _resolve_config_file(
    config_file: str | Path | None,
    env_values: Mapping[str, str],
) -> Path:
    file_name = config_file or env_values.get("CUSTOMER_SERVICE_CONFIG_FILE") or DEFAULT_CONFIG_FILE
    return Path(file_name)


def _read_config_file(config_file: Path) -> dict[str, Any]:
    if not config_file.exists():
        raise ConfigError(f"配置文件不存在：{config_file}")

    content = config_file.read_text(encoding="utf-8-sig")
    try:
        import yaml  # type: ignore[import-not-found]
    except ModuleNotFoundError:
        return _parse_limited_yaml(content)

    loaded = yaml.safe_load(content) or {}
    if not isinstance(loaded, dict):
        raise ConfigError("配置文件根节点必须是对象")
    return loaded


def _require_env_value(env_values: Mapping[str, str], key: str) -> str:
    value = env_values.get(key)
    if value is None or not value.strip():
        raise ConfigError(f"缺少必要服务 token：{key}")
    return value


def _parse_limited_yaml(content: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    current_section: str | None = None
    current_list_key: str | None = None

    for raw_line in content.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue

        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()

        if indent == 0 and stripped.endswith(":"):
            current_section = stripped[:-1]
            result[current_section] = {}
            current_list_key = None
            continue

        if current_section is None:
            raise ConfigError(f"无法解析配置行：{raw_line}")

        section = result[current_section]
        if not isinstance(section, dict):
            raise ConfigError(f"配置 section 必须是对象：{current_section}")

        if indent == 2 and ":" in stripped:
            key, value = stripped.split(":", 1)
            key = key.strip()
            value = value.strip()
            if value == "":
                section[key] = []
                current_list_key = key
            else:
                section[key] = _parse_scalar(value)
                current_list_key = None
            continue

        if indent == 4 and stripped.startswith("- ") and current_list_key:
            items = section[current_list_key]
            if not isinstance(items, list):
                raise ConfigError(f"配置字段不是列表：{current_list_key}")
            items.append(_parse_scalar(stripped[2:].strip()))
            continue

        raise ConfigError(f"无法解析配置行：{raw_line}")

    return result


def _resolve_config_write_root(env_values: Mapping[str, str]) -> Path:
    root = env_values.get("CUSTOMER_SERVICE_CONFIG_WRITE_ROOT")
    return Path(root).resolve() if root else Path.cwd().resolve()


def _parse_scalar(value: str) -> Any:
    lowered = value.lower()
    if lowered in {"null", "none", "~"}:
        return None
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if value.isdigit():
        return int(value)
    return value.strip('"').strip("'")
