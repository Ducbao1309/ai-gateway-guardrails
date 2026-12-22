"use client";

import { useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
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
        <h1 className="text-2xl font-bold tracking-tight">Virtual Keys</h1>
        <p className="text-sm text-slate-400 mt-1">
          Issue tenant keys with RPM throttling, daily spend limits, and PII policies.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200">
          {error}
        </div>
      )}

      <form
        onSubmit={handleCreate}
        className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 grid grid-cols-1 md:grid-cols-5 gap-3 items-end"
      >
        <div className="md:col-span-2">
          <label className="block text-xs text-slate-400 mb-1">Key Name</label>
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Production DevSecOps Bot"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">RPM Limit</label>
          <input
            type="number"
            value={rpmLimit}
            onChange={(e) => setRpmLimit(Number(e.target.value))}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">Daily Budget ($)</label>
          <input
            type="number"
            step="0.5"
            value={budget}
            onChange={(e) => setBudget(Number(e.target.value))}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">PII Mode</label>
          <select
            value={piiMode}
            onChange={(e) => setPiiMode(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
          >
            <option value="redact_reversible">redact_reversible</option>
            <option value="redact">redact</option>
            <option value="block">block</option>
            <option value="off">off</option>
          </select>
        </div>
        <button
          type="submit"
          className="md:col-span-5 inline-flex items-center justify-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-500"
        >
          <Plus className="h-4 w-4" />
          Issue Virtual Key
        </button>
      </form>

      {createdRawKey && (
        <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-4 text-sm">
          <div className="font-semibold text-emerald-300">
            New Virtual Key created (copy now — stored as SHA-256 hash only):
          </div>
          <code className="mt-1 block font-mono text-emerald-100 select-all">
            {createdRawKey}
          </code>
        </div>
      )}

      <div className="rounded-xl border border-slate-800 bg-slate-900/50 overflow-hidden">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-900 text-xs uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">Name</th>
              <th className="px-4 py-3">Prefix</th>
              <th className="px-4 py-3">Limits</th>
              <th className="px-4 py-3">PII Mode</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {keys.map((k) => (
              <tr key={k.id}>
                <td className="px-4 py-3 font-medium">{k.name}</td>
                <td className="px-4 py-3 font-mono text-xs text-slate-300">
                  {k.key_prefix}...
                </td>
                <td className="px-4 py-3 text-xs text-slate-300">
                  {k.rpm_limit} RPM · ${k.daily_budget_usd}/day
                </td>
                <td className="px-4 py-3 text-xs font-mono text-amber-300">
                  {k.pii_mode}
                </td>
                <td className="px-4 py-3">
                  <button
                    onClick={() => toggleActive(k)}
                    className={`rounded px-2 py-0.5 text-xs ${
                      k.is_active
                        ? "bg-emerald-500/15 text-emerald-300"
                        : "bg-slate-800 text-slate-400"
                    }`}
                  >
                    {k.is_active ? "Active" : "Disabled"}
                  </button>
                </td>
                <td className="px-4 py-3 text-right">
                  <button
                    onClick={() => removeKey(k.id)}
                    className="text-slate-400 hover:text-rose-400"
                    title="Delete key"
                  >
                    <Trash2 className="h-4 w-4 inline" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
