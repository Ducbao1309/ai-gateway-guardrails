"use client";

import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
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
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Request Logs</h1>
          <p className="text-sm text-slate-400 mt-1">
            Audit trail of routing decisions, tokens, costs, cache hits, and guardrail flags.
          </p>
        </div>
        <button
          onClick={loadLogs}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm hover:bg-slate-800"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200">
          {error}
        </div>
      )}

      <div className="rounded-xl border border-slate-800 bg-slate-900/50 overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-900 uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">Request ID</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Route</th>
              <th className="px-4 py-3">Cache</th>
              <th className="px-4 py-3">Tokens</th>
              <th className="px-4 py-3">Cost / Saved</th>
              <th className="px-4 py-3">Latency</th>
              <th className="px-4 py-3">Security Flags</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {logs.map((row) => (
              <tr key={row.id} className="hover:bg-slate-800/30">
                <td className="px-4 py-3 font-mono text-slate-300">
                  {row.request_id}
                </td>
                <td className="px-4 py-3">{row.status_code}</td>
                <td className="px-4 py-3 font-mono">
                  {row.routed_provider}/{row.routed_model}
                  {row.fallback_used && (
                    <span className="ml-1.5 rounded bg-purple-500/20 px-1.5 py-0.5 text-[10px] text-purple-300">
                      fallback
                    </span>
                  )}
                </td>
                <td className="px-4 py-3">{row.cache_status}</td>
                <td className="px-4 py-3">
                  {row.prompt_tokens} / {row.completion_tokens}
                </td>
                <td className="px-4 py-3 font-mono">
                  ${row.estimated_cost_usd.toFixed(6)} /{" "}
                  <span className="text-emerald-400">
                    +${row.saved_cost_usd.toFixed(6)}
                  </span>
                </td>
                <td className="px-4 py-3">{row.latency_ms} ms</td>
                <td className="px-4 py-3 text-amber-300">
                  {row.pii_redacted_types.join(", ") || "-"}
                  {row.injection_risk_score > 0 &&
                    ` (inj=${row.injection_risk_score})`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
