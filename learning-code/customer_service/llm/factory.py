"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 3 - 多模型工厂
功能变化：
1. 新增统一模型创建入口 create_chat_model 的学习镜像。
2. 支持 fake、OpenAI、Gemini、DeepSeek、GLM、MiniMax provider 映射说明。
3. 解释 OpenAI-compatible 模型如何复用 ChatOpenAI。
4. 解释测试为什么使用 fake LLM。

学习说明：
模型工厂使用“工厂模式”：业务代码不直接 new ChatOpenAI 或 ChatGoogleGenerativeAI，
而是把配置交给 create_chat_model。这样后续更换模型供应商时，业务代码不用跟着改。
"""

from __future__ import annotations

import importlib
import os
from typing import Mapping

from src.customer_service.core.config import LLMConfig
from src.customer_service.llm.base import FakeChatModel, LLMProviderError, ProviderSpec

DEFAULT_LLM_API_KEY_ENV = "CUSTOMER_SERVICE_LLM_API_KEY"

# provider 映射表是模型工厂的核心。
# DeepSeek、GLM、MiniMax 都提供 OpenAI-compatible 接口，所以复用 langchain_openai.ChatOpenAI。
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
    """
    返回 provider 的 LangChain 集成描述。

    参数：
        provider: 用户配置的模型供应商名称。

    返回：
        ProviderSpec：包含包名、类名、是否 OpenAI-compatible 等信息。

    异常：
        LLMProviderError：provider 不在支持列表中。

    调试建议：
        如果配置了 deepseek 但报 unsupported，先检查 provider 是否拼写正确、是否有多余空格。
    """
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
    """
    根据 LLMConfig 创建聊天模型实例。

    参数：
        config: LLM 配置，包含 provider、model、base_url、timeout、retry 等。
        api_key: 可选显式 API key，测试或特殊启动流程可直接传入。
        environ: 可选环境变量字典，测试时用于避免读取真实系统环境。

    返回：
        fake provider 返回 FakeChatModel；真实 provider 返回对应 LangChain ChatModel 实例。

    学习说明：
        fake 分支不导入 LangChain，因此在没有依赖、没有网络、没有 API key 的环境中也能测试。
        真实 provider 只有在真正创建时才 import 对应包，这叫“延迟导入”。
    """
    spec = get_provider_spec(config.provider)
    if spec.provider == "fake":
        return FakeChatModel(model=config.model)

    resolved_api_key = api_key or _read_api_key(config=config, environ=environ)
    model_class = _import_model_class(spec)
    kwargs = _build_model_kwargs(config=config, spec=spec, api_key=resolved_api_key)
    return model_class(**kwargs)


def _read_api_key(config: LLMConfig, environ: Mapping[str, str] | None) -> str:
    """从环境变量读取真实模型 API key。"""
    env_values = os.environ if environ is None else environ
    api_key_env = getattr(config, "api_key_env", DEFAULT_LLM_API_KEY_ENV)
    api_key = env_values.get(api_key_env)
    if api_key is None or not api_key.strip():
        raise LLMProviderError(f"missing llm api key env: {api_key_env}")
    return api_key


def _import_model_class(spec: ProviderSpec):
    """
    延迟导入 LangChain 模型类。

    学习说明：
    importlib.import_module 可以根据字符串导入模块。
    这样 provider 映射表只需要保存包名和类名，不需要在文件顶部导入所有供应商依赖。
    """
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
    """
    构造传给 LangChain ChatModel 的初始化参数。

    学习说明：
    不同 LangChain 集成包参数名略有差异。
    OpenAI 和 OpenAI-compatible 使用 api_key/base_url；Gemini 使用 google_api_key。
    """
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