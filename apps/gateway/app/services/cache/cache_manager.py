"""Two-tier cache manager: L1 exact hash (Redis/memory) and L2 semantic vector."""

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import SemanticCacheEntry
from app.services.cache.embedder import LocalHashNgramEmbedder, TextEmbedder, cosine_similarity


@dataclass
class CacheLookupResult:
    """Outcome of a two-tier cache lookup."""

    status: str  # HIT_EXACT | HIT_SEMANTIC | MISS
    payload: dict | None = None
    similarity: float = 0.0


def normalize_messages(messages: list[dict[str, str]]) -> tuple[str, str]:
    """Split messages into (system_hash, normalized_user_prompt) for safe caching."""
    system_parts: list[str] = []
    dialogue_parts: list[str] = []
    for msg in messages:
        role = str(msg.get("role", "user")).strip().lower()
        content = " ".join(str(msg.get("content", "")).split())
        if role == "system":
            system_parts.append(content)
        else:
            dialogue_parts.append(f"{role}:{content}")

    system_joined = "\n".join(system_parts)
    system_hash = hashlib.sha256(system_joined.encode("utf-8")).hexdigest()
    prompt_text = "\n".join(dialogue_parts)
    return system_hash, prompt_text


def build_exact_cache_key(
    workspace_id: str,
    model_tier: str,
    system_hash: str,
    normalized_prompt: str,
) -> str:
    """Compute SHA-256 key for L1 exact cache."""
    raw = f"{workspace_id}|{model_tier}|{system_hash}|{normalized_prompt}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class CacheManager:
    """Coordinates L1 exact cache and L2 tenant-isolated semantic cache."""

    def __init__(
        self,
        redis_url: str = "",
        similarity_threshold: float = 0.92,
        ttl_seconds: int = 86400,
        embedder: TextEmbedder | None = None,
    ) -> None:
        self._redis_url = redis_url
        self._redis: aioredis.Redis | None = None
        self._local_l1: dict[str, tuple[float, dict]] = {}
        self.similarity_threshold = similarity_threshold
        self.ttl_seconds = ttl_seconds
        self.embedder: TextEmbedder = embedder or LocalHashNgramEmbedder()

    async def _get_redis(self) -> aioredis.Redis | None:
        if not self._redis_url:
            return None
        if self._redis is None:
            self._redis = aioredis.from_url(self._redis_url, decode_responses=True)
        return self._redis

    async def _l1_get(self, key_hash: str) -> dict | None:
        redis_client = await self._get_redis()
        if redis_client is not None:
            raw = await redis_client.get(f"aegis:l1:{key_hash}")
            return json.loads(raw) if raw else None

        entry = self._local_l1.get(key_hash)
        if not entry:
            return None
        expires_ts, payload = entry
        if time.time() > expires_ts:
            self._local_l1.pop(key_hash, None)
            return None
        return payload

    async def _l1_set(self, key_hash: str, payload: dict) -> None:
        redis_client = await self._get_redis()
        if redis_client is not None:
            await redis_client.setex(
                f"aegis:l1:{key_hash}",
                self.ttl_seconds,
                json.dumps(payload),
            )
            return
        self._local_l1[key_hash] = (time.time() + self.ttl_seconds, payload)

    async def lookup(
        self,
        db: AsyncSession,
        workspace_id: str,
        model_tier: str,
        messages: list[dict[str, str]],
    ) -> CacheLookupResult:
        """Query L1 exact cache first, then L2 semantic vector cache."""
        system_hash, normalized_prompt = normalize_messages(messages)
        if not normalized_prompt:
            return CacheLookupResult(status="MISS")

        key_hash = build_exact_cache_key(workspace_id, model_tier, system_hash, normalized_prompt)
        l1_hit = await self._l1_get(key_hash)
        if l1_hit is not None:
            return CacheLookupResult(status="HIT_EXACT", payload=l1_hit, similarity=1.0)

        query_vec = self.embedder.embed(normalized_prompt)
        now = datetime.now(UTC)
        stmt = (
            select(SemanticCacheEntry)
            .where(
                SemanticCacheEntry.workspace_id == workspace_id,
                SemanticCacheEntry.model_tier == model_tier,
                SemanticCacheEntry.system_hash == system_hash,
                SemanticCacheEntry.expires_at > now,
            )
            .order_by(SemanticCacheEntry.created_at.desc())
            .limit(200)
        )
        rows = (await db.execute(stmt)).scalars().all()

        best_entry: SemanticCacheEntry | None = None
        best_sim = -1.0
        for row in rows:
            sim = cosine_similarity(query_vec, row.embedding_json)
            if sim > best_sim:
                best_sim = sim
                best_entry = row

        if best_entry is not None and best_sim >= self.similarity_threshold:
            best_entry.hit_count += 1
            await db.commit()
            await self._l1_set(key_hash, best_entry.response_payload)
            return CacheLookupResult(
                status="HIT_SEMANTIC",
                payload=best_entry.response_payload,
                similarity=round(best_sim, 4),
            )

        return CacheLookupResult(status="MISS")

    async def store(
        self,
        db: AsyncSession,
        workspace_id: str,
        model_tier: str,
        messages: list[dict[str, str]],
        response_payload: dict,
    ) -> None:
        """Persist response into both L1 and L2 caches."""
        system_hash, normalized_prompt = normalize_messages(messages)
        if not normalized_prompt:
            return

        key_hash = build_exact_cache_key(workspace_id, model_tier, system_hash, normalized_prompt)
        await self._l1_set(key_hash, response_payload)

        vec = self.embedder.embed(normalized_prompt)
        entry = SemanticCacheEntry(
            workspace_id=workspace_id,
            cache_key_hash=key_hash,
            system_hash=system_hash,
            normalized_prompt=normalized_prompt,
            embedding_json=vec,
            model_tier=model_tier,
            response_payload=response_payload,
            expires_at=datetime.now(UTC) + timedelta(seconds=self.ttl_seconds),
        )
        db.add(entry)
        await db.commit()

    async def close(self) -> None:
        """Close Redis connection if open."""
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None
