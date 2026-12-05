"""End-to-end chat completion orchestration pipeline for AegisGate."""

import time
import uuid
from dataclasses import dataclass, field

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.metrics import (
    CACHE_HITS_TOTAL,
    COST_USD_TOTAL,
    PII_REDACTIONS_TOTAL,
    REQUEST_LATENCY_SECONDS,
    REQUESTS_TOTAL,
    SAVED_USD_TOTAL,
    TOKENS_TOTAL,
)
from app.core.security import hash_api_key
from app.db.models import RequestLog, VirtualKey
from app.services.billing.pricing import calculate_cost_usd
from app.services.billing.rate_limiter import RateBudgetManager
from app.services.cache.cache_manager import CacheManager
from app.services.guardrails.injection_scanner import scan_prompt_injection
from app.services.guardrails.pii_detector import redact_pii_text, restore_pii_text
from app.services.providers.base import ProviderError
from app.services.router.model_router import ModelRouter


@dataclass
class GatewayContext:
    """Shared runtime singletons held on app.state."""

    settings: Settings
    rate_budget: RateBudgetManager
    cache: CacheManager
    router: ModelRouter


@dataclass
class GatewayCompletionResponse:
    """Structured gateway response including observability metadata."""

    request_id: str
    openai_payload: dict
    cache_status: str
    provider: str
    model: str
    estimated_cost_usd: float
    saved_cost_usd: float
    latency_ms: int
    fallback_used: bool
    pii_redacted_types: list[str] = field(default_factory=list)
    similarity: float = 0.0


async def _authenticate_virtual_key(db: AsyncSession, raw_key: str) -> VirtualKey:
    if not raw_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Virtual API Key in Authorization header",
        )
    key_hash = hash_api_key(raw_key)
    stmt = select(VirtualKey).where(VirtualKey.key_hash == key_hash, VirtualKey.is_active.is_(True))
    vkey = (await db.execute(stmt)).scalar_one_or_none()
    if vkey is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive Virtual API Key",
        )
    return vkey


async def _record_log(
    db: AsyncSession,
    *,
    workspace_id: str,
    virtual_key_id: str | None,
    request_id: str,
    requested_model: str,
    routed_provider: str,
    routed_model: str,
    cache_status: str,
    status_code: int,
    prompt_tokens: int,
    completion_tokens: int,
    estimated_cost_usd: float,
    saved_cost_usd: float,
    latency_ms: int,
    fallback_used: bool,
    pii_redacted_types: list[str],
    injection_risk_score: float,
    error_message: str | None = None,
) -> None:
    log_row = RequestLog(
        workspace_id=workspace_id,
        virtual_key_id=virtual_key_id,
        request_id=request_id,
        requested_model=requested_model,
        routed_provider=routed_provider,
        routed_model=routed_model,
        cache_status=cache_status,
        status_code=status_code,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        estimated_cost_usd=estimated_cost_usd,
        saved_cost_usd=saved_cost_usd,
        latency_ms=latency_ms,
        fallback_used=fallback_used,
        pii_redacted_types=pii_redacted_types,
        injection_risk_score=injection_risk_score,
        error_message=error_message,
    )
    db.add(log_row)
    await db.commit()


