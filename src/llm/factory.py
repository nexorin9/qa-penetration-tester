"""
LLM 提供商工厂函数
根据配置创建相应的 LLM 提供商实例
"""

from typing import Dict, Any, Optional

import yaml
from loguru import logger

from src.llm.base import (
    LLMProvider,
    LLMConfig,
    ProviderType,
    ModelNotSupportedError,
)


def load_config_from_yaml(config_path: str) -> Dict[str, Any]:
    """
    从 YAML 文件加载 LLM 配置

    Args:
        config_path: 配置文件路径

    Returns:
        Dict[str, Any]: 配置字典
    """
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    return config.get("llm", {})


def create_llm_config(
    provider: str,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    api_key_env: Optional[str] = None,
    temperature: float = 0.7,
    max_tokens: int = 2048,
    timeout: int = 120,
    base_url: Optional[str] = None,
) -> LLMConfig:
    """
    创建 LLM 配置对象

    Args:
        provider: 提供商名称 (openai/anthropic/local)
        model: 模型名称（如果为 None，使用提供商默认值）
        api_key: API 密钥（直接提供）
        api_key_env: API 密钥环境变量名
        temperature: 温度参数
        max_tokens: 最大 token 数
        timeout: 超时时间（秒）
        base_url: API 基础 URL（用于本地模型）

    Returns:
        LLMConfig: LLM 配置对象
    """
    # 设置默认值
    if model is None:
        if provider == "openai":
            model = "gpt-4o"
        elif provider == "anthropic":
            model = "claude-sonnet-4-20250514"
        elif provider == "local":
            model = "local-model"
        else:
            model = "unknown"

    return LLMConfig(
        provider=provider,
        model=model,
        api_key=api_key,
        api_key_env=api_key_env,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
        base_url=base_url,
    )


def create_llm_provider(
    config_or_path: Any,
    provider: Optional[str] = None,
    model: Optional[str] = None,
) -> LLMProvider:
    """
    创建 LLM 提供商实例的工厂函数

    支持多种配置方式：
    1. 直接传入 LLMConfig 对象
    2. 传入配置字典
    3. 传入 YAML 配置文件路径

    Args:
        config_or_path: 配置对象、配置字典或 YAML 文件路径
        provider: 提供商名称（如果 config_or_path 是字典或路径，可以覆盖）
        model: 模型名称（如果 config_or_path 是字典或路径，可以覆盖）

    Returns:
        LLMProvider: LLM 提供商实例

    Raises:
        ModelNotSupportedError: 不支持的提供商
        ValueError: 配置无效
    """
    # 解析配置
    if isinstance(config_or_path, LLMConfig):
        config = config_or_path
    elif isinstance(config_or_path, dict):
        # 字典配置
        llm_config = config_or_path.get("llm", config_or_path)

        # 确定提供商
        effective_provider = provider or llm_config.get("provider", "openai")

        # 获取提供商特定配置
        provider_config = {}
        if effective_provider == "openai":
            provider_config = llm_config.get("openai", {})
        elif effective_provider == "anthropic":
            provider_config = llm_config.get("anthropic", {})
        elif effective_provider == "local":
            provider_config = llm_config.get("local", {})

        config = create_llm_config(
            provider=effective_provider,
            model=model or provider_config.get("model"),
            api_key=provider_config.get("api_key"),
            api_key_env=provider_config.get("api_key_env"),
            temperature=provider_config.get("temperature", llm_config.get("temperature", 0.7)),
            max_tokens=provider_config.get("max_tokens", llm_config.get("max_tokens", 2048)),
            timeout=provider_config.get("timeout", llm_config.get("timeout", 120)),
            base_url=provider_config.get("base_url"),
        )
    elif isinstance(config_or_path, str):
        # YAML 文件路径
        yaml_config = load_config_from_yaml(config_or_path)

        # 确定提供商
        effective_provider = provider or yaml_config.get("provider", "openai")

        # 获取提供商特定配置
        provider_config = {}
        if effective_provider == "openai":
            provider_config = yaml_config.get("openai", {})
        elif effective_provider == "anthropic":
            provider_config = yaml_config.get("anthropic", {})
        elif effective_provider == "local":
            provider_config = yaml_config.get("local", {})

        config = create_llm_config(
            provider=effective_provider,
            model=model or provider_config.get("model"),
            api_key=provider_config.get("api_key"),
            api_key_env=provider_config.get("api_key_env"),
            temperature=provider_config.get("temperature", yaml_config.get("temperature", 0.7)),
            max_tokens=provider_config.get("max_tokens", yaml_config.get("max_tokens", 2048)),
            timeout=provider_config.get("timeout", yaml_config.get("timeout", 120)),
            base_url=provider_config.get("base_url"),
        )
    else:
        raise ValueError(
            f"Invalid config type: {type(config_or_path)}. "
            "Expected LLMConfig, dict, or str (file path)."
        )

    # 根据提供商类型创建实例
    if config.provider == "openai":
        from src.llm.openai_client import OpenAIClient
        logger.info(f"Creating OpenAI provider with model: {config.model}")
        return OpenAIClient(config)
    elif config.provider == "anthropic":
        from src.llm.claude_client import ClaudeClient
        logger.info(f"Creating Anthropic Claude provider with model: {config.model}")
        return ClaudeClient(config)
    elif config.provider == "local":
        from src.llm.local_client import LocalClient
        logger.info(f"Creating Local LLM provider with model: {config.model}")
        return LocalClient(config)
    else:
        raise ModelNotSupportedError(
            f"Unsupported LLM provider: {config.provider}. "
            "Supported providers: openai, anthropic, local"
        )


def get_available_providers() -> list:
    """
    获取当前环境支持的 LLM 提供商列表

    Returns:
        list: 支持的提供商名称列表
    """
    providers = ["openai", "anthropic", "local"]

    # 检查 API 密钥是否可用
    import os
    available = []
    if os.getenv("OPENAI_API_KEY"):
        available.append("openai")
    if os.getenv("ANTHROPIC_API_KEY"):
        available.append("anthropic")
    # local 始终可用
    available.append("local")

    return available