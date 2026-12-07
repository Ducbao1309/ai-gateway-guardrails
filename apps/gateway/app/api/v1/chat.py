"""OpenAI-compatible /v1/chat/completions and /v1/models endpoints."""

import asyncio
import json
import time
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.services.gateway_pipeline import GatewayContext, process_chat_completion

router = APIRouter(prefix="/v1", tags=["OpenAI-Compatible Proxy"])


class ChatMessageInput(BaseModel):
    """Single message in OpenAI chat format."""

    role: str
    content: str


class ChatCompletionInput(BaseModel):
    """OpenAI-compatible /v1/chat/completions request body."""

    model: str = "auto"
    messages: list[ChatMessageInput] = Field(..., min_length=1)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, gt=0)
    stream: bool = False


def _extract_bearer(authorization: str | None) -> str:
    if not authorization:
        return ""
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return authorization.strip()


async def _sse_replay_stream(payload: dict) -> AsyncIterator[str]:
    """Convert a completed response payload into OpenAI-compatible SSE chunks."""
    comp_id = payload.get("id", "chatcmpl-stream")
    model = payload.get("model", "mock-fast")
    content = payload.get("choices", [{}])[0].get("message", {}).get("content", "")
    words = content.split(" ")

    role_chunk = {
        "id": comp_id,
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "model": model,
        "choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}],
    }
    yield f"data: {json.dumps(role_chunk)}\n\n"

    for idx, word in enumerate(words):
        piece = word + (" " if idx < len(words) - 1 else "")
        chunk = {
            "id": comp_id,
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "model": model,
            "choices": [{"index": 0, "delta": {"content": piece}, "finish_reason": None}],
        }
        yield f"data: {json.dumps(chunk)}\n\n"
        await asyncio.sleep(0.004)

    done_chunk = {
        "id": comp_id,
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "model": model,
        "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
    }
    yield f"data: {json.dumps(done_chunk)}\n\n"
    yield "data: [DONE]\n\n"


@router.get("/models")
async def list_models() -> dict:
    """List logical and upstream models exposed by AegisGate."""
    models = [
        "auto",
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
        "qwen/qwen3.8-27b",
        "gpt-4o-mini",
        "gpt-4o",
        "mock-fast",
        "mock-strong",
    ]
    return {
        "object": "list",
        "data": [{"id": m, "object": "model", "owned_by": "aegisgate"} for m in models],
    }


@router.post("/chat/completions")
async def create_chat_completion(
    body: ChatCompletionInput,
    request: Request,
    authorization: str | None = Header(default=None),
    x_cache_bypass: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
):
    """OpenAI-compatible chat completion proxy with caching, guardrails, and routing."""
    ctx: GatewayContext = request.app.state.ctx
    raw_key = _extract_bearer(authorization)
    bypass = (x_cache_bypass or "").lower() in {"1", "true", "yes"}

    result = await process_chat_completion(
        db=db,
        ctx=ctx,
        raw_api_key=raw_key,
        requested_model=body.model,
        messages=[m.model_dump() for m in body.messages],
        temperature=body.temperature,
        max_tokens=body.max_tokens,
        cache_bypass=bypass,
    )

    headers = {
        "X-Aegis-Request-Id": result.request_id,
        "X-Aegis-Cache-Status": result.cache_status,
        "X-Aegis-Provider": result.provider,
        "X-Aegis-Model": result.model,
        "X-Aegis-Cost-USD": f"{result.estimated_cost_usd:.8f}",
        "X-Aegis-Saved-USD": f"{result.saved_cost_usd:.8f}",
        "X-Aegis-Latency-MS": str(result.latency_ms),
        "X-Aegis-Fallback-Used": str(result.fallback_used).lower(),
        "X-Aegis-PII-Redacted": ",".join(result.pii_redacted_types) or "none",
    }

    if body.stream:
        return StreamingResponse(
            _sse_replay_stream(result.openai_payload),
            media_type="text/event-stream",
            headers=headers,
        )

    return JSONResponse(content=result.openai_payload, headers=headers)
