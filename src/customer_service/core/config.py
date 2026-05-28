"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 2 - 配置系统
功能变化：
1. 新增 YAML 配置文件读取。
2. 新增 .env 文件读取和环境变量合并。
3. 新增服务间认证 token 必填校验。
4. 新增 LLM、knowledge、templates、security 配置模型。
5. 兼容 UTF-8 BOM 配置文件读取。
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, HttpUrl

from src.customer_service.core.errors import ConfigError

DEFAULT_CONFIG_FILE = "config.yaml"
DEFAULT_ENV_FILE = ".env"


class ServiceConfig(BaseModel):
    """服务自身运行配置。"""

    name: str = "customer-service-agent"
    version: str = "v0.1.0"
    host: str = "0.0.0.0"
    port: int = 8001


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


class AppConfig(BaseModel):
    """CustomerService Agent 总配置。"""

    service: ServiceConfig = Field(default_factory=ServiceConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    knowledge: KnowledgeConfig = Field(default_factory=KnowledgeConfig)
    templates: TemplateConfig = Field(default_factory=TemplateConfig)
    security: SecurityConfig = Field(default_factory=SecurityConfig)
    service_token: str
    hmac_secret: str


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
    service_token = _require_env_value(env_values, security.bearer_token_env)
    hmac_secret = _require_env_value(env_values, security.hmac_secret_env)

    return AppConfig.model_validate(
        {
            **raw_config,
            "security": security.model_dump(),
            "service_token": service_token,
            "hmac_secret": hmac_secret,
        }
    )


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