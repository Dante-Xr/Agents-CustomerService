"""
开发日期：2026-06-10
版本号：v0.2.3
关联任务：v0.2.3 M2 - 配置读写服务
功能变化：
1. 新增配置脱敏读取服务。
2. 新增结构化配置校验、备份和原子写入服务。
3. 禁止 service token、HMAC secret、LLM API key 等真实 secret 写入 config.yaml。
4. v0.2.4: 新增 config.yaml.lock 文件锁，避免并发保存互相覆盖。

【学习说明】
这个模块是管理配置页最重要的安全边界：
- 前端可以提交 JSON，但不能决定写哪个文件；
- 后端只允许写 configured project root 下的 `config.yaml`；
- Pydantic 校验失败时返回结构化字段错误，前端可以展示字段路径；
- 保存前先备份，再写临时文件，最后用 `os.replace` 做原子替换。
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from src.customer_service.core.config import (
    AdminUIConfig,
    AppConfig,
    ConcurrencyConfig,
    KnowledgeConfig,
    LLMConfig,
    ObservabilityConfig,
    RateLimitConfig,
    RedisConfig,
    SecurityConfig,
    ServiceConfig,
    TemplateConfig,
)
from src.customer_service.core.errors import ConfigError

SECRET_FIELD_NAMES = {
    "service_token",
    "hmac_secret",
    "admin_token",
    "api_key",
    "llm_api_key",
    "redis_url",
    "CUSTOMER_SERVICE_API_TOKEN",
    "CUSTOMER_SERVICE_HMAC_SECRET",
    "CUSTOMER_SERVICE_ADMIN_TOKEN",
    "CUSTOMER_SERVICE_LLM_API_KEY",
}


class ConfigSaveError(ValueError):
    """配置保存失败。

    学习说明：
    details 用来保存结构化字段错误，例如：
    {"loc": ["service", "port"], "msg": "..."}
    这样前端不需要解析一整段错误字符串。
    """

    def __init__(self, message: str, details: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message)
        self.details = details


class ConfigLockError(ConfigSaveError):
    """
    配置文件正在被其他保存操作占用。

    学习说明：
    管理配置页可能被多个浏览器窗口同时打开。如果两个保存请求同时写 config.yaml，
    后写入的请求可能覆盖先写入的内容。这里用 lock 文件做本地互斥保护。
    """


def build_config_view(
    config: AppConfig,
    environ: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """构建前端可读取的脱敏配置视图。"""
    env_values = dict(os.environ if environ is None else environ)
    editable_config = _editable_config(config)
    return {
        "config": editable_config,
        "source": str(config.config_file),
        "admin_ui": config.admin_ui.model_dump(mode="json"),
        "requires_restart": True,
        "secrets": {
            "service_token": _secret_status(
                config.security.bearer_token_env,
                env_values,
                configured=bool(config.service_token),
            ),
            "hmac_secret": _secret_status(
                config.security.hmac_secret_env,
                env_values,
                configured=bool(config.hmac_secret),
            ),
            "admin_token": _secret_status(
                config.admin_ui.admin_token_env,
                env_values,
                configured=bool(config.admin_token),
            ),
            "llm_api_key": _secret_status(config.llm.api_key_env, env_values),
            "redis_url": _secret_status(
                config.redis.url_env,
                env_values,
                configured=bool(config.redis.url),
            ),
        },
    }


def save_config(config: AppConfig, payload: Mapping[str, Any]) -> dict[str, Any]:
    """校验并保存配置到固定 config.yaml。"""
    if "config" not in payload or not isinstance(payload["config"], Mapping):
        raise ConfigSaveError("config payload must contain object field: config")

    submitted_config = dict(payload["config"])
    _reject_secret_plaintext(submitted_config)
    editable = _validate_editable_config(submitted_config)
    target = _resolve_writable_config_path(
        config_file=config.config_file,
        config_write_root=config.config_write_root,
    )
    serialized = _dump_yaml(editable)
    _write_config_with_lock(target=target, serialized=serialized)

    # config hash 用于审计：记录“保存的是哪一版配置”，但不记录配置正文。
    config_hash = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    return {
        "success": True,
        "source": str(target),
        "config_sha256": config_hash,
        "requires_restart": True,
        "admin_ui": editable["admin_ui"],
    }


def _write_config_with_lock(*, target: Path, serialized: str) -> None:
    """
    使用 lock 文件保护 config.yaml 写入。

    学习说明：
    os.O_CREAT | os.O_EXCL 可以保证 lock 文件创建是原子的：
    - 创建成功：当前请求获得写锁；
    - 文件已存在：说明另一个保存操作正在进行，当前请求直接失败。

    最后无论写入成功还是失败，都要删除 lock 文件，避免永久锁死。
    """
    lock_path = target.with_name(f"{target.name}.lock")
    try:
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise ConfigLockError("config file is locked by another save operation") from exc

    try:
        os.write(lock_fd, str(os.getpid()).encode("utf-8"))
    finally:
        os.close(lock_fd)

    try:
        backup_path = target.with_name(f"{target.name}.bak")
        if target.exists():
            backup_path.write_text(target.read_text(encoding="utf-8-sig"), encoding="utf-8")

        temp_path = target.with_name(f"{target.name}.tmp")
        try:
            temp_path.write_text(serialized, encoding="utf-8")
            os.replace(temp_path, target)
        finally:
            if temp_path.exists():
                temp_path.unlink()
    finally:
        if lock_path.exists():
            lock_path.unlink()

    backup_path = target.with_name(f"{target.name}.bak")
    if target.exists():
        backup_path.write_text(target.read_text(encoding="utf-8-sig"), encoding="utf-8")

    temp_path = target.with_name(f"{target.name}.tmp")
    try:
        temp_path.write_text(serialized, encoding="utf-8")
        os.replace(temp_path, target)
    finally:
        if temp_path.exists():
            temp_path.unlink()

    config_hash = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    return {
        "success": True,
        "source": str(target),
        "config_sha256": config_hash,
        "requires_restart": True,
        "admin_ui": editable["admin_ui"],
    }


def _editable_config(config: AppConfig) -> dict[str, Any]:
    return {
        "service": config.service.model_dump(mode="json"),
        "llm": config.llm.model_dump(mode="json"),
        "knowledge": config.knowledge.model_dump(mode="json"),
        "templates": config.templates.model_dump(mode="json"),
        "security": config.security.model_dump(mode="json"),
        "admin_ui": config.admin_ui.model_dump(mode="json"),
        "redis": _redis_config_for_file(config.redis),
        "concurrency": config.concurrency.model_dump(mode="json"),
        "rate_limit": config.rate_limit.model_dump(mode="json"),
        "observability": config.observability.model_dump(mode="json"),
    }


def _validate_editable_config(raw_config: Mapping[str, Any]) -> dict[str, Any]:
    validated: dict[str, BaseModel] = {}
    errors: list[dict[str, Any]] = []
    section_models = {
        "service": ServiceConfig,
        "llm": LLMConfig,
        "knowledge": KnowledgeConfig,
        "templates": TemplateConfig,
        "security": SecurityConfig,
        "admin_ui": AdminUIConfig,
        "redis": RedisConfig,
        "concurrency": ConcurrencyConfig,
        "rate_limit": RateLimitConfig,
        "observability": ObservabilityConfig,
    }
    for section, model in section_models.items():
        try:
            validated[section] = model.model_validate(raw_config.get(section, {}))
        except ValidationError as exc:
            for error in exc.errors():
                errors.append(
                    {
                        "loc": [section, *list(error.get("loc", ()))],
                        "msg": str(error.get("msg", "字段校验失败")),
                        "type": str(error.get("type", "value_error")),
                    }
                )
    if errors:
        raise ConfigSaveError("config validation failed", details=errors)

    return {
        "service": validated["service"].model_dump(mode="json"),
        "llm": validated["llm"].model_dump(mode="json"),
        "knowledge": validated["knowledge"].model_dump(mode="json"),
        "templates": validated["templates"].model_dump(mode="json"),
        "security": validated["security"].model_dump(mode="json"),
        "admin_ui": validated["admin_ui"].model_dump(mode="json"),
        "redis": _redis_config_for_file(validated["redis"]),
        "concurrency": validated["concurrency"].model_dump(mode="json"),
        "rate_limit": validated["rate_limit"].model_dump(mode="json"),
        "observability": validated["observability"].model_dump(mode="json"),
    }


def _redis_config_for_file(redis: RedisConfig) -> dict[str, Any]:
    data = redis.model_dump(mode="json")
    data.pop("url", None)
    return data


def _secret_status(
    env_name: str,
    env_values: Mapping[str, str],
    *,
    configured: bool | None = None,
) -> dict[str, Any]:
    return {
        "env": env_name,
        "configured": (
            bool(env_values.get(env_name, "").strip()) if configured is None else configured
        ),
    }


def _reject_secret_plaintext(value: Any) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            if str(key) in SECRET_FIELD_NAMES:
                raise ConfigSaveError(f"secret plaintext field is not allowed: {key}")
            _reject_secret_plaintext(nested)
    elif isinstance(value, list):
        for item in value:
            _reject_secret_plaintext(item)


def _resolve_writable_config_path(*, config_file: Path, config_write_root: Path) -> Path:
    """解析可写配置路径，并限制在允许根目录内。

    学习说明：
    只检查文件名是 `config.yaml` 不够安全，因为外部也可以有同名文件。
    这里使用 `resolve()` 比较完整目录，避免配置写入跑到允许目录之外。
    """
    target = Path(config_file).resolve()
    allowed_root = Path(config_write_root).resolve()
    if target.name != "config.yaml":
        raise ConfigError("管理配置 API 只允许写入固定 config.yaml")
    if target.parent != allowed_root:
        raise ConfigError("管理配置 API 只允许写入 configured project root 下的 config.yaml")
    return target


def _dump_yaml(config_data: Mapping[str, Any]) -> str:
    try:
        import yaml  # type: ignore[import-not-found]
    except ModuleNotFoundError:
        return _dump_limited_yaml(config_data)
    return yaml.safe_dump(
        dict(config_data),
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    )


def _dump_limited_yaml(config_data: Mapping[str, Any]) -> str:
    lines: list[str] = []
    for section, values in config_data.items():
        lines.append(f"{section}:")
        if not isinstance(values, Mapping):
            raise ConfigSaveError(f"config section must be an object: {section}")
        for key, value in values.items():
            if isinstance(value, list):
                lines.append(f"  {key}:")
                for item in value:
                    lines.append(f"    - {_format_yaml_scalar(item)}")
            else:
                lines.append(f"  {key}: {_format_yaml_scalar(value)}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _format_yaml_scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return str(value)
    text = str(value)
    if not text or any(char in text for char in [":", "#", "{", "}", "[", "]", ","]):
        return '"' + text.replace('"', '\\"') + '"'
    return text
