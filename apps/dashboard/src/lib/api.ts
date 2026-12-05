export const GATEWAY_URL =
  process.env.NEXT_PUBLIC_GATEWAY_URL || "http://localhost:8000";

const ADMIN_KEY =
  process.env.NEXT_PUBLIC_ADMIN_API_KEY || "aegis_admin_dev_secret";

export interface AnalyticsSummary {
  total_requests: number;
  cache_hits: number;
  exact_hits: number;
  semantic_hits: number;
  cache_hit_rate_pct: number;
  total_cost_usd: number;
  total_saved_usd: number;
  avg_latency_ms: number;
  p95_latency_ms: number;
  pii_requests_count: number;
  fallback_count: number;
}

export interface VirtualKeyItem {
  id: string;
  workspace_id: string;
  name: string;
  key_prefix: string;
  is_active: boolean;
  rpm_limit: number;
  daily_budget_usd: number;
  pii_mode: string;
  routing_policy: string;
  cache_enabled: boolean;
  created_at: string;
}

export interface RequestLogItem {
  id: string;
  request_id: string;
  requested_model: string;
  routed_provider: string;
  routed_model: string;
  cache_status: string;
  status_code: number;
  prompt_tokens: number;
  completion_tokens: number;
  estimated_cost_usd: number;
  saved_cost_usd: number;
  latency_ms: number;
  fallback_used: boolean;
  pii_redacted_types: string[];
  injection_risk_score: number;
  error_message: string | null;
  created_at: string;
}

export async function adminFetch<T>(
  path: string,
  init?: RequestInit
): Promise<T> {
  const res = await fetch(`${GATEWAY_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      "X-Admin-Key": ADMIN_KEY,
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`HTTP ${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}
