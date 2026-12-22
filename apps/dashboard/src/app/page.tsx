"use client";

import { useEffect, useState } from "react";
import { Activity, DollarSign, Gauge, RefreshCw, ShieldCheck, Zap } from "lucide-react";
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
      sub: summary ? `${summary.fallback_count} auto-fallbacks` : "Awaiting telemetry",
      icon: Activity,
      accent: "text-emerald-400 bg-emerald-500/10 border-emerald-500/20",
    },
    {
      label: "Cache Hit Rate",
      value: summary ? `${summary.cache_hit_rate_pct}%` : "-",
      sub: summary
        ? `${summary.exact_hits} exact · ${summary.semantic_hits} semantic`
        : "L1 Redis + L2 pgvector",
      icon: Zap,
      accent: "text-teal-300 bg-teal-500/10 border-teal-500/20",
    },
    {
      label: "Total Saved (USD)",
      value: summary ? `$${summary.total_saved_usd.toFixed(6)}` : "-",
      sub: summary ? `Spent: $${summary.total_cost_usd.toFixed(6)}` : "Cumulative savings",
      icon: DollarSign,
      accent: "text-emerald-300 bg-emerald-500/10 border-emerald-500/20",
    },
    {
      label: "p95 Latency",
      value: summary ? `${summary.p95_latency_ms} ms` : "-",
      sub: summary
        ? `Avg ${summary.avg_latency_ms} ms · ${summary.pii_requests_count} PII hits`
        : "End-to-end proxy",
      icon: Gauge,
      accent: "text-sky-300 bg-sky-500/10 border-sky-500/20",
    },
  ];

  return (
    <div className="space-y-8 max-w-6xl">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/20 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-300 mb-2">
            <ShieldCheck className="h-3 w-3" /> Real-Time Observability
          </div>
          <h1 className="text-3xl font-bold tracking-tight text-white">Gateway Overview</h1>
          <p className="text-sm text-slate-400 mt-1">
            Cache efficiency, API cost savings, p95 latency, and active guardrail telemetry.
          </p>
        </div>
        <button
          onClick={loadData}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-xl border border-white/10 bg-white/[0.04] px-4 py-2 text-sm font-medium text-slate-200 hover:bg-white/[0.08] transition"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-sm text-amber-200">
          Could not reach Gateway API: {error}. Ensure the AegisGate API service is running.
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className="glass-panel rounded-2xl p-5 flex items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  {c.label}
                </div>
                <div className="mt-2.5 text-2xl font-bold text-white tabular-nums tracking-tight truncate">
                  {c.value}
                </div>
                <div className="mt-1.5 text-xs text-slate-400">{c.sub}</div>
              </div>
              <div className={`h-9 w-9 rounded-xl border flex items-center justify-center shrink-0 ${c.accent}`}>
                <Icon className="h-4 w-4" />
              </div>
            </div>
          );
        })}
      </div>

      <div className="glass-panel rounded-2xl overflow-hidden">
        <div className="border-b border-white/[0.07] px-6 py-4 flex items-center justify-between">
          <div className="font-semibold text-sm text-white">Recent Gateway Requests</div>
          <span className="text-[11px] font-mono text-slate-400">Latest {logs.length} events</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-black/30 text-[11px] font-semibold uppercase tracking-wider text-slate-400 border-b border-white/[0.06]">
              <tr>
                <th className="px-6 py-3">Status</th>
                <th className="px-4 py-3">Provider / Model</th>
                <th className="px-4 py-3">Cache</th>
                <th className="px-4 py-3">PII Flags</th>
                <th className="px-4 py-3">Latency</th>
                <th className="px-6 py-3 text-right">Cost / Saved</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.05]">
              {logs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-6 py-10 text-center text-slate-500 text-sm">
                    No requests logged yet. Send a test prompt in the Playground.
                  </td>
                </tr>
              ) : (
                logs.map((row) => (
                  <tr key={row.id} className="hover:bg-white/[0.03] transition">
                    <td className="px-6 py-3.5">
                      <span
                        className={`rounded-full border px-2.5 py-0.5 text-[11px] font-mono font-semibold ${
                          row.status_code === 200
                            ? "bg-emerald-500/12 border-emerald-500/25 text-emerald-300"
                            : "bg-rose-500/12 border-rose-500/25 text-rose-300"
                        }`}
                      >
                        {row.status_code}
                      </span>
                    </td>
                    <td className="px-4 py-3.5 font-mono text-xs text-slate-200">
                      {row.routed_provider} / {row.routed_model}
                    </td>
                    <td className="px-4 py-3.5">
                      <span
                        className={`rounded-full border px-2.5 py-0.5 text-[11px] font-mono font-medium ${
                          row.cache_status.startsWith("HIT")
                            ? "bg-teal-500/15 border-teal-400/30 text-teal-300"
                            : "bg-white/[0.04] border-white/10 text-slate-300"
                        }`}
                      >
                        {row.cache_status}
                      </span>
                    </td>
                    <td className="px-4 py-3.5 text-xs font-mono text-amber-300">
                      {row.pii_redacted_types.length
                        ? row.pii_redacted_types.join(", ")
                        : <span className="text-slate-600">—</span>}
                    </td>
                    <td className="px-4 py-3.5 font-mono text-xs text-slate-300 tabular-nums">
                      {row.latency_ms} ms
                    </td>
                    <td className="px-6 py-3.5 font-mono text-xs text-right tabular-nums">
                      <span className="text-slate-300">${row.estimated_cost_usd.toFixed(6)}</span>{" "}
                      <span className="text-emerald-400 font-semibold">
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
