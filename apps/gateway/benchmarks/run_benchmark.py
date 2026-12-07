"""Benchmark script measuring Cache Hit Rate, Latency Reduction, and Cost Savings."""

import argparse
import asyncio
import os
import statistics
import time

import httpx

DEFAULT_GATEWAY_URL = "http://localhost:8000"
DEFAULT_VIRTUAL_KEY = "ag_live_demo_local_dev_key_2026"
DEFAULT_ADMIN_KEY = "aegis_admin_dev_secret"

BENCHMARK_PROMPTS = [
    "How do I write a multi-stage Dockerfile for Python FastAPI?",
    "How to write a multi-stage Dockerfile for FastAPI in Python",
    "Explain PostgreSQL pgvector cosine similarity indexing",
    "Explain pgvector cosine similarity indexing in PostgreSQL",
    "What is the difference between Redis caching and CDN caching?",
    "Difference between Redis cache and CDN cache",
    "How do I configure GitHub Actions CI for pytest and Next.js?",
    "Configure GitHub Actions CI pipeline for pytest and Next.js",
    "Explain circuit breaker pattern for microservice resilience",
    "What is the circuit breaker pattern in microservices?",
] * 3


async def _resolve_virtual_key(
    client: httpx.AsyncClient,
    explicit_key: str,
    admin_key: str,
) -> str:
    """Use explicit key, or auto-provision one via Admin API in production mode."""
    if explicit_key != DEFAULT_VIRTUAL_KEY:
        return explicit_key

    health = await client.get("/health")
    health.raise_for_status()
    if health.json().get("env") == "dev":
        return explicit_key

    created = await client.post(
        "/admin/keys",
        headers={"X-Admin-Key": admin_key},
        json={
            "name": "Benchmark Runner Key",
            "rpm_limit": 500,
            "daily_budget_usd": 25.0,
            "pii_mode": "redact_reversible",
            "routing_policy": "auto",
            "cache_enabled": True,
        },
    )
    created.raise_for_status()
    raw_key = created.json()["raw_key"]
    print(f"Auto-created benchmark key (production mode): {raw_key}")
    return raw_key


async def run_benchmark(gateway_url: str, virtual_key: str, admin_key: str) -> None:
    """Send benchmark workload to running gateway and print CV-ready metrics."""
    latencies_miss: list[float] = []
    latencies_hit: list[float] = []
    exact_hits = 0
    semantic_hits = 0
    total_cost = 0.0
    total_saved = 0.0

    use_env_proxy = not ("localhost" in gateway_url or "127.0.0.1" in gateway_url)
    async with httpx.AsyncClient(
        base_url=gateway_url, timeout=60.0, trust_env=use_env_proxy
    ) as client:
        active_key = await _resolve_virtual_key(client, virtual_key, admin_key)
        headers = {"Authorization": f"Bearer {active_key}"}
        for prompt in BENCHMARK_PROMPTS:
            t0 = time.perf_counter()
            resp = await client.post(
                "/v1/chat/completions",
                headers=headers,
                json={"model": "auto", "messages": [{"role": "user", "content": prompt}]},
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000
            resp.raise_for_status()

            cache_status = resp.headers.get("X-Aegis-Cache-Status", "MISS")
            cost = float(resp.headers.get("X-Aegis-Cost-USD", "0"))
            saved = float(resp.headers.get("X-Aegis-Saved-USD", "0"))
            total_cost += cost
            total_saved += saved

            if cache_status == "MISS":
                latencies_miss.append(elapsed_ms)
            else:
                if cache_status == "HIT_EXACT":
                    exact_hits += 1
                else:
                    semantic_hits += 1
                latencies_hit.append(elapsed_ms)

    total = len(BENCHMARK_PROMPTS)
    cache_hits = exact_hits + semantic_hits
    hit_rate = (cache_hits / total) * 100
    avg_miss = statistics.mean(latencies_miss) if latencies_miss else 0.0
    avg_hit = statistics.mean(latencies_hit) if latencies_hit else 0.0
    latency_reduction = ((avg_miss - avg_hit) / avg_miss * 100) if avg_miss > 0 else 0.0

    print("=== AegisGate Benchmark Summary ===")
    print(f"Total Requests    : {total}")
    print(f"Cache Hits        : {cache_hits} ({hit_rate:.1f}%) "
          f"[Exact: {exact_hits}, Semantic: {semantic_hits}]")
    print(f"Avg Miss Latency  : {avg_miss:.2f} ms")
    print(f"Avg Hit Latency   : {avg_hit:.2f} ms (-{latency_reduction:.1f}%)")
    print(f"Total Spend       : ${total_cost:.6f}")
    print(f"Total Saved       : ${total_saved:.6f}")


def main() -> None:
    """Parse CLI args and run benchmark."""
    parser = argparse.ArgumentParser(description="Run AegisGate cache & latency benchmark")
    parser.add_argument("--url", default=os.getenv("AEGIS_GATEWAY_URL", DEFAULT_GATEWAY_URL))
    parser.add_argument("--key", default=os.getenv("AEGIS_VIRTUAL_KEY", DEFAULT_VIRTUAL_KEY))
    parser.add_argument("--admin-key", default=os.getenv("AEGIS_ADMIN_KEY", DEFAULT_ADMIN_KEY))
    args = parser.parse_args()
    asyncio.run(run_benchmark(args.url, args.key, args.admin_key))


if __name__ == "__main__":
    main()