async def process_chat_completion(
    db: AsyncSession,
    ctx: GatewayContext,
    raw_api_key: str,
    requested_model: str,
    messages: list[dict[str, str]],
    temperature: float = 0.2,
    max_tokens: int | None = None,
    cache_bypass: bool = False,
) -> GatewayCompletionResponse:
    """Execute the full gateway pipeline for a chat completion request."""
    started = time.perf_counter()
    request_id = f"req_{uuid.uuid4().hex[:16]}"
    vkey = await _authenticate_virtual_key(db, raw_api_key)

    allowed, _ = await ctx.rate_budget.check_and_increment_rpm(vkey.id, vkey.rpm_limit)
    if not allowed:
        latency_ms = int((time.perf_counter() - started) * 1000)
        await _record_log(
            db,
            workspace_id=vkey.workspace_id,
            virtual_key_id=vkey.id,
            request_id=request_id,
            requested_model=requested_model,
            routed_provider="gateway",
            routed_model="rate-limiter",
            cache_status="BYPASS",
            status_code=429,
            prompt_tokens=0,
            completion_tokens=0,
            estimated_cost_usd=0.0,
            saved_cost_usd=0.0,
            latency_ms=latency_ms,
            fallback_used=False,
            pii_redacted_types=[],
            injection_risk_score=0.0,
            error_message="RPM limit exceeded",
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded ({vkey.rpm_limit} RPM)",
        )

    daily_spend = await ctx.rate_budget.get_daily_spend(vkey.id)
    if daily_spend >= vkey.daily_budget_usd:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"Daily budget exceeded (${vkey.daily_budget_usd:.4f})",
        )

    joined_user_text = "\n".join(
        m.get("content", "") for m in messages if m.get("role") != "system"
    )
    injection_scan = scan_prompt_injection(
        joined_user_text,
        block_threshold=ctx.settings.injection_block_threshold,
    )
    if injection_scan.is_blocked:
        latency_ms = int((time.perf_counter() - started) * 1000)
        await _record_log(
            db,
            workspace_id=vkey.workspace_id,
            virtual_key_id=vkey.id,
            request_id=request_id,
            requested_model=requested_model,
            routed_provider="guardrails",
            routed_model="injection-scanner",
            cache_status="BYPASS",
            status_code=400,
            prompt_tokens=0,
            completion_tokens=0,
            estimated_cost_usd=0.0,
            saved_cost_usd=0.0,
            latency_ms=latency_ms,
            fallback_used=False,
            pii_redacted_types=[],
            injection_risk_score=injection_scan.risk_score,
            error_message=f"Blocked prompt injection: {injection_scan.matched_rules}",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": "Prompt blocked by AegisGate security guardrails",
                "risk_score": injection_scan.risk_score,
                "matched_rules": injection_scan.matched_rules,
            },
        )

    sanitized_messages: list[dict[str, str]] = []
    pii_mappings: dict[str, str] = {}
    pii_counters: dict[str, int] = {}
    pii_types_found: list[str] = []

    for msg in messages:
        content = msg.get("content", "")
        if vkey.pii_mode == "off":
            sanitized_messages.append({"role": msg["role"], "content": content})
            continue
        scan = redact_pii_text(content, existing_mappings=pii_mappings, counters=pii_counters)
        pii_mappings = scan.mappings
        for ptype in scan.detected_types:
            if ptype not in pii_types_found:
                pii_types_found.append(ptype)
            PII_REDACTIONS_TOTAL.labels(pii_type=ptype, action=vkey.pii_mode).inc()
        sanitized_messages.append({"role": msg["role"], "content": scan.redacted_text})

    if vkey.pii_mode == "block" and pii_types_found:
        latency_ms = int((time.perf_counter() - started) * 1000)
        await _record_log(
            db,
            workspace_id=vkey.workspace_id,
            virtual_key_id=vkey.id,
            request_id=request_id,
            requested_model=requested_model,
            routed_provider="guardrails",
            routed_model="pii-blocker",
            cache_status="BYPASS",
            status_code=400,
            prompt_tokens=0,
            completion_tokens=0,
            estimated_cost_usd=0.0,
            saved_cost_usd=0.0,
            latency_ms=latency_ms,
            fallback_used=False,
            pii_redacted_types=pii_types_found,
            injection_risk_score=injection_scan.risk_score,
            error_message=f"Blocked sensitive PII types: {pii_types_found}",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": "Request blocked due to sensitive PII/secrets policy",
                "detected_types": pii_types_found,
            },
        )

    tier = ctx.router.determine_tier(requested_model, sanitized_messages, vkey.routing_policy)
    can_use_cache = (
        vkey.cache_enabled
        and not cache_bypass
        and temperature <= 0.3
        and not pii_types_found
    )

    if can_use_cache:
        cache_hit = await ctx.cache.lookup(db, vkey.workspace_id, tier, sanitized_messages)
        if cache_hit.status != "MISS" and cache_hit.payload is not None:
            latency_ms = int((time.perf_counter() - started) * 1000)
            cached_payload = dict(cache_hit.payload)
            usage = cached_payload.get("usage", {})
            p_tok = int(usage.get("prompt_tokens", 0))
            c_tok = int(usage.get("completion_tokens", 0))
            cached_model = str(cached_payload.get("model", "mock-fast"))
            saved_usd = calculate_cost_usd(cached_model, p_tok, c_tok)

            CACHE_HITS_TOTAL.labels(status=cache_hit.status).inc()
            SAVED_USD_TOTAL.labels(cache_layer=cache_hit.status).inc(saved_usd)
            REQUESTS_TOTAL.labels(
                provider="cache",
                model=cached_model,
                cache_status=cache_hit.status,
                status_code="200",
            ).inc()
            REQUEST_LATENCY_SECONDS.labels(cache_status=cache_hit.status).observe(
                latency_ms / 1000.0
            )

            await _record_log(
                db,
                workspace_id=vkey.workspace_id,
                virtual_key_id=vkey.id,
                request_id=request_id,
                requested_model=requested_model,
                routed_provider="cache",
                routed_model=cached_model,
                cache_status=cache_hit.status,
                status_code=200,
                prompt_tokens=p_tok,
                completion_tokens=c_tok,
                estimated_cost_usd=0.0,
                saved_cost_usd=saved_usd,
                latency_ms=latency_ms,
                fallback_used=False,
                pii_redacted_types=pii_types_found,
                injection_risk_score=injection_scan.risk_score,
            )

            return GatewayCompletionResponse(
                request_id=request_id,
                openai_payload=cached_payload,
                cache_status=cache_hit.status,
                provider="cache",
                model=cached_model,
                estimated_cost_usd=0.0,
                saved_cost_usd=saved_usd,
                latency_ms=latency_ms,
                fallback_used=False,
                pii_redacted_types=pii_types_found,
                similarity=cache_hit.similarity,
            )

    CACHE_HITS_TOTAL.labels(status="MISS").inc()

    try:
        routed = await ctx.router.execute_chat(
            requested_model=requested_model,
            messages=sanitized_messages,
            routing_policy=vkey.routing_policy,
            temperature=temperature,
            max_tokens=max_tokens,
        )
    except ProviderError as exc:
        latency_ms = int((time.perf_counter() - started) * 1000)
        await _record_log(
            db,
            workspace_id=vkey.workspace_id,
            virtual_key_id=vkey.id,
            request_id=request_id,
            requested_model=requested_model,
            routed_provider=exc.provider,
            routed_model=requested_model,
            cache_status="MISS",
            status_code=502,
            prompt_tokens=0,
            completion_tokens=0,
            estimated_cost_usd=0.0,
            saved_cost_usd=0.0,
            latency_ms=latency_ms,
            fallback_used=True,
            pii_redacted_types=pii_types_found,
            injection_risk_score=injection_scan.risk_score,
            error_message=str(exc),
        )
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    res = routed.result
    final_content = res.content
    if vkey.pii_mode == "redact_reversible" and pii_mappings:
        final_content = restore_pii_text(final_content, pii_mappings)

    cost_usd = calculate_cost_usd(res.model, res.prompt_tokens, res.completion_tokens)
    await ctx.rate_budget.add_daily_spend(vkey.id, cost_usd)

    openai_payload = {
        "id": res.id,
        "object": "chat.completion",
        "created": int(time.time()),
        "model": res.model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": final_content},
                "finish_reason": res.finish_reason,
            }
        ],
        "usage": {
            "prompt_tokens": res.prompt_tokens,
            "completion_tokens": res.completion_tokens,
            "total_tokens": res.prompt_tokens + res.completion_tokens,
        },
    }

    if can_use_cache:
        await ctx.cache.store(
            db, vkey.workspace_id, routed.tier, sanitized_messages, openai_payload
        )

    latency_ms = int((time.perf_counter() - started) * 1000)
    TOKENS_TOTAL.labels(provider=res.provider, direction="prompt").inc(res.prompt_tokens)
    TOKENS_TOTAL.labels(provider=res.provider, direction="completion").inc(res.completion_tokens)
    COST_USD_TOTAL.labels(provider=res.provider, model=res.model).inc(cost_usd)
    REQUESTS_TOTAL.labels(
        provider=res.provider,
        model=res.model,
        cache_status="MISS",
        status_code="200",
    ).inc()
    REQUEST_LATENCY_SECONDS.labels(cache_status="MISS").observe(latency_ms / 1000.0)

    await _record_log(
        db,
        workspace_id=vkey.workspace_id,
        virtual_key_id=vkey.id,
        request_id=request_id,
        requested_model=requested_model,
        routed_provider=res.provider,
        routed_model=res.model,
        cache_status="MISS",
        status_code=200,
        prompt_tokens=res.prompt_tokens,
        completion_tokens=res.completion_tokens,
        estimated_cost_usd=cost_usd,
        saved_cost_usd=0.0,
        latency_ms=latency_ms,
        fallback_used=routed.fallback_used,
        pii_redacted_types=pii_types_found,
        injection_risk_score=injection_scan.risk_score,
    )

    return GatewayCompletionResponse(
        request_id=request_id,
        openai_payload=openai_payload,
        cache_status="MISS",
        provider=res.provider,
        model=res.model,
        estimated_cost_usd=cost_usd,
        saved_cost_usd=0.0,
        latency_ms=latency_ms,
        fallback_used=routed.fallback_used,
        pii_redacted_types=pii_types_found,
    )
