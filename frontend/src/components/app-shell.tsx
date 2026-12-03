"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";

import { getApiBaseUrl } from "@/lib/api";

const NAV_ITEMS = [
  { href: "/", label: "Dashboard" },
  { href: "/projects", label: "Projects" },
];

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-slate-900">
      <header className="border-b border-slate-700/60 bg-[#0f2942] text-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-6 py-4">
          <Link href="/" className="flex items-center gap-3">
            <ShieldCheck className="h-6 w-6 text-sky-300" aria-hidden="true" />
            <span>
              <span className="block text-lg font-semibold leading-tight tracking-tight">
                SiteSentry
              </span>
              <span className="block text-xs text-slate-300">
                Construction Site Intelligence &amp; Material Verification
              </span>
            </span>
          </Link>
          <nav className="flex items-center gap-1 text-sm" aria-label="Primary">
            {NAV_ITEMS.map((item) => {
              const active =
                item.href === "/"
                  ? pathname === "/"
                  : pathname.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={`rounded px-3 py-1.5 font-medium transition-colors ${
                    active
                      ? "bg-white/15 text-white"
                      : "text-slate-300 hover:bg-white/10 hover:text-white"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </div>
      </header>
      <main className="mx-auto w-full max-w-7xl flex-1 px-6 py-8">{children}</main>
      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-6 py-3 text-xs text-slate-500">
          <span>Evidence-first delivery verification · all results come from the live API</span>
          <code className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-700">
            {getApiBaseUrl()}
          </code>
        </div>
      </footer>
    </div>
  );
}
