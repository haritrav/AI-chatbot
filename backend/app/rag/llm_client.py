"""Modular LLM client supporting OpenAI and Anthropic Claude with error handling."""

from abc import ABC, abstractmethod

import anthropic
import httpx
import openai

from app.config import ConfigurationError, get_settings


class LLMServiceError(RuntimeError):
    """Raised when an upstream LLM call fails after safe error handling."""


class BaseLLMClient(ABC):
    @abstractmethod
    def generate(self, system_prompt: str, user_prompt: str) -> str:
        ...


class OpenAILLMClient(BaseLLMClient):
    def __init__(
        self,
        api_key: str,
        model: str,
        timeout: int,
        max_tokens: int,
        base_url: str | None = None,
    ) -> None:
        self.client = openai.OpenAI(
            api_key=api_key,
            base_url=base_url.strip() if base_url and base_url.strip() else None,
            timeout=float(timeout),
        )
        self.model = model
        self.max_tokens = max_tokens

    def _is_gemini_endpoint(self) -> bool:
        return "generativelanguage.googleapis.com" in str(self.client.base_url) or self.model.startswith("gemini-")

    def _native_gemini_generate(self, system_prompt: str, user_prompt: str) -> str:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        base_payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        }
        headers = {"x-goog-api-key": self.client.api_key, "Content-Type": "application/json"}
        gen_configs = [
            {
                "temperature": 0.2,
                "maxOutputTokens": max(self.max_tokens, 2048),
                "thinkingConfig": {"thinkingBudget": 0},
            },
            {
                "temperature": 0.2,
                "maxOutputTokens": max(self.max_tokens, 2048),
            },
        ]
        last_err: Exception | None = None
        for cfg in gen_configs:
            try:
                resp = httpx.post(
                    url,
                    headers=headers,
                    json={**base_payload, "generationConfig": cfg},
                    timeout=30.0,
                )
                if resp.status_code == 400 and "thinkingConfig" in cfg:
                    continue
                resp.raise_for_status()
                data = resp.json()
                candidates = data.get("candidates") or []
                for cand in candidates:
                    parts = (cand.get("content") or {}).get("parts") or []
                    text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
                    if text:
                        return text
                raise LLMServiceError("Gemini returned an empty response.")
            except LLMServiceError:
                raise
            except Exception as exc:
                last_err = exc
        raise LLMServiceError(f"Gemini API error: {last_err}") from last_err

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        is_gemini = self._is_gemini_endpoint()
        kwargs: dict = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
            "max_tokens": max(self.max_tokens, 2048) if is_gemini else self.max_tokens,
        }
        if is_gemini:
            kwargs["reasoning_effort"] = "none"

        try:
            response = self.client.chat.completions.create(**kwargs)
            content = response.choices[0].message.content
            if not content or not content.strip():
                if is_gemini:
                    return self._native_gemini_generate(system_prompt, user_prompt)
                raise LLMServiceError("LLM returned an empty response.")
            return content.strip()
        except openai.RateLimitError as exc:
            raise LLMServiceError("AI provider rate limit reached. Please retry shortly.") from exc
        except openai.APITimeoutError as exc:
            raise LLMServiceError("AI provider request timed out.") from exc
        except openai.APIError as exc:
            if is_gemini:
                return self._native_gemini_generate(system_prompt, user_prompt)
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
    openai_compat = {
        "openai": (settings.OPENAI_API_KEY, settings.OPENAI_MODEL, settings.OPENAI_BASE_URL),
        "gemini": (settings.GEMINI_API_KEY, settings.GEMINI_MODEL, settings.GEMINI_BASE_URL),
        "groq": (settings.GROQ_API_KEY, settings.GROQ_MODEL, settings.GROQ_BASE_URL),
    }
    if settings.LLM_PROVIDER in openai_compat:
        api_key, model, base_url = openai_compat[settings.LLM_PROVIDER]
        return OpenAILLMClient(
            api_key=api_key,
            model=model,
            timeout=settings.LLM_TIMEOUT_SECONDS,
            max_tokens=settings.LLM_MAX_TOKENS,
            base_url=base_url,
        )
    if settings.LLM_PROVIDER == "anthropic":
        return AnthropicLLMClient(
            api_key=settings.ANTHROPIC_API_KEY,
            model=settings.ANTHROPIC_MODEL,
            timeout=settings.LLM_TIMEOUT_SECONDS,
            max_tokens=settings.LLM_MAX_TOKENS,
        )
    raise ConfigurationError(f"Unsupported LLM_PROVIDER: {settings.LLM_PROVIDER}")
