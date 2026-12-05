"""Prometheus metrics definitions for AegisGate observability."""

from prometheus_client import Counter, Histogram

REQUESTS_TOTAL = Counter(
    "aegis_requests_total",
    "Total chat completion requests handled by AegisGate",
    ["provider", "model", "cache_status", "status_code"],
)

CACHE_HITS_TOTAL = Counter(
    "aegis_cache_hits_total",
    "Cache lookup outcomes across L1 exact and L2 semantic layers",
    ["status"],
)

TOKENS_TOTAL = Counter(
    "aegis_tokens_total",
    "Total tokens processed by direction and provider",
    ["provider", "direction"],
)

COST_USD_TOTAL = Counter(
    "aegis_cost_usd_total",
    "Estimated upstream LLM spend in USD",
    ["provider", "model"],
)

SAVED_USD_TOTAL = Counter(
    "aegis_saved_usd_total",
    "Estimated cost saved via cache hits in USD",
    ["cache_layer"],
)

PII_REDACTIONS_TOTAL = Counter(
    "aegis_pii_redactions_total",
    "Total PII entities detected and handled",
    ["pii_type", "action"],
)

PROVIDER_FALLBACKS_TOTAL = Counter(
    "aegis_provider_fallbacks_total",
    "Total fallback invocations triggered by upstream provider failures",
    ["from_provider", "to_provider"],
)

REQUEST_LATENCY_SECONDS = Histogram(
    "aegis_request_latency_seconds",
    "End-to-end request latency in seconds",
    ["cache_status"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)
