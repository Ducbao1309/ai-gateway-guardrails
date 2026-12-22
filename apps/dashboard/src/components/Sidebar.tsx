"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  KeyRound,
  LayoutDashboard,
  Play,
  ShieldCheck,
  Zap,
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
    <aside className="w-64 shrink-0 border-r border-white/[0.07] bg-[#070b0f]/90 backdrop-blur-xl p-5 flex flex-col justify-between">
      <div>
        <Link href="/" className="mb-8 flex items-center gap-3 group">
          <div className="relative flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-400 to-teal-600 text-slate-950 shadow-lg shadow-emerald-500/20">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <div className="font-bold tracking-tight text-white text-[15px] leading-none">
              Aegis<span className="text-emerald-400">Gate</span>
            </div>
            <div className="text-[11px] text-slate-400 mt-1 font-medium">
              AI Gateway &amp; Guardrails
            </div>
          </div>
        </Link>

        <div className="text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500 px-3 mb-2">
          Control Plane
        </div>
        <nav className="space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${
                  active
                    ? "bg-emerald-500/12 text-emerald-300 border border-emerald-400/25 shadow-[0_0_20px_rgba(16,185,129,0.08)]"
                    : "text-slate-400 hover:bg-white/[0.04] hover:text-slate-100 border border-transparent"
                }`}
              >
                {active && (
                  <span className="absolute left-0 top-2.5 bottom-2.5 w-0.5 rounded-full bg-emerald-400" />
                )}
                <Icon className="h-4 w-4" />
                {item.label}
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="rounded-xl border border-emerald-500/15 bg-emerald-500/[0.04] p-3.5 text-xs space-y-1.5">
        <div className="flex items-center gap-2 font-semibold text-emerald-300">
          <span className="relative flex h-2 w-2">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
            <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-400" />
          </span>
          Enterprise AI Gateway
        </div>
        <div className="text-slate-400 text-[11px] leading-relaxed">
          OpenAI-compatible proxy with Two-Tier Semantic Cache, PII Redaction &amp; Auto-Fallback.
        </div>
        <div className="pt-1 flex items-center gap-1 text-[10px] font-mono text-teal-400/80">
          <Zap className="h-3 w-3" /> Prometheus /metrics active
        </div>
      </div>
    </aside>
  );
}
