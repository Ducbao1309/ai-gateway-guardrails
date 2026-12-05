"""Complexity-aware model router with circuit breaker and fallback chain."""

import time
from dataclasses import dataclass

from app.core.config import Settings
from app.core.metrics import PROVIDER_FALLBACKS_TOTAL
from app.services.providers.base import BaseProvider, ChatCompletionResult, ProviderError
from app.services.providers.mock import MockProvider
from app.services.providers.openai_compat import OpenAICompatibleProvider


class CircuitBreaker:
    """In-memory per-provider circuit breaker with failure threshold and cooldown."""

    def __init__(self, failure_threshold: int = 3, cooldown_seconds: int = 60) -> None:
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self._failures: dict[str, int] = {}
        self._open_until: dict[str, float] = {}

    def is_open(self, provider_name: str) -> bool:
        """Return True when the provider is temporarily isolated."""
        until = self._open_until.get(provider_name, 0.0)
        if until == 0.0:
            return False
        if time.time() >= until:
            self._open_until.pop(provider_name, None)
            self._failures[provider_name] = 0
            return False
        return True

    def record_success(self, provider_name: str) -> None:
        """Reset failure counters after a successful call."""
        self._failures[provider_name] = 0
        self._open_until.pop(provider_name, None)

    def record_failure(self, provider_name: str) -> None:
        """Increment failure count and open circuit when threshold is reached."""
        count = self._failures.get(provider_name, 0) + 1
        self._failures[provider_name] = count
        if count >= self.failure_threshold:
            self._open_until[provider_name] = time.time() + self.cooldown_seconds


@dataclass
class RouteCandidate:
    """Single (provider, model, tier) execution target."""

    provider: BaseProvider
    model: str
    tier: str


@dataclass
class RoutedExecutionResult:
    """Result after executing across the fallback chain."""

    result: ChatCompletionResult
    tier: str
    fallback_used: bool


class ModelRouter:
    """Selects optimal model tier and falls back cleanly on upstream errors."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=settings.circuit_breaker_failure_threshold,
            cooldown_seconds=settings.circuit_breaker_cooldown_seconds,
        )
        self._providers = self._build_providers(settings)

    @staticmethod
    def _build_providers(settings: Settings) -> dict[str, BaseProvider]:
        providers: dict[str, BaseProvider] = {}
        if settings.openai_api_key:
            providers["openai"] = OpenAICompatibleProvider(
                name="openai",
                api_key=settings.openai_api_key,
                base_url=settings.openai_base_url,
            )
        if settings.gemini_api_key:
            providers["gemini"] = OpenAICompatibleProvider(
                name="gemini",
                api_key=settings.gemini_api_key,
                base_url="https://generativelanguage.googleapis.com/v1beta/openai",
            )
        if settings.groq_api_key:
            providers["groq"] = OpenAICompatibleProvider(
                name="groq",
                api_key=settings.groq_api_key,
                base_url="https://api.groq.com/openai/v1",
            )
        if settings.enable_mock_fallback or not providers:
            providers["mock-primary"] = MockProvider(name="mock-primary")
            providers["mock-fallback"] = MockProvider(name="mock-fallback")
        return providers

    @staticmethod
    def determine_tier(
        requested_model: str,
        messages: list[dict[str, str]],
        routing_policy: str,
    ) -> str:
        """Infer 'fast' or 'strong' tier based on policy and prompt complexity."""
        if requested_model in {"gpt-4o", "gemini-2.5-pro", "mock-strong"}:
            return "strong"
        fast_models = {
            "gpt-4o-mini",
            "gemini-2.5-flash",
            "llama-3.1-8b-instant",
            "mock-fast",
        }
        if requested_model in fast_models:
            return "fast"

        if routing_policy == "cost_saver":
            return "fast"
        if routing_policy == "quality_first":
            return "strong"

        total_chars = sum(len(m.get("content", "")) for m in messages)
        joined_lower = " ".join(m.get("content", "").lower() for m in messages)
        complex_signals = ("architecture", "refactor", "sql", "kubernetes", "```", "security")
        if total_chars > 900 or any(sig in joined_lower for sig in complex_signals):
            return "strong"
        return "fast"

    def build_candidates(
        self,
        requested_model: str,
        messages: list[dict[str, str]],
        routing_policy: str = "auto",
    ) -> list[RouteCandidate]:
        """Build ordered list of provider+model candidates for the request."""
        tier = self.determine_tier(requested_model, messages, routing_policy)
        candidates: list[RouteCandidate] = []

        if "openai" in self._providers:
            model_name = requested_model if requested_model.startswith("gpt-") else (
                "gpt-4o" if tier == "strong" else "gpt-4o-mini"
            )
            candidates.append(RouteCandidate(self._providers["openai"], model_name, tier))

        if "gemini" in self._providers:
            model_name = requested_model if requested_model.startswith("gemini-") else (
                "gemini-2.5-pro" if tier == "strong" else "gemini-2.5-flash"
            )
            candidates.append(RouteCandidate(self._providers["gemini"], model_name, tier))

        if "groq" in self._providers:
            candidates.append(
                RouteCandidate(self._providers["groq"], "llama-3.1-8b-instant", "fast")
            )

        if "mock-primary" in self._providers:
            mock_model = "mock-strong" if tier == "strong" else "mock-fast"
            candidates.append(RouteCandidate(self._providers["mock-primary"], mock_model, tier))
        if "mock-fallback" in self._providers:
            mock_model = "mock-strong" if tier == "strong" else "mock-fast"
            candidates.append(RouteCandidate(self._providers["mock-fallback"], mock_model, tier))

        return candidates

    async def execute_chat(
        self,
        requested_model: str,
        messages: list[dict[str, str]],
        routing_policy: str = "auto",
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> RoutedExecutionResult:
        """Execute request across candidates with circuit breaker and fallback."""
        candidates = self.build_candidates(requested_model, messages, routing_policy)
        healthy = [c for c in candidates if not self.circuit_breaker.is_open(c.provider.name)]
        ordered = healthy if healthy else candidates

        last_error: Exception | None = None
        first_provider_name: str | None = None

        for idx, candidate in enumerate(ordered):
            if idx == 0:
                first_provider_name = candidate.provider.name
            try:
                res = await candidate.provider.chat(
                    model=candidate.model,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                self.circuit_breaker.record_success(candidate.provider.name)
                fallback_used = idx > 0
                if fallback_used and first_provider_name:
                    PROVIDER_FALLBACKS_TOTAL.labels(
                        from_provider=first_provider_name,
                        to_provider=candidate.provider.name,
                    ).inc()
                return RoutedExecutionResult(
                    result=res,
                    tier=candidate.tier,
                    fallback_used=fallback_used,
                )
            except ProviderError as exc:
                self.circuit_breaker.record_failure(candidate.provider.name)
                last_error = exc

        raise last_error or ProviderError("router", 503, "No providers available")
