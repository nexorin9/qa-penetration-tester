"""
LLM Provider 抽象基类
定义所有 LLM 提供商需要实现的接口
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional, Generator, Dict, Any, List
from enum import Enum

from loguru import logger


class LLMError(Exception):
    """LLM 相关错误基类"""
    pass


class RateLimitError(LLMError):
    """速率限制错误"""
    pass


class APIError(LLMError):
    """API 调用错误"""
    pass


class AuthenticationError(APIError):
    """认证错误"""
    pass


class InvalidRequestError(APIError):
    """无效请求错误"""
    pass


class ModelNotSupportedError(LLMError):
    """模型不支持错误"""
    pass


class ProviderType(Enum):
    """LLM 提供商类型"""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    LOCAL = "local"


@dataclass
class LLMResponse:
    """LLM 响应数据结构"""
    content: str
    model: str
    usage: Dict[str, int]  # prompt_tokens, completion_tokens, total_tokens
    finish_reason: str
    raw_response: Optional[Dict[str, Any]] = None


@dataclass
class LLMConfig:
    """LLM 配置"""
    provider: str
    model: str
    api_key_env: Optional[str] = None
    api_key: Optional[str] = None
    temperature: float = 0.7
    max_tokens: int = 2048
    timeout: int = 120
    base_url: Optional[str] = None


class LLMProvider(ABC):
    """
    LLM 提供商抽象基类
    所有 LLM 实现必须继承此类并实现抽象方法
    """

    def __init__(self, config: LLMConfig):
        """
        初始化 LLM 提供商

        Args:
            config: LLM 配置
        """
        self.config = config
        self._validate_config()

    def _validate_config(self) -> None:
        """验证配置"""
        if not self.config.model:
            raise InvalidRequestError("model is required")

    @abstractmethod
    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> LLMResponse:
        """
        生成文本

        Args:
            prompt: 用户提示
            system_prompt: 系统提示
            temperature: 温度参数
            max_tokens: 最大 token 数
            **kwargs: 其他参数

        Returns:
            LLMResponse: LLM 响应
        """
        pass

    @abstractmethod
    def generate_stream(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> Generator[str, None, None]:
        """
        流式生成文本

        Args:
            prompt: 用户提示
            system_prompt: 系统提示
            temperature: 温度参数
            max_tokens: 最大 token 数
            **kwargs: 其他参数

        Yields:
            str: 生成的文本片段
        """
        pass

    @abstractmethod
    def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> LLMResponse:
        """
        对话模式

        Args:
            messages: 消息列表 [{"role": "user/assistant/system", "content": "..."}]
            temperature: 温度参数
            max_tokens: 最大 token 数
            **kwargs: 其他参数

        Returns:
            LLMResponse: LLM 响应
        """
        pass

    def _get_effective_temperature(self, temperature: Optional[float]) -> float:
        """获取有效的温度参数"""
        return temperature if temperature is not None else self.config.temperature

    def _get_effective_max_tokens(self, max_tokens: Optional[int]) -> int:
        """获取有效的最大 token 数"""
        return max_tokens if max_tokens is not None else self.config.max_tokens

    def _log_request(self, prompt: str, system_prompt: Optional[str] = None) -> None:
        """记录请求日志"""
        logger.debug(f"LLM Request - Model: {self.config.model}")
        if system_prompt:
            logger.debug(f"System prompt length: {len(system_prompt)} chars")
        logger.debug(f"User prompt length: {len(prompt)} chars")

    def _log_response(self, response: LLMResponse) -> None:
        """记录响应日志"""
        logger.debug(
            f"LLM Response - Model: {response.model}, "
            f"Usage: {response.usage}, "
            f"Finish reason: {response.finish_reason}"
        )