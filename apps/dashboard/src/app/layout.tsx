import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { Sidebar } from "@/components/Sidebar";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono" });

export const metadata: Metadata = {
  title: "AegisGate — AI Gateway & Guardrails Console",
  description: "Cost optimization, semantic caching, PII protection, and routing telemetry",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${inter.variable} ${mono.variable}`}>
      <body className="min-h-screen flex obsidian-bg text-slate-100 antialiased">
        <Sidebar />
        <main className="flex-1 overflow-y-auto px-6 py-8 lg:px-10">{children}</main>
      </body>
    </html>
  );
}
