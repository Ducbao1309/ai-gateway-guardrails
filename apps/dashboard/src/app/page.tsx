"use client";

import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import {
  adminFetch,
  AnalyticsSummary,
  RequestLogItem,
} from "@/lib/api";

export default function OverviewPage() {
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [logs, setLogs] = useState<RequestLogItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  async function loadData() {
    setLoading(true);
    setError(null);
    try {
      const [s, l] = await Promise.all([
        adminFetch<AnalyticsSummary>("/admin/analytics/summary"),
        adminFetch<RequestLogItem[]>("/admin/logs?limit=8"),
      ]);
      setSummary(s);
      setLogs(l);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to connect to gateway");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadData();
  }, []);

  const cards = [
    {
      label: "Total Requests",
      value: summary ? summary.total_requests.toString() : "-",
      sub: summary ? `${summary.fallback_count} auto-fallbacks` : "",
    },
    {
      label: "Cache Hit Rate",
      value: summary ? `${summary.cache_hit_rate_pct}%` : "-",
      sub: summary
        ? `${summary.exact_hits} exact / ${summary.semantic_hits} semantic`
        : "",
    },
    {
      label: "Total Saved (USD)",
      value: summary ? `$${summary.total_saved_usd.toFixed(6)}` : "-",
      sub: summary ? `Spent: $${summary.total_cost_usd.toFixed(6)}` : "",
    },
    {
      label: "p95 Latency",
      value: summary ? `${summary.p95_latency_ms} ms` : "-",
      sub: summary ? `Avg: ${summary.avg_latency_ms} ms · ${summary.pii_requests_count} PII hits` : "",
    },
  ];

  return (
    <div className="space-y-8 max-w-6xl">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Gateway Overview</h1>
          <p className="text-sm text-slate-400 mt-1">
            Real-time cache efficiency, cost savings, latency, and guardrail telemetry.
          </p>
        </div>
        <button
          onClick={loadData}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm font-medium hover:bg-slate-800"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-4 text-sm text-amber-200">
          Could not reach Gateway API: {error}. Ensure the AegisGate API service is running.
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {cards.map((c) => (
          <div
            key={c.label}
            className="rounded-xl border border-slate-800 bg-slate-900/60 p-5"
          >
            <div className="text-xs font-medium uppercase tracking-wider text-slate-400">
              {c.label}
            </div>
            <div className="mt-2 text-2xl font-bold text-slate-100">{c.value}</div>
            <div className="mt-1 text-xs text-slate-400">{c.sub}</div>
          </div>
        ))}
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/50 overflow-hidden">
        <div className="border-b border-slate-800 px-5 py-4 font-semibold text-sm">
          Recent Gateway Requests
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-900 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Provider / Model</th>
                <th className="px-4 py-3">Cache</th>
                <th className="px-4 py-3">PII</th>
                <th className="px-4 py-3">Latency</th>
                <th className="px-4 py-3">Cost / Saved</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {logs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                    No requests logged yet. Try sending prompts in the Playground!
                  </td>
                </tr>
              ) : (
                logs.map((row) => (
                  <tr key={row.id} className="hover:bg-slate-800/30">
                    <td className="px-4 py-3">
                      <span
                        className={`rounded px-2 py-0.5 text-xs font-medium ${
                          row.status_code === 200
                            ? "bg-emerald-500/15 text-emerald-300"
                            : "bg-rose-500/15 text-rose-300"
                        }`}
                      >
                        {row.status_code}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono text-xs">
                      {row.routed_provider} / {row.routed_model}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`rounded px-2 py-0.5 text-xs ${
                          row.cache_status.startsWith("HIT")
                            ? "bg-sky-500/15 text-sky-300"
                            : "bg-slate-800 text-slate-300"
                        }`}
                      >
                        {row.cache_status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-xs text-amber-300">
                      {row.pii_redacted_types.length
                        ? row.pii_redacted_types.join(", ")
                        : "-"}
                    </td>
                    <td className="px-4 py-3 text-xs">{row.latency_ms} ms</td>
                    <td className="px-4 py-3 font-mono text-xs">
                      ${row.estimated_cost_usd.toFixed(6)} /{" "}
                      <span className="text-emerald-400">
                        +${row.saved_cost_usd.toFixed(6)}
                      </span>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
