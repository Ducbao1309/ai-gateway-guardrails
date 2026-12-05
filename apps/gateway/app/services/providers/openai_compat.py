"""OpenAI-compatible HTTP provider adapter (OpenAI, Groq, Gemini, Ollama)."""

import json
import uuid
from collections.abc import AsyncIterator

import httpx

from app.services.providers.base import BaseProvider, ChatCompletionResult, ProviderError


class OpenAICompatibleProvider(BaseProvider):
    """Async adapter for any OpenAI-compatible /chat/completions endpoint."""

    def __init__(
        self,
        name: str,
        api_key: str,
        base_url: str,
        timeout_seconds: float = 30.0,
    ) -> None:
        self.name = name
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    async def chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> ChatCompletionResult:
        """Send non-streaming completion request via httpx."""
        payload: dict = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "stream": False,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=self._headers(),
                    json=payload,
                )
        except httpx.RequestError as exc:
            raise ProviderError(self.name, 502, f"Network error: {exc}") from exc

        if resp.status_code >= 400:
            raise ProviderError(self.name, resp.status_code, resp.text[:300])

        data = resp.json()
        choices = data.get("choices", [])
        if not choices:
            raise ProviderError(self.name, 502, "Empty choices returned by provider")

        usage = data.get("usage", {})
        message = choices[0].get("message", {})
        return ChatCompletionResult(
            id=data.get("id", f"chatcmpl-{uuid.uuid4().hex[:12]}"),
            model=data.get("model", model),
            provider=self.name,
            content=message.get("content", "") or "",
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
            finish_reason=choices[0].get("finish_reason", "stop") or "stop",
        )

    async def stream_chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        """Stream SSE deltas from an OpenAI-compatible provider."""
        payload: dict = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "stream": True,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                async with client.stream(
                    "POST",
                    f"{self.base_url}/chat/completions",
                    headers=self._headers(),
                    json=payload,
                ) as resp:
                    if resp.status_code >= 400:
                        body = await resp.aread()
                        raise ProviderError(self.name, resp.status_code, body.decode("utf-8")[:300])

                    async for line in resp.aiter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        if raw == "[DONE]":
                            break
                        chunk = json.loads(raw)
                        delta = chunk.get("choices", [{}])[0].get("delta", {})
                        content = delta.get("content")
                        if content:
                            yield content
        except httpx.RequestError as exc:
            raise ProviderError(self.name, 502, f"Stream error: {exc}") from exc
