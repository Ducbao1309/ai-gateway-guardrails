"""Benchmark script measuring Cache Hit Rate, Latency Reduction, and Cost Savings."""

import asyncio
import statistics
import time

import httpx

GATEWAY_URL = "http://localhost:8000"
VIRTUAL_KEY = "ag_live_demo_local_dev_key_2026"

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


async def main() -> None:
    """Send benchmark workload to running gateway and print CV-ready metrics."""
    latencies_miss: list[float] = []
    latencies_hit: list[float] = []
    cache_hits = 0
    total_cost = 0.0
    total_saved = 0.0

    async with httpx.AsyncClient(base_url=GATEWAY_URL, timeout=30.0) as client:
        headers = {"Authorization": f"Bearer {VIRTUAL_KEY}"}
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
                cache_hits += 1
                latencies_hit.append(elapsed_ms)

    total = len(BENCHMARK_PROMPTS)
    hit_rate = (cache_hits / total) * 100
    avg_miss = statistics.mean(latencies_miss) if latencies_miss else 0.0
    avg_hit = statistics.mean(latencies_hit) if latencies_hit else 0.0

    print("=== AegisGate Benchmark Summary ===")
    print(f"Total Requests : {total}")
    print(f"Cache Hits     : {cache_hits} ({hit_rate:.1f}%)")
    print(f"Avg Miss Latency: {avg_miss:.2f} ms")
    print(f"Avg Hit Latency : {avg_hit:.2f} ms")
    print(f"Total Spend    : ${total_cost:.6f}")
    print(f"Total Saved    : ${total_saved:.6f}")


if __name__ == "__main__":
    asyncio.run(main())
