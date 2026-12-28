"""Modular LLM client supporting OpenAI and Anthropic Claude with error handling."""

from abc import ABC, abstractmethod

import anthropic
import openai

from app.config import ConfigurationError, get_settings


class LLMServiceError(RuntimeError):
    """Raised when an upstream LLM call fails after safe error handling."""


class BaseLLMClient(ABC):
    @abstractmethod
    def generate(self, system_prompt: str, user_prompt: str) -> str:
        ...


class OpenAILLMClient(BaseLLMClient):
    def __init__(self, api_key: str, model: str, timeout: int, max_tokens: int) -> None:
        self.client = openai.OpenAI(api_key=api_key, timeout=float(timeout))
        self.model = model
        self.max_tokens = max_tokens

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.2,
                max_tokens=self.max_tokens,
            )
            content = response.choices[0].message.content
            if not content or not content.strip():
                raise LLMServiceError("LLM returned an empty response.")
            return content.strip()
        except openai.RateLimitError as exc:
            raise LLMServiceError("AI provider rate limit reached. Please retry shortly.") from exc
        except openai.APITimeoutError as exc:
            raise LLMServiceError("AI provider request timed out.") from exc
        except openai.APIError as exc:
            raise LLMServiceError(f"AI provider error: {exc}") from exc


class AnthropicLLMClient(BaseLLMClient):
    def __init__(self, api_key: str, model: str, timeout: int, max_tokens: int) -> None:
        self.client = anthropic.Anthropic(api_key=api_key, timeout=float(timeout))
        self.model = model
        self.max_tokens = max_tokens

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        try:
            response = self.client.messages.create(
                model=self.model,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
                temperature=0.2,
                max_tokens=self.max_tokens,
            )
            parts = [block.text for block in response.content if getattr(block, "type", "") == "text"]
            content = "\n".join(parts).strip()
            if not content:
                raise LLMServiceError("Anthropic returned an empty response.")
            return content
        except anthropic.RateLimitError as exc:
            raise LLMServiceError("Anthropic rate limit reached. Please retry shortly.") from exc
        except anthropic.APITimeoutError as exc:
            raise LLMServiceError("Anthropic request timed out.") from exc
        except anthropic.APIError as exc:
            raise LLMServiceError(f"Anthropic API error: {exc}") from exc


_custom_llm_client: BaseLLMClient | None = None


def set_llm_client(client: BaseLLMClient | None) -> None:
    """Allow test suites to inject a deterministic LLM client."""
    global _custom_llm_client
    _custom_llm_client = client


def get_llm_client() -> BaseLLMClient:
    if _custom_llm_client is not None:
        return _custom_llm_client

    settings = get_settings()
    settings.require_llm_credentials()
    if settings.LLM_PROVIDER == "openai":
        return OpenAILLMClient(
            api_key=settings.OPENAI_API_KEY,
            model=settings.OPENAI_MODEL,
            timeout=settings.LLM_TIMEOUT_SECONDS,
            max_tokens=settings.LLM_MAX_TOKENS,
        )
    if settings.LLM_PROVIDER == "anthropic":
        return AnthropicLLMClient(
            api_key=settings.ANTHROPIC_API_KEY,
            model=settings.ANTHROPIC_MODEL,
            timeout=settings.LLM_TIMEOUT_SECONDS,
            max_tokens=settings.LLM_MAX_TOKENS,
        )
    raise ConfigurationError(f"Unsupported LLM_PROVIDER: {settings.LLM_PROVIDER}")
