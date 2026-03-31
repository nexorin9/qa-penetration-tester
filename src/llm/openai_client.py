"""
OpenAI GPT LLM 提供商实现
支持 GPT-4、GPT-3.5 等 OpenAI 模型
"""

import os
import time
from typing import Optional, Generator, Dict, Any, List

import openai
from openai import OpenAI, APIError as OpenAI_APIError, RateLimitError as OpenAI_RateLimitError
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


class OpenAIClient(LLMProvider):
    """OpenAI GPT 提供商"""

    def __init__(self, config: LLMConfig):
        """
        初始化 OpenAI 客户端

        Args:
            config: LLM 配置
        """
        super().__init__(config)
        self._api_key = self._get_api_key()
        self._client = OpenAI(
            api_key=self._api_key,
            timeout=config.timeout if config.timeout else 120,
        )
        logger.info(f"OpenAI client initialized with model: {config.model}")

    def _get_api_key(self) -> str:
        """获取 API 密钥"""
        if self.config.api_key:
            return self.config.api_key

        env_var = self.config.api_key_env or "OPENAI_API_KEY"
        api_key = os.getenv(env_var)

        if not api_key:
            raise AuthenticationError(
                f"OpenAI API key not found. Set {env_var} environment variable "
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

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        return self._call_with_retry(
            self._chat_complete,
            messages=messages,
            temperature=self._get_effective_temperature(temperature),
            max_tokens=self._get_effective_max_tokens(max_tokens),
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

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        effective_temp = self._get_effective_temperature(temperature)
        effective_max_tokens = self._get_effective_max_tokens(max_tokens)

        try:
            stream = self._client.chat.completions.create(
                model=self.config.model,
                messages=messages,
                temperature=effective_temp,
                max_tokens=effective_max_tokens,
                stream=True,
                **kwargs
            )

            for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content

        except OpenAI_RateLimitError as e:
            logger.warning(f"OpenAI rate limit hit: {e}")
            raise RateLimitError(f"OpenAI rate limit exceeded: {e}") from e
        except OpenAI_APIError as e:
            logger.error(f"OpenAI API error: {e}")
            raise APIError(f"OpenAI API error: {e}") from e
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
            messages: 消息列表
            temperature: 温度参数
            max_tokens: 最大 token 数
            **kwargs: 其他参数

        Returns:
            LLMResponse: LLM 响应
        """
        logger.debug(f"Chat request with {len(messages)} messages")

        return self._call_with_retry(
            self._chat_complete,
            messages=messages,
            temperature=self._get_effective_temperature(temperature),
            max_tokens=self._get_effective_max_tokens(max_tokens),
            **kwargs
        )

    def _chat_complete(
        self,
        messages: List[Dict[str, str]],
        temperature: float,
        max_tokens: int,
        **kwargs
    ) -> LLMResponse:
        """
        调用 Chat Completion API

        Args:
            messages: 消息列表
            temperature: 温度参数
            max_tokens: 最大 token 数
            **kwargs: 其他参数

        Returns:
            LLMResponse: LLM 响应
        """
        try:
            response = self._client.chat.completions.create(
                model=self.config.model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                **kwargs
            )

            choice = response.choices[0]
            usage = response.usage

            llm_response = LLMResponse(
                content=choice.message.content or "",
                model=response.model,
                usage={
                    "prompt_tokens": usage.prompt_tokens if usage else 0,
                    "completion_tokens": usage.completion_tokens if usage else 0,
                    "total_tokens": usage.total_tokens if usage else 0,
                },
                finish_reason=choice.finish_reason or "unknown",
                raw_response=response.model_dump() if hasattr(response, 'model_dump') else None,
            )

            self._log_response(llm_response)
            return llm_response

        except OpenAI_RateLimitError as e:
            logger.warning(f"OpenAI rate limit hit: {e}")
            raise RateLimitError(f"OpenAI rate limit exceeded: {e}") from e
        except OpenAI_APIError as e:
            error_msg = str(e)
            if "401" in error_msg or "authentication" in error_msg.lower():
                raise AuthenticationError(f"OpenAI authentication failed: {e}") from e
            elif "400" in error_msg or "invalid_request" in error_msg.lower():
                raise InvalidRequestError(f"OpenAI invalid request: {e}") from e
            else:
                raise APIError(f"OpenAI API error: {e}") from e
        except Exception as e:
            logger.error(f"Unexpected error in chat completion: {e}")
            raise LLMError(f"Chat completion failed: {e}") from e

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