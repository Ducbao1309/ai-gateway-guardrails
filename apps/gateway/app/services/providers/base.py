"""Upstream LLM provider abstractions and shared request/response models."""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass


@dataclass
class ChatCompletionResult:
    """Normalized response returned by any upstream LLM provider."""

    id: str
    model: str
    provider: str
    content: str
    prompt_tokens: int
    completion_tokens: int
    finish_reason: str = "stop"


class ProviderError(Exception):
    """Raised when an upstream LLM provider fails or times out."""

    def __init__(self, provider: str, status_code: int, message: str) -> None:
        self.provider = provider
        self.status_code = status_code
        self.message = message
        super().__init__(f"[{provider}] HTTP {status_code}: {message}")


class BaseProvider(ABC):
    """Abstract base class for LLM provider adapters."""

    name: str

    @abstractmethod
    async def chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> ChatCompletionResult:
        """Execute a non-streaming chat completion request."""

    @abstractmethod
    async def stream_chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        """Yield incremental text deltas for a streaming request."""
