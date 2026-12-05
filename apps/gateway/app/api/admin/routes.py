"""Admin REST API for Virtual Keys, Analytics, Logs, and Guardrails Testing."""

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import generate_virtual_key
from app.db.models import RequestLog, VirtualKey, Workspace
from app.db.session import get_db
from app.services.guardrails.injection_scanner import scan_prompt_injection
from app.services.guardrails.pii_detector import redact_pii_text

router = APIRouter(prefix="/admin", tags=["Admin & Analytics"])


def require_admin(x_admin_key: str | None = Header(default=None)) -> None:
    """Validate admin API key header."""
    settings = get_settings()
    if not x_admin_key or x_admin_key != settings.admin_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Admin-Key header",
        )


class CreateKeyInput(BaseModel):
    """Payload to issue a new virtual key."""

    name: str = Field(..., min_length=2, max_length=120)
    workspace_slug: str = "default"
    rpm_limit: int = Field(default=60, ge=1, le=10000)
    daily_budget_usd: float = Field(default=5.0, gt=0.0, le=10000.0)
    pii_mode: str = Field(default="redact_reversible")
    routing_policy: str = Field(default="auto")
    cache_enabled: bool = True


class UpdateKeyInput(BaseModel):
    """Payload to update an existing virtual key policy."""

    is_active: bool | None = None
    rpm_limit: int | None = Field(default=None, ge=1, le=10000)
    daily_budget_usd: float | None = Field(default=None, gt=0.0, le=10000.0)
    pii_mode: str | None = None
    routing_policy: str | None = None
    cache_enabled: bool | None = None


class GuardrailTestInput(BaseModel):
    """Interactive prompt test payload for Guardrails Lab."""

    text: str = Field(..., min_length=1)
    block_threshold: float = Field(default=0.75, ge=0.0, le=1.0)


@router.get("/analytics/summary", dependencies=[Depends(require_admin)])
async def get_analytics_summary(db: AsyncSession = Depends(get_db)) -> dict:
    """Compute summary metrics across all gateway requests."""
    logs = (await db.execute(select(RequestLog))).scalars().all()
    total_requests = len(logs)
    cache_hits = sum(1 for row in logs if row.cache_status in {"HIT_EXACT", "HIT_SEMANTIC"})
    exact_hits = sum(1 for row in logs if row.cache_status == "HIT_EXACT")
    semantic_hits = sum(1 for row in logs if row.cache_status == "HIT_SEMANTIC")
    total_cost = round(sum(row.estimated_cost_usd for row in logs), 6)
    total_saved = round(sum(row.saved_cost_usd for row in logs), 6)
    pii_requests = sum(1 for row in logs if row.pii_redacted_types)
    fallback_count = sum(1 for row in logs if row.fallback_used)

    latencies = sorted(row.latency_ms for row in logs)
    avg_latency = round(sum(latencies) / total_requests, 1) if total_requests else 0.0
    p95_idx = min(int(total_requests * 0.95), total_requests - 1) if total_requests else 0
    p95_latency = latencies[p95_idx] if total_requests else 0

    hit_rate = round((cache_hits / total_requests) * 100, 1) if total_requests else 0.0

    return {
        "total_requests": total_requests,
        "cache_hits": cache_hits,
        "exact_hits": exact_hits,
        "semantic_hits": semantic_hits,
        "cache_hit_rate_pct": hit_rate,
        "total_cost_usd": total_cost,
        "total_saved_usd": total_saved,
        "avg_latency_ms": avg_latency,
        "p95_latency_ms": p95_latency,
        "pii_requests_count": pii_requests,
        "fallback_count": fallback_count,
    }


@router.get("/keys", dependencies=[Depends(require_admin)])
async def list_virtual_keys(db: AsyncSession = Depends(get_db)) -> list[dict]:
    """List all issued virtual keys without revealing hashes."""
    stmt = select(VirtualKey).order_by(VirtualKey.created_at.desc())
    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": row.id,
            "workspace_id": row.workspace_id,
            "name": row.name,
            "key_prefix": row.key_prefix,
            "is_active": row.is_active,
            "rpm_limit": row.rpm_limit,
            "daily_budget_usd": row.daily_budget_usd,
            "pii_mode": row.pii_mode,
            "routing_policy": row.routing_policy,
            "cache_enabled": row.cache_enabled,
            "created_at": row.created_at.isoformat(),
        }
        for row in rows
    ]


