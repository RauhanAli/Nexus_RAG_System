"""LLM provider abstraction (OpenAI).

Each provider returns plain text plus token usage. Grounding, citation parsing and
verification happen *outside* the provider so they are identical for every model.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.config import get_settings
from app.core.errors import ProviderUnavailable


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    refused: bool = False
    note: str | None = None


class LLMProvider(Protocol):
    name: str

    def complete(self, *, system: str, user: str, model: str, temperature: float, max_tokens: int) -> LLMResult: ...


class OpenAIProvider:
    name = "openai"

    def __init__(self) -> None:
        key = get_settings().openai_api_key
        if not key:
            raise ProviderUnavailable("OpenAI generation requires OPENAI_API_KEY")
        from openai import OpenAI

        self.client = OpenAI(api_key=key, timeout=120)

    def complete(self, *, system: str, user: str, model: str, temperature: float, max_tokens: int) -> LLMResult:
        r = self.client.chat.completions.create(
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        )
        u = r.usage
        return LLMResult(
            text=r.choices[0].message.content or "",
            provider=self.name,
            model=model,
            prompt_tokens=u.prompt_tokens if u else 0,
            completion_tokens=u.completion_tokens if u else 0,
        )


def get_llm(provider: str) -> LLMProvider:
    if provider == "openai":
        return OpenAIProvider()
    raise ProviderUnavailable(f"'{provider}' is not an LLM provider")
