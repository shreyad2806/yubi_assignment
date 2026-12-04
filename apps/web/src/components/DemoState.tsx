"use client";

import * as React from "react";
import { CheckCircle2, Info, X } from "lucide-react";
import type { DateRangeKey, EnvironmentKey, Policy } from "@/lib/types";
import { POLICIES } from "@/lib/mock-data/policies";
import { cn } from "@/lib/utils";

interface Toast {
  id: number;
  message: string;
  tone: "info" | "success";
}

interface DemoStateValue {
  range: DateRangeKey;
  setRange: (r: DateRangeKey) => void;
  env: EnvironmentKey;
  setEnv: (e: EnvironmentKey) => void;
  reviewed: Set<string>;
  markReviewed: (callId: string) => void;
  policies: Policy[];
  upsertPolicy: (p: Policy) => void;
  togglePolicy: (id: string, enabled: boolean) => void;
  toast: (message: string, tone?: Toast["tone"]) => void;
}

const Ctx = React.createContext<DemoStateValue | null>(null);

export function useDemo() {
  const v = React.useContext(Ctx);
  if (!v) throw new Error("useDemo must be used within DemoStateProvider");
  return v;
}

/**
 * In-memory mock state. Nothing here is persisted — a full page reload resets it.
 * This is intentional until backend endpoints exist.
 */
export function DemoStateProvider({ children }: { children: React.ReactNode }) {
  const [range, setRange] = React.useState<DateRangeKey>("7d");
  const [env, setEnv] = React.useState<EnvironmentKey>("demo");
  const [reviewed, setReviewed] = React.useState<Set<string>>(() => new Set());
  const [policies, setPolicies] = React.useState<Policy[]>(POLICIES);
  const [toasts, setToasts] = React.useState<Toast[]>([]);
  const nextId = React.useRef(1);

  const toast = React.useCallback((message: string, tone: Toast["tone"] = "info") => {
    const id = nextId.current++;
    setToasts((t) => [...t, { id, message, tone }]);
    window.setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 5000);
  }, []);

  const value = React.useMemo<DemoStateValue>(
    () => ({
      range,
      setRange,
      env,
      setEnv,
      reviewed,
      markReviewed: (id) => setReviewed((s) => new Set(s).add(id)),
      policies,
      upsertPolicy: (p) =>
        setPolicies((list) => (list.some((x) => x.id === p.id) ? list.map((x) => (x.id === p.id ? p : x)) : [...list, p])),
      togglePolicy: (id, enabled) =>
        setPolicies((list) => list.map((p) => (p.id === id ? { ...p, enabled, localDraft: true } : p))),
      toast,
    }),
    [range, env, reviewed, policies, toast],
  );

  return (
    <Ctx.Provider value={value}>
      {children}
      <div className="pointer-events-none fixed inset-x-0 bottom-4 z-[60] flex flex-col items-center gap-2 px-4" aria-live="polite" role="status">
        {toasts.map((t) => (
          <div key={t.id} className={cn("vg-in pointer-events-auto flex max-w-md items-start gap-2 rounded-lg border bg-navy-900 px-3.5 py-2.5 text-sm text-white shadow-xl", "border-navy-700")}>
            {t.tone === "success" ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-emerald-400" aria-hidden /> : <Info className="mt-0.5 size-4 shrink-0 text-indigo-300" aria-hidden />}
            <span>{t.message}</span>
            <button type="button" aria-label="Dismiss" onClick={() => setToasts((l) => l.filter((x) => x.id !== t.id))} className="-mr-1 ml-1 rounded p-0.5 text-white/60 hover:text-white">
              <X className="size-3.5" aria-hidden />
            </button>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}