@router.post("/keys", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)])
async def create_virtual_key(
    body: CreateKeyInput,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Issue a new Virtual API Key (raw key is returned only once)."""
    ws = (
        await db.execute(select(Workspace).where(Workspace.slug == body.workspace_slug))
    ).scalar_one_or_none()
    if ws is None:
        ws = Workspace(name=body.workspace_slug.title(), slug=body.workspace_slug)
        db.add(ws)
        await db.flush()

    raw_key, key_prefix, key_hash = generate_virtual_key()
    vkey = VirtualKey(
        workspace_id=ws.id,
        name=body.name,
        key_prefix=key_prefix,
        key_hash=key_hash,
        rpm_limit=body.rpm_limit,
        daily_budget_usd=body.daily_budget_usd,
        pii_mode=body.pii_mode,
        routing_policy=body.routing_policy,
        cache_enabled=body.cache_enabled,
    )
    db.add(vkey)
    await db.commit()
    await db.refresh(vkey)

    return {
        "id": vkey.id,
        "name": vkey.name,
        "raw_key": raw_key,
        "key_prefix": vkey.key_prefix,
        "rpm_limit": vkey.rpm_limit,
        "daily_budget_usd": vkey.daily_budget_usd,
        "pii_mode": vkey.pii_mode,
        "routing_policy": vkey.routing_policy,
        "cache_enabled": vkey.cache_enabled,
    }


@router.patch("/keys/{key_id}", dependencies=[Depends(require_admin)])
async def update_virtual_key(
    key_id: str,
    body: UpdateKeyInput,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Update status or policies of an existing virtual key."""
    stmt = select(VirtualKey).where(VirtualKey.id == key_id)
    vkey = (await db.execute(stmt)).scalar_one_or_none()
    if vkey is None:
        raise HTTPException(status_code=404, detail="Virtual key not found")

    for field_name, value in body.model_dump(exclude_none=True).items():
        setattr(vkey, field_name, value)

    await db.commit()
    await db.refresh(vkey)
    return {
        "id": vkey.id,
        "name": vkey.name,
        "is_active": vkey.is_active,
        "rpm_limit": vkey.rpm_limit,
        "daily_budget_usd": vkey.daily_budget_usd,
        "pii_mode": vkey.pii_mode,
        "routing_policy": vkey.routing_policy,
        "cache_enabled": vkey.cache_enabled,
    }


@router.delete("/keys/{key_id}", dependencies=[Depends(require_admin)])
async def delete_virtual_key(key_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Delete a virtual key permanently."""
    stmt = select(VirtualKey).where(VirtualKey.id == key_id)
    vkey = (await db.execute(stmt)).scalar_one_or_none()
    if vkey is None:
        raise HTTPException(status_code=404, detail="Virtual key not found")
    await db.delete(vkey)
    await db.commit()
    return {"deleted": True, "id": key_id}


@router.get("/logs", dependencies=[Depends(require_admin)])
async def list_request_logs(
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Return most recent gateway request logs."""
    stmt = select(RequestLog).order_by(RequestLog.created_at.desc()).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": row.id,
            "request_id": row.request_id,
            "requested_model": row.requested_model,
            "routed_provider": row.routed_provider,
            "routed_model": row.routed_model,
            "cache_status": row.cache_status,
            "status_code": row.status_code,
            "prompt_tokens": row.prompt_tokens,
            "completion_tokens": row.completion_tokens,
            "estimated_cost_usd": row.estimated_cost_usd,
            "saved_cost_usd": row.saved_cost_usd,
            "latency_ms": row.latency_ms,
            "fallback_used": row.fallback_used,
            "pii_redacted_types": row.pii_redacted_types,
            "injection_risk_score": row.injection_risk_score,
            "error_message": row.error_message,
            "created_at": row.created_at.isoformat(),
        }
        for row in rows
    ]


@router.post("/guardrails/test", dependencies=[Depends(require_admin)])
async def test_guardrails(body: GuardrailTestInput) -> dict:
    """Test PII redaction and prompt injection scanner interactively."""
    pii_res = redact_pii_text(body.text)
    inj_res = scan_prompt_injection(body.text, block_threshold=body.block_threshold)
    return {
        "original_text": body.text,
        "redacted_text": pii_res.redacted_text,
        "detected_pii_types": pii_res.detected_types,
        "mappings_count": len(pii_res.mappings),
        "injection_risk_score": inj_res.risk_score,
        "matched_injection_rules": inj_res.matched_rules,
        "would_block": inj_res.is_blocked,
    }
