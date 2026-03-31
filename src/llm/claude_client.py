"""
Anthropic Claude LLM 提供商实现
支持 Claude 3.5 Sonnet、Claude 3 Opus 等模型
"""

import os
import time
from typing import Optional, Generator, Dict, Any, List

import anthropic
from anthropic import Anthropic, APIError as Anthropic_APIError, RateLimitError as Anthropic_RateLimitError
from loguru import logger

from src.llm.base import (
    LLMProvider,
    LLMResponse,
    LLMConfig,
    LLMError,
    RateLimitError,
    APIError,
    AuthenticationError,
    InvalidRequestError,
)


class ClaudeClient(LLMProvider):
    """Anthropic Claude 提供商"""

    def __init__(self, config: LLMConfig):
        """
        初始化 Claude 客户端

        Args:
            config: LLM 配置
        """
        super().__init__(config)
        self._api_key = self._get_api_key()
        self._client = Anthropic(
            api_key=self._api_key,
            timeout=config.timeout if config.timeout else 120,
        )
        logger.info(f"Claude client initialized with model: {config.model}")

    def _get_api_key(self) -> str:
        """获取 API 密钥"""
        if self.config.api_key:
            return self.config.api_key

        env_var = self.config.api_key_env or "ANTHROPIC_API_KEY"
        api_key = os.getenv(env_var)

        if not api_key:
            raise AuthenticationError(
                f"Claude API key not found. Set {env_var} environment variable "
                "or provide api_key in config."
            )

        return api_key

    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> LLMResponse:
        """
        生成文本（非对话模式）

        Args:
            prompt: 用户提示
            system_prompt: 系统提示
            temperature: 温度参数
            max_tokens: 最大 token 数
            **kwargs: 其他参数

        Returns:
            LLMResponse: LLM 响应
        """
        self._log_request(prompt, system_prompt)

        effective_temp = self._get_effective_temperature(temperature)
        effective_max_tokens = self._get_effective_max_tokens(max_tokens)

        # Claude 需要 max_tokens 最小值
        if effective_max_tokens < 1:
            effective_max_tokens = 2048

        return self._call_with_retry(
            self._content_create,
            prompt=prompt,
            system_prompt=system_prompt,
            temperature=effective_temp,
            max_tokens=effective_max_tokens,
            **kwargs
        )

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
        self._log_request(prompt, system_prompt)

        effective_temp = self._get_effective_temperature(temperature)
        effective_max_tokens = self._get_effective_max_tokens(max_tokens)

        if effective_max_tokens < 1:
            effective_max_tokens = 2048

        try:
            with self._client.messages.stream(
                model=self.config.model,
                max_tokens=effective_max_tokens,
                temperature=effective_temp,
                system=system_prompt if system_prompt else None,
                messages=[{"role": "user", "content": prompt}],
                **kwargs
            ) as stream:
                for text_chunk in stream.text_stream:
                    yield text_chunk

        except Anthropic_RateLimitError as e:
            logger.warning(f"Claude rate limit hit: {e}")
            raise RateLimitError(f"Claude rate limit exceeded: {e}") from e
        except Anthropic_APIError as e:
            logger.error(f"Claude API error: {e}")
            raise APIError(f"Claude API error: {e}") from e
        except Exception as e:
            logger.error(f"Unexpected error in stream generation: {e}")
            raise LLMError(f"Stream generation failed: {e}") from e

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
        logger.debug(f"Chat request with {len(messages)} messages")

        # 转换消息格式：Claude 使用不同的 role 名称
        claude_messages = []
        system_prompt = None

        for msg in messages:
            role = msg.get("role")
            content = msg.get("content", "")

            if role == "system":
                # Claude 的 system 消息单独传递
                system_prompt = content
            elif role == "user":
                claude_messages.append({"role": "user", "content": content})
            elif role == "assistant":
                claude_messages.append({"role": "assistant", "content": content})
            else:
                # 未知 role 当作用户消息处理
                claude_messages.append({"role": "user", "content": f"{role}: {content}"})

        effective_temp = self._get_effective_temperature(temperature)
        effective_max_tokens = self._get_effective_max_tokens(max_tokens)

        if effective_max_tokens < 1:
            effective_max_tokens = 2048

        return self._call_with_retry(
            self._messages_create,
            messages=claude_messages,
            system_prompt=system_prompt,
            temperature=effective_temp,
            max_tokens=effective_max_tokens,
            **kwargs
        )

    def _content_create(
        self,
        prompt: str,
        system_prompt: Optional[str],
        temperature: float,
        max_tokens: int,
        **kwargs
    ) -> LLMResponse:
        """
        调用 Content Creation API

        Args:
            prompt: 用户提示
            system_prompt: 系统提示
            temperature: 温度参数
            max_tokens: 最大 token 数
            **kwargs: 其他参数

        Returns:
            LLMResponse: LLM 响应
        """
        try:
            response = self._client.messages.create(
                model=self.config.model,
                max_tokens=max_tokens,
                temperature=temperature,
                system=system_prompt if system_prompt else None,
                messages=[{"role": "user", "content": prompt}],
                **kwargs
            )

            content = ""
            if response.content and len(response.content) > 0:
                # 获取文本内容
                for block in response.content:
                    if hasattr(block, 'text'):
                        content += block.text

            llm_response = LLMResponse(
                content=content,
                model=response.model,
                usage={
                    "prompt_tokens": response.usage.input_tokens if response.usage else 0,
                    "completion_tokens": response.usage.output_tokens if response.usage else 0,
                    "total_tokens": (
                        response.usage.input_tokens + response.usage.output_tokens
                    ) if response.usage else 0,
                },
                finish_reason=response.stop_reason or "unknown",
                raw_response=response.model_dump() if hasattr(response, 'model_dump') else None,
            )

            self._log_response(llm_response)
            return llm_response

        except Anthropic_RateLimitError as e:
            logger.warning(f"Claude rate limit hit: {e}")
            raise RateLimitError(f"Claude rate limit exceeded: {e}") from e
        except Anthropic_APIError as e:
            error_msg = str(e)
            if "401" in error_msg or "authentication" in error_msg.lower():
                raise AuthenticationError(f"Claude authentication failed: {e}") from e
            elif "400" in error_msg or "invalid_request" in error_msg.lower():
                raise InvalidRequestError(f"Claude invalid request: {e}") from e
            else:
                raise APIError(f"Claude API error: {e}") from e
        except Exception as e:
            logger.error(f"Unexpected error in content creation: {e}")
            raise LLMError(f"Content creation failed: {e}") from e

    def _messages_create(
        self,
        messages: List[Dict[str, str]],
        system_prompt: Optional[str],
        temperature: float,
        max_tokens: int,
        **kwargs
    ) -> LLMResponse:
        """
        调用 Messages API（对话模式）

        Args:
            messages: 消息列表
            system_prompt: 系统提示
            temperature: 温度参数
            max_tokens: 最大 token 数
            **kwargs: 其他参数

        Returns:
            LLMResponse: LLM 响应
        """
        try:
            response = self._client.messages.create(
                model=self.config.model,
                max_tokens=max_tokens,
                temperature=temperature,
                system=system_prompt if system_prompt else None,
                messages=messages,
                **kwargs
            )

            content = ""
            if response.content and len(response.content) > 0:
                for block in response.content:
                    if hasattr(block, 'text'):
                        content += block.text

            llm_response = LLMResponse(
                content=content,
                model=response.model,
                usage={
                    "prompt_tokens": response.usage.input_tokens if response.usage else 0,
                    "completion_tokens": response.usage.output_tokens if response.usage else 0,
                    "total_tokens": (
                        response.usage.input_tokens + response.usage.output_tokens
                    ) if response.usage else 0,
                },
                finish_reason=response.stop_reason or "unknown",
                raw_response=response.model_dump() if hasattr(response, 'model_dump') else None,
            )

            self._log_response(llm_response)
            return llm_response

        except Anthropic_RateLimitError as e:
            logger.warning(f"Claude rate limit hit: {e}")
            raise RateLimitError(f"Claude rate limit exceeded: {e}") from e
        except Anthropic_APIError as e:
            error_msg = str(e)
            if "401" in error_msg or "authentication" in error_msg.lower():
                raise AuthenticationError(f"Claude authentication failed: {e}") from e
            elif "400" in error_msg or "invalid_request" in error_msg.lower():
                raise InvalidRequestError(f"Claude invalid request: {e}") from e
            else:
                raise APIError(f"Claude API error: {e}") from e
        except Exception as e:
            logger.error(f"Unexpected error in messages creation: {e}")
            raise LLMError(f"Messages creation failed: {e}") from e

    def _call_with_retry(
        self,
        func,
        max_retries: int = 3,
        initial_delay: float = 1.0,
        **kwargs
    ) -> LLMResponse:
        """
        带重试的调用

        Args:
            func: 要调用的函数
            max_retries: 最大重试次数
            initial_delay: 初始延迟（秒）
            **kwargs: 传递给函数的参数

        Returns:
            LLMResponse: LLM 响应
        """
        last_exception = None
        delay = initial_delay

        for attempt in range(max_retries):
            try:
                return func(**kwargs)
            except RateLimitError:
                # 速率限制，重试
                if attempt < max_retries - 1:
                    logger.warning(f"Rate limit hit, retrying in {delay}s (attempt {attempt + 1}/{max_retries})")
                    time.sleep(delay)
                    delay *= 2  # 指数退避
                else:
                    raise
            except (AuthenticationError, InvalidRequestError):
                # 认证和请求错误不重试
                raise
            except APIError as e:
                # 其他 API 错误，可能临时，重试
                last_exception = e
                if attempt < max_retries - 1:
                    logger.warning(f"API error: {e}, retrying in {delay}s (attempt {attempt + 1}/{max_retries})")
                    time.sleep(delay)
                    delay *= 2
                else:
                    raise last_exception from e
            except LLMError:
                raise

        raise last_exception if last_exception else LLMError("Max retries exceeded")