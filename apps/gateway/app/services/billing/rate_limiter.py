"""Distributed (Redis) and local in-memory rate limit & daily budget state."""

import time
from datetime import UTC, datetime

import redis.asyncio as aioredis


class RateBudgetManager:
    """Manages RPM throttling and daily USD spend tracking."""

    def __init__(self, redis_url: str = "") -> None:
        self._redis_url = redis_url
        self._redis: aioredis.Redis | None = None
        self._local_rpm: dict[str, list[float]] = {}
        self._local_spend: dict[str, float] = {}

    async def _get_redis(self) -> aioredis.Redis | None:
        if not self._redis_url:
            return None
        if self._redis is None:
            self._redis = aioredis.from_url(self._redis_url, decode_responses=True)
        return self._redis

    async def check_and_increment_rpm(self, key_id: str, rpm_limit: int) -> tuple[bool, int]:
        """Return (allowed, current_count) within the current 60s window."""
        now = time.time()
        redis_client = await self._get_redis()
        if redis_client is not None:
            bucket = int(now // 60)
            redis_key = f"aegis:rpm:{key_id}:{bucket}"
            count = await redis_client.incr(redis_key)
            if count == 1:
                await redis_client.expire(redis_key, 70)
            return count <= rpm_limit, int(count)

        window_start = now - 60.0
        timestamps = [ts for ts in self._local_rpm.get(key_id, []) if ts > window_start]
        if len(timestamps) >= rpm_limit:
            self._local_rpm[key_id] = timestamps
            return False, len(timestamps)
        timestamps.append(now)
        self._local_rpm[key_id] = timestamps
        return True, len(timestamps)

    async def get_daily_spend(self, key_id: str) -> float:
        """Return today's accumulated USD spend for a virtual key."""
        day_str = datetime.now(UTC).strftime("%Y-%m-%d")
        redis_client = await self._get_redis()
        if redis_client is not None:
            val = await redis_client.get(f"aegis:spend:{key_id}:{day_str}")
            return float(val) if val else 0.0
        return self._local_spend.get(f"{key_id}:{day_str}", 0.0)

    async def add_daily_spend(self, key_id: str, amount_usd: float) -> float:
        """Increment today's spend for a virtual key."""
        if amount_usd <= 0:
            return await self.get_daily_spend(key_id)
        day_str = datetime.now(UTC).strftime("%Y-%m-%d")
        redis_client = await self._get_redis()
        if redis_client is not None:
            redis_key = f"aegis:spend:{key_id}:{day_str}"
            new_total = await redis_client.incrbyfloat(redis_key, amount_usd)
            await redis_client.expire(redis_key, 86400 * 2)
            return float(new_total)
        local_key = f"{key_id}:{day_str}"
        updated = self._local_spend.get(local_key, 0.0) + amount_usd
        self._local_spend[local_key] = updated
        return updated

    async def close(self) -> None:
        """Close underlying Redis pool if open."""
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None
