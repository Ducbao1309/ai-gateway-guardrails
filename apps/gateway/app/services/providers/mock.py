"""Deterministic mock provider for local development, demos, and fallback tests."""

import asyncio
import uuid
from collections.abc import AsyncIterator

from app.services.providers.base import BaseProvider, ChatCompletionResult, ProviderError


class MockProvider(BaseProvider):
    """Simulates fast/strong LLM responses without requiring external API keys."""

    def __init__(self, name: str = "mock", force_fail: bool = False) -> None:
        self.name = name
        self.force_fail = force_fail

    @staticmethod
    def _estimate_tokens(text: str) -> int:
        return max(4, int(len(text.split()) * 1.35))

    def _build_reply(self, model: str, messages: list[dict[str, str]]) -> str:
        user_msgs = [m["content"] for m in messages if m.get("role") == "user"]
        last_prompt = user_msgs[-1] if user_msgs else "Hello"
        if self.force_fail or "[SIMULATE_ERROR]" in last_prompt:
            if self.name == "mock-primary":
                raise ProviderError(self.name, 503, "Simulated upstream overload")
        return (
            f"[{self.name}/{model}] Processed prompt safely: "
            f"\"{last_prompt[:140]}\". "
            "Response generated via AegisGate local provider."
        )

    async def chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> ChatCompletionResult:
        """Return a realistic deterministic completion."""
        if self.force_fail:
            raise ProviderError(self.name, 503, "Simulated provider failure")

        await asyncio.sleep(0.02)
        reply = self._build_reply(model, messages)
        prompt_text = " ".join(m.get("content", "") for m in messages)
        return ChatCompletionResult(
            id=f"chatcmpl-{uuid.uuid4().hex[:12]}",
            model=model,
            provider=self.name,
            content=reply,
            prompt_tokens=self._estimate_tokens(prompt_text),
            completion_tokens=self._estimate_tokens(reply),
        )

    async def stream_chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        """Yield word-by-word text chunks for SSE streaming."""
        result = await self.chat(model, messages, temperature=temperature, max_tokens=max_tokens)
        words = result.content.split(" ")
        for idx, word in enumerate(words):
            suffix = " " if idx < len(words) - 1 else ""
            await asyncio.sleep(0.005)
            yield word + suffix
