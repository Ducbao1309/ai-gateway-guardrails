"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  KeyRound,
  LayoutDashboard,
  Play,
  ShieldCheck,
} from "lucide-react";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/playground", label: "Playground", icon: Play },
  { href: "/keys", label: "Virtual Keys", icon: KeyRound },
  { href: "/guardrails", label: "Guardrails Lab", icon: ShieldCheck },
  { href: "/logs", label: "Request Logs", icon: Activity },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="w-64 shrink-0 border-r border-slate-800 bg-slate-900/60 p-5 flex flex-col justify-between">
      <div>
        <div className="mb-8 flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <div className="font-semibold tracking-tight text-slate-100">
              AegisGate
            </div>
            <div className="text-xs text-slate-400">AI Gateway &amp; Guardrails</div>
          </div>
        </div>

        <nav className="space-y-1.5">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                  active
                    ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                    : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-100"
                }`}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs text-slate-400">
        <div className="font-medium text-slate-300 mb-1">Enterprise AI Gateway</div>
        <div>OpenAI-compatible proxy with Two-Tier Semantic Cache &amp; PII Guardrails.</div>
      </div>
    </aside>
  );
}
