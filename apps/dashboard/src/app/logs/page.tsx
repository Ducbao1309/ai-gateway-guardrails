"use client";

import { useEffect, useState } from "react";
import { Activity, RefreshCw } from "lucide-react";
import { adminFetch, RequestLogItem } from "@/lib/api";

export default function LogsPage() {
  const [logs, setLogs] = useState<RequestLogItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  async function loadLogs() {
    setError(null);
    try {
      const data = await adminFetch<RequestLogItem[]>("/admin/logs?limit=100");
      setLogs(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load logs");
    }
  }

  useEffect(() => {
    loadLogs();
  }, []);

  return (
    <div className="space-y-6 max-w-6xl">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/20 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-300 mb-2">
            <Activity className="h-3 w-3" /> Audit Trail
          </div>
          <h1 className="text-3xl font-bold tracking-tight text-white">Request Logs</h1>
          <p className="text-sm text-slate-400 mt-1">
            Routing decisions, token usage, cost savings, cache hits, and guardrail security flags.
          </p>
        </div>
        <button
          onClick={loadLogs}
          className="inline-flex items-center gap-2 rounded-xl border border-white/10 bg-white/[0.04] px-4 py-2 text-sm font-medium text-slate-200 hover:bg-white/[0.08] transition"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-amber-500/35 bg-amber-500/10 p-3.5 text-xs text-amber-200">
          {error}
        </div>
      )}

      <div className="glass-panel rounded-2xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-black/30 uppercase text-[11px] tracking-wider text-slate-400 font-semibold border-b border-white/[0.06]">
              <tr>
                <th className="px-5 py-3">Request ID</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Route</th>
                <th className="px-4 py-3">Cache</th>
                <th className="px-4 py-3">Tokens</th>
                <th className="px-4 py-3">Cost / Saved</th>
                <th className="px-4 py-3">Latency</th>
                <th className="px-5 py-3">Security Flags</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.05]">
              {logs.map((row) => (
                <tr key={row.id} className="hover:bg-white/[0.03] transition">
                  <td className="px-5 py-3 font-mono text-slate-300">{row.request_id}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold ${
                        row.status_code === 200
                          ? "bg-emerald-500/12 border-emerald-500/25 text-emerald-300"
                          : "bg-rose-500/12 border-rose-500/25 text-rose-300"
                      }`}
                    >
                      {row.status_code}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-200">
                    {row.routed_provider}/{row.routed_model}
                    {row.fallback_used && (
                      <span className="ml-1.5 rounded-full bg-purple-500/20 border border-purple-500/30 px-1.5 py-0.5 text-[10px] text-purple-300">
                        fallback
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`rounded-full border px-2 py-0.5 font-mono text-[10px] ${
                        row.cache_status.startsWith("HIT")
                          ? "bg-teal-500/15 border-teal-400/30 text-teal-300 font-semibold"
                          : "bg-white/[0.04] border-white/10 text-slate-400"
                      }`}
                    >
                      {row.cache_status}
                    </span>
                  </td>
                  <td className="px-4 py-3 tabular-nums text-slate-300">
                    {row.prompt_tokens} / {row.completion_tokens}
                  </td>
                  <td className="px-4 py-3 font-mono tabular-nums">
                    ${row.estimated_cost_usd.toFixed(6)} /{" "}
                    <span className="text-emerald-400 font-semibold">
                      +${row.saved_cost_usd.toFixed(6)}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono tabular-nums text-slate-300">
                    {row.latency_ms} ms
                  </td>
                  <td className="px-5 py-3 font-mono text-amber-300">
                    {row.pii_redacted_types.join(", ") || <span className="text-slate-600">—</span>}
                    {row.injection_risk_score > 0 && ` (inj=${row.injection_risk_score})`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
