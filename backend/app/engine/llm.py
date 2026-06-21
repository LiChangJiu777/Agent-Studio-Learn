"""LLM provider factory for Agent Studio.

Supports OpenAI, Anthropic, Gemini, DeepSeek, OpenAI-compatible, and custom providers.
"""

import json
from typing import Any, Optional
from langchain_core.language_models import BaseChatModel

from app.config import settings


def get_llm(
    provider: Optional[str] = None,
    model: Optional[str] = None,
    temperature: float = 0.1,
    runtime_cfg: Optional[dict[str, str]] = None,
    custom_providers: Optional[list[dict[str, Any]]] = None,
) -> BaseChatModel:
    """Create a LangChain chat model based on the configured provider.

    Priority: explicit params > runtime_cfg (from UI settings) > .env settings.

    Args:
        provider: LLM provider name (built-in or custom).
        model: Model name.
        temperature: Model temperature (0.0 - 1.0).
        runtime_cfg: Runtime overrides (from DB/app_settings).
        custom_providers: List of custom provider definitions from DB.

    Returns:
        A LangChain BaseChatModel instance.
    """
    provider = provider or settings.default_llm_provider
    model = model or settings.default_llm_model

    # Check custom providers first
    if custom_providers:
        for cp in custom_providers:
            if cp.get("id") == provider or cp.get("name") == provider:
                return _build_custom(model, temperature, cp)

    # Built-in providers
    if provider == "openai":
        return _build_openai(model, temperature, runtime_cfg)
    elif provider == "anthropic":
        return _build_anthropic(model, temperature, runtime_cfg)
    elif provider == "gemini":
        return _build_gemini(model, temperature, runtime_cfg)
    elif provider == "deepseek":
        return _build_deepseek(model, temperature, runtime_cfg)
    elif provider == "openai-compatible":
        return _build_openai_compatible(model, temperature, runtime_cfg)
    else:
        raise ValueError(
            f"未知 LLM 提供商: {provider}"
        )


def _cfg(key: str, runtime_cfg: Optional[dict[str, str]] = None) -> str:
    """Read a config value: runtime_cfg > settings (env/.env)."""
    if runtime_cfg and key in runtime_cfg and runtime_cfg[key]:
        return runtime_cfg[key]
    return getattr(settings, key, "") or ""


def _build_openai(
    model: str, temperature: float, runtime_cfg: Optional[dict[str, str]] = None
) -> BaseChatModel:
    api_key = _cfg("openai_api_key", runtime_cfg)
    base_url = _cfg("openai_base_url", runtime_cfg)
    if not api_key:
        raise ValueError("OpenAI API key not configured")
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=model,
        api_key=api_key,
        base_url=base_url or None,
        temperature=temperature,
    )


def _build_anthropic(
    model: str, temperature: float, runtime_cfg: Optional[dict[str, str]] = None
) -> BaseChatModel:
    api_key = _cfg("anthropic_api_key", runtime_cfg)
    if not api_key:
        raise ValueError("Anthropic API key not configured")
    from langchain_anthropic import ChatAnthropic

    return ChatAnthropic(
        model=model,
        api_key=api_key,
        temperature=temperature,
    )


def _build_gemini(
    model: str, temperature: float, runtime_cfg: Optional[dict[str, str]] = None
) -> BaseChatModel:
    api_key = _cfg("gemini_api_key", runtime_cfg)
    if not api_key:
        raise ValueError("Gemini API key not configured")
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI
    except ImportError:
        raise ImportError("Google GenAI not installed. Run: uv add langchain-google-genai")

    return ChatGoogleGenerativeAI(
        model=model,
        api_key=api_key,
        temperature=temperature,
    )


def _build_deepseek(
    model: str, temperature: float, runtime_cfg: Optional[dict[str, str]] = None
) -> BaseChatModel:
    api_key = _cfg("deepseek_api_key", runtime_cfg)
    if not api_key:
        raise ValueError("DeepSeek API key not configured")
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=model,
        api_key=api_key,
        base_url="https://api.deepseek.com/v1",
        temperature=temperature,
    )


def _build_openai_compatible(
    model: str, temperature: float, runtime_cfg: Optional[dict[str, str]] = None
) -> BaseChatModel:
    api_key = _cfg("openai_api_key", runtime_cfg)
    base_url = _cfg("openai_base_url", runtime_cfg)
    if not api_key:
        raise ValueError("OpenAI-compatible API key not configured")
    if not base_url:
        raise ValueError("OpenAI-compatible base URL not configured")
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=model,
        api_key=api_key,
        base_url=base_url,
        temperature=temperature,
    )


def _build_custom(
    model: str, temperature: float, provider_cfg: dict[str, Any]
) -> BaseChatModel:
    """Build an LLM from a custom provider definition.

    Custom providers use the OpenAI-compatible API format.
    """
    api_key = provider_cfg.get("api_key", "")
    base_url = provider_cfg.get("base_url", "")
    name = provider_cfg.get("name", "未知")
    if not base_url:
        raise ValueError(f"自定义提供商 '{name}' 未配置 Base URL")
    if not api_key:
        raise ValueError(f"自定义提供商 '{name}' 未配置 API Key")
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=model or provider_cfg.get("model", ""),
        api_key=api_key,
        base_url=base_url,
        temperature=temperature,
    )
