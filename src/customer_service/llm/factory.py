"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 3 - 多模型工厂
功能变化：
1. 新增统一模型创建入口 create_chat_model。
2. 支持 fake、OpenAI、Gemini、DeepSeek、GLM、MiniMax provider 映射。
3. DeepSeek、GLM、MiniMax 走 OpenAI-compatible ChatOpenAI 初始化路径。
4. 测试环境可使用 fake LLM，不依赖真实 API key。
"""

from __future__ import annotations

import importlib
import os
from collections.abc import Mapping

from src.customer_service.core.config import LLMConfig
from src.customer_service.llm.base import (
    FakeChatModel,
    LangChainChatAdapter,
    LLMProviderError,
    ProviderSpec,
)

DEFAULT_LLM_API_KEY_ENV = "CUSTOMER_SERVICE_LLM_API_KEY"

_PROVIDER_SPECS: dict[str, ProviderSpec] = {
    "fake": ProviderSpec(provider="fake", package="", class_name="FakeChatModel"),
    "openai": ProviderSpec(provider="openai", package="langchain_openai", class_name="ChatOpenAI"),
    "gemini": ProviderSpec(
        provider="gemini",
        package="langchain_google_genai",
        class_name="ChatGoogleGenerativeAI",
    ),
    "deepseek": ProviderSpec(
        provider="deepseek",
        package="langchain_openai",
        class_name="ChatOpenAI",
        openai_compatible=True,
        default_base_url="https://api.deepseek.com",
    ),
    "glm": ProviderSpec(
        provider="glm",
        package="langchain_openai",
        class_name="ChatOpenAI",
        openai_compatible=True,
        default_base_url="https://open.bigmodel.cn/api/paas/v4/",
    ),
    "minimax": ProviderSpec(
        provider="minimax",
        package="langchain_openai",
        class_name="ChatOpenAI",
        openai_compatible=True,
        default_base_url="https://api.minimax.chat/v1",
    ),
}


def get_provider_spec(provider: str) -> ProviderSpec:
    """返回 provider 的 LangChain 集成描述。"""
    normalized = provider.strip().lower()
    try:
        return _PROVIDER_SPECS[normalized]
    except KeyError as exc:
        raise LLMProviderError(f"unsupported llm provider: {provider}") from exc


def create_chat_model(
    config: LLMConfig,
    *,
    api_key: str | None = None,
    environ: Mapping[str, str] | None = None,
):
    """根据 LLMConfig 创建聊天模型实例。"""
    spec = get_provider_spec(config.provider)
    if spec.provider == "fake":
        return FakeChatModel(model=config.model)

    resolved_api_key = api_key or _read_api_key(config=config, environ=environ)
    model_class = _import_model_class(spec)
    kwargs = _build_model_kwargs(config=config, spec=spec, api_key=resolved_api_key)
    return LangChainChatAdapter(model_class(**kwargs), provider=spec.provider, model_name=config.model)


def _read_api_key(config: LLMConfig, environ: Mapping[str, str] | None) -> str:
    env_values = os.environ if environ is None else environ
    api_key_env = getattr(config, "api_key_env", DEFAULT_LLM_API_KEY_ENV)
    api_key = env_values.get(api_key_env)
    if api_key is None or not api_key.strip():
        raise LLMProviderError(f"missing llm api key env: {api_key_env}")
    return api_key


def _import_model_class(spec: ProviderSpec):
    try:
        module = importlib.import_module(spec.package)
    except ModuleNotFoundError as exc:
        raise LLMProviderError(
            f"missing dependency for provider {spec.provider}: {spec.package}"
        ) from exc

    try:
        return getattr(module, spec.class_name)
    except AttributeError as exc:
        raise LLMProviderError(
            f"provider {spec.provider} does not expose class {spec.class_name}"
        ) from exc


def _build_model_kwargs(config: LLMConfig, spec: ProviderSpec, api_key: str) -> dict[str, object]:
    kwargs: dict[str, object] = {
        "model": config.model,
        "api_key": api_key,
        "timeout": config.timeout_seconds,
        "max_retries": config.max_retries,
    }

    base_url = str(config.base_url) if config.base_url is not None else spec.default_base_url
    if base_url and spec.provider != "gemini":
        kwargs["base_url"] = base_url

    if spec.provider == "gemini":
        kwargs = {
            "model": config.model,
            "google_api_key": api_key,
            "timeout": config.timeout_seconds,
            "max_retries": config.max_retries,
        }

    return kwargs
