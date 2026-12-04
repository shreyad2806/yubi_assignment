import { Lock, Sparkles, AlertOctagon, AlertTriangle, CheckCircle2, CircleHelp, CircleSlash, Eye, ShieldAlert, XCircle } from "lucide-react";
import type { CallStatus, FindingOutcome, Severity } from "@/lib/types";
import { cn } from "@/lib/utils";

const base = "inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2 py-0.5 text-xs font-medium leading-4";

const STATUS: Record<CallStatus, { label: string; cls: string; Icon: typeof CheckCircle2 }> = {
  passed: { label: "Passed", cls: "bg-ok-soft text-ok border-ok-line", Icon: CheckCircle2 },
  violation: { label: "Violation", cls: "bg-crit-soft text-crit border-crit-line", Icon: XCircle },
  needs_review: { label: "Needs review", cls: "bg-warn-soft text-warn border-warn-line", Icon: Eye },
  error: { label: "Error", cls: "bg-grey-soft text-ink-2 border-line-strong", Icon: AlertOctagon },
};

export function StatusBadge({ status, className }: { status: CallStatus; className?: string }) {
  const { label, cls, Icon } = STATUS[status];
  return (
    <span className={cn(base, cls, className)}>
      <Icon className="size-3" aria-hidden />
      {label}
    </span>
  );
}

const OUTCOME: Record<FindingOutcome, { label: string; status: CallStatus | "na" }> = {
  pass: { label: "Pass", status: "passed" },
  violation: { label: "Violation", status: "violation" },
  needs_review: { label: "Needs review", status: "needs_review" },
  not_applicable: { label: "Not applicable", status: "na" },
  evaluation_error: { label: "Evaluation error", status: "error" },
};

export function OutcomeBadge({ outcome, className }: { outcome: FindingOutcome; className?: string }) {
  const o = OUTCOME[outcome];
  if (o.status === "na")
    return (
      <span className={cn(base, "bg-grey-soft text-ink-2 border-line-strong", className)}>
        <CircleSlash className="size-3" aria-hidden />
        {o.label}
      </span>
    );
  const s = STATUS[o.status];
  return (
    <span className={cn(base, s.cls, className)}>
      <s.Icon className="size-3" aria-hidden />
      {o.label}
    </span>
  );
}

const SEVERITY: Record<Severity, { label: string; cls: string; Icon: typeof ShieldAlert }> = {
  critical: { label: "Critical", cls: "bg-crit-soft text-crit border-crit-line", Icon: ShieldAlert },
  high: { label: "High", cls: "bg-high-soft text-high border-high-line", Icon: AlertTriangle },
  medium: { label: "Medium", cls: "bg-warn-soft text-warn border-warn-line", Icon: AlertTriangle },
  low: { label: "Low", cls: "bg-grey-soft text-ink-2 border-line-strong", Icon: CircleHelp },
};

export function SeverityBadge({ severity, className }: { severity: Severity | null; className?: string }) {
  if (!severity) return <span className="text-ink-3" aria-label="No severity">—</span>;
  const { label, cls, Icon } = SEVERITY[severity];
  return (
    <span className={cn(base, cls, className)}>
      <Icon className="size-3" aria-hidden />
      {label}
    </span>
  );
}

export function Pill({ children, tone = "neutral", className }: { children: React.ReactNode; tone?: "neutral" | "accent" | "ok" | "warn" | "crit"; className?: string }) {
  const tones = {
    neutral: "bg-subtle text-ink-2 border-line",
    accent: "bg-accent-soft text-accent-strong border-accent-line",
    ok: "bg-ok-soft text-ok border-ok-line",
    warn: "bg-warn-soft text-warn border-warn-line",
    crit: "bg-crit-soft text-crit border-crit-line",
  };
  return <span className={cn(base, tones[tone], className)}>{children}</span>;
}

export function ModePill({ mode }: { mode: "hard_invariant" | "semantic_review" }) {
  return mode === "hard_invariant" ? (
    <Pill tone="accent">
      <Lock className="size-3" aria-hidden /> Hard invariant
    </Pill>
  ) : (
    <Pill>
      <Sparkles className="size-3" aria-hidden /> Semantic review
    </Pill>
  );
}
