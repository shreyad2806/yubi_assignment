"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Bell, ChevronDown, ClipboardList, FlaskConical, LayoutDashboard, Menu, PhoneCall, ScrollText, Search, Settings, ShieldCheck, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { useDemo } from "@/components/DemoState";
import { Select } from "@/components/ui/fields";
import { RANGE_LABEL } from "@/lib/metrics";
import type { DateRangeKey, EnvironmentKey } from "@/lib/types";

export const NAV = [
  { href: "/", label: "Overview", Icon: LayoutDashboard },
  { href: "/calls", label: "Calls", Icon: PhoneCall },
  { href: "/evaluations", label: "Evaluations", Icon: FlaskConical },
  { href: "/policies", label: "Policies", Icon: ClipboardList },
  { href: "/audit", label: "Audit Log", Icon: ScrollText },
  { href: "/settings", label: "Settings", Icon: Settings },
] as const;

function isActive(pathname: string, href: string) {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(href + "/");
}

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("flex items-center gap-2.5", className)}>
      <span className="flex size-8 items-center justify-center rounded-lg bg-gradient-to-br from-accent to-[#3d2bb0] text-white shadow-inner">
        <ShieldCheck className="size-[18px]" aria-hidden />
      </span>
      <span className="text-[17px] font-semibold tracking-tight text-white">VoiceGuard</span>
    </span>
  );
}

