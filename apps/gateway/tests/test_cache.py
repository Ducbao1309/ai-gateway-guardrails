"""Tests for two-tier caching, similarity matching, and tenant isolation."""

from pathlib import Path

import pytest

from app.core.config import get_settings
from app.db.models import Workspace
from app.db.session import get_session_factory, init_db, reset_engine
from app.services.cache.cache_manager import CacheManager
from app.services.cache.embedder import LocalHashNgramEmbedder, cosine_similarity


def test_local_embedder_similarity_higher_for_paraphrase():
    embedder = LocalHashNgramEmbedder()
    v1 = embedder.embed("How do I deploy FastAPI with Docker Compose?")
    v2 = embedder.embed("How to deploy FastAPI using Docker Compose")
    v3 = embedder.embed("What is the weather in Tokyo tomorrow morning?")

    sim_related = cosine_similarity(v1, v2)
    sim_unrelated = cosine_similarity(v1, v3)
    assert sim_related > 0.75
    assert sim_related > sim_unrelated + 0.4


@pytest.mark.asyncio
async def test_semantic_cache_isolates_tenants(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "cache_isolation.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_file.as_posix()}")
    get_settings.cache_clear()
    await reset_engine()
    await init_db()

    cache = CacheManager(similarity_threshold=0.80)
    factory = get_session_factory()

    async with factory() as db:
        ws_a = Workspace(name="Tenant A", slug="tenant-a")
        ws_b = Workspace(name="Tenant B", slug="tenant-b")
        db.add_all([ws_a, ws_b])
        await db.commit()
        await db.refresh(ws_a)
        await db.refresh(ws_b)

        msgs = [{"role": "user", "content": "Explain Redis caching strategy for FastAPI"}]
        sample_payload = {
            "id": "chatcmpl-test",
            "model": "mock-fast",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "Secret A"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 20},
        }
        await cache.store(db, ws_a.id, "fast", msgs, sample_payload)

        hit_a = await cache.lookup(
            db,
            ws_a.id,
            "fast",
            [{"role": "user", "content": "Explain Redis caching strategy in FastAPI"}],
        )
        miss_b = await cache.lookup(db, ws_b.id, "fast", msgs)

        assert hit_a.status in {"HIT_EXACT", "HIT_SEMANTIC"}
        assert hit_a.payload is not None
        assert miss_b.status == "MISS"

    await reset_engine()
    get_settings.cache_clear()
