"""FastAPI application entrypoint for AegisGate AI Gateway."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import select

from app.api.admin.routes import router as admin_router
from app.api.v1.chat import router as v1_router
from app.core.config import get_settings
from app.core.security import hash_api_key
from app.db.models import VirtualKey, Workspace
from app.db.session import get_session_factory, init_db
from app.services.billing.rate_limiter import RateBudgetManager
from app.services.cache.cache_manager import CacheManager
from app.services.gateway_pipeline import GatewayContext
from app.services.router.model_router import ModelRouter

DEMO_DEV_KEY = "ag_live_demo_local_dev_key_2026"


async def _seed_dev_defaults() -> None:
    """Ensure a default workspace and demo virtual key exist for immediate dev use."""
    factory = get_session_factory()
    async with factory() as db:
        ws_stmt = select(Workspace).where(Workspace.slug == "default")
        ws = (await db.execute(ws_stmt)).scalar_one_or_none()
        if ws is None:
            ws = Workspace(name="Default Workspace", slug="default")
            db.add(ws)
            await db.flush()

        demo_hash = hash_api_key(DEMO_DEV_KEY)
        existing_key = (
            await db.execute(select(VirtualKey).where(VirtualKey.key_hash == demo_hash))
        ).scalar_one_or_none()
        if existing_key is None:
            db.add(
                VirtualKey(
                    workspace_id=ws.id,
                    name="Demo Local Dev Key",
                    key_prefix=DEMO_DEV_KEY[:14],
                    key_hash=demo_hash,
                    rpm_limit=120,
                    daily_budget_usd=25.0,
                    pii_mode="redact_reversible",
                    routing_policy="auto",
                    cache_enabled=True,
                )
            )
        await db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize DB, seed dev key, and manage runtime services."""
    settings = get_settings()
    await init_db()
    if settings.app_env == "dev":
        await _seed_dev_defaults()

    rate_budget = RateBudgetManager(redis_url=settings.redis_url)
    cache = CacheManager(
        redis_url=settings.redis_url,
        similarity_threshold=settings.semantic_cache_threshold,
        ttl_seconds=settings.cache_ttl_seconds,
    )
    router = ModelRouter(settings=settings)
    app.state.ctx = GatewayContext(
        settings=settings,
        rate_budget=rate_budget,
        cache=cache,
        router=router,
    )
    try:
        yield
    finally:
        await rate_budget.close()
        await cache.close()


def create_app() -> FastAPI:
    """Construct configured FastAPI instance."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description=(
            "OpenAI-compatible AI Gateway with Semantic Cache, PII Guardrails & Smart Routing"
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[
            "X-Aegis-Request-Id",
            "X-Aegis-Cache-Status",
            "X-Aegis-Provider",
            "X-Aegis-Model",
            "X-Aegis-Cost-USD",
            "X-Aegis-Saved-USD",
            "X-Aegis-Latency-MS",
            "X-Aegis-Fallback-Used",
            "X-Aegis-PII-Redacted",
        ],
    )

    app.include_router(v1_router)
    app.include_router(admin_router)

    @app.get("/health", tags=["System"])
    async def health() -> dict:
        return {"status": "ok", "service": "aegisgate-gateway", "env": settings.app_env}

    @app.get("/metrics", tags=["System"])
    async def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()