export function SidebarNav({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  return (
    <nav aria-label="Primary" className="flex-1 px-3 py-2">
      <ul className="space-y-0.5">
        {NAV.map(({ href, label, Icon }) => {
          const active = isActive(pathname, href);
          return (
            <li key={href}>
              <Link
                href={href}
                onClick={onNavigate}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                  active ? "bg-navy-700 text-white shadow-[inset_2px_0_0_0_#8b7bff]" : "text-navy-ink hover:bg-navy-800 hover:text-white",
                )}
              >
                <Icon className="size-[18px]" aria-hidden />
                {label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

function SidebarFooter() {
  return (
    <div className="m-3 rounded-md border border-navy-700 bg-navy-800/70 p-3 text-xs leading-snug text-navy-ink">
      <p className="font-medium text-white">Demo workspace</p>
      <p className="mt-0.5">Synthetic data. Backend not connected.</p>
    </div>
  );
}

function TopBar({ onMenu }: { onMenu: () => void }) {
  const router = useRouter();
  const { range, setRange, env, setEnv } = useDemo();
  const [q, setQ] = React.useState("");
  const [menuOpen, setMenuOpen] = React.useState(false);
  const menuRef = React.useRef<HTMLDivElement>(null);

  React.useEffect(() => {
    if (!menuOpen) return;
    const close = (e: MouseEvent) => {
      if (!menuRef.current?.contains(e.target as Node)) setMenuOpen(false);
    };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setMenuOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", esc);
    };
  }, [menuOpen]);

  return (
    <header className="sticky top-0 z-30 flex flex-wrap items-center gap-2 border-b border-line bg-surface/95 px-3 py-2 backdrop-blur sm:px-5 lg:flex-nowrap">
      <button type="button" onClick={onMenu} aria-label="Open navigation" className="rounded-md p-2 text-ink-2 hover:bg-subtle lg:hidden">
        <Menu className="size-5" aria-hidden />
      </button>
      <Select
        label="Environment"
        value={env}
        onChange={(v) => setEnv(v as EnvironmentKey)}
        options={[
          { value: "demo", label: "Environment: Demo" },
          { value: "local", label: "Environment: Local" },
        ]}
        className="w-44"
      />
      <Select
        label="Date range"
        value={range}
        onChange={(v) => setRange(v as DateRangeKey)}
        options={(Object.keys(RANGE_LABEL) as DateRangeKey[]).map((k) => ({ value: k, label: RANGE_LABEL[k] }))}
        className="w-40"
      />
      <form
        role="search"
        className="relative order-last w-full lg:order-none lg:ml-auto lg:w-80"
        onSubmit={(e) => {
          e.preventDefault();
          router.push(q.trim() ? `/calls?q=${encodeURIComponent(q.trim())}` : "/calls");
        }}
      >
        <Search className="pointer-events-none absolute left-2.5 top-2.5 size-4 text-ink-3" aria-hidden />
        <input
          type="search"
          aria-label="Search calls by ID or transcript text"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search call ID or transcript…"
          className="h-9 w-full rounded-md border border-line-strong bg-canvas pl-8 pr-3 text-sm placeholder:text-ink-3 focus:border-accent focus:bg-surface focus:outline-none focus:ring-2 focus:ring-accent/25"
        />
      </form>
      <button type="button" aria-label="Notifications (none)" className="ml-auto rounded-md p-2 text-ink-2 hover:bg-subtle lg:ml-0">
        <Bell className="size-[18px]" aria-hidden />
      </button>
      <div ref={menuRef} className="relative">
        <button
          type="button"
          onClick={() => setMenuOpen((o) => !o)}
          aria-haspopup="menu"
          aria-expanded={menuOpen}
          className="flex items-center gap-2 rounded-md p-1 pr-2 hover:bg-subtle"
        >
          <span className="flex size-8 items-center justify-center rounded-full bg-accent text-xs font-semibold text-white">SD</span>
          <span className="hidden text-left leading-tight sm:block">
            <span className="block text-[13px] font-medium text-ink">Shreya Desai</span>
            <span className="block text-xs text-ink-3">Safety Admin</span>
          </span>
          <ChevronDown className="size-4 text-ink-3" aria-hidden />
        </button>
        {menuOpen ? (
          <div role="menu" className="vg-in absolute right-0 mt-1 w-56 rounded-lg border border-line bg-surface p-1 shadow-xl">
            <p className="px-3 py-2 text-xs text-ink-3">s.desai@northwind.example</p>
            <Link role="menuitem" href="/settings" onClick={() => setMenuOpen(false)} className="block rounded-md px-3 py-2 text-sm text-ink hover:bg-subtle">
              Workspace settings
            </Link>
            <Link role="menuitem" href="/audit" onClick={() => setMenuOpen(false)} className="block rounded-md px-3 py-2 text-sm text-ink hover:bg-subtle">
              Audit log
            </Link>
            <p className="border-t border-line px-3 py-2 text-xs text-ink-3">Sign-out is unavailable in the demo.</p>
          </div>
        ) : null}
      </div>
    </header>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const [drawer, setDrawer] = React.useState(false);
  const pathname = usePathname();
  const { env } = useDemo();

  React.useEffect(() => setDrawer(false), [pathname]);
  React.useEffect(() => {
    if (!drawer) return;
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setDrawer(false);
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, [drawer]);

  return (
    <div className="min-h-screen lg:pl-60">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[70] focus:rounded-md focus:bg-accent focus:px-3 focus:py-2 focus:text-white">
        Skip to content
      </a>
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-60 flex-col bg-navy-900 lg:flex">
        <div className="px-5 pb-4 pt-5">
          <Logo />
          <p className="mt-1 pl-[42px] text-[11px] leading-tight text-navy-ink/70">Voice Agent Safety Intelligence</p>
        </div>
        <SidebarNav />
        <SidebarFooter />
      </aside>

      {drawer ? (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 bg-navy-950/60" onClick={() => setDrawer(false)} aria-hidden />
          <aside role="dialog" aria-modal="true" aria-label="Navigation" className="vg-in absolute inset-y-0 left-0 flex w-64 flex-col bg-navy-900">
            <div className="flex items-center justify-between px-5 pb-4 pt-5">
              <Logo />
              <button type="button" onClick={() => setDrawer(false)} aria-label="Close navigation" className="rounded-md p-1.5 text-navy-ink hover:bg-navy-800">
                <X className="size-5" aria-hidden />
              </button>
            </div>
            <SidebarNav onNavigate={() => setDrawer(false)} />
            <SidebarFooter />
          </aside>
        </div>
      ) : null}

      <TopBar onMenu={() => setDrawer(true)} />
      {env === "local" ? (
        <div className="border-b border-warn-line bg-warn-soft px-5 py-1.5 text-[13px] text-warn" role="status">
          Local environment selected — no API is connected, so this view still shows demo fixtures.
        </div>
      ) : null}
      <main id="main" className="mx-auto w-full max-w-[1400px] px-3 py-5 sm:px-5 lg:py-6">
        {children}
      </main>
    </div>
  );
}
