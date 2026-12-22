"use client";

import { useEffect, useState } from "react";
import { KeyRound, Plus, Trash2 } from "lucide-react";
import { adminFetch, VirtualKeyItem } from "@/lib/api";

export default function VirtualKeysPage() {
  const [keys, setKeys] = useState<VirtualKeyItem[]>([]);
  const [name, setName] = useState("");
  const [rpmLimit, setRpmLimit] = useState(60);
  const [budget, setBudget] = useState(5);
  const [piiMode, setPiiMode] = useState("redact_reversible");
  const [createdRawKey, setCreatedRawKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function loadKeys() {
    setError(null);
    const data = await adminFetch<VirtualKeyItem[]>("/admin/keys");
    setKeys(data);
  }

  useEffect(() => {
    loadKeys().catch((err) =>
      setError(err instanceof Error ? err.message : "Failed to load keys")
    );
  }, []);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setError(null);
    try {
      const res = await adminFetch<{ raw_key: string }>("/admin/keys", {
        method: "POST",
        body: JSON.stringify({
          name,
          rpm_limit: rpmLimit,
          daily_budget_usd: budget,
          pii_mode: piiMode,
        }),
      });
      setCreatedRawKey(res.raw_key);
      setName("");
      await loadKeys();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create key");
    }
  }

  async function toggleActive(item: VirtualKeyItem) {
    setError(null);
    try {
      await adminFetch(`/admin/keys/${item.id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: !item.is_active }),
      });
      await loadKeys();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update key");
    }
  }

  async function removeKey(id: string) {
    setError(null);
    try {
      await adminFetch(`/admin/keys/${id}`, { method: "DELETE" });
      await loadKeys();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete key");
    }
  }

  return (
    <div className="space-y-6 max-w-5xl">
      <div>
        <div className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/20 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-300 mb-2">
          <KeyRound className="h-3 w-3" /> Access &amp; Budget Control
        </div>
        <h1 className="text-3xl font-bold tracking-tight text-white">Virtual Keys</h1>
        <p className="text-sm text-slate-400 mt-1">
          Issue tenant keys with RPM throttling, daily spend limits, and reversible PII policies.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-amber-500/35 bg-amber-500/10 p-3.5 text-xs text-amber-200">
          {error}
        </div>
      )}

      <form
        onSubmit={handleCreate}
        className="glass-panel rounded-2xl p-6 grid grid-cols-1 md:grid-cols-5 gap-3.5 items-end"
      >
        <div className="md:col-span-2">
          <label className="block text-xs font-medium text-slate-400 mb-1.5">Key Name</label>
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Production DevSecOps Bot"
            className="w-full rounded-xl border border-white/10 bg-black/40 px-3.5 py-2.5 text-sm text-slate-100 focus:border-emerald-400 focus:outline-none"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-400 mb-1.5">RPM Limit</label>
          <input
            type="number"
            value={rpmLimit}
            onChange={(e) => setRpmLimit(Number(e.target.value))}
            className="w-full rounded-xl border border-white/10 bg-black/40 px-3.5 py-2.5 text-sm text-slate-100 tabular-nums focus:border-emerald-400 focus:outline-none"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-400 mb-1.5">Daily Budget ($)</label>
          <input
            type="number"
            step="0.5"
            value={budget}
            onChange={(e) => setBudget(Number(e.target.value))}
            className="w-full rounded-xl border border-white/10 bg-black/40 px-3.5 py-2.5 text-sm text-slate-100 tabular-nums focus:border-emerald-400 focus:outline-none"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-400 mb-1.5">PII Mode</label>
          <select
            value={piiMode}
            onChange={(e) => setPiiMode(e.target.value)}
            className="w-full rounded-xl border border-white/10 bg-black/40 px-3.5 py-2.5 text-sm text-slate-100 focus:border-emerald-400 focus:outline-none"
          >
            <option value="redact_reversible">redact_reversible</option>
            <option value="redact">redact</option>
            <option value="block">block</option>
            <option value="off">off</option>
          </select>
        </div>
        <button
          type="submit"
          className="md:col-span-5 inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-500 px-4 py-2.5 text-sm font-semibold text-slate-950 shadow-lg shadow-emerald-500/20 hover:brightness-110 transition"
        >
          <Plus className="h-4 w-4" />
          Issue Virtual Key
        </button>
      </form>

      {createdRawKey && (
        <div className="rounded-2xl border border-emerald-400/35 bg-emerald-500/10 p-5 text-sm">
          <div className="font-semibold text-emerald-300">
            New Virtual Key created (copy now — stored as SHA-256 hash only):
          </div>
          <code className="mt-2 block rounded-lg bg-black/50 border border-emerald-500/20 px-3 py-2 font-mono text-emerald-100 select-all">
            {createdRawKey}
          </code>
        </div>
      )}

      <div className="glass-panel rounded-2xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-black/30 text-[11px] font-semibold uppercase tracking-wider text-slate-400 border-b border-white/[0.06]">
              <tr>
                <th className="px-6 py-3">Name</th>
                <th className="px-4 py-3">Prefix</th>
                <th className="px-4 py-3">Limits</th>
                <th className="px-4 py-3">PII Policy</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-6 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.05]">
              {keys.map((k) => (
                <tr key={k.id} className="hover:bg-white/[0.03] transition">
                  <td className="px-6 py-3.5 font-semibold text-white">{k.name}</td>
                  <td className="px-4 py-3.5 font-mono text-xs text-slate-300">
                    {k.key_prefix}...
                  </td>
                  <td className="px-4 py-3.5 text-xs text-slate-300 tabular-nums">
                    {k.rpm_limit} RPM · ${k.daily_budget_usd}/day
                  </td>
                  <td className="px-4 py-3.5">
                    <span className="rounded-full border border-amber-500/25 bg-amber-500/10 px-2.5 py-0.5 text-[11px] font-mono text-amber-300">
                      {k.pii_mode}
                    </span>
                  </td>
                  <td className="px-4 py-3.5">
                    <button
                      onClick={() => toggleActive(k)}
                      className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold transition ${
                        k.is_active
                          ? "bg-emerald-500/12 border-emerald-500/30 text-emerald-300"
                          : "bg-white/[0.04] border-white/10 text-slate-400"
                      }`}
                    >
                      {k.is_active ? "Active" : "Disabled"}
                    </button>
                  </td>
                  <td className="px-6 py-3.5 text-right">
                    <button
                      onClick={() => removeKey(k.id)}
                      className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-500/15 hover:text-rose-400 transition"
                      title="Delete key"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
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
