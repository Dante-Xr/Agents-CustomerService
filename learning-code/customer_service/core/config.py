"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 2 - 配置系统
功能变化：
1. 新增 YAML 配置文件读取的学习镜像。
2. 新增 .env 与环境变量合并逻辑的详细解释。
3. 新增服务间认证 token 必填校验说明。
4. 解释 Pydantic 配置模型如何帮助减少手写校验。
5. 记录 Windows UTF-8 BOM 读取兼容处理。

学习说明：
配置系统的目标是把“会变化的东西”从代码中移出去。
比如模型供应商、模型名、超时时间、安全字段、宿主站知识库地址，
都不应该硬编码在客服逻辑里，而应该由 config.yaml 和 .env 管理。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Mapping

from pydantic import BaseModel, Field, HttpUrl

from src.customer_service.core.errors import ConfigError

DEFAULT_CONFIG_FILE = "config.yaml"
DEFAULT_ENV_FILE = ".env"


class ServiceConfig(BaseModel):
    """
    服务自身运行配置。

    学习说明：
    BaseModel 来自 Pydantic，它会自动做类型转换和校验。
    例如 port: int 表示端口必须能转换为整数。
    """

    name: str = "customer-service-agent"
    version: str = "v0.1.0"
    host: str = "0.0.0.0"
    port: int = 8001


class LLMConfig(BaseModel):
    """
    大模型供应商配置。

    学习说明：
    provider 表示模型供应商，例如 openai、gemini、deepseek。
    base_url 用 HttpUrl 类型，可以让 Pydantic 帮我们校验 URL 格式。
    timeout_seconds 和 max_retries 后续会传给 LangChain 模型工厂。
    """

    provider: str = "fake"
    model: str = "fake-chat-model"
    base_url: HttpUrl | None = None
    api_key_env: str = "CUSTOMER_SERVICE_LLM_API_KEY"
    timeout_seconds: int = Field(default=20, ge=1)
    max_retries: int = Field(default=2, ge=0)


class KnowledgeConfig(BaseModel):
    """
    本地知识库和宿主站知识库配置。

    学习说明：
    local_enabled 控制服务自身知识库是否启用。
    host_enabled 控制是否读取宿主站知识库，例如 SoloSales 的已发布知识库。
    """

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
    """
    CustomerService Agent 总配置。

    学习说明：
    AppConfig 把 service、llm、knowledge、templates、security 放在一起。
    service_token 和 hmac_secret 来自环境变量，不直接写入 config.yaml，避免密钥泄露。
    """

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
    """
    读取配置文件、合并环境变量，并返回校验后的应用配置。

    参数：
        config_file: YAML 配置文件路径。为 None 时读取 CUSTOMER_SERVICE_CONFIG_FILE 或 config.yaml。
        env_file: .env 文件路径。为 None 时跳过 .env 读取。
        environ: 测试时可传入的环境变量字典；生产运行默认使用 os.environ。

    返回：
        AppConfig：经过 Pydantic 校验后的总配置对象。

    异常：
        ConfigError：配置文件不存在、密钥缺失或 YAML 格式无法解析。

    调试建议：
        如果启动时报缺少 token，先检查 config.yaml 中 security.bearer_token_env 指向的变量名，
        再检查 .env 或系统环境变量中是否真的设置了这个变量。
    """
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
    """
    合并系统环境变量和 .env 文件。

    学习说明：
    `utf-8-sig` 可以同时读取普通 UTF-8 和带 BOM 的 UTF-8 文件。
    Windows 工具有时会写入 BOM，所以配置读取层主动兼容。
    """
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
    """确定最终要读取的配置文件路径。"""
    file_name = config_file or env_values.get("CUSTOMER_SERVICE_CONFIG_FILE") or DEFAULT_CONFIG_FILE
    return Path(file_name)


def _read_config_file(config_file: Path) -> dict[str, Any]:
    """
    读取 YAML 配置文件。

    学习说明：
    生产环境优先使用 PyYAML 的 safe_load。
    当前开发环境可能暂时没有安装 PyYAML，所以保留一个受限解析器。
    """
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
    """读取必填环境变量，缺失时抛出 ConfigError。"""
    value = env_values.get(key)
    if value is None or not value.strip():
        raise ConfigError(f"缺少必要服务 token：{key}")
    return value


def _parse_limited_yaml(content: str) -> dict[str, Any]:
    """
    解析受限 YAML。

    学习说明：
    这不是完整 YAML 解析器，只用于依赖未安装时支持本项目示例配置。
    真正生产环境仍建议安装 PyYAML，让成熟库处理复杂 YAML 语法。
    """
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
    """把 YAML 中的简单标量字符串转换为 Python 类型。"""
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